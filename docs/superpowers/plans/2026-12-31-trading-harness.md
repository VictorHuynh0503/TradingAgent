# Phase 1 Trading Harness Implementation Plan

> **For agentic workers:** Implement task-by-task. Design: `docs/superpowers/specs/2026-12-31-trading-harness-design.md`.

**Goal:** Package the MT5 agent, add Parquet+DuckDB lake/snapshots, unify strategy/risk domain, ship pytest trade-test harness with research journal.

**Architecture:** Strangler migration into `src/tradingagent/` with adapters / domain / data / runtime / harness / cli; root shims preserve imports.

**Tech Stack:** Python 3.10–3.12, MetaTrader5, pandas, numpy, pyarrow, duckdb, pytest, PyYAML, requests.

## Tasks

1. Design spec (done)
2. Package scaffold + pyproject + thin main.py
3. Adapters + Notifier
4. Domain strategy/risk unification
5. Data plane ingest/store/snapshots/QC
6. Harness journal + trade-test + workflow YAML + golden fixture
7. CI pytest verification
