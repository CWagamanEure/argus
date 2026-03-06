from dataclasses import dataclass, field
from collections import deque
import time
from adapters.cex_node import Quote, composite_mid


@dataclass
class DashboardState:
    max_bars: int = 30
    gui_candles: deque = field(default_factory=lambda: deque(maxlen=30))
    total_candles: int = 0
    gui_cur: dict | None = None

    pair_label: str | None = None

    # CEX tracking
    cex_quotes: dict[str, Quote] = field(default_factory=dict)
    last_dex_px: float | None = None


def compute_ref_mid(state: DashboardState, ref_choice: str, max_age_s: float = 3.0):
    """Returns (mid, venue) or (None, None)."""
    if ref_choice == "composite":
        mid = composite_mid(state.cex_quotes, max_age_s=max_age_s)
        return (float(mid), "composite") if mid is not None else (None, None)

    q = state.cex_quotes.get(ref_choice)
    if not q:
        return None, None
    if (time.time() - float(q.ts)) > max_age_s:
        return None, None
    return float(q.mid), ref_choice
