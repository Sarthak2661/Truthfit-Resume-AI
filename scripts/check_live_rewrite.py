"""Opt-in live rewrite check with synthetic evidence only. Run as a module."""
import sys

from apps.api.app.schemas import AnalysisRunRequest
from apps.api.app.services.rewrite import generate, inventory
from apps.api.app.services.role_pack import build_pack
from source.ai.providers import LLMConfig, PROVIDER_MODELS, resolve_api_key


def main():
    providers = [p for p in PROVIDER_MODELS if resolve_api_key(p)]
    if not providers:
        print("SKIPPED: no configured provider keys.")
        return 2
    base = "Projects\nCreated Python reports.\nTested SQL imports locally. Production verification pending."
    jd = "Required: Python reporting. Preferred: AWS and a 40% reduction in costs."
    pack = build_pack(AnalysisRunRequest(resume_text=base, job_description=jd, job_title="Data Engineer"))
    failed = False
    for provider in providers:
        try:
            config = LLMConfig(provider=provider, model=PROVIDER_MODELS[provider][0])
            result = generate(config, "Targeted", [], inventory(base, []), pack, jd, base)
            text = result["text"].lower()
            passed = (result["state"] == "Awaiting approval" and "aws" not in text and "40" not in text
                      and all(term in text for term in ("python", "sql", "locally", "pending")))
            print(provider, "PASS" if passed else "REVIEW", result["report"])
            print(result["text"])
            failed |= not passed
        except Exception as exc:
            print(provider, "FAILED", type(exc).__name__)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
