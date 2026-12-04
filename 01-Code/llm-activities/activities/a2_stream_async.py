"""Activity 2C (A131): asynchronous streaming with AsyncGroq.

Two questions are streamed at the same time on one event loop while a heartbeat task keeps
ticking, which shows what async adds: the program is not blocked while it waits for tokens.
Pieces are prefixed with [A] or [B] so the interleaving is visible.

    uv run --env-file ../.env python -m activities.a2_stream_async
"""

import argparse
import asyncio
import sys
import time

import groq

from activities.a2_stream_sync import save_timeline, timeline_text
from activities.common import DEFAULT_TIMEOUT, MODEL, api_key, print_usage

QUESTIONS = {
    "A": "In two sentences: what is an SLA in IT support?",
    "B": "In two sentences: why mask phone numbers before sending text to an AI model?",
}


async def stream_one(client: groq.AsyncGroq, label: str, question: str, out=sys.stdout) -> dict:
    started = time.perf_counter()
    first, pieces, usage = None, 0, None
    arrivals: list[int] = []
    response = await client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": question}],
        stream=True,
        reasoning_effort="low",
        max_completion_tokens=800,
    )
    try:
        async for chunk in response:
            text = chunk.choices[0].delta.content if chunk.choices else None
            if text:
                first = first or time.perf_counter()
                pieces += 1
                arrivals.append(round((time.perf_counter() - started) * 1000))
                print(f"[{label}]{text}", end="", flush=True, file=out)
            if chunk.x_groq and chunk.x_groq.usage:
                usage = chunk.x_groq.usage
    finally:
        await response.close()
    return {
        "stream": label,
        "pieces": pieces,
        "time_to_first_token_ms": round((first - started) * 1000) if first else None,
        "total_ms": round((time.perf_counter() - started) * 1000),
        "completion_tokens": usage.completion_tokens if usage else None,
        "arrivals_ms": arrivals,
    }


async def heartbeat(ticks: list[float], every: float = 0.1) -> None:
    while True:
        ticks.append(time.perf_counter())
        await asyncio.sleep(every)


async def run(client: groq.AsyncGroq, out=sys.stdout) -> tuple[list[dict], int, float]:
    ticks: list[float] = []
    beat = asyncio.create_task(heartbeat(ticks))
    started = time.perf_counter()
    try:
        results = await asyncio.gather(
            *(stream_one(client, label, q, out) for label, q in QUESTIONS.items())
        )
    finally:
        beat.cancel()
    return list(results), len(ticks), time.perf_counter() - started


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    args = parser.parse_args()
    client = groq.AsyncGroq(api_key=api_key(), timeout=args.timeout, max_retries=0)
    print(f"Asynchronous streaming of two questions at once, model {MODEL}\n")
    try:
        results, ticks, wall = asyncio.run(run(client))
    except groq.RateLimitError:
        sys.exit("\nRate limited (429). Try again in a minute.")
    except groq.APITimeoutError:
        sys.exit(f"\nTimed out after {args.timeout:g} s.")
    except groq.APIError as exc:
        sys.exit(f"\nProvider error: {type(exc).__name__}")
    print()
    for stats in results:
        arrivals = stats.pop("arrivals_ms")
        print_usage("stream", **stats)
        print(f"[timeline {stats['stream']}] {timeline_text(arrivals)}")
        stats["arrivals_ms"] = arrivals
    print_usage("event loop", heartbeat_ticks=ticks, wall_ms=round(wall * 1000))
    saved = save_timeline({"streams": results, "heartbeat_ticks": ticks}, "stream-async")
    print(f"Saved the arrival time of every piece to {saved.name}")


if __name__ == "__main__":
    main()
