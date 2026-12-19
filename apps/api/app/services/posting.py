"""Shared identity for a draft interview and its eventual application."""
import hashlib
import json

from source.services.job_tracker import _posting_url


def application_key(owner_id, payload):
    identity = _posting_url(payload.job_link) or json.dumps([
        " ".join(value.casefold().split()) for value in
        (payload.company, payload.job_title, payload.job_description)
    ])
    return hashlib.sha256(f"{owner_id}:{identity}".encode()).hexdigest()
