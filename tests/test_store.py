'''Unit tests for SQLite sample persistence.'''

import unittest

from rpclat.store import Sample, connect, init_db, record_sample, summarize


class StoreSummaryTest(unittest.TestCase):
    def setUp(self):
        self.conn = connect(':memory:')
        init_db(self.conn)

    def tearDown(self):
        self.conn.close()

    def _record(self, latency, ok=True, age=1.0, block=1):
        record_sample(
            self.conn,
            Sample(
                endpoint='http://127.0.0.1:8545',
                method='eth_getBlockByNumber',
                latency_ms=latency,
                ok=ok,
                block_number=block if ok else None,
                block_hash='0xabc' if ok else None,
                block_age_s=age if ok else None,
                error=None if ok else 'transport',
            ),
        )

    def test_summary_counts_successes_and_failures(self):
        self._record(10.0)
        self._record(20.0)
        self._record(0.0, ok=False)
        stats = summarize(self.conn, 'http://127.0.0.1:8545')
        self.assertEqual(stats['samples'], 3)
        self.assertEqual(stats['successes'], 2)
        self.assertEqual(stats['failures'], 1)
        self.assertEqual(stats['median_latency_ms'], 15.0)

    def test_latest_block_uses_newest_success(self):
        self._record(12.0, block=100, age=2.0)
        self._record(8.0, block=101, age=0.5)
        stats = summarize(self.conn, 'http://127.0.0.1:8545')
        self.assertEqual(stats['latest_block'], 101)
        self.assertEqual(stats['latest_age_s'], 0.5)

    def test_empty_endpoint_returns_zeroes(self):
        stats = summarize(self.conn, 'http://127.0.0.1:9999')
        self.assertEqual(stats['samples'], 0)
        self.assertIsNone(stats['median_latency_ms'])
