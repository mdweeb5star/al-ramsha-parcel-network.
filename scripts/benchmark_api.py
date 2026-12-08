"""Small repeatable HTTP latency baseline; it does not define a production SLO."""

from __future__ import annotations

import argparse
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def request_once(url: str, timeout: float) -> float:
    request = Request(url, headers={"User-Agent": "alramsha-api-benchmark/1.0"})
    started = time.perf_counter()
    try:
        with urlopen(request, timeout=timeout) as response:
            if not 200 <= response.status < 300:
                raise RuntimeError(f"unexpected_http_status:{response.status}")
            response.read()
    except HTTPError as error:
        raise RuntimeError(f"unexpected_http_status:{error.code}") from error
    except URLError as error:
        raise RuntimeError(f"request_failed:{error.reason}") from error
    return (time.perf_counter() - started) * 1000


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(fraction * len(ordered) + 0.999999) - 1))
    return ordered[index]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--path", default="/api/v1/health/live")
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--concurrency", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=5.0)
    args = parser.parse_args()
    if args.count < 1 or args.concurrency < 1 or args.timeout <= 0:
        parser.error("count, concurrency, and timeout must be positive")
    url = f"{args.base_url.rstrip('/')}/{args.path.lstrip('/')}"
    started = time.perf_counter()
    try:
        with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
            latencies = list(
                executor.map(lambda _: request_once(url, args.timeout), range(args.count))
            )
    except RuntimeError as error:
        parser.exit(1, f"Benchmark failed: {error}\n")
    elapsed = time.perf_counter() - started
    print(
        f"requests={len(latencies)} concurrency={args.concurrency} "
        f"throughput_rps={len(latencies) / elapsed:.2f} "
        f"min_ms={min(latencies):.2f} median_ms={statistics.median(latencies):.2f} "
        f"p95_ms={percentile(latencies, 0.95):.2f} max_ms={max(latencies):.2f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
