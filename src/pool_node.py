from abis import ABI_POOL_TOKENS, ABI_OBSERVE, ABI_SLOT0, ABI_ERC20_META, ABI_FEE, ABI_SWAP 
from web3 import AsyncWeb3 
import asyncio
import websockets
from web3.providers.persistent import WebSocketProvider
from web3.utils.subscriptions import LogsSubscriptionContext, LogsSubscription
from web3 import Web3

class PoolNode: 
    def __init__(self, wss_rpc, chain, pool_addr ):
        self.chain = chain
        self.provider = WebSocketProvider(wss_rpc, websocket_kwargs={
            "ping_interval": 20,  
            "ping_timeout": 20,   
            "close_timeout": 10,
        }, 
                                          request_timeout=120.0, subscription_response_queue_size=5000,
            max_connection_retries=10,
            silence_listener_task_exceptions=False,)
        self.w3 = AsyncWeb3(self.provider)
        self._block_ts_cache = {}

        self.pool_addr = Web3.to_checksum_address(pool_addr)
        self.pool = self.w3.eth.contract(address=self.pool_addr, abi= ABI_POOL_TOKENS + ABI_SLOT0 + ABI_OBSERVE + ABI_FEE + ABI_SWAP)


    # ======================== Websocket =======================================
    async def connect(self):
        await self.provider.connect()

    async def close(self):
        await self.provider.disconnect()

    #===================== Token Query Methods ==================================== 
    async def token0(self):
        return Web3.to_checksum_address(await self.pool.functions.token0().call())

    async def token1(self):
        return Web3.to_checksum_address(await self.pool.functions.token1().call())

    # gets ERC web3 object
    def getErc(self, token):
        token_addr = Web3.to_checksum_address(token)
        return self.w3.eth.contract(address=token_addr, abi=ABI_ERC20_META)
    
    # returns symbol of token
    async def getSymbol(self, token_addr):
        return await self.getErc(token_addr).functions.symbol().call()

    # returns decimals of token
    async def getDecimals(self, token_addr):
        return await self.getErc(token_addr).functions.decimals().call()

    # checks if token is a stablecoin
    async def isStable(self, token_addr):
        stable_stems = ("USD", "EUR", "GBP", "JPY", "CAD" )
        return str( await self.getSymbol(token_addr)).upper().startswith(stable_stems) 

    # returns tuple including: (sqrtPriceX96, tick, observationIndex, feeProtocol, unlocked)
    async def slot0(self):
        return await self.pool.functions.slot0().call()

    # current pool price
    async def sqrtPriceX96(self):
        s0 = await self.slot0()
        return int(s0[0])

    # current pool tick
    async def tick(self):
        s0 = await self.slot0()
        return int(s0[1])
    
    # For some reason always returning 0, maybe rounding issue, not sure
    async def feeProtocol(self):
        return int(await self.pool.functions.fee().call())


    # Need to implement fetcher for tickCumulatives (time weighted average tick)

    # Need to implement fetcher for secondsPerLIquidityCumulative (depth of pool)

    #===================== Swap subscriber========================================

    # gets ts from block number cache, queries it if not existing
    async def _get_block_ts(self, block_number):
        ts = self._block_ts_cache.get(block_number)
        if ts is None:
            block = await self.w3.eth.get_block(block_number)
            ts = int(block["timestamp"])
            self._block_ts_cache[block_number] = ts
        return ts

    async def _swap_handler(self, ctx):
        try:
            log = ctx.result

            block = int(log["blockNumber"])
            ts = await self._get_block_ts(block)

            swap_event = ctx.swap_event
            decoded = swap_event.process_log(log)

            args = decoded["args"]

            await ctx.queue.put({
                "ts": ts,
                    "blockNumber": block,
                    "txHash": log["transactionHash"].hex(),
                    "logIndex": int(log["logIndex"]),
                    "args": args,
            })
            
        except Exception as e:
            print("SWAP HANDLER ERROR:", repr(e))
            print("RAW LOG WAS:", ctx.result)

    async def _raw_log_handler(self, ctx):
        print("POOL LOG: ", ctx.result)

    async def run_swaps(self, out_queue ):
        swap_event = self.pool.events.Swap()

        try:
            await self.w3.subscription_manager.unsubscribe_all()
        except Exception:
            pass

        sub = LogsSubscription(
        address=self.pool_addr,
        topics=[swap_event.topic],
        handler=self._swap_handler,
        handler_context={"swap_event": swap_event, "queue": out_queue},
    )

        await self.w3.subscription_manager.subscribe([sub])
        await self.w3.subscription_manager.handle_subscriptions(run_forever=True)

        


    




        




