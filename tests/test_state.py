import time
import unittest

from adapters.cex_node import Quote
from app.state import DashboardState, compute_ref_mid


class DashboardStateTests(unittest.TestCase):
    def test_compute_ref_mid_returns_none_for_stale_direct_venue(self):
        state = DashboardState()
        state.cex_quotes["coinbase"] = Quote(
            ex="coinbase", bid=100.0, ask=102.0, mid=101.0, ts=time.time() - 10
        )
        self.assertEqual(compute_ref_mid(state, "coinbase", max_age_s=3.0), (None, None))


if __name__ == "__main__":
    unittest.main()
