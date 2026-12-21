from fastapi.testclient import TestClient

from apps.api.app.auth import CurrentUser, get_current_user
from apps.api.app.db.database import configure_database_for_tests
from apps.api.app.main import create_app

TEST_USER_A = CurrentUser(subject="supabase-user-a", email="a@example.com")
TEST_USER_B = CurrentUser(subject="supabase-user-b", email="b@example.com")


def client(tmp_path, current_user: CurrentUser = TEST_USER_A) -> TestClient:
    db_path = tmp_path / "truthfit-test.db"
    configure_database_for_tests(f"sqlite:///{db_path.as_posix()}")
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: current_user
    return TestClient(app)


def sample_analysis() -> dict:
    return {
        "job_details": {
            "job_title": "Data Engineer",
            "company_name": "Northstar Analytics",
        },
        "scores": {
            "overall_match_score": 82,
            "technical_match_score": 90,
            "ats_keyword_coverage_score": 75,
            "eligibility_score": 85,
            "experience_match_score": 80,
            "match_label": "Strong Match",
        },
        "match_summary": {
            "headline": "Strong evidence fit",
            "short_explanation": "The resume supports the core data engineering requirements.",
            "apply_recommendation": "Apply after tailoring",
            "top_strengths": ["SQL", "Python"],
            "top_concerns": ["Add orchestration detail"],
        },
        "skills_analysis": {
            "matched_skills": [
                {
                    "skill": "Python",
                    "category": "Programming",
                    "evidence_status": "Supported",
                    "resume_evidence": "Built Python ETL pipelines.",
                }
            ],
            "missing_skills": [],
            "nice_to_have_skills": [],
        },
        "tailored_resume_content": {
            "tailored_summary": "Data engineer with Python and SQL experience.",
            "rewritten_bullets": [
                {
                    "original_or_source": "Worked on data tasks.",
                    "rewritten": "Built Python ETL pipelines with SQL validation.",
                    "evidence_status": "Supported",
                    "why_improved": "Adds supported tools and scope.",
                }
            ],
        },
        "before_after_bullets": [
            {
                "before": "Worked on data tasks.",
                "after": "Built Python ETL pipelines with SQL validation.",
            }
        ],
        "resume_fix_suggestions": [
            {"issue": "Missing orchestration detail", "suggested_fix": "Add Airflow or scheduling evidence."}
        ],
        "cover_letter": "Dear hiring team...",
    }


def test_health_and_providers_endpoints(tmp_path):
    api = client(tmp_path)

    health = api.get("/health")
    providers = api.get("/providers")

    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["database"] == "ok"
    assert providers.status_code == 200
    assert providers.json()["providers"][0]["name"] == "Gemini"


def test_protected_routes_require_authentication(tmp_path):
    db_path = tmp_path / "truthfit-unauthenticated.db"
    configure_database_for_tests(f"sqlite:///{db_path.as_posix()}")
    api = TestClient(create_app())

    assert api.get("/analysis").status_code == 401
    assert api.get("/dashboard/summary").status_code == 401
    assert api.get("/tracker").status_code == 401
    assert (
        api.post(
            "/resumes/parse",
            files={"file": ("resume.txt", b"Python SQL", "text/plain")},
        ).status_code
        == 401
    )


def test_parse_resume_redacts_personal_details(tmp_path):
    api = client(tmp_path)
    resume = b"Sarthak Srivastava\nsarthak@example.com\nPython SQL PostgreSQL"

    response = api.post(
        "/resumes/parse",
        files={"file": ("resume.txt", resume, "text/plain")},
    )

    body = response.json()
    assert response.status_code == 200
    assert body["filename"] == "resume.txt"
    assert "Python SQL PostgreSQL" in body["text"]
    assert "sarthak@example.com" not in body["redacted_text"]
    assert "[REDACTED" in body["redacted_text"]
    assert "overview" in body["sections"]
    assert body["ats_formatting_checks"]
    assert {item["check"] for item in body["ats_formatting_checks"]} >= {
        "File type",
        "Section headings",
        "Measurable impact",
    }
    assert response.headers["x-request-id"]


def test_parse_job_combines_file_text_and_pasted_text(tmp_path):
    api = client(tmp_path)

    response = api.post(
        "/jobs/parse",
        files={"file": ("job.txt", b"Uploaded JD text", "text/plain")},
        data={"pasted_text": "Pasted JD text", "job_link": "https://example.com/job/123"},
    )

    body = response.json()
    assert response.status_code == 200
    assert body["text"] == "Uploaded JD text\n\nPasted JD text"
    assert body["job_link"] == "https://example.com/job/123"


def test_parse_job_returns_hard_and_preferred_requirements(tmp_path):
    api = client(tmp_path)

    response = api.post(
        "/jobs/parse",
        data={
            "pasted_text": (
                "Required experience with Python and SQL pipelines.\n"
                "Preferred experience with Airflow orchestration."
            )
        },
    )

    body = response.json()
    assert response.status_code == 200
    assert body["hard_requirements"] == ["Required experience with Python and SQL pipelines."]
    assert body["preferred_requirements"] == ["Preferred experience with Airflow orchestration."]


def test_parse_job_respects_requirement_section_boundaries(tmp_path):
    api = client(tmp_path)

    response = api.post(
        "/jobs/parse",
        data={
            "pasted_text": (
                "Required Qualifications\n"
                "- Strong Python and SQL skills.\n"
                "- Experience with PostgreSQL.\n"
                "Nice to Have\n"
                "- Workflow orchestration experience with Airflow.\n"
                "- Cloud deployment experience."
            )
        },
    )

    body = response.json()
    assert response.status_code == 200
    assert body["hard_requirements"] == [
        "Strong Python and SQL skills.",
        "Experience with PostgreSQL.",
    ]
    assert body["preferred_requirements"] == [
        "Workflow orchestration experience with Airflow.",
        "Cloud deployment experience.",
    ]


def test_parse_job_extracts_project_role_metadata(tmp_path):
    api = client(tmp_path)

    response = api.post(
        "/jobs/parse",
        data={
            "pasted_text": (
                "About the job\n"
                "Project Role : Data Engineer  Project Role Description : Design and maintain data solutions.\n"
                "Must have skills : Snowflake Data Warehouse\n"
                "Minimum 3 Year(s) Of Experience Is Required"
            )
        },
    )

    body = response.json()
    assert response.status_code == 200
    assert body["job_title"] == "Data Engineer"
    assert body["company"] == ""


def test_parse_job_extracts_title_and_company_from_header_lines(tmp_path):
    api = client(tmp_path)

    response = api.post(
        "/jobs/parse",
        data={
            "pasted_text": (
                "Data Engineer\n"
                "Northstar Analytics\n"
                "Hybrid - New York, NY\n"
                "Required experience with Python and SQL pipelines."
            )
        },
    )

    body = response.json()
    assert response.status_code == 200
    assert body["job_title"] == "Data Engineer"
    assert body["company"] == "Northstar Analytics"


def test_run_analysis_stores_completed_result(monkeypatch, tmp_path):
    from apps.api.app.services import analysis_service

    monkeypatch.setattr(analysis_service, "generate_resume_analysis", lambda **_: sample_analysis())
    api = client(tmp_path)

    response = api.post(
        "/analysis/run",
        json={
            "resume_text": "Sarthak Srivastava\nsarthak@example.com\nPython ETL SQL",
            "job_description": "Data Engineer with Python and SQL",
            "provider": "Gemini",
            "model": "gemini-3.8-flash",
            "job_link": "https://example.com/job/123",
            "resume_file_name": "resume.txt",
            "job_title": "Data Engineer",
            "company": "Northstar Analytics",
            "target_region": "India",
            "resume_formatting_checks": [
                {
                    "check": "File type",
                    "status": "Pass",
                    "severity": "Low",
                    "detail": "Uploaded as .txt.",
                    "recommendation": "Use DOCX or a clean text-based PDF.",
                }
            ],
        },
    )

    body = response.json()
    assert response.status_code == 202
    assert body["run_id"]
    assert body["status"] == "pending"
    assert body["status_url"] == f"/analysis/{body['run_id']}"

    stored = api.get(f"/analysis/{body['run_id']}")
    assert stored.status_code == 200
    assert stored.json()["status"] == "completed"
    assert stored.json()["overall_score"] == 82
    assert stored.json()["analysis"]["match_summary"]["headline"] == "Strong evidence fit"
    assert stored.json()["analysis"]["job_details"]["job_link"] == "https://example.com/job/123"
    assert stored.json()["analysis"]["job_details"]["target_region"] == "India"
    assert stored.json()["analysis"]["ats_formatting_checks"][0]["check"] == "File type"

    listed = api.get("/analysis")
    assert listed.status_code == 200
    assert listed.json()["analyses"][0]["run_id"] == body["run_id"]
    assert listed.json()["analyses"][0]["job_title"] == "Data Engineer"

    summary = api.get("/dashboard/summary")
    assert summary.status_code == 200
    assert summary.json()["total_runs"] == 1
    assert summary.json()["completed_runs"] == 1
    assert summary.json()["average_match_score"] == 82.0
    assert summary.json()["score_history"][0]["score"] == 82
    assert summary.json()["resume_versions"][0]["role"] == "Data Engineer"
    assert summary.json()["resume_versions"][0]["latest_resume_file_name"] == "resume.txt"

    saved = api.post(
        f"/tracker/{body['run_id']}",
        json={
            "status": "Applied",
            "notes": "Follow up next week.",
            "priority": "High",
            "applied_at": "2026-11-02",
            "follow_up_date": "2026-11-09",
        },
    )
    assert saved.status_code == 200
    assert saved.json()["tracker_status"] == "Applied"
    assert saved.json()["match_score"] == 82
    assert saved.json()["company"] == "Northstar Analytics"
    assert saved.json()["role"] == "Data Engineer"
    assert saved.json()["job_link"] == "https://example.com/job/123"
    assert saved.json()["notes"] == "Follow up next week."
    assert saved.json()["priority"] == "High"
    assert saved.json()["applied_at"] == "2026-11-02"
    assert saved.json()["follow_up_date"] == "2026-11-09"
    assert saved.json()["analysis_url"] == f"/analysis/{body['run_id']}"

    tracker = api.get("/tracker")
    assert tracker.status_code == 200
    assert tracker.json()["jobs"][0]["run_id"] == body["run_id"]
    assert tracker.json()["jobs"][0]["tracker_status"] == "Applied"

    tracked_summary = api.get("/dashboard/summary").json()
    assert tracked_summary["tracker_status_counts"]["Applied"] == 1
    assert tracked_summary["upcoming_actions"][0]["follow_up_date"] == "2026-11-09"


def test_region_context_is_sent_to_model(monkeypatch, tmp_path):
    from apps.api.app.services import analysis_service

    captured = {}

    def fake_generate_resume_analysis(**kwargs):
        captured.update(kwargs)
        return sample_analysis()

    monkeypatch.setattr(analysis_service, "generate_resume_analysis", fake_generate_resume_analysis)
    api = client(tmp_path)

    response = api.post(
        "/analysis/run",
        json={
            "resume_text": "Python ETL SQL",
            "job_description": "Data Engineer with Snowflake",
            "provider": "Gemini",
            "model": "gemini-3.8-flash",
            "target_region": "GCC",
        },
    )

    assert response.status_code == 202
    assert "Target region: GCC" in captured["job_description"]


def test_tracker_ignores_invalid_legacy_job_link(monkeypatch, tmp_path):
    from apps.api.app.services import analysis_service

    legacy_analysis = sample_analysis()
    legacy_analysis.setdefault("job_details", {})["job_link"] = "Not specified in job description"

    monkeypatch.setattr(
        analysis_service,
        "generate_resume_analysis",
        lambda **_kwargs: legacy_analysis,
    )
    api = client(tmp_path)

    created = api.post(
        "/analysis/run",
        json={
            "resume_text": "Python ETL SQL",
            "job_description": "Data Engineer with Snowflake",
            "provider": "Gemini",
            "model": "gemini-3.8-flash",
        },
    )
    run_id = created.json()["run_id"]
    assert api.post(f"/tracker/{run_id}", json={"status": "Saved"}).status_code == 200

    tracker = api.get("/tracker")
    assert tracker.status_code == 200
    assert tracker.json()["jobs"][0]["job_link"] == ""


def test_completed_analysis_can_be_read_without_rerunning_model(monkeypatch, tmp_path):
    from apps.api.app.services import analysis_service

    calls = {"count": 0}

    def fake_generate_resume_analysis(**_):
        calls["count"] += 1
        return sample_analysis()

    monkeypatch.setattr(analysis_service, "generate_resume_analysis", fake_generate_resume_analysis)
    api = client(tmp_path)

    created = api.post(
        "/analysis/run",
        json={
            "resume_text": "Python ETL SQL",
            "job_description": "Data Engineer with Python and SQL",
            "provider": "Gemini",
            "model": "gemini-3.8-flash",
        },
    ).json()

    stored = api.get(f"/analysis/{created['run_id']}")

    assert stored.status_code == 200
    assert calls["count"] == 1
    assert stored.json()["analysis"]["scores"]["overall_match_score"] == 82


def test_provider_failure_is_persisted_as_failed_run(monkeypatch, tmp_path):
    from apps.api.app.services import analysis_service
    from apps.api.app.db.database import session_scope
    from apps.api.app.db.models import AgentEvent
    from sqlalchemy import select
    from source.ai.errors import ProviderAuthenticationError

    def reject_key(**_kwargs):
        raise ProviderAuthenticationError(
            "invalid API key",
            provider="Gemini",
            model="gemini-3.8-flash",
        )

    monkeypatch.setattr(analysis_service, "generate_resume_analysis", reject_key)
    api = client(tmp_path)

    created = api.post(
        "/analysis/run",
        json={
            "resume_text": "Python ETL SQL",
            "job_description": "Data Engineer with Python and SQL",
            "provider": "Gemini",
            "model": "gemini-3.8-flash",
        },
    )

    assert created.status_code == 202
    stored = api.get(f"/analysis/{created.json()['run_id']}")
    assert stored.status_code == 200
    assert stored.json()["status"] == "failed"
    assert stored.json()["overall_score"] == 0
    assert stored.json()["analysis"]["error"] == {
        "type": "provider_authentication_error",
        "message": "The provider rejected the API key. Check the key and try again.",
    }
    summary = api.get("/dashboard/summary").json()
    assert summary["failed_runs"] == 1
    assert summary["completed_runs"] == 0
    with session_scope() as session:
        events = list(
            session.scalars(select(AgentEvent).where(AgentEvent.analysis_run_id == created.json()["run_id"]))
        )
    assert {event.status for event in events} == {"pending", "processing", "failed"}
    failed_event = next(event for event in events if event.status == "failed")
    assert failed_event.error_type == "provider_authentication_error"


def test_unsupported_provider_model_is_rejected(tmp_path):
    api = client(tmp_path)
    response = api.post(
        "/analysis/run",
        json={
            "resume_text": "Python ETL SQL",
            "job_description": "Data Engineer with Python and SQL",
            "provider": "Gemini",
            "model": "gemini-2.0-flash",
        },
    )
    assert response.status_code == 422


def test_tailor_returns_resume_improvement_sections(tmp_path):
    api = client(tmp_path)

    response = api.post(
        "/tailor",
        json={"analysis": sample_analysis()},
    )

    body = response.json()
    assert response.status_code == 200
    assert body["tailored_resume_content"]["tailored_summary"].startswith("Data engineer")
    assert body["before_after_bullets"][0]["rewritten"].startswith("Built Python")
    assert body["cover_letter"] == "Dear hiring team..."


def test_missing_analysis_run_returns_404(tmp_path):
    api = client(tmp_path)

    response = api.get("/analysis/not-a-real-run")

    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_client_cannot_choose_record_owner(monkeypatch, tmp_path):
    from apps.api.app.services import analysis_service

    monkeypatch.setattr(analysis_service, "generate_resume_analysis", lambda **_: sample_analysis())
    api = client(tmp_path)

    response = api.post(
        "/analysis/run",
        json={
            "resume_text": "Python ETL SQL",
            "job_description": "Data Engineer with Python and SQL",
            "provider": "Gemini",
            "user_email": "victim@example.com",
        },
    )

    assert response.status_code == 422


def test_daily_analysis_quota_blocks_new_runs_but_allows_idempotent_replay(monkeypatch, tmp_path):
    from apps.api.app.services import analysis_service

    monkeypatch.setenv("TRUTHFIT_DAILY_ANALYSIS_QUOTA", "1")
    monkeypatch.setattr(analysis_service, "generate_resume_analysis", lambda **_: sample_analysis())
    api = client(tmp_path)
    payload = {
        "resume_text": "Python ETL SQL",
        "job_description": "Data Engineer with Python and SQL",
        "provider": "Gemini",
    }
    headers = {"Idempotency-Key": "quota-test-request-1"}

    first = api.post("/analysis/run", json=payload, headers=headers)
    replay = api.post("/analysis/run", json=payload, headers=headers)
    blocked = api.post(
        "/analysis/run",
        json={**payload, "job_description": "Another data engineering role"},
        headers={"Idempotency-Key": "quota-test-request-2"},
    )

    assert first.status_code == 202
    assert replay.status_code == 202
    assert replay.json()["run_id"] == first.json()["run_id"]
    assert replay.json()["idempotent_replay"] is True
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"]
    assert "daily analysis limit" in blocked.json()["detail"].lower()


def test_analysis_records_consent_versions_and_provider_usage(monkeypatch, tmp_path):
    from sqlalchemy import select

    from apps.api.app.db.database import session_scope
    from apps.api.app.db.models import AgentEvent, AnalysisRun
    from apps.api.app.services import analysis_service

    monkeypatch.setattr(
        analysis_service,
        "generate_resume_analysis",
        lambda **_: {
            "analysis": sample_analysis(),
            "usage": {
                "provider": "Gemini",
                "requested_model": "gemini-3.8-flash",
                "actual_model": "gemini-3.8-flash",
                "input_tokens": 120,
                "output_tokens": 80,
                "estimated_cost_micros": 15,
            },
        },
    )
    api = client(tmp_path)
    response = api.post(
        "/analysis/run",
        json={
            "resume_text": "Python ETL SQL",
            "job_description": "Data Engineer with Python and SQL",
            "provider": "Gemini",
            "model": "gemini-3.8-flash",
            "analysis_consent": True,
            "consent_version": "2026-11-04",
        },
    )

    assert response.status_code == 202
    with session_scope() as session:
        run = session.scalar(select(AnalysisRun))
        completed = session.scalar(select(AgentEvent).where(AgentEvent.status == "completed"))
        assert run is not None
        assert run.prompt_version == "2026-11-04"
        assert run.schema_version == "v1"
        assert run.consent_version == "2026-11-04"
        assert run.consented_at is not None
        assert run.result_json["analysis_metadata"]["actual_model"] == "gemini-3.8-flash"
        assert completed is not None
        assert completed.input_tokens == 120
        assert completed.output_tokens == 80
        assert completed.estimated_cost_micros == 15


def test_cross_user_analysis_and_tracker_access_returns_404(monkeypatch, tmp_path):
    from apps.api.app.services import analysis_service

    monkeypatch.setattr(analysis_service, "generate_resume_analysis", lambda **_: sample_analysis())
    api = client(tmp_path, TEST_USER_A)

    created = api.post(
        "/analysis/run",
        json={
            "resume_text": "Python ETL SQL",
            "job_description": "Data Engineer with Python and SQL",
            "provider": "Gemini",
            "job_title": "Data Engineer",
            "company": "Northstar Analytics",
        },
    )
    assert created.status_code == 202
    run_id = created.json()["run_id"]

    api.app.dependency_overrides[get_current_user] = lambda: TEST_USER_B

    assert api.get(f"/analysis/{run_id}").status_code == 404
    assert api.post(f"/tracker/{run_id}", json={"status": "Saved"}).status_code == 404
    assert api.get("/analysis").json()["analyses"] == []
    assert api.get("/tracker").json()["jobs"] == []
    assert api.get("/dashboard/summary").json()["total_runs"] == 0


def test_analysis_persists_redacted_resume_only_by_default(monkeypatch, tmp_path):
    from sqlalchemy import select

    from apps.api.app.db.database import session_scope
    from apps.api.app.db.models import Resume
    from apps.api.app.services import analysis_service

    monkeypatch.setattr(analysis_service, "generate_resume_analysis", lambda **_: sample_analysis())
    api = client(tmp_path)
    original = "Sarthak Srivastava\nsarthak@example.com\n+91 99841 50955\nPython SQL"

    response = api.post(
        "/analysis/run",
        json={
            "resume_text": original,
            "job_description": "Data Engineer with Python and SQL",
            "provider": "Gemini",
        },
    )

    assert response.status_code == 202
    with session_scope() as session:
        resume = session.scalar(select(Resume))
        assert resume is not None
        assert resume.parsed_text is None
        assert resume.encrypted_original is None
        assert resume.encryption_nonce is None
        assert resume.original_retained is False
        assert "sarthak@example.com" not in resume.redacted_text
        assert "99841" not in resume.redacted_text


def test_explicit_retention_encrypts_original_resume(monkeypatch, tmp_path):
    import base64
    import os

    from sqlalchemy import select

    from apps.api.app.db.database import session_scope
    from apps.api.app.db.models import Resume
    from apps.api.app.services import analysis_service
    from source.services.privacy_storage import decrypt_retained_text

    monkeypatch.setenv(
        "TRUTHFIT_RETENTION_ENCRYPTION_KEY",
        base64.urlsafe_b64encode(os.urandom(32)).decode("ascii"),
    )
    monkeypatch.setattr(analysis_service, "generate_resume_analysis", lambda **_: sample_analysis())
    api = client(tmp_path)
    original = "Private resume with candidate@example.com and Python experience"

    response = api.post(
        "/analysis/run",
        json={
            "resume_text": original,
            "job_description": "Data Engineer with Python",
            "provider": "Gemini",
            "retain_original_resume": True,
        },
    )

    assert response.status_code == 202
    with session_scope() as session:
        resume = session.scalar(select(Resume))
        assert resume is not None
        assert resume.parsed_text is None
        assert resume.original_retained is True
        assert original not in resume.encrypted_original
        assert decrypt_retained_text(resume.encrypted_original, resume.encryption_nonce) == original


def test_account_summary_and_owned_analysis_deletion(monkeypatch, tmp_path):
    from sqlalchemy import func, select

    from apps.api.app.db.database import session_scope
    from apps.api.app.db.models import AgentEvent, AnalysisRun, Evidence, Job, Resume
    from apps.api.app.services import analysis_service

    monkeypatch.setattr(analysis_service, "generate_resume_analysis", lambda **_: sample_analysis())
    api = client(tmp_path)
    created = api.post(
        "/analysis/run",
        json={
            "resume_text": "candidate@example.com\nPython SQL",
            "job_description": "Data Engineer with Python and SQL",
            "provider": "Gemini",
        },
    )
    run_id = created.json()["run_id"]

    summary = api.get("/account/data")
    assert summary.status_code == 200
    assert summary.json()["analyses"] == 1
    assert summary.json()["resumes"] == 1
    assert summary.json()["jobs"] == 1
    assert summary.json()["daily_analyses_used"] == 1
    assert summary.json()["daily_analysis_limit"] == 100

    deleted = api.delete(f"/analysis/{run_id}")
    assert deleted.status_code == 204
    assert api.get(f"/analysis/{run_id}").status_code == 404
    with session_scope() as session:
        assert session.scalar(select(func.count()).select_from(AnalysisRun)) == 0
        assert session.scalar(select(func.count()).select_from(Resume)) == 0
        assert session.scalar(select(func.count()).select_from(Job)) == 0
        assert session.scalar(select(func.count()).select_from(Evidence)) == 0
        assert session.scalar(select(func.count()).select_from(AgentEvent)) == 0


def test_cross_user_cannot_delete_analysis(monkeypatch, tmp_path):
    from apps.api.app.services import analysis_service

    monkeypatch.setattr(analysis_service, "generate_resume_analysis", lambda **_: sample_analysis())
    api = client(tmp_path, TEST_USER_A)
    created = api.post(
        "/analysis/run",
        json={
            "resume_text": "Python SQL",
            "job_description": "Data Engineer with Python and SQL",
            "provider": "Gemini",
        },
    )
    run_id = created.json()["run_id"]

    api.app.dependency_overrides[get_current_user] = lambda: TEST_USER_B

    assert api.delete(f"/analysis/{run_id}").status_code == 404
    api.app.dependency_overrides[get_current_user] = lambda: TEST_USER_A
    assert api.get(f"/analysis/{run_id}").status_code == 200


def test_account_data_deletion_removes_application_records(monkeypatch, tmp_path):
    from sqlalchemy import func, select

    from apps.api.app.db.database import session_scope
    from apps.api.app.db.models import AnalysisRun, Job, Resume, User
    from apps.api.app.services import analysis_service

    monkeypatch.setattr(analysis_service, "generate_resume_analysis", lambda **_: sample_analysis())
    api = client(tmp_path)
    api.post(
        "/analysis/run",
        json={
            "resume_text": "Python SQL",
            "job_description": "Data Engineer with Python and SQL",
            "provider": "Gemini",
        },
    )

    deleted = api.delete("/account/data")

    assert deleted.status_code == 200
    assert deleted.json()["deleted"] == {"analyses": 1, "resumes": 1, "jobs": 1}
    with session_scope() as session:
        assert session.scalar(select(func.count()).select_from(User)) == 0
        assert session.scalar(select(func.count()).select_from(AnalysisRun)) == 0
        assert session.scalar(select(func.count()).select_from(Resume)) == 0
        assert session.scalar(select(func.count()).select_from(Job)) == 0


def test_expired_analysis_cleanup_respects_retention_flag(monkeypatch, tmp_path):
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import select

    from apps.api.app.db.database import session_scope
    from apps.api.app.db.models import AnalysisRun
    from apps.api.app.services import analysis_service
    from apps.api.app.services.privacy_service import cleanup_expired_data

    monkeypatch.setenv("TRUTHFIT_CLEANUP_ENABLED", "true")
    monkeypatch.setattr(analysis_service, "generate_resume_analysis", lambda **_: sample_analysis())
    api = client(tmp_path)
    created = api.post(
        "/analysis/run",
        json={
            "resume_text": "Python SQL",
            "job_description": "Data Engineer with Python and SQL",
            "provider": "Gemini",
        },
    )
    run_id = created.json()["run_id"]
    with session_scope() as session:
        run = session.get(AnalysisRun, run_id)
        run.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)

    assert cleanup_expired_data() == {"analyses": 1, "resumes": 1, "jobs": 1}
    with session_scope() as session:
        assert session.scalar(select(AnalysisRun).where(AnalysisRun.id == run_id)) is None


def test_rq_queue_rejects_browser_api_keys_before_creating_run(monkeypatch, tmp_path):
    monkeypatch.setenv("TRUTHFIT_ANALYSIS_QUEUE", "rq")
    api = client(tmp_path)

    response = api.post(
        "/analysis/run",
        json={
            "resume_text": "Python SQL",
            "job_description": "Data Engineer with Python and SQL",
            "provider": "Gemini",
            "api_key": "must-not-enter-redis",
        },
    )

    assert response.status_code == 400
    assert api.get("/analysis").json()["analyses"] == []


def test_master_resume_is_opt_in_encrypted_and_owned(tmp_path, monkeypatch):
    import base64
    import os
    from apps.api.app.db.database import session_scope
    from apps.api.app.db.models import MasterResume

    monkeypatch.setenv("TRUTHFIT_RETENTION_ENCRYPTION_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode())
    api = client(tmp_path)
    path = "/resumes/master"
    parsed = api.post(
        "/resumes/parse",
        files={"file": ("private.txt", b"Python developer with SQL experience", "text/plain")},
    ).json()
    assert api.get(path).json() is None
    assert api.put(path, json=parsed).status_code == 200
    with session_scope() as session:
        row = session.query(MasterResume).one()
        assert "private.txt" not in row.ciphertext and "Python" not in row.ciphertext
    api.app.dependency_overrides[get_current_user] = lambda: TEST_USER_B
    assert api.get(path).json() is None
    assert api.delete(path).status_code == 204
    api.app.dependency_overrides[get_current_user] = lambda: TEST_USER_A
    assert api.get(path).json()["resume"] == parsed
    assert api.put(path, json={**parsed, "filename": "new.txt"}).is_success
    assert api.get(path).json()["resume"]["filename"] == "new.txt"
    assert api.delete("/account/data").is_success
    assert api.get(path).json() is None


def test_private_profile_sources_and_ownership(tmp_path, monkeypatch):
    import base64
    import os
    from apps.api.app.profile_facts import confirmed_context, unpack
    from apps.api.app.db.models import MasterResume
    from apps.api.app.db.database import session_scope

    monkeypatch.setenv("TRUTHFIT_RETENTION_ENCRYPTION_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode())
    api = client(tmp_path)
    master = "/resumes/master"
    notes = "/profile/notes"
    body = {"text": "Built SQL reports", "category": "projects", "source": "chat"}
    assert api.post(notes, json=body).status_code == 409
    parsed = api.post(
        "/resumes/parse", files={"file": ("x.txt", b"Projects\nExample\n- Built ETL", "text/plain")}
    ).json()
    assert api.put(master, json=parsed).is_success
    result = api.post(notes, json=body).json()
    assert api.post(notes, json=body).json() == result
    path = notes + "/" + result["id"]
    assert not confirmed_context(TEST_USER_A, parsed["text"])
    assert api.post(path + "/approve").is_success
    assert confirmed_context(TEST_USER_A, parsed["text"]) == body["text"]
    assert "Built SQL reports" not in api.get(master).text
    with session_scope() as session:
        row = session.query(MasterResume).one()
        assert any(
            x["association"] == "Example" and x["status"] == "source_backed" for x in unpack(row)["facts"]
        )
    api.app.dependency_overrides[get_current_user] = lambda: TEST_USER_B
    assert api.put(master, json=parsed).is_success
    assert api.delete(path).status_code == 404
    assert api.post(path + "/approve").status_code == 404
    assert api.get("/profile/contributions").json() == []
    api.app.dependency_overrides[get_current_user] = lambda: TEST_USER_A
    assert api.put(master, json={**parsed, "text": "Skills\nSQL"}).is_success
    assert not confirmed_context(TEST_USER_A, parsed["text"])
    assert confirmed_context(TEST_USER_A, "Skills\nSQL") == body["text"]
    assert api.patch(path, json={**body, "text": "Edited"}).is_success
    assert not confirmed_context(TEST_USER_A, "Skills\nSQL")
    assert api.delete(path).is_success
    assert api.post("/profile/github?repository=../bad").status_code == 422
    assert api.post(
        "/profile/certificate", files={"file": ("cert.txt", b"Example certification", "text/plain")}
    ).is_success
    assert api.delete(master).is_success
    assert api.get("/profile/contributions").json() == []


def test_independent_applications(monkeypatch, tmp_path):
    from apps.api.app.services import analysis_service

    def analyze(**kwargs):
        result = sample_analysis()
        result["skills_analysis"] = {
            "matched_skills": [
                {"skill": "Python", "resume_evidence": "Python ETL", "evidence_status": "Supported"}
            ],
            "missing_skills": [{"skill": "Airflow"}],
        }
        return result

    monkeypatch.setattr(analysis_service, "generate_resume_analysis", analyze)
    api = client(tmp_path)

    def submit(link, jd):
        return api.post(
            "/analysis/run",
            json=dict(
                create_application=True,
                resume_text="Skills: Python ETL SQL",
                job_description=jd,
                job_title="Engineer",
                company="Example",
                job_link="https://example.org/jobs/" + link,
            ),
        ).json()["run_id"]

    jd = "Required: Python and SQL. Preferred: Airflow automation."
    a = submit("1", jd)
    assert submit("1/?utm_source=test", jd) == a
    b = submit("2", "Required: SQL and Airflow")
    assert b != a
    result = api.get("/applications").json()
    assert [row["id"] for row in result["rows"]] == [a, b]
    assert result["rows"][0]["supported"] == ["python"]
    assert result["rows"][0]["mandatory"] and result["rows"][0]["preferred"]
    assert result["recurring"] == {"airflow": 2}
    path = "/applications/" + a
    draft = {"version": 0, "text": "Skills: SQL"}
    assert api.post(path, json=draft).is_success
    assert api.post(path, json=draft).status_code == 409
    assert api.post(path, json={**draft, "version": 1, "ready": True}).status_code == 422
    assert api.get("/applications/" + b).json()["versions"] == []
    assert api.get(path).json()["versions"][-1]["state"] == "Draft"
    api.app.dependency_overrides[get_current_user] = lambda: TEST_USER_B
    assert api.get("/applications").json()["rows"] == []
    assert api.get(path).status_code == 404
    assert api.post(path, json=draft).status_code == 404


def test_interview_consent_and_profile_isolation(tmp_path, monkeypatch):
    import base64
    import os
    from apps.api.app.services import analysis_service

    monkeypatch.setenv("TRUTHFIT_RETENTION_ENCRYPTION_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode())
    api = client(tmp_path)
    master = api.post(
        "/resumes/parse", files={"file": ("x.txt", b"Skills: Python and SQL", "text/plain")}
    ).json()
    jd = "Required: automated pipeline scheduling with Airflow. Preferred: AWS."
    data = {"resume_text": master["text"], "job_description": jd}
    questions = api.post("/interview/questions", json=data).json()["questions"]
    assert any("Airflow" in q["prompt"] for q in questions)
    assert any("scheduled" in q["prompt"] for q in questions)
    assert not api.get("/profile/contributions").json()
    answer = "I configured GitHub Actions. Production verification is pending."
    q = next(q for q in questions if "scheduled" in q["prompt"])
    note = dict(
        **data,
        text=answer,
        category=q["category"],
        requirement=q["requirement"],
        prompt=q["prompt"],
        company="Sample",
        job_title="Engineer",
    )
    assert api.post("/profile/interview", json={**note, "requirement": "fabricated"}).status_code == 422
    assert api.post("/profile/interview", json=note).status_code == 409
    assert api.put("/resumes/master", json=master).is_success
    assert api.post("/profile/interview", json={**note, "resume_text": "different"}).status_code == 409
    saved = api.post("/profile/interview", json=note).json()
    assert saved["status"] == "user_confirmed"
    assert api.post("/profile/interview", json=note).json() == saved
    assert len(api.get("/profile/contributions").json()) == 1
    (origin,) = api.get("/profile/contributions").json()[0]["origins"]
    assert origin["requirement"] == q["requirement"] and origin["company"] == "Sample"
    assert len(origin["posting_key"]) == 64
    second = {**data, "use_profile": True, "job_description": "Required: production deployment on AWS."}

    def suggestions(payload):
        return [
            s
            for q in api.post("/interview/questions", json=payload).json()["questions"]
            for s in q["suggestions"]
        ]

    assert suggestions(second)[0] == {"text": answer, "id": saved["id"]}
    assert not suggestions({**second, "use_profile": False})
    assert not suggestions({**second, "resume_text": "unrelated"})
    data["interview_ids"] = [saved["id"]]
    assert api.post("/analysis/run", json=data).status_code == 400
    data["analysis_consent"] = True
    api.app.dependency_overrides[get_current_user] = lambda: TEST_USER_B
    assert not suggestions(second)
    assert api.post("/analysis/run", json=data).status_code == 409
    api.app.dependency_overrides[get_current_user] = lambda: TEST_USER_A
    captured = {}

    def generate(**kwargs):
        captured.update(kwargs)
        return sample_analysis()

    monkeypatch.setattr(analysis_service, "generate_resume_analysis", generate)
    assert api.post("/analysis/run", json=data).status_code == 202
    assert captured["user_projects"] == answer
    assert api.post("/analysis/run", json={**data, "user_projects": "x" * 5000}).status_code == 422
    assert "Airflow" not in captured["formatting_guidance"]
    api.delete("/profile/notes/" + saved["id"])
    assert api.post("/analysis/run", json=data).status_code == 409


def test_rewrite_integrity_and_export(tmp_path, monkeypatch):
    # This test exercises all rewrite modes and validation errors in one window.
    monkeypatch.setenv("TRUTHFIT_ANALYSIS_RATE_LIMIT_REQUESTS", "30")
    import json
    from apps.api.app.services import analysis_service, rewrite

    api = client(tmp_path)
    monkeypatch.setattr(analysis_service, "generate_resume_analysis", lambda **kwargs: sample_analysis())
    data = dict(
        create_application=True,
        resume_text="Skills\nPython and SQL\nProjects\nCreated Python reports.",
        job_description="Required: Python reporting and AWS.",
        company="Example",
        job_title="Engineer",
        analysis_consent=True,
        confirmed_answers=["I tested locally. Production verification is pending."],
    )
    path = "/applications/" + api.post("/analysis/run", json=data).json()["run_id"]
    args = {"mode": "Targeted", "version": 0, "consent": True}
    assert api.post(path + "/rewrite", json={**args, "consent": False}).status_code == 400
    assert api.post(path + "/rewrite", json={**args, "mode": "Custom"}).status_code == 422
    proposed = "Developed enterprise-scale ETL pipelines processing millions of records daily, reducing costs by 40%."
    entailed = True

    def model(prompt, config):
        payload = json.loads(prompt.split("\nDATA\n")[1])
        if isinstance(payload, list):
            assert "AWS" not in str(payload)
            return json.dumps({"verdicts": [{"target": c["target"], "entailed": entailed} for c in payload]})
        return json.dumps({"changes": [{"target": "E002", "text": proposed, "citations": ["E002"]}]})

    monkeypatch.setattr(rewrite, "call_llm_with_retry", model)
    blocked = api.post(path + "/rewrite", json=args).json()
    assert blocked["state"] == "Blocked" and blocked["report"]["numerical"] == 1
    assert api.post(path + "/versions/1/approve").status_code == 409
    assert api.get(path + "/versions/1/export").status_code == 409
    assert api.post(path + "/rewrite", json=args).status_code == 409
    proposed = "Developed Python reports."
    entailed = False
    assert api.post(path + "/rewrite", json={**args, "version": 1}).json()["state"] == "Blocked"
    entailed = True
    for version, mode in enumerate(
        ["Conservative", "Targeted", "ATS-focused", "Complete rewrite", "Custom"], 2
    ):
        result = api.post(
            path + "/rewrite",
            json={**args, "version": version, "mode": mode, "sections": ["Relevant Projects"]},
        ).json()
        assert result["state"] == "Awaiting approval", result
        assert result["report"] == dict(total=3, source_backed=2, confirmed=1, unsupported=0, numerical=0)
        assert "Production verification is pending." in result["text"]
    assert result["text"].startswith("Skills\nPython and SQL\nProjects\nDeveloped Python reports.")
    assert api.get(path + "/versions/7/export").status_code == 409
    build = path + "/versions/7/build/"
    sources = path + "/answer-sources"
    response = api.get(sources)
    assert response.is_success and "no-store" in response.headers["cache-control"]
    assert any("Python" in item["text"] for item in response.json()["facts"].values())
    assert api.get(sources + "?include_profile=true").status_code == 409
    layout_path = path + "/versions/7/layout"
    assert api.put(layout_path, json={}).status_code == 409
    assert api.post(build + "pdf", json={}).status_code == 409
    assert api.post(path + "/versions/7/approve").is_success
    assert api.put(layout_path, json={"template": "Data engineer", "contact_space": True}).is_success
    saved = api.get(path).json()["versions"][6]["layout"]
    assert api.get(sources).json()["approved"] == result["text"]
    assert saved["template"] == "Data engineer" and "contact_space" not in saved
    preview = api.post(build + "preview", json={}).json()
    assert preview["pages"] and preview["diff"]
    for fmt in ("pdf", "docx", "txt", "md", "json"):
        file = api.post(build + fmt, json={})
        assert file.is_success, file.text[:300]
        assert "no-store" in file.headers["cache-control"]
        assert "attachment" in file.headers["content-disposition"]
    assert api.post(build + "pdf", json={"text": "fake"}).status_code == 422
    assert api.post(build + "pdf", json={"order": [1, 1]}).status_code == 422
    assert api.get(path + "/versions/7/export").text == result["text"]
    monkeypatch.setattr(
        rewrite,
        "call_llm_with_retry",
        lambda prompt, config: '{"verdicts":[]}' if "Independently verify" in prompt else '{"changes":[]}',
    )
    assert api.post(path + "/rewrite", json={**args, "version": 7}).status_code == 502
    monkeypatch.setattr(rewrite, "call_llm_with_retry", lambda *args: "{}")
    assert api.post(path + "/rewrite", json={**args, "version": 7}).status_code == 502
    assert len(api.get(path).json()["versions"]) == 7
    api.app.dependency_overrides[get_current_user] = lambda: TEST_USER_B
    assert api.get(sources).status_code == 404
    assert api.post(sources, json={"confirmed": True, "text": "Built tools."}).status_code == 404
    assert api.put(layout_path, json={}).status_code == 404
    assert api.post(build + "docx", json={}).status_code == 404
    assert api.get(path + "/versions/7/export").status_code == 404
    assert api.post(path + "/versions/7/approve").status_code == 404
    assert api.post(path + "/rewrite", json=args).status_code == 404


def test_rewrite_deterministic_checks():
    from apps.api.app.services.rewrite import deterministic

    evidence = ["Data Engineer at Acme in 2022. Built Python workflows."]
    for claim in [
        "Built workflows in AWS",
        "Senior Data Engineer",
        "Data Engineer at Other",
        "Built workflows in 2023",
        "Built 40% more workflows",
        "Built millions of workflows",
    ]:
        assert len(deterministic(claim, evidence)) == 1
    assert not deterministic("Developed Python workflows.", evidence)
    assert deterministic("Deployed in production", ["Deployed locally. Production verification pending."])
    assert deterministic("Tested in production", ["Not tested in production"])


def test_application_answer_sources_opt_in(tmp_path, monkeypatch):
    import base64
    import os
    from apps.api.app.services import analysis_service

    monkeypatch.setenv("TRUTHFIT_RETENTION_ENCRYPTION_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode())
    monkeypatch.setattr(analysis_service, "generate_resume_analysis", lambda **kwargs: sample_analysis())
    api = client(tmp_path)
    parsed = api.post(
        "/resumes/parse", files={"file": ("x.txt", b"Projects\nBuilt SQL tools.", "text/plain")}
    ).json()
    assert api.put("/resumes/master", json=parsed).is_success
    data = dict(
        create_application=True,
        resume_text=parsed["text"],
        company="Test",
        job_title="Developer",
        job_description="Python, SQL and AWS required for reporting.",
        analysis_consent=True,
    )
    run = api.post("/analysis/run", json=data).json()["run_id"]
    url = f"/applications/{run}/answer-sources"
    note = dict(text="Implemented daily scheduling.", category="projects", source="chat")
    item = api.post("/profile/notes", json=note).json()
    assert note["text"] not in api.get(url + "?include_profile=true").text
    assert api.post("/profile/notes/" + item["id"] + "/approve").is_success
    assert note["text"] not in api.get(url).text
    response = api.get(url + "?include_profile=true")
    assert note["text"] in response.text and "AWS" not in response.text
    assert api.delete("/profile/notes/" + item["id"]).is_success
    assert note["text"] not in api.get(url + "?include_profile=true").text
    body = {"text": "I tested Airflow locally."}
    assert api.post(url, json=body).status_code == 422
    assert api.post(url, json={**body, "confirmed": True, "question": "private"}).status_code == 422
    saved = api.post(url, json={**body, "confirmed": True}).json()
    assert saved["status"] == "user_confirmed"
    assert api.post(url, json={**body, "confirmed": True}).json()["id"] == saved["id"]
    assert body["text"] not in api.get(url).text
    assert body["text"] in api.get(url + "?include_profile=true").text
    other = api.post(
        "/resumes/parse", files={"file": ("y.txt", b"Projects\nCreated reports.", "text/plain")}
    ).json()
    assert api.put("/resumes/master", json=other).is_success
    assert api.post(url, json={**body, "confirmed": True}).status_code == 409


def test_portal_action_sentence_redaction():
    from source.services.resume_heatmap import redact_personal_details

    assert redact_personal_details("Built SQL reports.") == "Built SQL reports."
    assert "Jane DOE" not in redact_personal_details("Jane DOE")
    assert "user@example.com" not in redact_personal_details("Built SQL reports. user@example.com")


def test_history_ownership_restoration_and_cleanup(tmp_path, monkeypatch):
    import base64
    import os
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import select
    from apps.api.app.db import history
    from apps.api.app.db.database import session_scope
    from apps.api.app.db.models import AnalysisRun, HISTORY_TABLES
    from apps.api.app.services import analysis_service
    from apps.api.app.services.privacy_service import cleanup_expired_data

    monkeypatch.setenv("TRUTHFIT_RETENTION_ENCRYPTION_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode())
    monkeypatch.setenv("TRUTHFIT_CLEANUP_ENABLED", "true")
    monkeypatch.setattr(analysis_service, "generate_resume_analysis", lambda **_: sample_analysis())
    api = client(tmp_path)
    payload = dict(
        create_application=True,
        resume_text="Projects\nBuilt SQL reports.",
        company="History",
        job_title="Engineer",
        job_description="SQL and Python required.",
        analysis_consent=True,
    )
    rid = api.post("/analysis/run", json=payload).json()["run_id"]
    path = "/applications/" + rid
    first = path + "/versions/0"
    assert api.get(path + "/history").json()["versions"][0]["state"] == "Original"
    assert api.post(first + "/evidence", json={"q": "SQL"}).json()[0]["code"] == "E001"
    assert api.post(path, json={"text": "Created Python reports.", "version": 0}).is_success
    assert "Python" in api.get(first + "/compare?other=1").text
    assert api.post(first + "/restore", json={"latest": 0}).status_code == 409
    assert api.post(first + "/restore", json={"latest": 1}).json()["version"] == 2
    data = api.get(path).json()
    assert data["versions"][1]["text"] == data["base"]
    assert api.post(path + "/versions/2/submit", json={"digest": "a" * 64}).status_code == 409
    assert api.post(first + "/submit", json={"digest": "a" * 64}).is_success
    assert api.post(first + "/submit", json={"digest": "a" * 64}).is_success
    assert api.put(first + "/label", json={"label": "Final application"}).is_success
    timeline = api.get(path + "/history").json()
    assert timeline["versions"][0]["label"] == "Final application"
    assert len(timeline["submissions"]) == 1
    assert timeline["submissions"][0]["created_at"].endswith("+00:00")
    assert all(row["saved"].endswith("+00:00") for row in timeline["versions"])
    assert api.get("/tracker").json()["jobs"][0]["submitted_version"] == 0
    assert api.get("/career").json()["groups"]["Overall"]["Unique postings"] == [1, 1, 0, 0]
    assert api.get("/career/" + rid + "/prepare").json()["version"] == 0
    entry = dict(kind="interview", text="Private STAR example")
    item = api.post(first + "/journal", json=entry).json()["id"]
    url = path + "/journal/" + item
    with session_scope() as session:
        assert entry["text"] not in session.scalar(select(history.answers.c.ciphertext))
    assert api.get(url).json()["text"] == entry["text"]
    api.app.dependency_overrides[get_current_user] = lambda: TEST_USER_B
    assert not api.get("/career").json()["groups"]
    for endpoint in (path + "/history", first + "/compare?other=1", url, "/career/" + rid + "/prepare"):
        assert api.get(endpoint).status_code == 404
    assert api.delete(url).status_code == 404
    assert api.post(first + "/journal", json=entry).status_code == 404
    assert api.post(first + "/restore", json={"latest": 2}).status_code == 404
    assert api.post(first + "/submit", json={"digest": "a" * 64}).status_code == 404
    api.app.dependency_overrides[get_current_user] = lambda: TEST_USER_A
    assert api.delete(url).is_success
    assert api.get(url).status_code == 404
    assert api.post(first + "/journal", json={**entry, "kind": "answers"}).is_success
    with session_scope() as session:
        session.get(AnalysisRun, rid).expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    assert api.get(path + "/history").status_code == 404
    assert api.get("/analysis/" + rid).status_code == 404
    assert not api.get("/tracker").json()["jobs"]
    assert cleanup_expired_data()["analyses"] == 1
    with session_scope() as session:
        for table in HISTORY_TABLES:
            assert not session.scalar(select(table.c.id))


def test_production_requires_verification(monkeypatch):
    import pytest
    from apps.api.app.readiness import require_production_controls

    monkeypatch.setenv("TRUTHFIT_ENV", "production")
    monkeypatch.delenv("TRUTHFIT_HOSTED_VERIFIED", raising=False)
    with pytest.raises(RuntimeError, match="Hosted checks"):
        require_production_controls()


def test_rewrite_shares_the_expensive_request_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("TRUTHFIT_ANALYSIS_RATE_LIMIT_REQUESTS", "1")
    api = client(tmp_path)
    assert api.post("/applications/missing/rewrite", json={}).status_code == 422
    assert api.post("/applications/missing/rewrite", json={}).status_code == 429


def test_revisions_and_meter(tmp_path, monkeypatch):
    from apps.api.app.services import analysis_service
    from apps.api.app.budget import account
    from apps.api.app.db.database import session_scope
    from apps.api.app.db.models import AnalysisRun
    from source.ai.meter import metering
    from source.ai.errors import SpendingLimitError
    from source.ai.providers import ProviderResponse
    import pytest

    monkeypatch.setattr(analysis_service, "generate_resume_analysis", lambda **_: sample_analysis())
    api = client(tmp_path)
    payload = dict(
        create_application=True,
        resume_text="Built SQL reports.",
        company="Acme",
        job_title="Engineer",
        job_description="SQL required.",
        job_link="https://example.org/jobs/42",
        analysis_consent=True,
    )

    def submit(**kwargs):
        return api.post("/analysis/run", json={**payload, **kwargs}).json()["run_id"]

    rid = submit()
    assert rid == submit()
    assert submit(job_description="Python required.") != rid
    assert api.get("/applications").json()["rows"][0]["revision"] or any(
        r["revision"] for r in api.get("/applications").json()["rows"]
    )
    assert submit() == rid
    assert submit(confirmed_answers=["Created Python reports."]) != rid
    assert submit(resume_text="Developed SQL reports.") != rid
    assert submit(target_region="India") != rid
    summary = api.get("/career").json()
    assert summary["analyses"] == 5 and summary["hits"] == 2 and summary["unpriced"] == 2
    assert summary["groups"]["Overall"]["Unique postings"] == [1, 0, 0, 0]
    assert not api.get("/career?end=2000-01-01").json()["groups"]
    assert api.get("/career?start=2025-01-01&end=2024-01-01").status_code == 422
    assert api.post("/tracker/" + rid, json={"status": "Offer"}).is_success
    assert api.get("/career").json()["missingInterview"] == 1
    with session_scope() as s:
        owner = s.get(AnalysisRun, rid).user_id
    monkeypatch.setenv("TRUTHFIT_DAILY_USD", "0.1")
    monkeypatch.setenv("TRUTHFIT_CALL_RESERVE_USD", "0.1")
    with account(owner):
        with metering("Gemini", "sample") as settle:
            settle(ProviderResponse("ok", "Gemini", "sample", "sample", 12, 7))
        with pytest.raises(SpendingLimitError, match="limit"):
            with metering("Gemini", "sample"):
                pass
        monkeypatch.setenv("TRUTHFIT_DAILY_USD", "0")
        monkeypatch.setenv("TRUTHFIT_MONTHLY_USD", "0.1")
        with pytest.raises(SpendingLimitError, match="limit"):
            with metering("Gemini", "sample"):
                pass
    assert api.get("/career").json()["providers"]["Gemini / sample"][:2] == [1, 19]
    api.app.dependency_overrides[get_current_user] = lambda: TEST_USER_B
    monkeypatch.setenv("TRUTHFIT_MONTHLY_USD", "0")
    monkeypatch.setenv(
        "TRUTHFIT_MODEL_PRICING_JSON", '{"sample":{"input_usd_per_million":2,"output_usd_per_million":4}}'
    )
    with account(owner):
        with metering("Gemini", "sample") as settle:
            settle(ProviderResponse("ok", "Gemini", "sample", "sample", 12, 7))
    assert not api.get("/career").json()["providers"]
    assert submit() != rid
    api.app.dependency_overrides[get_current_user] = lambda: TEST_USER_A
    assert api.get("/career").json()["providers"]["Gemini / sample"] == [2, 38, 52, 1, 0]
    monkeypatch.setenv("TRUTHFIT_MODEL_MAX_USD_JSON", '{"sample":0.000050}')
    monkeypatch.setenv("TRUTHFIT_DAILY_USD", "0.100102")
    with account(owner):
        with metering("Gemini", "sample") as settle:
            settle(ProviderResponse("ok", "Gemini", "sample", "sample", 12, 7))
            settle(ProviderResponse("repeat", "Gemini", "sample", "sample", 0, 0))
        with pytest.raises(SpendingLimitError):
            with metering("Gemini", "sample"):
                pass
    report = api.get("/career").json()
    assert report["over"] == 2 and report["held"] == 100000
    assert report["spend"] == [100104, 100104]


def test_outcome_dates():
    from apps.api.app.career import outcome

    tracker = {
        "applied_at": "2026-01-02",
        "status": "Offer",
        "stages": {"Interview": "2026-01-06", "Offer": "2026-01-10"},
    }
    assert outcome(tracker) == ([1, 1, 1, 1], "2026-01-02", 4)
    assert outcome({"status": "Saved"}) == ([1, 0, 0, 0], None, None)
