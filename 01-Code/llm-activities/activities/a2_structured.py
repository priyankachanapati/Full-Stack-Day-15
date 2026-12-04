"""Activity 2A (A130): extract name, company and intent from 5 sample emails into a Pydantic model.

- The request uses Groq structured outputs (`response_format` = strict JSON Schema from the model).
- The answer is still validated with Pydantic, because the code must not trust the provider.
- Invalid output is retried once with the validation error; a second failure gives an explicit
  error record, never a guessed value.
- `--inject-invalid E2` replaces the model's first answer for that email with broken JSON
  (printed as SIMULATED) to show the retry path with a real second call.

    uv run --env-file ../.env python -m activities.a2_structured [--inject-invalid E2]
"""

import argparse
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import groq
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from activities.common import DEFAULT_TIMEOUT, MODEL, api_key

ROOT = Path(__file__).parents[1]
Intent = Literal[
    "purchase_inquiry",
    "support_request",
    "partnership_proposal",
    "job_application",
    "meeting_request",
]
SYSTEM = (
    "Extract the sender's full name, the sender's company and the main intent from the email. "
    "Use only information in the email. Answer with JSON only."
)
BROKEN = '{"name": "Daniel Okafor", "company": "Okafor & Reid", "intent": "complaint"'  # no }


class EmailExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    company: str
    intent: Intent

    @field_validator("name", "company")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value.strip()


def json_schema() -> dict:
    schema = EmailExtraction.model_json_schema()
    return {"name": "email_extraction", "strict": True, "schema": schema}


def validate(text: str) -> EmailExtraction:
    """Raises ValueError with a short reason when the text is not a valid extraction."""
    try:
        return EmailExtraction.model_validate_json(text)
    except ValidationError as exc:
        reasons = "; ".join(
            f"{'.'.join(map(str, e['loc'])) or 'json'}: {e['msg']}" for e in exc.errors()
        )
        raise ValueError(reasons) from exc


def extract(client, email: dict, inject_invalid: bool = False) -> dict:
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Subject: {email['subject']}\n\n{email['body']}"},
    ]
    record = {"id": email["id"], "attempts": [], "input_tokens": 0, "output_tokens": 0}
    for attempt in (1, 2):
        try:
            response = client.chat.completions.create(
                model=MODEL,
                messages=messages,
                response_format={"type": "json_schema", "json_schema": json_schema()},
                max_completion_tokens=400,
            )
            text = response.choices[0].message.content or ""
            record["input_tokens"] += response.usage.prompt_tokens
            record["output_tokens"] += response.usage.completion_tokens
        except groq.BadRequestError as exc:  # Groq rejected output that broke the schema
            text, note = "", f"provider rejected the output (HTTP {exc.status_code})"
        else:
            note = None
        if attempt == 1 and inject_invalid:
            text, note = BROKEN, "SIMULATED invalid output replaced the model's first answer"
        try:
            result = validate(text) if text else None
            if result is None:
                raise ValueError(note or "empty answer")
        except ValueError as exc:
            record["attempts"].append(
                {"attempt": attempt, "valid": False, "error": str(exc), "note": note}
            )
            messages += [
                {"role": "assistant", "content": text or "(no answer)"},
                {"role": "user", "content": f"Invalid: {exc}. Return JSON matching the schema."},
            ]
            continue
        record["attempts"].append({"attempt": attempt, "valid": True, "note": note})
        record["result"] = result.model_dump()
        return record
    record["error"] = "No valid extraction after one retry; needs manual review."
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--inject-invalid", metavar="ID", help="e.g. E2 (simulated bad output)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    args = parser.parse_args()

    # Here the SDK's built-in retry (1 retry for 429/5xx/timeouts) is used on purpose; Activity 1
    # shows the same handling written out by hand.
    client = groq.Groq(api_key=api_key(), timeout=args.timeout, max_retries=1)
    emails = json.loads((ROOT / "data" / "emails.json").read_text())
    print(f"Groq structured outputs, model {MODEL}, schema:\n{json.dumps(json_schema())}\n")
    records = []
    for email in emails:
        started = time.perf_counter()
        record = extract(client, email, inject_invalid=email["id"] == args.inject_invalid)
        record["latency_ms"] = round((time.perf_counter() - started) * 1000)
        records.append(record)
        for a in record["attempts"]:
            state = "valid" if a["valid"] else f"INVALID ({a['error']})"
            print(
                f"{email['id']} attempt {a['attempt']}: {state}"
                + (f"  [{a['note']}]" if a["note"] else "")
            )
        print(
            f"{email['id']} -> {record.get('result') or record['error']}  "
            f"tokens={record['input_tokens']}+{record['output_tokens']} {record['latency_ms']} ms\n"
        )
    valid = sum("result" in r for r in records)
    print(f"Validated extractions: {valid}/{len(records)}")
    out = ROOT / "output" / f"structured-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.json"
    out.write_text(
        json.dumps({"model": MODEL, "inputs": emails, "outputs": records}, indent=2) + "\n"
    )
    print(f"Saved inputs and outputs to {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
