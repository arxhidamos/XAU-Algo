# Day 1 Plan — Algo Trading Bot Foundation

**Status:** Awaiting product owner approval. No implementation has started.
**Branch:** `claude/build-trading-dashboard-L4m5e`
**Scope:** Foundation only — data pipeline, market structure parser, validation harness, dummy backtest. No pattern-specific entry strategies.

---

## 1. Executive Summary

Day 1 delivers a four-layer trading framework skeleton you can run three commands against:

1. **Pull 3 years of BTCUSDT OHLCV** from Binance public API into local Parquet storage.
2. **Run a dummy SMA-crossover backtest** end-to-end to prove the architecture is wired correctly.
3. **Render a chart with detected market structures** (swings, BOS/CHoCH, order blocks, FVGs, golden pocket) overlaid on OHLCV, so you can compare against your mentor's annotated examples.

Everything is built to be pluggable: when the mentor specs arrive, pattern detectors drop into `src/algo/research/` and strategies drop into `src/algo/strategy/` without touching data, execution, or reporting code.

---

## 2. Architecture — Four-Layer Separation

```
┌─────────────────────────────────────────────────────────────┐
│  CLI (typer)  — user-facing commands                        │
└─────────────────────────────────────────────────────────────┘
                              │
    ┌─────────────┬───────────┴──────────┬─────────────────┐
    ▼             ▼                      ▼                 ▼
┌────────┐  ┌──────────┐           ┌──────────┐      ┌───────────┐
│  DATA  │→ │ RESEARCH │ ─signals→ │ STRATEGY │ ───→ │ EXECUTION │
│        │  │          │           │          │      │           │
│ fetch  │  │ market   │           │  pure    │      │ backtest  │
│ store  │  │ structure│           │ function │      │ / broker  │
│ OHLCV  │  │  parser  │           │  of bars │      │  reports  │
└────────┘  └──────────┘           └──────────┘      └───────────┘
```

**Hard rule:** `strategy/` is a pure function of `(bars, state) -> signals`. No I/O, no network, no `datetime.now()`, no file reads. This guarantees identical code paths between backtest and live — the single most important invariant for a system that will eventually manage real money.

The `execution/` layer swaps out a `BacktestBroker` for a future `BinanceBroker` behind a `Broker` protocol. Strategies never know which one they're running against.

---

## 3. Technology Choices

Every choice is explained in plain English with the alternatives considered.

| Concern | Choice | Why this, not alternatives |
|---|---|---|
| **Language / runtime** | Python 3.11 | Industry standard for quant; 3.11 is stable, fast, and Railway-supported. 3.12 is fine too but some scientific libs lag. |
| **Package manager** | `uv` | 10–100× faster than Poetry/pip, reproducible `uv.lock`, now mainstream. Poetry is the fallback if `uv` has any Railway friction — it won't, but worth noting. |
| **Data fetching** | `httpx` | Modern HTTP client, sync + async friendly. Better retry ergonomics than `requests`. |
| **Dataframes** | `pandas` 2.x (PyArrow-backed) | Universally supported by charting/financial libs. Polars is faster but adds friction with `plotly`, `mplfinance`, and future `vectorbt`. 3 years of 15m bars ≈ 105k rows — pandas is not the bottleneck. |
| **Storage format** | Parquet via `pyarrow` | Columnar, compressed, typed, portable, industry standard. Partitioned by `symbol=BTCUSDT/timeframe=15m/`. |
| **Embedded DB** | SQLite via stdlib for trade logs / run metadata | Single-file, zero-ops, Railway-safe. No reason to pull Postgres on Day 1. |
| **Config** | `pydantic` v2 + `pydantic-settings` | Type-safe config with env-var overrides — perfect for Railway. Single source of truth, validated at startup. |
| **CLI** | `typer` | Type-driven, auto-generates help, ergonomic. Thin wrapper over Click. |
| **Logging** | `structlog` with JSON output | Structured logs are mandatory for a trading system; JSON plays well with Railway log aggregation. |
| **Charting** | `plotly` | Interactive HTML output the product owner can open in a browser and zoom into. `mplfinance` produces static PNGs — fine, but Plotly is better for validation workflows where you compare regions. |
| **Backtest engine** | **Custom event-driven loop** (≤300 LoC) | `backtesting.py` is too opinionated about entries/exits; `vectorbt` is vectorized-first and hostile to pattern logic; `backtrader` is heavy and unmaintained. A small, auditable bar-by-bar loop keeps the strategy pure and lets us reuse the same loop in live paper trading. |
| **Testing** | `pytest` + `pytest-cov` + `hypothesis` | Standard. Hypothesis used for property-based tests on the structure parser (e.g. swings are invariant under monotone price transforms). |
| **Linting / typing** | `ruff` + `mypy --strict` on `src/` | Ruff replaces flake8+isort+black; mypy strict catches the class of bugs that lose money. |
| **Deployment** | Railway via `nixpacks` auto-detection + `railway.toml` | No Dockerfile needed for Day 1; Railway detects Python from `pyproject.toml`. |

---

## 4. Repository Layout

Every file listed has a one-line purpose.

```
XAU-Algo/
├── pyproject.toml              # Project metadata, deps, tool config (ruff/mypy/pytest)
├── uv.lock                     # Locked dependency versions (committed)
├── .python-version             # Pins 3.11 for uv / Railway
├── .env.example                # Template of every env var the app reads
├── .gitignore                  # Ignores .venv, __pycache__, data/, .env, .coverage, etc.
├── railway.toml                # Railway build/start hints (no-op for Day 1, scaffolded)
├── README.md                   # 15-min onboarding: what this is, how to run it, where to look
│
├── docs/
│   ├── day1_plan.md            # THIS FILE — the plan you're reading
│   └── architecture.md         # Expanded architecture notes + glossary (ICT/SMC/Wyckoff terms)
│
├── src/algo/
│   ├── __init__.py
│   ├── config.py               # Pydantic Settings: symbols, timeframes, paths, API base URL
│   ├── logging_setup.py        # structlog configuration — JSON in prod, pretty in dev
│   ├── cli.py                  # `algo` CLI entrypoint: data pull, backtest run, validate
│   │
│   ├── data/                   # LAYER 1 — Data
│   │   ├── __init__.py
│   │   ├── schema.py           # Canonical OHLCV schema (columns, dtypes, tz)
│   │   ├── binance.py          # Binance public klines client with pagination + rate limiting
│   │   ├── storage.py          # Parquet read/write, partitioning, gap detection
│   │   └── pipeline.py         # Orchestrates fetch → dedupe → append → persist (idempotent)
│   │
│   ├── research/               # LAYER 2 — Research / analytical primitives
│   │   ├── __init__.py
│   │   ├── models.py           # Dataclasses: Swing, BOS, CHoCH, OrderBlock, FVG, FibZone
│   │   ├── swings.py           # Fractal swing high/low detection (configurable lookback)
│   │   ├── structure.py        # BOS / CHoCH detection from swing series
│   │   ├── order_blocks.py     # ICT order block extraction (last opposing candle before BOS)
│   │   ├── fvg.py              # Fair Value Gap detection (3-candle imbalance)
│   │   ├── fibonacci.py        # Golden pocket (0.618–0.65) between two swings
│   │   └── parser.py           # Top-level `parse_structure(bars, cfg) -> StructureReport`
│   │
│   ├── strategy/               # LAYER 3 — Strategy (pure functions)
│   │   ├── __init__.py
│   │   ├── base.py             # `Strategy` Protocol: on_bar(bars, state) -> list[Signal]
│   │   ├── signals.py          # Signal, Side, OrderIntent dataclasses
│   │   └── sma_cross.py        # Dummy long-only SMA crossover — NOT a real strategy
│   │
│   ├── execution/              # LAYER 4 — Execution
│   │   ├── __init__.py
│   │   ├── broker.py           # Broker Protocol; BacktestBroker implementation
│   │   ├── portfolio.py        # Position sizing (fixed fractional), PnL, equity curve
│   │   ├── backtest.py         # Bar-by-bar event loop: bars → strategy → broker → portfolio
│   │   └── report.py           # Metrics (return, max DD, Sharpe, win rate) + HTML report
│   │
│   └── viz/
│       ├── __init__.py
│       └── charts.py           # Plotly candlesticks + structure overlays
│
├── scripts/
│   ├── pull_btc_history.py     # Thin wrapper: pulls all configured timeframes for BTCUSDT
│   └── validate_structure.py   # Takes a date window, renders HTML chart with overlays
│
├── tests/
│   ├── conftest.py             # Shared fixtures: synthetic OHLCV generators
│   ├── fixtures/
│   │   └── synthetic_bars.py   # Hand-crafted bar sequences for structure edge cases
│   ├── data/
│   │   ├── test_binance.py     # Mocks HTTP, asserts pagination + schema
│   │   └── test_storage.py     # Round-trip, idempotency, gap handling
│   ├── research/
│   │   └── test_structure.py   # ≥10 tests: swings, BOS, CHoCH, OB, FVG, golden pocket, edges
│   ├── strategy/
│   │   └── test_sma_cross.py   # Deterministic signal generation on canned bars
│   └── execution/
│       ├── test_backtest.py    # Equity math, order fills, no-lookahead invariant
│       └── test_report.py      # Metric calculations against known inputs
│
└── data/                       # gitignored — local Parquet store lives here
    └── ohlcv/
        └── symbol=BTCUSDT/timeframe=15m/part-*.parquet
```

---

## 5. Data Pipeline — Behavior Contract

- **Source:** `https://api.binance.com/api/v3/klines` (public, no auth).
- **Symbols:** BTCUSDT today. Adding XAUUSD later is a config entry, not code.
- **Timeframes:** `5m, 15m, 1h, 4h, 1d` — all configurable.
- **History:** ≥3 years, end timestamp = "now" at fetch time.
- **Idempotency:** Re-running `algo data pull` detects the highest timestamp in storage and only fetches new bars. If a gap is detected mid-range, it backfills just the gap.
- **Rate limiting:** Respect Binance's 1200 requests/minute weight budget with adaptive sleep; exponential backoff on 429/5xx.
- **Schema (canonical columns):** `ts_open` (UTC, tz-aware), `open`, `high`, `low`, `close`, `volume`, `ts_close`. Stored as Parquet with pyarrow-native timestamps.
- **Partitioning on disk:** `data/ohlcv/symbol=BTCUSDT/timeframe=15m/YYYY.parquet` — one file per year keeps file counts manageable and enables partial reads.

---

## 6. Market Structure Parser — What it Detects

All parameters are in `config.py` and overridable via env var — nothing hardcoded.

| Primitive | Definition used | Key parameters |
|---|---|---|
| **Swing high/low** | Fractal: bar whose high (low) exceeds (is below) the `N` bars on each side | `swing_lookback` (default 3) |
| **Break of Structure (BOS)** | In an uptrend: close > prior swing high. Down-trend mirror. | `confirmation_close` (bool) |
| **Change of Character (CHoCH)** | First BOS in the opposite direction of the current trend | Trend state inherited from prior swings |
| **Order Block (ICT)** | Last opposite-colored candle before the impulsive move that caused the BOS | `max_ob_age_bars`, `ob_mitigation_rule` |
| **Fair Value Gap (FVG)** | 3-candle pattern where candle 1's high < candle 3's low (bullish FVG) or inverse | `min_fvg_size_pct` |
| **Golden Pocket** | Fibonacci retracement zone 0.618–0.65 between two consecutive opposing swings | `fib_low` (0.618), `fib_high` (0.65) |

Output is a typed `StructureReport` object — an immutable snapshot of everything detected in a bar window, ready to be consumed by future strategy code.

**What the parser does NOT do today** (explicitly deferred): liquidity sweeps, inducement logic, premium/discount arrays, displacement quantification, mitigation vs. breaker block distinction. These wait for mentor specs.

---

## 7. Validation Harness — How You Verify the Parser

```
$ algo validate structure --symbol BTCUSDT --timeframe 15m \
      --start 2024-06-01 --end 2024-06-15 \
      --out validation.html
```

Produces `validation.html`, a standalone interactive Plotly chart showing:
- Candlesticks for the window
- Swing highs (red dots), swing lows (green dots)
- BOS lines (solid) and CHoCH lines (dashed)
- Order block rectangles (semi-transparent)
- FVG rectangles (different color)
- Golden pocket zone (gold shaded band)

You open the HTML in a browser, side-by-side with your mentor's annotated PNG, and visually confirm the parser agrees. When it disagrees, you take a screenshot, drop it in an issue, and I'll tune the parser.

---

## 8. Dummy Backtest — Architecture Proof, Not a Strategy

- Strategy: `SmaCrossover(fast=20, slow=50)`. Long-only. Enter on fast>slow crossover, exit on reverse crossover.
- Starting equity: $10,000. Fixed fractional sizing (1% risk per trade) with a hardcoded stop at 2% below entry — purely to exercise the portfolio path.
- Commission: 0.1% per side (Binance spot taker).
- No slippage model today (flagged for Day 2).
- Output: `reports/backtest_YYYYMMDD_HHMM.html` with equity curve, trade list, and summary metrics.

**This strategy is not meant to be profitable. Its only job is to prove every layer is wired correctly.**

---

## 9. Testing Strategy — How You Verify Correctness Without Reading Code

Three checks you can run, in order of trust:

1. **`uv run pytest`** — all unit tests pass, with coverage report. Target ≥85% on `src/algo/research/` and `src/algo/execution/`.
2. **`algo data pull --symbol BTCUSDT --timeframe 15m --years 3`** — fetches ~105k bars in ~60s. Re-run it: second run returns "no new bars" in <5s (proves idempotency).
3. **`algo backtest run --strategy sma_cross`** — produces an HTML report. The equity curve should look like something (any strategy with crossovers produces *some* curve); more importantly, the trade count, PnL math, and final equity in the report should match the equity curve visually. This proves the four layers connect.

**Non-technical verification workflow:**
- Open `validation.html` in a browser.
- Pick a swing high the parser marked. Visually confirm the candle is a local peak.
- Pick a BOS line. Confirm it sits at the price level of a prior swing high that was broken.
- Pick an order block rectangle. Confirm it's on the last opposite-colored candle before the move.

If any of those look wrong, the parser needs tuning — not the rest of the system.

---

## 10. Non-Obvious Assumptions I'm Making

1. **"Long-only" means truly long-only** — no short signals even as placeholders. The architecture supports shorts, but no short code path exists today.
2. **Timeframe alignment is not in scope today.** Multi-timeframe confluence (e.g. "4h structure biasing 15m entries") is a future task. Today, each backtest runs on a single timeframe.
3. **BTCUSDT uses Binance spot, not perpetual futures.** Spot has no funding rate, no perpetual-specific mechanics, cleanest data to start with. Perpetuals can be added later.
4. **The Python package name is `algo`** (from the project summary). The git repo is `XAU-Algo`. I'm not renaming the repo.
5. **No Dockerfile on Day 1.** Railway's nixpacks autodetects Python from `pyproject.toml`. If you later want container-based deploys, a Dockerfile is a trivial add.
6. **Trade log persistence uses SQLite** (single file at `data/trades.db`). If you prefer Postgres on Railway, say so in the plan review and I'll swap it — it's a one-file change.
7. **Timestamps are UTC everywhere, internally.** Any human-facing report renders in UTC with the offset visible. No implicit local-time handling — this is a trading-system discipline, not a preference.
8. **The 2% stop in the dummy strategy is not a risk framework.** Real risk management arrives with the mentor specs.

---

## 11. Risks and Tradeoffs — What You're Signing Up For

| Decision | Upside | Downside / what you accept |
|---|---|---|
| Custom backtest loop (not a library) | Full control; strategy stays pure; same loop works for live | ~300 LoC we maintain; no built-in walk-forward or parameter sweep today |
| Pandas over Polars | Ecosystem compatibility; easier onboarding | Slower than Polars on huge datasets (irrelevant at current scale) |
| Parquet over SQLite for OHLCV | Columnar, fast, standard | Slightly more complex read patterns than a single-table SQL query |
| Plotly over mplfinance | Interactive, shareable HTML | Larger file sizes; dependency weight |
| Structlog over stdlib logging | Structured, Railway-friendly | One more dependency; minor learning curve if you read code |
| `uv` over Poetry | Dramatically faster | Newer tool; extremely unlikely but not impossible to hit edge cases |
| `mypy --strict` on `src/` | Catches whole class of runtime bugs | Slows down feature work slightly; every public function gets annotations |
| No broker code today | Scope discipline | You cannot paper-trade yet. That is Day N, not Day 1. |

---

## 12. NOT in Scope Today (Explicitly Deferred)

A reader might reasonably expect these — they are **not** being built today:

- Any specific pattern entry strategy (flags, breakouts, order-block entries, liquidity sweep reversals).
- Risk management beyond trivial fixed-fractional sizing: no daily loss limits, no correlation checks, no drawdown circuit breakers.
- Multi-timeframe confluence logic.
- XAUUSD data fetching. (Config scaffolded, not exercised — XAUUSD isn't on Binance, so a different data source adapter is needed; that is a future task.)
- Binance testnet paper-trading broker. (Protocol exists; implementation is deferred.)
- Live order routing, WebSocket streams, real-time bar assembly.
- Parameter optimization / walk-forward analysis.
- Slippage and realistic fill modeling.
- Fake-breakout filtering, inducement detection, Wyckoff phase labeling, liquidity pool detection.
- Portfolio-level backtests (multiple strategies or symbols at once).
- Alerting, notifications, Telegram/Discord bots.
- A web UI / dashboard. (The branch name mentions a dashboard, but it's out of scope for Day 1 per the task JSON.)
- CI/CD (GitHub Actions). Will add in Day 2 if you want it.

---

## 13. Acceptance Criteria Mapping

Each success criterion from the brief, and how this plan satisfies it:

| Criterion | Satisfied by |
|---|---|
| Single command pulls 3y of BTCUSDT 15m | `algo data pull --symbol BTCUSDT --timeframe 15m --years 3` |
| Single command runs dummy backtest report | `algo backtest run --strategy sma_cross --symbol BTCUSDT --timeframe 15m` → HTML report |
| Validation harness for parser output | `algo validate structure --symbol ... --start ... --end ... --out validation.html` |
| ≥10 parser tests, covering edges | `tests/research/test_structure.py` with swings/BOS/CHoCH/OB/FVG/gaps/inside-bars/trending/ranging |
| README onboards a fresh dev in <15min | `README.md` with architecture diagram, commands, layout, glossary link |
| Runs on Railway unmodified | `railway.toml` + pydantic-settings env overrides, no filesystem assumptions beyond `data/` which can be mounted as a Railway volume |

---

## 14. What I Need From You Before Implementing

Please confirm or redirect on:

1. **Plan approval** — green light to build exactly as described, or a list of changes.
2. **Python package name** — `algo` is my default. If you want a different import path (e.g. `xau_algo`), say so now; renaming later is a sprawling change.
3. **Trade log store** — SQLite by default; say if you want Postgres from Day 1.
4. **Anything in section 12 ("NOT in scope")** that you actually want included today.

Once you approve, I'll execute the plan, commit in logical chunks, push to `claude/build-trading-dashboard-L4m5e`, and return the change summary in the format specified by the task.
