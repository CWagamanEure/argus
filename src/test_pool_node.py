from pool_node import PoolNode
from abis import ABI_POOL_TOKENS  
import os 
from dotenv import load_dotenv
import asyncio
load_dotenv()

RPC = os.getenv("MAINNET_RPC")



async def main():
    node = PoolNode(RPC, "Mainnet", "0x88e6A0c2dDD26FEEb64F039a2c41296FcB3f5640")
    await node.connect()
    try:
        t0 = await node.token0()
        erc0 = node.getErc(t0)
        sym0 = await erc0.functions.symbol().call()
        dec0 = await erc0.functions.decimals().call()
        print(t0, sym0, dec0)
        print( await node.isStable(t0))
        print(f"Tick: {await node.tick()}")
        print(f"Price: {await node.sqrtPriceX96()}" )
    finally:
        await node.close()

if __name__ == "__main__":
    asyncio.run(main())

