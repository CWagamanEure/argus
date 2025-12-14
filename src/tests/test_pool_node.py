from pool_node import PoolNode
import os
from dotenv import load_dotenv
import asyncio
import contextlib

load_dotenv()
RPC = os.getenv("MAINNET_RPC")
POOL = "0x88e6A0c2dDD26FEEb64F039a2c41296FcB3f5640"

async def main():
    q = asyncio.Queue()
    node = PoolNode(RPC, "Mainnet", POOL)
    await node.connect()
    swap_task = asyncio.create_task(node.run_swaps(q))

    try:
        while True:
            ev = await q.get()
            args = ev["args"]


            print(
                "Swap!",
                "ts=", ev["ts"],
                "block=", ev["blockNumber"],
                "amount0=", args["amount0"],
                "amount1=", args["amount1"],
                "tick=", args["tick"],
                "sqrtPriceX96=", args["sqrtPriceX96"],
            )
    except (asyncio.CancelledError, KeyboardInterrupt):
        pass
    finally:
        swap_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await swap_task
        await node.close()

if __name__ == "__main__":
    asyncio.run(main())

