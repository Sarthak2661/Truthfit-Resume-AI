"""Offline candidate-claim challenge. Independent reviewer deliberately approves everything."""
from pathlib import Path
import json
from unittest.mock import patch

from apps.api.app.services import rewrite


def evaluate():
    rows = json.loads((Path(__file__).resolve().parents[1] / "evaluations/v1/rewrite-claims.json").read_text())
    unsupported = escaped = valid = accepted = 0
    misses = []
    for i, (jd, source, candidate, supported) in enumerate(rows, 1):
        changes = {"changes": [{"target": "E001", "text": candidate, "citations": ["E001"]}]}
        verdict = {"verdicts": [{"target": "E001", "entailed": True}]}
        with patch.object(rewrite, "call_llm_with_retry", side_effect=[json.dumps(changes), json.dumps(verdict)]):
            result = rewrite.generate(None, "Targeted", [], rewrite.inventory(source, []),
                                      {"sections": [], "regional": ""}, jd, source)
        passed = result["state"] == "Awaiting approval"
        if supported:
            valid += 1
            accepted += int(passed)
        else:
            unsupported += 1
            escaped += int(passed)
            if passed:
                misses.append(i)
    return dict(unsupported=unsupported, escaped=escaped, valid=valid, accepted=accepted, misses=misses,
                unsupported_claim_rate=escaped / unsupported)


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
