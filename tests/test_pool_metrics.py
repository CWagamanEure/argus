import unittest

from adapters.pool_metrics import PoolMetrics


class PoolMetricsLogicTests(unittest.TestCase):
    def test_price_handles_zero_when_token0_is_stable(self):
        m = PoolMetrics(node=None)
        m.dec0 = 6
        m.dec1 = 18
        m.token0_is_stable = True
        m.token1_is_stable = False
        self.assertEqual(m.price(0), 0.0)


if __name__ == "__main__":
    unittest.main()
