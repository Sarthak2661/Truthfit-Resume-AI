from fastapi import BackgroundTasks

from apps.api.app.config import analysis_queue_backend, redis_url


def enqueue_analysis(
    background_tasks: BackgroundTasks,
    run_id: str,
    payload: dict,
    request_id: str,
) -> None:
    if analysis_queue_backend() == "rq":
        from redis import Redis
        from rq import Queue

        safe_payload = dict(payload)
        safe_payload["api_key"] = ""
        from apps.api.app.config import runtime_environment
        if runtime_environment() == "production":
            import json
            from source.services.privacy_storage import encrypt_retained_text
            encrypted, nonce = encrypt_retained_text(json.dumps([run_id, safe_payload]))
            safe_payload = {"encrypted": encrypted, "nonce": nonce}
        queue = Queue("truthfit-analysis", connection=Redis.from_url(redis_url()))
        queue.enqueue(
            "apps.api.app.tasks.process_analysis_task",
            run_id,
            safe_payload,
            request_id,
            job_timeout=240,
            result_ttl=0,
            failure_ttl=600,
            ttl=600,
        )
        return

    background_tasks.add_task(process_analysis_locally, run_id, payload, request_id)


def process_analysis_locally(run_id: str, payload: dict, request_id: str) -> None:
    from apps.api.app.tasks import process_analysis_task

    process_analysis_task(run_id, payload, request_id)
