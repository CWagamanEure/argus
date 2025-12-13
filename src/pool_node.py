from abis import ABI_POOL_TOKENS, ABI_OBSERVE, ABI_SLOT0 
from web3 import AsyncWeb3
from web3.providers.persistent import WebSocketProvider
from web3 import Web3

class PoolNode: 
    def __init__(self, wss_rpc, chain, pool_addr ):
        self.chain = chain
        self.provider = WebSocketProvider(wss_rpc)
        self.w3 = AsyncWeb3(self.provider)

        self.pool_addr = Web3.to_checksum_address(pool_addr)
        self.pool = self.w3.eth.contract(address=Web3.to_checksum_address(self.pool_addr), abi= ABI_POOL_TOKENS + ABI_SLOT0 + ABI_OBSERVE)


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
        ABI_ERC20_META = [
            {"name": "decimals", "type": "function", "stateMutability": "view", "inputs": [], "outputs": [{"type": "uint8"}]},
            {"name": "symbol",   "type": "function", "stateMutability": "view", "inputs": [], "outputs": [{"type": "string"}]},
        ]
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

    async def sqrtPriceX96(self):
        s0 = await self.slot0()
        return int(s0[0])

    async def tick(self):
        s0 = await self.slot0()
        return int(s0[1])





        




        




