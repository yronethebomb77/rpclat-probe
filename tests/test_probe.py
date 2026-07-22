'''Unit tests for endpoint loading and quantity parsing.'''

import tempfile
import unittest
from pathlib import Path

from rpclat.probe import load_endpoints, parse_quantity


class EndpointFileTest(unittest.TestCase):
    def test_ignores_comments_blanks_and_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'endpoints.txt'
            path.write_text(
                '# primary\nhttp://127.0.0.1:8545\n\nhttp://127.0.0.1:8546\nhttp://127.0.0.1:8545\n',
                encoding='utf-8',
            )
            self.assertEqual(
                load_endpoints(path),
                ['http://127.0.0.1:8545', 'http://127.0.0.1:8546'],
            )

    def test_missing_file_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                load_endpoints(Path(tmp) / 'missing.txt')


class QuantityTest(unittest.TestCase):
    def test_parses_hex_and_integer(self):
        self.assertEqual(parse_quantity('0x10'), 16)
        self.assertEqual(parse_quantity(42), 42)

    def test_rejects_unusable_values(self):
        self.assertIsNone(parse_quantity(None))
        self.assertIsNone(parse_quantity('0xzz'))
        self.assertIsNone(parse_quantity('16'))
