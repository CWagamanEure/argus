import os
import asyncio
import contextlib
from dotenv import load_dotenv

from pool_node import PoolNode
from pool_metrics import PoolMetrics  # wherever you put the class

load_dotenv()
RPC = os.getenv("MAINNET_RPC")  # must be wss://...
POOL = "0x88e6A0c2dDD26FEEb64F039a2c41296FcB3f5640"

PRINT_EVERY_N_SWAPS = 20

def fmt_ts(ts: int) -> str:
    # local time formatting (optional)
    import datetime
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")

async def main():
    q = asyncio.Queue(maxsize=5000)

    node = PoolNode(RPC, "Mainnet", POOL)
    await node.connect()
    swap_task = asyncio.create_task(node.run_swaps(q))

    await asyncio.sleep(1)
    if swap_task.done():
        exc = swap_task.exception()
        raise exc if exc else RuntimeError("swap_task stopped without exception")

    metrics = PoolMetrics(node, candle_sec=60)
    await metrics.init()

    print(f"token0={metrics.sym0} dec0={metrics.dec0} stable0={metrics.token0_is_stable}")
    print(f"token1={metrics.sym1} dec1={metrics.dec1} stable1={metrics.token1_is_stable}")
    print("Listening for swaps...\n")

    swaps_seen = 0
    last_bucket = None

    try:
        while True:
            ev = await q.get()
            swaps_seen += 1

            # before update, remember bucket of current candle
            prev_bucket = metrics._cur["t"] if metrics._cur is not None else None

            px = metrics.on_swap(ev)

            # throttled live print
            if swaps_seen % PRINT_EVERY_N_SWAPS == 0:
                print(f"[swap {swaps_seen}] ts={fmt_ts(ev['ts'])} price={px:.2f}")

            # if candle rolled over, on_swap appended the previous candle to deque
            # detect rollover by bucket change
            cur_bucket = metrics._cur["t"] if metrics._cur is not None else None
            if prev_bucket is not None and cur_bucket is not None and cur_bucket != prev_bucket:
                # last completed candle is the one we just appended
                c = metrics.candles[-1]
                print(
                    f"\nCANDLE {fmt_ts(c['t'])}  "
                    f"O={c['o']:.2f} H={c['h']:.2f} L={c['l']:.2f} C={c['c']:.2f}  "
                    f"n={c.get('n', 0)} vol0={c.get('vol0', 0.0):.4f} vol1={c.get('vol1', 0.0):.6f}\n"
                )

    except (KeyboardInterrupt, asyncio.CancelledError):
        print("\nStopping...")
    finally:
        swap_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await swap_task
        await node.close()

if __name__ == "__main__":
    asyncio.run(main())

