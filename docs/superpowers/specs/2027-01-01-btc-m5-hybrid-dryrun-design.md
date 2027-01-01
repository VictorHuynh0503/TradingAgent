# BTCUSDm M5 Hybrid Signal + Dry-Run Design

**Date:** 2027-01-01  
**Status:** Approved (design dialogue)  
**Approach:** Package-first vertical slice (Approach 1)  
**Scope:** Single symbol `BTCUSDm`, timeframe `M5`, hybrid ATR gates + ML classifier, dry-run live loop only

## Goal

Deliver an end-to-end research → classify → continuous dry-trade loop for `BTCUSDm` M5 that:

1. Reuses the Phase-1 `src/tradingbot` architecture (adapters / domain / data / runtime / harness)
2. Adapts patterns from [claude-trading-skills](https://github.com/agiprolabs/claude-trading-skills) (signal-classification, feature-engineering, walk-forward-validation, exit-strategies / position-sizing concepts)
3. Replaces ad-hoc notebook-only strategy math with shared package APIs used by a new analysis notebook
4. Emits graded, explainable trade signals with intended SL and staged TP adjustments
5. Never places MT5 orders in this slice (`--dry-run` default)

## Decisions (locked)

| Decision | Choice |
|----------|--------|
| Delivery style | Vertical slice (one symbol E2E), then expand |
| Symbol / TF | `BTCUSDm` / `M5` (+ H4 for existing trend gate) |
| Signal logic | Hybrid: ATR/regime gates then ML classifier (XGBoost/LightGBM) |
| Live aggressiveness | Paper/dry-run only (no broker orders) |
| Packaging | Package-first research modules; notebook orchestrates APIs |

## Architecture

```
MT5 BTCUSDm → data ingest (Parquet/DuckDB/snapshots/QC)
                    ↓
            research features + labels
                    ↓
         ATR/regime gates (domain) → ML classifier
                    ↓
     artifacts (model, threshold, params)
                    ↓
     runtime dry-run loop (StageSimulator SL/TP)
                    ↓
     research journal + Telegram/log notifications
```

### Package layout (additions)

- `src/tradingbot/research/features.py` — shared feature matrix builder
- `src/tradingbot/research/labels.py` — forward-return binary labels with neutral band
- `src/tradingbot/research/classifier.py` — train / predict / load artifact
- `src/tradingbot/research/walk_forward.py` — time-ordered splits with embargo
- `src/tradingbot/research/tuning.py` — Optuna over ATR + model + threshold
- `src/tradingbot/research/backtest.py` — bar replay using shared domain levels/stages + ML filter
- `src/tradingbot/domain/strategy/hybrid_signal.py` — gate then ML decision → `Signal` (+ confidence metadata)
- `src/tradingbot/runtime/dry_run_bot.py` — continuous dry loop (or extend `LiveTradingBot` with dry-run flag)
- `src/tradingbot/cli/research.py` — `train` / `tune` / `backtest` entrypoints
- Extend `cli/live.py` + `run.bat` with `dry` mode
- `research_btc_m5_hybrid.ipynb` — thin analysis notebook
- Artifacts under `models/btcusdm_m5/` (gitignored except README)

### Existing code to leverage

- [`evaluate_atr_signal`](src/tradingbot/domain/strategy/atr_signal.py) — closed-bar ATR/volume/SMA/H4 gates
- [`StrategyParams`, `Signal`, `TradeLevels`, `TradeState`](src/tradingbot/domain/models.py)
- [`build_trade_levels`, stage simulator](src/tradingbot/domain/risk/)
- [`MarketStore` / ingest / QC / snapshots](src/tradingbot/data/)
- [`ResearchJournal`](src/tradingbot/harness/journal.py)
- Legacy reference only: [`backtest_analysis_btc.ipynb`](backtest_analysis_btc.ipynb) (IS/OOS ideas; do not keep duplicate strategy math)

## Data plane

- Ingest via existing `tradingbot.cli.ingest` for `BTCUSDm` M5 (and H4 as needed)
- QC before train/tune/backtest
- Closed bars only; embargo gap = label horizon to prevent leakage
- Assumed round-trip cost parameter for net evaluation (configurable; default conservative crypto CFD friction)

## Features

Shared builder used by notebook, trainer, and dry-run:

- Domain-derived: ATR ratio, SMA distance (std), volume vs MA, H4 slope %
- Modest extras: short returns, range/ATR, RSI or SMA slope, volatility z-score
- Keep feature count small relative to M5 sample size; persist feature name list in artifact metadata

## Labels and ML

- Binary labels from forward return over horizon *H* vs threshold *τ*; drop neutral band
- Model: XGBoost (default) or LightGBM; optional probability calibration
- Walk-forward validation (no shuffled CV)
- Threshold optimized for OOS profit factor / expectancy (not raw accuracy)
- Hybrid decision order:
  1. ATR gate must pass (existing filters)
  2. Calibrated probability must clear optimized threshold
  3. Direction must agree with gate; else skip
- Persist: model file, `threshold.json`, `params.yaml`, feature list, train window metadata

## Hyperparameter tuning

- Optuna searches ATR gate params + model hyperparams + probability threshold (+ optionally H/τ)
- Objective: walk-forward OOS net profit factor (primary), with secondary constraints (min trades, max drawdown)
- Each trial logged to research journal

## Dry-run trading

- Continuous poll of closed M5 bars
- On accepted signal: compute lots/SL/TP1–4 via existing risk helpers
- Simulate stage transitions (TP partials, SL to BE, trail semantics as in `StageSimulator`) in-process
- One virtual position at a time
- Log and optionally Telegram: would-open / would-modify / would-close with full reason (gate metrics + ML prob)
- Missing/stale artifact → no entries, alert, loop continues
- MT5 disconnect → backoff retry; no invented bars

## CLI / run.bat

- `run.bat dry BTCUSDm [RISK] [M5]` → dry hybrid loop (default no orders)
- `python -m tradingbot.cli.research train|tune|backtest --symbol BTCUSDm --timeframe M5`
- Existing `buy` / `sell` / `close` / `monitor` modes unchanged; real order path out of scope for this slice

## Skills mapping (adapt, do not vendor wholesale)

| Skill | Use in this slice |
|-------|-------------------|
| signal-classification | Labels, walk-forward, threshold, SHAP optional in notebook |
| feature-engineering / ohlcv-processing | Feature builder patterns |
| walk-forward-validation | Split/embargo design |
| exit-strategies | Align staged TP/SL narrative with existing stages |
| position-sizing / portfolio-analytics | Risk $ → lots; notebook metrics only |
| mean-reversion / regime-detection / mev / options / prediction markets | Explicit non-goals |

## Explicit non-goals

- Multi-symbol process manager
- Real MT5 order submission from hybrid path
- Durable multi-position portfolio state across restarts
- Prediction markets, MEV, options, Solana/DeFi skills
- Rewriting legacy `backtester.py` in place (prefer new `research/backtest.py` on shared domain)

## Error handling

- QC fail → refuse train/tune/backtest; journal rejection
- Artifact load fail → dry-run skips entries with clear log
- Order path unreachable in dry-run (assert / early return before `order_send`)
- Notify best-effort; trading/research continues if Telegram fails

## Testing

- Unit: features, labels, hybrid decision, artifact load, dry-run no-order invariant
- Trade-test: snapshot replay → deterministic dry signals vs golden expectations
- CI: pytest without MT5; ML deps in optional extra if needed for CI-light path (stub or small fixture model)

## Acceptance criteria

1. Ingest `BTCUSDm` M5 → train/walk-forward → artifacts under `models/btcusdm_m5/`
2. Notebook shows OOS metrics, tuned params, and signal examples with reasons
3. `run.bat dry BTCUSDm` runs continuously, logs graded signals + intended SL/TP stages, places zero orders
4. Research and dry-run call the same domain + feature + hybrid decision code
5. `pytest` green without live MT5

## Dependencies to add

- `xgboost` (required for classifier path)
- `optuna` (tuning)
- `scikit-learn` (calibration / metrics)
- Optional: `lightgbm`, `shap` (notebook/analysis)

Add under `[project.optional-dependencies] research` and/or main deps as decided at implementation time (prefer `research` extra + documented install for dry-run needing the model runtime).

## Follow-ups (after this slice)

1. Flip dry-run → live orders behind explicit flag on demo, then real
2. Expand symbol universe scanner using same artifacts pattern
3. Durable trade state and portfolio risk limits
