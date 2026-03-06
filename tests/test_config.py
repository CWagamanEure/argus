from app.config import bar_vol_feature, default_rpc_for_chain


def test_default_rpc_for_chain_prefers_first_populated_env(monkeypatch):
    monkeypatch.setenv("BASE_WSS", "")
    monkeypatch.setenv("BASE_RPC", "https://base.example/rpc")
    assert default_rpc_for_chain("base") == "https://base.example/rpc"


def test_default_rpc_for_chain_returns_empty_for_unknown_chain():
    assert default_rpc_for_chain("unknown-chain") == ""


def test_bar_vol_feature_non_negative():
    candle = {"c": 100.0, "h": 110.0, "l": 90.0}
    assert bar_vol_feature(candle) == 0.2


def test_bar_vol_feature_handles_zero_close():
    candle = {"c": 0.0, "h": 2.0, "l": 1.0}
    assert bar_vol_feature(candle) > 0.0
