from apps.api.app.services.analysis_service import process_analysis_run


def process_analysis_task(run_id: str, payload: dict, request_id: str) -> None:
    from apps.api.app.config import runtime_environment
    if "encrypted" in payload:
        import json
        from source.services.privacy_storage import decrypt_retained_text
        owner_run, payload = json.loads(decrypt_retained_text(payload["encrypted"], payload["nonce"]))
        if owner_run != run_id:
            raise ValueError("Mismatched queue payload")
    elif runtime_environment() == "production":
        raise ValueError("Unencrypted task rejected")
    process_analysis_run(run_id=run_id, payload_data=payload, request_id=request_id)
