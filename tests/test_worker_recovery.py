from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Event

from sqlalchemy import select

from apps.api.app.db import repositories
from apps.api.app.db.database import configure_database_for_tests, session_scope
from apps.api.app.db.models import AgentEvent, AnalysisRun, Evidence
from apps.api.app.services import analysis_service
from tests.test_api import sample_analysis


def pending_run(tmp_path):
    configure_database_for_tests(f"sqlite:///{(tmp_path / 'worker.db').as_posix()}")
    with session_scope() as session:
        user = repositories.get_or_create_user(session, "worker-test", "worker@example.com")
        resume = repositories.create_resume(session, user.id, "resume.txt", "Python SQL")
        job = repositories.create_job(session, user.id, "Data Engineer", "Example", "Python SQL")
        run = repositories.create_analysis_run(session, user.id, resume.id, job.id, "Gemini", "gemini-3.8-flash")
        return run.id


def payload():
    return {"resume_text": "Python SQL", "job_description": "Python SQL", "provider": "Gemini", "model": "gemini-3.8-flash"}


def test_concurrent_workers_call_provider_once(tmp_path, monkeypatch):
    run_id = pending_run(tmp_path)
    entered, release = Event(), Event()
    calls = []
    def generate(**kwargs):
        calls.append(1)
        entered.set()
        assert release.wait(10)
        return sample_analysis()
    monkeypatch.setattr(analysis_service, "generate_resume_analysis", generate)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(analysis_service.process_analysis_run, run_id, payload(), "first")
        assert entered.wait(10)
        try:
            second = pool.submit(analysis_service.process_analysis_run, run_id, payload(), "duplicate")
            second.result(timeout=10)
        finally:
            release.set()
        first.result(timeout=10)
    assert len(calls) == 1
    with session_scope() as session:
        assert session.get(AnalysisRun, run_id).status == "completed"
        completed = list(session.scalars(select(AgentEvent).where(AgentEvent.analysis_run_id == run_id, AgentEvent.status == "completed")))
        assert len(completed) == 1


def test_only_one_atomic_claim_succeeds(tmp_path):
    run_id = pending_run(tmp_path)
    def claim(_):
        with session_scope() as session:
            return repositories.claim_analysis_run(session, run_id)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(claim, range(8)))
    assert results.count(True) == 1


def test_recovery_fails_stalled_run_and_blocks_late_result(tmp_path, monkeypatch):
    run_id = pending_run(tmp_path)
    def late_provider(**kwargs):
        with session_scope() as session:
            run = session.get(AnalysisRun, run_id)
            run.processing_deadline = datetime.now(timezone.utc) - timedelta(seconds=1)
        with session_scope() as session:
            assert repositories.recover_stalled_analyses(session) == 1
        return sample_analysis()
    monkeypatch.setattr(analysis_service, "generate_resume_analysis", late_provider)
    analysis_service.process_analysis_run(run_id, payload(), "late-result")
    with session_scope() as session:
        run = session.get(AnalysisRun, run_id)
        assert run.status == "failed"
        assert run.result_json["error"]["type"] == "analysis_stalled"
        assert list(session.scalars(select(Evidence).where(Evidence.analysis_run_id == run_id))) == []
        assert repositories.recover_stalled_analyses(session) == 0
        assert not repositories.claim_analysis_run(session, run_id)


def test_recovery_of_pending_preserves_active_run(tmp_path):
    stale_id = pending_run(tmp_path)
    with session_scope() as session:
        stale = session.get(AnalysisRun, stale_id)
        stale.created_at = datetime.now(timezone.utc) - timedelta(minutes=16)
        active = repositories.create_analysis_run(session, stale.user_id, stale.resume_id, stale.job_id, "Gemini", "gemini-3.8-flash")
        active_id = active.id
        assert repositories.claim_analysis_run(session, active_id)
    with session_scope() as session:
        assert repositories.recover_stalled_analyses(session) == 1
        assert session.get(AnalysisRun, stale_id).status == "failed"
        assert session.get(AnalysisRun, active_id).status == "processing"


def test_late_failure_cannot_replace_success(tmp_path, monkeypatch):
    run_id = pending_run(tmp_path)
    monkeypatch.setattr(analysis_service, "generate_resume_analysis", lambda **_: sample_analysis())
    analysis_service.process_analysis_run(run_id, payload(), "success")
    analysis_service.fail_pending_analysis(run_id, "late queue error")
    analysis_service._record_analysis_failure(run_id, "late_error", "Late error", 0)
    with session_scope() as session:
        assert session.get(AnalysisRun, run_id).status == "completed"


def test_expired_worker_cannot_complete_before_recovery_runs(tmp_path, monkeypatch):
    run_id = pending_run(tmp_path)
    def expired_provider(**kwargs):
        with session_scope() as session:
            session.get(AnalysisRun, run_id).processing_deadline = datetime.now(timezone.utc) - timedelta(seconds=1)
        return sample_analysis()
    monkeypatch.setattr(analysis_service, "generate_resume_analysis", expired_provider)
    analysis_service.process_analysis_run(run_id, payload(), "expired")
    with session_scope() as session:
        assert session.get(AnalysisRun, run_id).status == "processing"
        assert repositories.recover_stalled_analyses(session) == 1
