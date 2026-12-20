import pytest

from scripts.evaluate_claims import evaluate


@pytest.mark.evaluation
def test_adversarial_claim_acceptance():
    result = evaluate()
    assert result["escaped"] == 0, result
    assert result["accepted"] == result["valid"] == 16
    assert result["unsupported"] == 34
