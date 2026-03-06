import asyncio
from dataclasses import dataclass
import json
import time
import websockets

STABLES = {"USD", "USDC", "USDT", "DAI"}

NORM_MAPPING = {
    "WETH": "ETH",
    "WBTC": "BTC",
}


def _norm_sym(sym):
    s = (sym or "").upper()
    if s in NORM_MAPPING:
        return NORM_MAPPING[s]
    else:
        return s


def infer_cex_pair(sym0, sym1):
    """
    returns base quote tuple
    """
    a = _norm_sym(sym0)
    b = _norm_sym(sym1)

    if b in STABLES and a not in STABLES:
        return a, b
    if a in STABLES and b not in STABLES:
        return b, a
    return a, b


@dataclass(slots=True)
class Quote:
    ex: str
    bid: float
    ask: float
    mid: float
    ts: float


def composite_mid(quotes, max_age_s):
    """
    gives the median of fresh mids. If only one fresh quote exists, return that
    """
    now = time.time()
    mids = []
    for q in quotes.values():
        if (now - q.ts) <= max_age_s:
            mids.append(q.mid)
    if not mids:
        return None
    mids.sort()
    return mids[len(mids) // 2]


class CexNode:
    """
    Runs both coinbase and binanceus and emits normalized quote updates

    added to out_q
    """

    def __init__(self, sym0, sym1):
        self.base, self.quote = infer_cex_pair(sym0, sym1)
        cb_quote = "USD" if self.quote == "USDC" else self.quote
        self.coinbase_product = f"{self.base}-{cb_quote}"
        self.coinbase_ws = "wss://ws-feed.exchange.coinbase.com"

        self.binance_symbol = f"{self.base}{self.quote}".lower()
        self.binance_ws = "wss://stream.binance.us:9443/ws"

    async def run(self, out_q, stop_event):
        t1 = asyncio.create_task(self._run_coinbase(out_q, stop_event))
        t2 = asyncio.create_task(self._run_binance_us(out_q, stop_event))

        try:
            await asyncio.gather(t1, t2)
        finally:
            for t in (t1, t2):
                t.cancel()
            await asyncio.gather(t1, t2, return_exceptions=True)

    async def _run_coinbase(self, out_q, stop_event):
        backoff = 1
        while not stop_event.is_set():
            try:
                async with websockets.connect(
                    self.coinbase_ws,
                    ping_interval=20,
                    ping_timeout=20,
                    close_timeout=10,
                ) as ws:
                    backoff = 1
                    sub = {
                        "type": "subscribe",
                        "product_ids": [self.coinbase_product],
                        "channels": ["ticker"],
                    }
                    await ws.send(json.dumps(sub))

                    while not stop_event.is_set():
                        msg = json.loads(await ws.recv())
                        if msg.get("type") == "error":
                            print("COINBASE:", msg)
                            break
                        if msg.get("type") != "ticker":
                            continue
                        bid = msg.get("best_bid")
                        ask = msg.get("best_ask")
                        if bid is None or ask is None:
                            continue

                        bid = float(bid)
                        ask = float(ask)
                        mid = (bid + ask) / 2.0

                        await out_q.put(
                            {
                                "type": "cex",
                                "ex": "coinbase",
                                "bid": bid,
                                "ask": ask,
                                "mid": mid,
                                "ts": time.time(),
                                "base": self.base,
                                "quote": self.quote,
                            }
                        )

            except Exception:
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30)

    async def _run_binance_us(self, out_q, stop_event):
        backoff = 1
        stream = f"{self.binance_symbol}@bookTicker"
        url = f"{self.binance_ws}/{stream}"

        while not stop_event.is_set():
            try:
                async with websockets.connect(
                    url,
                    ping_interval=20,
                    ping_timeout=20,
                    close_timeout=10,
                ) as ws:
                    backoff = 1
                    while not stop_event.is_set():
                        msg = json.loads(await ws.recv())

                        # check for error
                        if msg.get("type") == "error":
                            print("BINANCE:", msg)
                            break
                        bid = msg.get("b")
                        ask = msg.get("a")
                        if bid is None or ask is None:
                            continue

                        bid = float(bid)
                        ask = float(ask)
                        mid = (bid + ask) / 2.0

                        await out_q.put(
                            {
                                "type": "cex",
                                "ex": "binance_us",
                                "bid": bid,
                                "ask": ask,
                                "mid": mid,
                                "ts": time.time(),
                                "base": self.base,
                                "quote": self.quote,
                            }
                        )

            except Exception:
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30)
