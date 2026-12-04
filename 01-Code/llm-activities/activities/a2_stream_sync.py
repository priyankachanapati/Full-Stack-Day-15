"""Activity 2B (A131): stream the answer to the terminal with the synchronous Groq client.

Each text piece is printed as soon as it arrives (`flush=True`), so the answer appears
gradually. The script reports time to first token and total time, and token usage from the
final chunk. The loop blocks this thread until the stream ends.

    uv run --env-file ../.env python -m activities.a2_stream_sync
"""

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import groq

from activities.common import DEFAULT_TIMEOUT, MODEL, SYSTEM_PROMPT, api_key, print_usage

ROOT = Path(__file__).parents[1]
PROMPT = "Explain in about 120 words how a help desk should handle a suspected phishing email."


def stream(client: groq.Groq, prompt: str = PROMPT, out=sys.stdout) -> dict:
    started = time.perf_counter()
    first = None
    pieces = 0
    usage = None
    finish = None
    arrivals: list[int] = []  # ms after the request started, one per text piece
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT.split(" Answer")[0]},
            {"role": "user", "content": prompt},
        ],
        stream=True,
        # gpt-oss is a reasoning model: hidden reasoning tokens count against this limit. With
        # 600 tokens and default effort the first run used everything on reasoning (no text).
        reasoning_effort="low",
        max_completion_tokens=1500,
    )
    try:
        for chunk in response:
            text = chunk.choices[0].delta.content if chunk.choices else None
            if text:
                first = first or time.perf_counter()
                pieces += 1
                arrivals.append(round((time.perf_counter() - started) * 1000))
                print(text, end="", flush=True, file=out)
            if chunk.choices and chunk.choices[0].finish_reason:
                finish = chunk.choices[0].finish_reason
            if chunk.x_groq and chunk.x_groq.usage:
                usage = chunk.x_groq.usage
    finally:
        response.close()
    end = time.perf_counter()
    return {
        "pieces": pieces,
        "time_to_first_token_ms": round((first - started) * 1000) if first else None,
        "total_ms": round((end - started) * 1000),
        "prompt_tokens": usage.prompt_tokens if usage else None,
        "completion_tokens": usage.completion_tokens if usage else None,
        "finish_reason": finish,
        "arrivals_ms": arrivals,
    }


def save_timeline(stats: dict, name: str) -> Path:
    out = ROOT / "output" / f"{name}-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.json"
    out.write_text(json.dumps(stats, indent=2) + "\n")
    return out


def timeline_text(arrivals: list[int]) -> str:
    if not arrivals:
        return "no text arrived"
    gaps = [b - a for a, b in zip(arrivals, arrivals[1:], strict=False)]
    return (
        f"{len(arrivals)} pieces, first at {arrivals[0]} ms, last at {arrivals[-1]} ms, "
        f"largest gap {max(gaps, default=0)} ms; first ten at {arrivals[:10]} ms"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    args = parser.parse_args()
    client = groq.Groq(api_key=api_key(), timeout=args.timeout, max_retries=0)
    print(f"Synchronous streaming, model {MODEL}\n")
    try:
        stats = stream(client)
    except groq.RateLimitError:
        sys.exit("\nRate limited (429). Try again in a minute.")
    except groq.APITimeoutError:
        sys.exit(f"\nTimed out after {args.timeout:g} s.")
    except groq.APIError as exc:
        sys.exit(f"\nProvider error: {type(exc).__name__}")
    arrivals = stats.pop("arrivals_ms")
    print_usage("stream", **stats)
    print(f"[timeline] {timeline_text(arrivals)}")
    saved = save_timeline({**stats, "arrivals_ms": arrivals}, "stream-sync")
    print(f"Saved the arrival time of every piece to {saved.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
