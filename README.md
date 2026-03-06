# Argus - Live DEX/CEX Microstructure Dashboard

## Summary

Argus is a real-time trading dashboard that streams **Uniswap v3 pool swaps** (DEX) alongside **centralized exchange quotes** (Coinbase and Binance.US), builds **time-based OHLC bars**, classifies **volatility regimes** (online HMM), and displays **CEX-DEX basis** in bps.

## Features

- Live Uniswap v3 swap stream - **time-bucketed OHLC bars**
- **Online regime detection** over bar volatility (HMM 3-state)
- Live **CEX reference price** (Coinbase / Binance.US / composite)
- **Basis (DEX vs CEX)** computed and displayed in bps
- Dark-mode candlestick chart and rolling window (configurable bar seconds and max bars)

## Quickstart

### 1) Install
```bash
git clone <repo>
cd argus

poetry install --with dev
```

### 2) Configure environment in .env
Fill in your chain RPC WSS URLs for the chains you plan to run on:
1. `MAINNET_WSS=`
2. `ARBITRUM_WSS=`
3. `BASE_WSS=`

### 3) Run
```bash
poetry run python -m src
```

## Quality Checks

Run tests:
```bash
poetry run pytest
```

Lint:
```bash
poetry run ruff check .
```

Format:
```bash
poetry run ruff format .
```

## Notes
- `argus` launches a desktop GUI and does not print live logs to terminal.
- Streaming starts only after clicking `Start` in the app.
- On first launch, font cache build can take a bit before the window appears.
