from collections import deque


class PoolMetrics:
    def __init__(self, node, bar_duration=60):
        self.node = node
        self.bar_duration = bar_duration

        self.token0 = None
        self.token1 = None
        self.dec0 = None
        self.dec1 = None
        self.sym0 = None
        self.sym1 = None
        self.token0_is_stable = None
        self.token1_is_stable = None

        self.max_bars = 10
        self.candles = deque(maxlen=self.max_bars)
        self.price_history = deque(maxlen=self.max_bars)
        # current candle dict
        self._cur = None

    async def init(self):
        self.token0 = await self.node.token0()
        self.token1 = await self.node.token1()
        self.dec0 = int(await self.node.getDecimals(self.token0))
        self.dec1 = int(await self.node.getDecimals(self.token1))
        self.sym0 = await self.node.getSymbol(self.token0)
        self.sym1 = await self.node.getSymbol(self.token1)
        self.token0_is_stable = await self.node.isStable(self.token0)
        self.token1_is_stable = await self.node.isStable(self.token1)

    def get_bar_duration(self):
        return self.bar_duration

    def price_token1_per_token0(self, sqrtPriceX96: int) -> float:
        p = (sqrtPriceX96 / (2**96)) ** 2
        if self.dec0 is None or self.dec1 is None:
            # need better solution to just returning 0
            return 0
        else:
            return p * (10 ** (self.dec0 - self.dec1))

    def price(self, sqrtPriceX96):
        px_1_per_0 = self.price_token1_per_token0(sqrtPriceX96)
        if self.token0_is_stable:
            if px_1_per_0 <= 0:
                return 0.0
            return 1.0 / px_1_per_0
        elif self.token1_is_stable:
            return px_1_per_0
        else:
            return px_1_per_0

    def on_swap(self, ev):
        ts = ev["ts"]
        args = ev["args"]
        sqrtP = int(args["sqrtPriceX96"])
        price = self.price(sqrtP)

        amt0 = abs(int(args["amount0"])) / (10**self.dec0)
        amt1 = abs(int(args["amount1"])) / (10**self.dec1)

        bucket = ts - (ts % self.bar_duration)

        if self._cur is None or self._cur["t"] != bucket:
            if self._cur is not None:
                self.candles.append(self._cur)
                self.price_history.append(self._cur["c"])

            # just have price here for all
            self._cur = {
                "t": bucket,
                "o": price,
                "h": price,
                "l": price,
                "c": price,
                "n": 1,
                "vol0": amt0,
                "vol1": amt1,
            }
        else:
            self._cur["h"] = max(self._cur["h"], price)
            self._cur["l"] = min(self._cur["l"], price)
            self._cur["c"] = price
            # number trades
            self._cur["n"] += 1
            self._cur["vol0"] += amt0
            self._cur["vol1"] += amt1

        return price
