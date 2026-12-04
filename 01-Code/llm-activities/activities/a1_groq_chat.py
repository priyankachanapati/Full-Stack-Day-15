"""Activity 1A (A128): first call with a system prompt and a user message, using the Groq SDK.

The curriculum's example is the Anthropic Messages API; Groq is the provider used here (learner's
decision). The shape is the same idea: a system instruction, a user message, a text answer and
token usage. Errors are handled explicitly; the SDK's own retries are switched off.

    uv run --env-file ../.env python -m activities.a1_groq_chat [--timeout 20] [--simulate-429]
"""

import argparse
import sys
import time

import groq
import httpx

from activities.common import (
    DEFAULT_TIMEOUT,
    MODEL,
    SYSTEM_PROMPT,
    USER_PROMPT,
    RateLimited,
    api_key,
    print_usage,
    retry_after_seconds,
    simulated_429_transport,
    with_rate_limit_retries,
)


def make_client(timeout: float, simulate_429: bool = False) -> groq.Groq:
    http_client = httpx.Client(transport=simulated_429_transport()) if simulate_429 else None
    return groq.Groq(api_key=api_key(), timeout=timeout, max_retries=0, http_client=http_client)


def ask(client: groq.Groq, system: str = SYSTEM_PROMPT, user: str = USER_PROMPT):
    try:
        return client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            max_completion_tokens=400,
        )
    except groq.RateLimitError as exc:
        raise RateLimited(retry_after_seconds(exc)) from exc


def run(timeout: float, simulate_429: bool = False) -> int:
    client = make_client(timeout, simulate_429)
    print(f"Provider: Groq  SDK: groq {groq.__version__}  model: {MODEL}  timeout: {timeout:g} s")
    print(f"System: {SYSTEM_PROMPT}\nUser:   {USER_PROMPT}\n")
    started = time.perf_counter()
    try:
        response = with_rate_limit_retries(lambda: ask(client))
    except RateLimited:
        print("Still rate limited after retries. Try again later.", file=sys.stderr)
        return 2
    except groq.APITimeoutError:
        print(f"The request timed out after {timeout:g} s. Nothing was printed.", file=sys.stderr)
        return 3
    except groq.APIConnectionError:
        print("Could not reach the provider (network problem).", file=sys.stderr)
        return 4
    except groq.AuthenticationError:
        print("The API key was rejected. Check GROQ_API_KEY.", file=sys.stderr)
        return 5
    except groq.APIStatusError as exc:
        print(f"The provider returned HTTP {exc.status_code}.", file=sys.stderr)
        return 6
    latency = (time.perf_counter() - started) * 1000
    print("Answer:", response.choices[0].message.content)
    usage = response.usage
    print_usage(
        "usage",
        prompt_tokens=usage.prompt_tokens,
        completion_tokens=usage.completion_tokens,
        total_tokens=usage.total_tokens,
        latency_ms=round(latency),
    )
    print(f"finish_reason={response.choices[0].finish_reason} model={response.model}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    parser.add_argument(
        "--simulate-429", action="store_true", help="local mock that always answers 429"
    )
    args = parser.parse_args()
    if args.simulate_429:
        print("SIMULATED: requests go to a local mock that answers HTTP 429, not to Groq.\n")
    sys.exit(run(args.timeout, args.simulate_429))


if __name__ == "__main__":
    main()
