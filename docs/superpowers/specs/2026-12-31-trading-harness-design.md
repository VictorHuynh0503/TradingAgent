# Phase 1 Trading Harness Design

**Date:** 2026-12-31  
**Status:** Approved  
**Approach:** Strangler migration (A)  
**Data stack:** Parquet + DuckDB + pytest (1)

## Goal

Restructure the flat MT5 ATR agent into a package with an organized market-data lake, a shared strategy/risk domain (live == harness), and a trade-test harness with research-journal artifacts inspired by [claude-trading-skills](https://github.com/tradermonty/claude-trading-skills). Keep live trading working via a thin `main.py` shim.

## Architecture

```
adapters (MT5, Telegram) → domain (strategy, risk) → runtime / research / harness
                              ↑
                    data (Parquet lake + DuckDB + snapshots)
```

### Package layout

- `src/tradingagent/adapters/` — I/O only (MT5, Telegram)
- `src/tradingagent/domain/` — pure strategy/risk; no MT5 imports
- `src/tradingagent/data/` — ingest, Parquet store, DuckDB, snapshots, QC
- `src/tradingagent/research/` — backtester / simulation runners
- `src/tradingagent/runtime/` — live agent orchestration
- `src/tradingagent/harness/` — journal, trade-test, fixtures
- `src/tradingagent/cli/` — live, ingest, harness entrypoints
- Root modules remain thin re-export shims during migration

### Data plane

- Append-only Parquet under `data/raw/mt5/{symbol}/{tf}/`
- DuckDB read helpers for range queries
- Immutable snapshots under `data/snapshots/{snapshot_id}/` with `meta.yaml`
- QC gate: monotonic time, no duplicate bars, OHLC sanity, min bar count
- Live may refresh tail from MT5; research/tests pin `snapshot_id`

### Harness (claude-trading-skills patterns)

- Append-only research journal (hypothesis, params, snapshot_id, disposition)
- Data-quality gate before trade-tests
- Bar-replay trade-test using shared domain + multi-TP stage simulator
- Golden fixture in `tests/trade_tests/fixtures/` (CI without MT5)
- Workflow manifest under `workflows/`

### Strategy unification

- Canonical volume rule: completed-bar tick_volume ≥ 1.5 × volume_MA(20)
- Shared params dataclass for ATR range, SL, TP1–TP4, SMA distance, H4 trend gate
- Live and harness call the same domain functions

### Outputs

- `Notifier` protocol: `send_text`, `send_photo`
- Adapters: TelegramNotifier, LogNotifier
- Notify is best-effort; trading continues if Telegram fails

## Error handling

- MT5/symbol failures: fail fast, no incomplete Parquet without success manifest
- QC fail: harness refuses run; journal records rejection
- Order failure: log retcode, notify, no invented fills
- Strategy uses closed bars only (no look-ahead)

## Phase-1 acceptance

1. Package under `src/tradingagent/` + thin `main.py`
2. Parquet lake + DuckDB + snapshot/QC
3. Shared domain used by live path and harness
4. Golden trade-test + journal format
5. Notifier protocol (Telegram + Log)
6. CI runs pytest without MT5
7. Deferred documented: event bus, knowledge graph, forecast/optimizer, durable trade state

## Explicit non-goals (Phase 1)

Neo4j/KG, Kafka, multi-symbol process manager, auto live orders from harness, notebook rewrite.

## Stack

Python 3.10–3.12, MetaTrader5, pandas, numpy, pyarrow, duckdb, pytest, requests, python-dotenv, matplotlib.
