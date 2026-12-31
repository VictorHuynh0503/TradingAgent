# MT5 Trading Agent

Automated MetaTrader 5 agent using ATR-based signals, multi-stage take profit, Telegram notifications, plus a **Parquet/DuckDB data lake** and **trade-test harness** (shared strategy logic for live and research).

## Important: Python Version Requirement

**Python 3.10–3.12 is required.** The MetaTrader5 package does not support Python 3.13+.

Prefer the Windows `py` launcher (`py -3.11` or `py -3.10`). An old 3.9 venv will not work for this project.

## Prerequisites

- **Python 3.10–3.12**
- **MetaTrader 5** installed and logged in
- **Telegram** bot token and chat ID
- For research/tests: no MT5 needed once a snapshot/fixture exists

## Quick Start (Windows)

### 1. Telegram credentials

Create a bot and get a chat id: [gist](https://gist.github.com/zapisnicar/247d53f8e3980f6013a221d8c7459dc3)

### 2. `.env` in the project root

```
TELEGRAM_BOT_TOKEN=your_telegram_bot_token_here
TELEGRAM_CHAT_ID=your_telegram_chat_id_here
LOG_FILE=logs/trading.log
```

(See `.env.example`.)

### 3. Run

Double-click `run.bat`, or from a shell:

```bat
run.bat BTCUSDm 300 M5
```

`run.bat` will:

- Select Python 3.10 / 3.11 / 3.12 via the `py` launcher
- Recreate `venv` if it is not 3.10–3.12
- Install the package editable (`pip install -e ".[dev]"`)
- Require `.env`, ensure `logs/`, then start the live agent

### Linux / Mac

`run.sh` exists as a starter; MT5 on Linux typically needs Wine. Prefer documenting your Wine prefix in `.env` (see `.env.example`).

## Live trading usage

```bash
# Via shim (same as run.bat)
python main.py SYMBOL [OPTIONS]

# Or module entry
python -m tradingagent.cli.live SYMBOL [OPTIONS]
```

### Examples

```bash
python main.py BTCUSDm --risk 100
python main.py XAUUSD --risk 200
python main.py BTCUSDm --risk 150 --atr-min 2.0 --atr-sl 3.5 --timeframe M15
```

### CLI parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `symbol` | str | Required | Trading symbol (e.g. BTCUSDm, XAUUSD) |
| `--risk` | float | 100.0 | Risk amount per trade ($) |
| `--atr-period` | int | 14 | ATR period |
| `--atr-min` | float | 1.75 | Min ATR multiplier for entry |
| `--atr-max` | float | 4.0 | Max ATR multiplier for entry |
| `--atr-sl` | float | 3.0 | ATR multiplier for stop loss |
| `--max-sma-std` | float | 3.0 | Max SMA distance (std) |
| `--tp1-mult` … `--tp4-mult` | float | 3 / 8 / 12 / 20 | TP candle-range multipliers |
| `--timeframe` | str | M5 | MT5 timeframe |

Stop with `Ctrl+C`. Logs default to `logs/trading.log` (JSON, rotating).

## Data ingest, snapshots, harness

Shared domain strategy means live filters match harness trade-tests.

```bash
# Pull MT5 bars into data/raw/mt5/... and optionally create a snapshot
python -m tradingagent.cli.ingest --symbol BTCUSDm --timeframe M5 --count 5000 --snapshot

# Replay a snapshot; append a research-journal trial
python -m tradingagent.cli.harness_cli --snapshot YYYYMMDD_BTCUSDM_M5 --hypothesis-id atr-v1

# Unit + trade tests (no live MT5; uses golden fixture)
pytest -q
```

Workflow outline: [workflows/strategy-trade-test.yaml](workflows/strategy-trade-test.yaml)  
Design: [docs/superpowers/specs/2026-12-31-trading-harness-design.md](docs/superpowers/specs/2026-12-31-trading-harness-design.md)

## Telegram commands

| Command | Description |
|---------|-------------|
| `/tradestatus` | Bot status and active trades |
| `/stopalgo` | Stop the algorithm |
| `/balance` | Account balance / equity |
| `/trades` | Active trade details |
| `/status` | Market status |
| `/charts` | SMA distance charts |

## Project structure

```
TradingAgent/
├── main.py                      # Thin shim → tradingagent.cli.live
├── pyproject.toml               # Package + deps (Python >=3.10,<3.13)
├── requirements.txt             # Pip fallback list
├── run.bat / run.sh             # Bootstrap + live launch
├── src/tradingagent/
│   ├── adapters/                # MT5, Telegram, Notifier
│   ├── domain/                  # Shared strategy + risk (no I/O)
│   ├── data/                    # Parquet lake, DuckDB, snapshots, QC
│   ├── runtime/                 # Live agent, signal analyzer, charts
│   ├── harness/                 # Journal + trade-test replay
│   ├── research/                # Research runners (extensible)
│   └── cli/                     # live, ingest, harness_cli
├── data/raw/mt5/                # Ingested Parquet (gitignored)
├── data/snapshots/              # Dated research panels (gitignored)
├── tests/unit/                  # Domain / data / notifier tests
├── tests/trade_tests/           # Golden harness trade-tests
├── workflows/                   # Process manifests
└── docs/superpowers/            # Design + plans
```

Root modules such as `mt5_core.py` / `signal_analyzer.py` remain as **re-export shims** for older imports.

## Documentation

- [QUICK_REFERENCE.MD](QUICK_REFERENCE.MD) — params / schemas cheat sheet  
- [Design spec](docs/superpowers/specs/2026-12-31-trading-harness-design.md) — Phase 1 harness architecture  

## Troubleshooting

### "Python is not recognized" / wrong version
- Install Python 3.10–3.12 and use `py -3.11 --version` (or 3.10/3.12)
- Delete `venv` and run `run.bat` again so it recreates on 3.10–3.12

### "No matching distribution found for MetaTrader5"
- You are on Python 3.13+ or 3.9; switch to 3.10–3.12

### "Missing Telegram credentials"
- Ensure `.env` exists with `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`

### Bot won't start
- Check `logs/`; confirm MT5 terminal is running and the symbol is visible

### Editable install fails
- `run.bat` falls back to `pip install -r requirements.txt`
- Or manually: `py -3.11 -m pip install -e ".[dev]"`

## License

Educational use. Trading involves risk; you are responsible for all live decisions.
