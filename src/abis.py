ABI_POOL_TOKENS = [
    {"name": "token0", "type": "function", "stateMutability": "view", "inputs": [], "outputs": [{"type": "address"}]},
    {"name": "token1", "type": "function", "stateMutability": "view", "inputs": [], "outputs": [{"type": "address"}]},
]


ABI_SLOT0 = [{
    "name": "slot0",
    "stateMutability": "view",
    "type": "function",
    "inputs": [],
    "outputs": [
        {"name": "sqrtPriceX96", "type": "uint160"},
        {"name": "tick", "type": "int24"},
        {"name": "observationIndex", "type": "uint16"},
        {"name": "observationCardinality", "type": "uint16"},
        {"name": "observationCardinalityNext", "type": "uint16"},
        {"name": "feeProtocol", "type": "uint8"},
        {"name": "unlocked", "type": "bool"},
    ],
}]

ABI_OBSERVE = [{
    "name": "observe",
    "stateMutability": "view",
    "type": "function",
    "inputs": [{"name": "secondsAgos", "type": "uint32[]"}],
    "outputs": [
        {"name": "tickCumulatives", "type": "int56[]"},
        {"name": "secondsPerLiquidityCumulativeX128s", "type": "uint160[]"},
    ],
}]




