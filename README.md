# rpclat-probe

A small JSON-RPC measurement utility for Ethereum-compatible endpoints. It samples `eth_getBlockByNumber` for a configured number of rounds, records latency and latest-block age in SQLite, and prints a compact per-endpoint summary.

Create `endpoints.txt` with one HTTP(S) URL per line, then run:

```sh
python -m rpclat.probe endpoints.txt --samples 5 --db probes.sqlite3
```

Each sample is stored in the `samples` table. The summary reports successful samples, median latency, and the most recent observed block age. Failed calls are retained with their error text so intermittent endpoints remain visible in later analysis.
