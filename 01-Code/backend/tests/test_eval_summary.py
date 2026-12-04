"""The evaluation arithmetic, checked on hand-made rows (not on real results)."""

import importlib.util
import json

from conftest import ROOT

from ticket_api.ai.settings import AiSettings

spec = importlib.util.spec_from_file_location("run_eval", ROOT / "eval" / "run_eval.py")
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)


def row(i, expected, predicted, attempts=1, invalid=0, error=None, latency=1000) -> dict:
    valid = predicted is not None
    return {
        "id": f"T{i:02}",
        "expected_category": expected,
        "predicted_category": predicted,
        "correct": predicted == expected,
        "valid_output": valid,
        "expected_priority": "low",
        "predicted_priority": "low" if valid else None,
        "status": "ok" if valid else "unavailable",
        "error_kind": error,
        "attempts": attempts,
        "invalid_outputs": invalid,
        "input_tokens": 300 if valid else 0,
        "output_tokens": 100 if valid else 0,
        "latency_ms": latency,
        "emails_masked": 1 if i == 1 else 0,
        "phones_masked": 0,
    }


SETTINGS = AiSettings("groq", "m", 20, 2, None)


def test_dataset_has_20_labelled_synthetic_tickets():
    rows = run_eval.load_tickets()
    assert len(rows) == 20 and len({r["id"] for r in rows}) == 20
    allowed = {"access", "hardware", "software", "network", "facilities", "other"}
    assert {r["expected_category"] for r in rows} == allowed
    assert all(r["expected_priority"] in {"low", "medium", "high"} for r in rows)
    text = json.dumps(rows)
    assert all(d in text for d in ("example.com", "example.net"))  # only reserved domains


def test_summary_counts_accuracy_reliability_tokens_and_latency():
    rows = [row(i, "access", "access", latency=1000 + i) for i in range(1, 17)]
    rows += [row(17, "network", "access"), row(18, "other", "software", attempts=2, invalid=1)]
    rows += [row(19, "hardware", None, attempts=2, invalid=2, error="invalid_output")]
    rows += [row(20, "software", None, attempts=3, error="timeout")]
    s = run_eval.summarise(rows, SETTINGS)
    assert (s["correct"], s["incorrect"], s["category_accuracy"]) == (16, 4, 0.8)
    assert (s["valid_outputs"], s["structured_output_reliability"]) == (18, 0.9)
    assert s["first_attempt_valid"] == 17
    assert (s["invalid_model_outputs"], s["model_outputs_checked"]) == (3, 21)
    assert s["failed_requests"] == ["T19", "T20"] == s["fallback_cases"]
    assert (s["input_tokens"], s["output_tokens"], s["total_tokens"]) == (5400, 1800, 7200)
    assert s["latency_ms_max"] == 1016 and s["emails_masked"] == 1


def test_markdown_table_has_the_required_columns():
    rows = [row(1, "access", "access"), row(2, "network", None, error="timeout")]
    text = run_eval.markdown(rows, run_eval.summarise(rows, SETTINGS), "test")
    assert (
        "| Ticket ID | Expected Category | Predicted Category | Correct? | Valid Output? "
        "| Tokens | Latency |" in text
    )
    assert "| T01 | access | access | Yes | Yes | 400 | 1000 ms |" in text
    assert "| T02 | network | — | No | No | 0 | 1000 ms |" in text
    assert "1/2 = 50%" in text
