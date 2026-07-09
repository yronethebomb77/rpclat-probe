'''CLI probes for JSON-RPC latency and block freshness.'''

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .store import Sample, connect, init_db, record_sample, summarize


class ProbeError(RuntimeError):
    '''Raised when an endpoint cannot return a usable JSON-RPC result.'''


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError('must be at least 1')
    return number


def load_endpoints(path: str | Path) -> list[str]:
    endpoints: list[str] = []
    seen: set[str] = set()
    for raw in Path(path).read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        if line not in seen:
            seen.add(line)
            endpoints.append(line)
    return endpoints


def parse_quantity(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.startswith('0x'):
        try:
            return int(value, 16)
        except ValueError:
            return None
    return None


def rpc_call(url: str, method: str, params: list[Any], timeout: float) -> tuple[Any, float]:
    payload = json.dumps(
        {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    ).encode('utf-8')
    request = urllib.request.Request(
        url,
        data=payload,
        headers={'Content-Type': 'application/json'},
        method='POST',
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ProbeError(f'transport: {exc}') from exc
    latency_ms = (time.perf_counter() - started) * 1000.0
    try:
        envelope = json.loads(body.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProbeError(f'invalid json: {exc}') from exc
    error = envelope.get('error') if isinstance(envelope, dict) else None
    if error:
        message = error.get('message', 'rpc error') if isinstance(error, dict) else 'rpc error'
        raise ProbeError(f'rpc: {message}')
    if not isinstance(envelope, dict) or 'result' not in envelope:
        raise ProbeError('missing result')
    return envelope['result'], latency_ms


def probe_endpoint(endpoint: str, samples: int, timeout: float) -> list[Sample]:
    rows: list[Sample] = []
    for _ in range(samples):
        try:
            result, latency_ms = rpc_call(
                endpoint,
                'eth_getBlockByNumber',
                ['latest', False],
                timeout,
            )
            block = result if isinstance(result, dict) else {}
            timestamp = parse_quantity(block.get('timestamp'))
            age = max(0.0, time.time() - timestamp) if timestamp else None
            rows.append(
                Sample(
                    endpoint=endpoint,
                    method='eth_getBlockByNumber',
                    latency_ms=latency_ms,
                    ok=True,
                    block_number=parse_quantity(block.get('number')),
                    block_hash=block.get('hash'),
                    block_age_s=age,
                )
            )
        except ProbeError as exc:
            rows.append(
                Sample(
                    endpoint=endpoint,
                    method='eth_getBlockByNumber',
                    latency_ms=0.0,
                    ok=False,
                    error=str(exc),
                )
            )
    return rows


def format_summary(stats: dict[str, object]) -> str:
    median = stats['median_latency_ms']
    latency = f'{median:.1f} ms' if isinstance(median, float) else 'n/a'
    age = stats['latest_age_s']
    freshness = f'{age:.1f} s' if isinstance(age, float) else 'n/a'
    block = stats['latest_block'] if stats['latest_block'] is not None else 'n/a'
    endpoint = stats['endpoint']
    samples = stats['samples']
    successes = stats['successes']
    return (
        f'{endpoint}\tsamples={samples}\tok={successes}'
        f'\tmedian={latency}\tblock={block}\tage={freshness}'
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='rpclat',
        description='Measure JSON-RPC latency and latest-block freshness.',
    )
    parser.add_argument('endpoints', type=Path, help='file with one JSON-RPC URL per line')
    parser.add_argument('--samples', type=positive_int, default=5)
    parser.add_argument('--db', type=Path, default=Path('rpclat.sqlite3'))
    parser.add_argument('--timeout', type=float, default=5.0)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    endpoints = load_endpoints(args.endpoints)
    if not endpoints:
        raise SystemExit('no endpoints found')
    conn = connect(args.db)
    init_db(conn)
    any_ok = False
    try:
        for endpoint in endpoints:
            rows = probe_endpoint(endpoint, args.samples, args.timeout)
            for row in rows:
                record_sample(conn, row)
            stats = summarize(conn, endpoint)
            any_ok = any_ok or bool(stats['successes'])
            print(format_summary(stats))
    finally:
        conn.close()
    return 0 if any_ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
