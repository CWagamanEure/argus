import time
import unittest

from adapters.cex_node import Quote, composite_mid, infer_cex_pair


class CexNodeLogicTests(unittest.TestCase):
    def test_infer_cex_pair_stable_quote(self):
        self.assertEqual(infer_cex_pair("WETH", "USDC"), ("ETH", "USDC"))
        self.assertEqual(infer_cex_pair("USDC", "WETH"), ("ETH", "USDC"))

    def test_composite_mid_ignores_stale_quotes(self):
        now = time.time()
        quotes = {
            "coinbase": Quote("coinbase", 100.0, 102.0, 101.0, now - 1),
            "binance_us": Quote("binance_us", 101.0, 103.0, 102.0, now - 1),
            "stale": Quote("stale", 500.0, 501.0, 500.5, now - 30),
        }
        self.assertEqual(composite_mid(quotes, max_age_s=3.0), 102.0)

    def test_composite_mid_returns_none_without_fresh_quotes(self):
        now = time.time()
        quotes = {
            "old1": Quote("old1", 1.0, 2.0, 1.5, now - 10),
            "old2": Quote("old2", 2.0, 3.0, 2.5, now - 11),
        }
        self.assertIsNone(composite_mid(quotes, max_age_s=3.0))


if __name__ == "__main__":
    unittest.main()
