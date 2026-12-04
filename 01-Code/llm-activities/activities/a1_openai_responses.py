"""Activity 1B (A129): the same prompt through the OpenAI Responses API shape.

The official OpenAI Python SDK is pointed at Groq's OpenAI-compatible endpoint and uses the Groq
key, so this is a real Responses API request served by Groq (no OpenAI key needed). The system
prompt becomes `instructions`, the user message becomes `input`.

    uv run --env-file ../.env python -m activities.a1_openai_responses [--timeout 20]
    (add --simulate-429 for the local 429 demo)
"""

import argparse
import sys
import time

import httpx
import openai

from activities.common import (
    DEFAULT_TIMEOUT,
    GROQ_OPENAI_BASE_URL,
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


def make_client(timeout: float, simulate_429: bool = False) -> openai.OpenAI:
    http_client = httpx.Client(transport=simulated_429_transport()) if simulate_429 else None
    return openai.OpenAI(
        api_key=api_key(),
        base_url=GROQ_OPENAI_BASE_URL,
        timeout=timeout,
        max_retries=0,
        http_client=http_client,
    )


def ask(client: openai.OpenAI, system: str = SYSTEM_PROMPT, user: str = USER_PROMPT):
    try:
        return client.responses.create(
            model=MODEL, instructions=system, input=user, max_output_tokens=400
        )
    except openai.RateLimitError as exc:
        raise RateLimited(retry_after_seconds(exc)) from exc


def run(timeout: float, simulate_429: bool = False) -> int:
    client = make_client(timeout, simulate_429)
    print(
        f"API: OpenAI Responses (openai {openai.__version__}) served by Groq at "
        f"{GROQ_OPENAI_BASE_URL}\nmodel: {MODEL}  timeout: {timeout:g} s"
    )
    print(f"instructions: {SYSTEM_PROMPT}\ninput:        {USER_PROMPT}\n")
    started = time.perf_counter()
    try:
        response = with_rate_limit_retries(lambda: ask(client))
    except RateLimited:
        print("Still rate limited after retries. Try again later.", file=sys.stderr)
        return 2
    except openai.APITimeoutError:
        print(f"The request timed out after {timeout:g} s. Nothing was printed.", file=sys.stderr)
        return 3
    except openai.APIConnectionError:
        print("Could not reach the provider (network problem).", file=sys.stderr)
        return 4
    except openai.AuthenticationError:
        print("The API key was rejected. Check GROQ_API_KEY.", file=sys.stderr)
        return 5
    except openai.APIStatusError as exc:
        print(f"The provider returned HTTP {exc.status_code}.", file=sys.stderr)
        return 6
    latency = (time.perf_counter() - started) * 1000
    print("Answer:", response.output_text)
    usage = response.usage
    print_usage(
        "usage",
        input_tokens=usage.input_tokens if usage else None,
        output_tokens=usage.output_tokens if usage else None,
        total_tokens=usage.total_tokens if usage else None,
        latency_ms=round(latency),
    )
    kinds = [item.type for item in response.output]
    print(f"status={response.status} output item types={kinds} model={response.model}")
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
