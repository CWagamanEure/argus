from web3 import AsyncWeb3
from web3.providers.persistent import WebSocketProvider
from web3 import Web3

class PoolNode: 
    def __init__(self, wss_rpc, chain, pool_addr, abi):
        self.chain = chain
        self.provider = WebSocketProvider(wss_rpc)
        self.w3 = AsyncWeb3(self.provider)

        self.pool_addr = Web3.to_checksum_address(pool_addr)
        self.pool = self.w3.eth.contract(address=Web3.to_checksum_address(self.pool_addr), abi= abi)

    async def connect(self):
        await self.provider.connect()

    async def close(self):
        await self.provider.disconnect()

    # Token methods
    async def token0(self):
        return Web3.to_checksum_address(await self.pool.functions.token0().call())

    async def token1(self):
        return Web3.to_checksum_address(await self.pool.functions.token1().call())

    def getErc(self, token):
        ABI_ERC20_META = [
            {"name": "decimals", "type": "function", "stateMutability": "view", "inputs": [], "outputs": [{"type": "uint8"}]},
            {"name": "symbol",   "type": "function", "stateMutability": "view", "inputs": [], "outputs": [{"type": "string"}]},
        ]
        token_addr = Web3.to_checksum_address(token)
        return self.w3.eth.contract(address=token_addr, abi=ABI_ERC20_META)

        




        




