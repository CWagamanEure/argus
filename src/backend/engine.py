import asyncio, contextlib, time
from collections import deque
from backend.regime_hmm import HMMRegime
from adapters.pool_node import PoolNode
from adapters.pool_metrics import PoolMetrics
from adapters.cex_node import CexNode
from app.config import CHAIN_TO_ID, bar_vol_feature


class MarketEngine:
    """
    backend thread + asyncio loop.
    Emits dict messages into ui_queue.
    """

    def __init__(self, ui_queue, stop_event):
        self.ui_queue = ui_queue
        self.stop_event = stop_event
        self.calibrate_after = 60

    def set_calibrate_after(self, candles: int):
        self.calibrate_after = max(1, int(candles))

    def run(self, wss: str, chain: str, pool: str, bar_sec: int):
        asyncio.run(self._main(wss, chain, pool, bar_sec))

    async def _main(self, wss: str, chain: str, pool: str, bar_sec: int):
        node = PoolNode(wss, chain, pool)

        try:
            await node.connect()
        except Exception as e:
            self.ui_queue.put({"type": "error", "msg": f"Failed to connect: {e!r}"})
            self.ui_queue.put({"type": "stopped"})
            return

        # chain id sanity
        try:
            cid = await node.w3.eth.chain_id
            expected = CHAIN_TO_ID.get(chain)
            if expected is not None and cid != expected:
                self.ui_queue.put(
                    {
                        "type": "error",
                        "msg": f"RPC chain_id={cid}, expected {expected} for {chain}.",
                    }
                )
                await node.close()
                self.ui_queue.put({"type": "stopped"})
                return
        except Exception:
            pass

        try:
            metrics = PoolMetrics(node, bar_duration=bar_sec)
            await metrics.init()
        except Exception as e:
            self.ui_queue.put({"type": "error", "msg": f"Backend init failed: {e!r}"})
            with contextlib.suppress(Exception):
                await node.close()
            self.ui_queue.put({"type": "stopped"})
            return

        # tell UI metadata
        self.ui_queue.put(
            {
                "type": "meta",
                "sym0": metrics.sym0,
                "sym1": metrics.sym1,
                "dec0": metrics.dec0,
                "dec1": metrics.dec1,
            }
        )

        # swaps task
        swap_q = asyncio.Queue(maxsize=5000)
        swap_task = asyncio.create_task(node.run_swaps(swap_q))

        # cex tasks
        cex_q = asyncio.Queue(maxsize=2000)
        cex = CexNode(metrics.sym0, metrics.sym1)
        cex_task = asyncio.create_task(cex.run(cex_q, self.stop_event))

        async def cex_forwarder():
            while not self.stop_event.is_set():
                try:
                    m = await asyncio.wait_for(cex_q.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue
                self.ui_queue.put(m)

        cex_fwd_task = asyncio.create_task(cex_forwarder())

        # ===================================== regime model ===========================================
        hmm = HMMRegime(n_states=3, sticky=0.97)
        # Historic vol queue
        vol_hist = deque(maxlen=600)
        lock = asyncio.Lock()
        last_px = None
        last_trade_ts = None
        last_trade_block = None

        def new_candle(bucket_ts: int, px: float) -> dict:
            """
            Function to create new candle given buckets
            """
            return {
                "t": bucket_ts,
                "o": px,
                "h": px,
                "l": px,
                "c": px,
                "n": 0,
                "vol0": 0.0,
                "vol1": 0.0,
            }

        async def seed():
            """ """
            nonlocal last_px
            try:
                s0 = await node.pool.functions.slot0().call()
                last_px = float(metrics.price(int(s0[0])))
            except Exception:
                last_px = None
            if last_px is None:
                return
            now = int(time.time())
            bucket = now - (now % bar_sec)
            metrics._cur = new_candle(bucket, last_px)
            self.ui_queue.put(
                {
                    "type": "snapshot",
                    "cur": dict(metrics._cur),
                    "price": last_px,
                    "ts": now,
                    "block": None,
                }
            )

        async def apply_swap(ev: dict):
            nonlocal last_px, last_trade_ts, last_trade_block
            ts = int(ev.get("ts") or time.time())
            args = ev["args"]
            px = float(metrics.price(int(args["sqrtPriceX96"])))

            amt0 = abs(int(args["amount0"])) / (10 ** int(metrics.dec0))
            amt1 = abs(int(args["amount1"])) / (10 ** int(metrics.dec1))

            bucket = ts - (ts % bar_sec)

            if metrics._cur is None:
                metrics._cur = new_candle(bucket, px if last_px is None else last_px)

            while metrics._cur["t"] < bucket:
                closed = dict(metrics._cur)
                self.ui_queue.put({"type": "candle", "candle": closed})
                metrics._cur = new_candle(metrics._cur["t"] + bar_sec, float(closed["c"]))

            metrics._cur["h"] = max(metrics._cur["h"], px)
            metrics._cur["l"] = min(metrics._cur["l"], px)
            metrics._cur["c"] = px
            metrics._cur["n"] += 1
            metrics._cur["vol0"] += float(amt0)
            metrics._cur["vol1"] += float(amt1)

            last_px = px
            last_trade_ts = ts
            last_trade_block = ev.get("blockNumber")

        async def bar_clock():
            nonlocal last_px
            while not self.stop_event.is_set():
                now = time.time()
                next_boundary = (int(now) - (int(now) % bar_sec)) + bar_sec
                await asyncio.sleep(max(0.0, next_boundary - time.time()))

                async with lock:
                    if metrics._cur is None:
                        if last_px is None:
                            try:
                                s0 = await node.pool.functions.slot0().call()
                                last_px = float(metrics.price(int(s0[0])))
                            except Exception:
                                continue
                        metrics._cur = new_candle(next_boundary - bar_sec, last_px)
                        continue

                    closed = dict(metrics._cur)

                    vol = bar_vol_feature(closed)
                    vol_hist.append(vol)
                    calibrate_after = max(1, int(self.calibrate_after))
                    if (not hmm.calibrated) and (len(vol_hist) >= calibrate_after):
                        hmm.calibrate(list(vol_hist), min_points=calibrate_after)
                    if hmm.calibrated:
                        regime, probs = hmm.update(vol)
                    else:
                        regime, probs = 0, None

                    closed["vol"] = vol
                    closed["regime"] = regime
                    closed["regime_probs"] = probs.tolist() if probs is not None else None
                    self.ui_queue.put({"type": "candle", "candle": closed})

                    carry = float(metrics._cur["c"])
                    metrics._cur = new_candle(next_boundary, carry)
                    self.ui_queue.put(
                        {
                            "type": "snapshot",
                            "cur": dict(metrics._cur),
                            "price": carry,
                            "ts": int(time.time()),
                            "block": None,
                        }
                    )

        try:
            await seed()
        except Exception:
            pass

        bar_task = asyncio.create_task(bar_clock())

        SNAPSHOT_EVERY = 0.20
        last_snapshot_t = 0.0

        try:
            while not self.stop_event.is_set():
                try:
                    ev = await asyncio.wait_for(swap_q.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue

                async with lock:
                    await apply_swap(ev)

                    nowm = time.monotonic()
                    if metrics._cur is not None and (nowm - last_snapshot_t) >= SNAPSHOT_EVERY:
                        last_snapshot_t = nowm
                        show_ts = last_trade_ts if last_trade_ts is not None else int(time.time())
                        self.ui_queue.put(
                            {
                                "type": "snapshot",
                                "cur": dict(metrics._cur),
                                "price": float(metrics._cur["c"]),
                                "ts": show_ts,
                                "block": last_trade_block,
                            }
                        )

        except Exception as e:
            self.ui_queue.put({"type": "error", "msg": f"Backend crashed: {e!r}"})
        finally:
            for task in (bar_task, swap_task, cex_task, cex_fwd_task):
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
            with contextlib.suppress(Exception):
                await node.close()
            self.ui_queue.put({"type": "stopped"})
