# Algo — Pattern-Based Trading Bot (Day 1 foundation)

A long-only systematic trading framework for **BTCUSDT** (primary) and **XAUUSD** (future).
Patterns are derived from ICT/SMC + Wyckoff methodology. Day 1 delivers the **foundation
only** — data pipeline, market-structure parser, validation harness, and a dummy backtest.
Pattern-specific entry strategies are **intentionally deferred** until the mentor
specification workstream lands.

---

## 1. What this repo is (and is not)

**Is**
- A production-grade trading framework skeleton with strict layer separation.
- A Binance public-API historical data pipeline, idempotent, Parquet-backed.
- A market-structure parser detecting swings, BOS, CHoCH, order blocks, FVGs, and golden-pocket zones.
- A validation harness (`algo validate structure`) producing interactive HTML charts for side-by-side review with mentor-annotated examples.
- An end-to-end dummy SMA-crossover backtest that proves every layer is wired correctly.

**Is not**
- A trading strategy. The SMA crossover is a wiring test, not a system you trade.
- A live broker integration. `BacktestBroker` exists; `BinanceBroker` is future work.
- Multi-timeframe, multi-symbol, or portfolio-level backtesting — coming later.

See `docs/day1_plan.md` for the full plan and `docs/architecture.md` for design notes.

---

## 2. Architecture at a glance

Four layers, strict dependency direction `data → research → strategy → execution`.

```
┌────────┐  ┌──────────┐  ┌──────────┐  ┌───────────┐
│  DATA  │→ │ RESEARCH │→ │ STRATEGY │→ │ EXECUTION │
│ fetch  │  │ structure│  │  pure    │  │ backtest  │
│ store  │  │  parser  │  │ function │  │ + reports │
└────────┘  └──────────┘  └──────────┘  └───────────┘
```

Strategies are **pure functions** of `(bars, state)`. No I/O, no network, no
`datetime.now()` — this guarantees identical code paths between backtest and
live. The execution layer swaps brokers behind a `Broker` protocol.

Repo layout:

```
src/algo/
  data/        # Binance client, Parquet storage, pipeline orchestrator
  research/    # swings, BOS/CHoCH, order blocks, FVGs, fib zones, top-level parser
  strategy/    # Strategy protocol, signals, SMA crossover (dummy)
  execution/   # Broker, portfolio, bar-by-bar backtest engine, HTML report
  viz/         # Plotly charts for the validation harness
  cli.py       # `algo` CLI (typer)
  config.py    # pydantic-settings, env-var driven
tests/         # ≥10 parser tests + data/strategy/execution coverage
scripts/       # Convenience wrappers for common workflows
docs/          # Plan + architecture notes
```

---

## 3. Getting started

### Prerequisites
- Python 3.11 (pinned via `.python-version`)
- [`uv`](https://docs.astral.sh/uv/) (or `pip` if you prefer)

### Install

```bash
uv venv --python 3.11
source .venv/bin/activate
uv pip install -e ".[dev]"
```

### Configure

```bash
cp .env.example .env
# Edit .env if you want to change paths, symbols, timeframes, or logging.
```

Everything the app reads is prefixed `ALGO_` and defined in `src/algo/config.py`.

---

## 4. Day-1 commands (success criteria)

### Pull 3 years of BTCUSDT 15m bars

```bash
algo data pull --symbol BTCUSDT --timeframe 15m --years 3
```

Idempotent — re-running only fetches new bars. Data lands in
`data/ohlcv/symbol=BTCUSDT/timeframe=15m/*.parquet`.

Pull every configured timeframe at once:

```bash
algo data pull-all --years 3
```

### Check local storage status

```bash
algo data status
```

### Run the dummy backtest

```bash
algo backtest run --strategy sma_cross --symbol BTCUSDT --timeframe 15m
```

Writes `reports/backtest_sma_cross_BTCUSDT_15m_<timestamp>.html` — open in a browser.

### Validate the market-structure parser visually

```bash
algo validate structure \
  --symbol BTCUSDT --timeframe 15m \
  --start 2024-06-01 --end 2024-06-15 \
  --out validation.html
```

Open `validation.html` and compare against mentor-annotated examples.

---

## 5. Running the test suite

```bash
pytest                              # full suite
pytest tests/research -v            # parser tests only (10+ tests)
pytest --cov=algo --cov-report=term # with coverage
```

Lint + typecheck:

```bash
ruff check .
mypy src/algo
```

---

## 6. Environment variables

All config is env-var driven (Railway-ready). See `.env.example` for the full list.
Common overrides:

| Var | Default | Purpose |
|---|---|---|
| `ALGO_DATA_DIR` | `data` | Where OHLCV + reports + trades.db live. Set to a mounted volume on Railway. |
| `ALGO_SYMBOLS` | `BTCUSDT` | Comma-separated symbols the pipeline/CLI target by default. |
| `ALGO_TIMEFRAMES` | `5m,15m,1h,4h,1d` | Comma-separated timeframes. |
| `ALGO_LOG_FORMAT` | `console` | `json` for Railway, `console` locally. |
| `ALGO_SWING_LOOKBACK` | `3` | Fractal lookback for swing detection. |
| `ALGO_FIB_LOW` / `ALGO_FIB_HIGH` | `0.618` / `0.65` | Golden-pocket bounds. |

---

## 7. Deployment (Railway)

`railway.toml` ships with a placeholder `startCommand`. When a real service
(paper-trading worker, data scheduler) is added, update the start command
and mount a persistent volume at whatever path `ALGO_DATA_DIR` points to.

Nixpacks auto-detects Python from `pyproject.toml`. No Dockerfile required.

---

## 8. Where to go next

The first task after Day 1 is the mentor-spec extraction workstream:
pattern playbook → one pattern detector in `src/algo/research/` → one real
strategy in `src/algo/strategy/`, validated against the same annotated
examples this parser is being tuned to.
