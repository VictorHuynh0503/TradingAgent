# MT5 Trading Bot V2

Automated MetaTrader 5 bot using ATR-based signals, multi-stage take profit, Telegram notifications, plus a **Parquet/DuckDB data lake** and **trade-test harness** (shared strategy logic for live and research).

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
- Require `.env`, ensure `logs/`, then start the live bot

### Linux / Mac

`run.sh` exists as a starter; MT5 on Linux typically needs Wine. Prefer documenting your Wine prefix in `.env` (see `.env.example`).

## Live trading usage

```bash
# Via shim (same as run.bat)
python main.py SYMBOL [OPTIONS]

# Or module entry
python -m tradingbot.cli.live SYMBOL [OPTIONS]
```

### Examples

```bash
# Train first, then hybrid LIVE (REAL orders) or dry-run:
python -m tradingbot.cli.research train --symbol BTCUSD --timeframe M5
run.bat live BTCUSD 100 M5
run.bat live BTCUSD 100 M5 0.01 5
run.bat dry BTCUSD 100 M5
python main.py BTCUSD --hybrid-live --continuous --flip --poll-seconds 5
python main.py BTCUSD --dry-run --hybrid --continuous

# Immediate market order (classic ATR monitor path, not ML hybrid):
python main.py BTCUSD --risk 100
python main.py XAUUSD --risk 200
python main.py BTCUSD --risk 150 --atr-min 2.0 --atr-sl 3.5 --timeframe M15
```

### CLI parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `symbol` | str | Required | Trading symbol (e.g. BTCUSD, XAUUSD) |
| `--risk` | float | 100.0 | Risk amount per trade ($) |
| `--atr-period` | int | 14 | ATR period |
| `--atr-min` | float | 1.75 | Min ATR multiplier for entry |
| `--atr-max` | float | 4.0 | Max ATR multiplier for entry |
| `--atr-sl` | float | 3.0 | ATR multiplier for stop loss |
| `--max-sma-std` | float | 3.0 | Max SMA distance (std) |
| `--tp1-mult` … `--tp4-mult` | float | 3 / 8 / 12 / 20 | TP candle-range multipliers |
| `--timeframe` | str | M5 | MT5 timeframe |
| `--dry-run` | flag | off | Hybrid ATR+ML loop; simulate only (no orders) |
| `--hybrid-live` | flag | off | Hybrid ATR+ML with **real** MT5 orders + SL/TP trail |
| `--hybrid` | flag | off | With `--dry-run` = paper; alone implies `--hybrid-live` |
| `--continuous` / `--no-continuous` | flag | on | Keep scanning for next BUY/SELL after each close |
| `--flip` / `--no-flip` | flag | off | Reverse when opposite ML side is strongly favored (`run.bat live` turns flip on) |
| `--poll-seconds` | float | 5 | Hybrid watch poll interval (lower = faster) |
| `--artifact-dir` | path | `models/{symbol}_{tf}` | Trained classifier bundle |

Stop with `Ctrl+C`. Logs default to `logs/trading.log` (JSON, rotating).

`run.bat live` prints a `[watch]` line every poll (`bid/ask`, `BUY_p`/`SELL_p`, `ENTER`/`HOLD`/`WAIT`) and repeats: enter → manage SL/TP → close → next opportunity.

## Hybrid research (BTCUSD M5 slice)

```bash
pip install -e ".[dev,research]"

# Ingest then train / tune / backtest (creates models/btcusd_m5/model.joblib)
python -m tradingbot.cli.ingest --symbol BTCUSD --timeframe M5 --count 5000 --snapshot
python -m tradingbot.cli.research train --symbol BTCUSD --timeframe M5
python -m tradingbot.cli.research tune --symbol BTCUSD --n-trials 30
python -m tradingbot.cli.research backtest --symbol BTCUSD

# Analysis notebooks (package APIs)
# research_btc_m5_hybrid.ipynb
# research_multi_symbol_m5_analysis.ipynb  (BTCUSD / SOLUSD / ETHUSD M5 IS-OOS + walk-forward)
```

Live process trail (after `run.bat live`):
- `logs/hybrid_live_<symbol>_m5_process.log` — human-readable wait / plan / SL / TP / exit
- `logs/hybrid_live_<symbol>_m5_process.jsonl` — structured events

Design: [docs/superpowers/specs/2027-01-01-btc-m5-hybrid-dryrun-design.md](docs/superpowers/specs/2027-01-01-btc-m5-hybrid-dryrun-design.md)

## Data ingest, snapshots, harness

Shared domain strategy means live filters match harness trade-tests.

```bash
# Pull MT5 bars into data/raw/mt5/... and optionally create a snapshot
python -m tradingbot.cli.ingest --symbol BTCUSD --timeframe M5 --count 5000 --snapshot

# Replay a snapshot; append a research-journal trial
python -m tradingbot.cli.harness_cli --snapshot YYYYMMDD_BTCUSDM_M5 --hypothesis-id atr-v1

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
tradingBotV2/
├── main.py                      # Thin shim → tradingbot.cli.live
├── pyproject.toml               # Package + deps (Python >=3.10,<3.13)
├── requirements.txt             # Pip fallback list
├── run.bat / run.sh             # Bootstrap + live launch
├── src/tradingbot/
│   ├── adapters/                # MT5, Telegram, Notifier
│   ├── domain/                  # Shared strategy + risk (no I/O)
│   ├── data/                    # Parquet lake, DuckDB, snapshots, QC
│   ├── runtime/                 # Live bot, signal analyzer, charts
│   ├── harness/                 # Journal + trade-test replay
│   ├── research/                # Features, ML classifier, Optuna, hybrid backtest
│   ├── runtime/                 # Live + dry_run_bot
│   └── cli/                     # live, ingest, harness_cli, research
├── models/btcusd_m5/            # Classifier artifacts (binaries gitignored)
├── research_btc_m5_hybrid.ipynb # Hybrid research notebook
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
