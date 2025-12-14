import os

CHAIN_TO_ENVS = {
    "mainnet": ["MAINNET_WSS", "MAINNET_RPC"],
    "base": ["BASE_WSS", "BASE_RPC"],
    "arbitrum": ["ARBITRUM_WSS", "ARBITRUM_RPC"],
    "polygon": ["POLYGON_WSS", "POLYGON_RPC"],
}
CHAIN_TO_ID = {"mainnet": 1, "base": 8453, "arbitrum": 42161, "polygon": 137}

def default_rpc_for_chain(chain: str) -> str:
    """
    Pulls the RPC from .env for the given chain
    """
    for env in CHAIN_TO_ENVS.get(chain, []):
        v = os.getenv(env, "").strip()
        if v:
            return v
    return ""

def bar_vol_feature(candle: dict) -> float:
    """
    Computes vol from ohlc 
    """
    c = float(candle["c"])
    h = float(candle["h"])
    l = float(candle["l"])
    eps = 1e-12
    return max((h - l) / max(c, eps), 0.0)

