# Architecture

This document is the map a new engineer (or a future agent) reads to get
oriented in under 15 minutes. For the Day 1 scope and rationale, see
`day1_plan.md`.

---

## 1. Four layers, one direction

```
         +----------+      +------------+      +-----------+      +-------------+
 CLI --> |   DATA   | ---> |  RESEARCH  | ---> |  STRATEGY | ---> |  EXECUTION  |
         |  fetch/  |      |  structure |      |   pure    |      |  backtest / |
         |  store   |      |   parser   |      |  function |      |  (live tbd) |
         +----------+      +------------+      +-----------+      +-------------+
                                |                    ^
                                |                    |
                                +--- StructureReport +
```

- **Dependency rule**: imports only flow left-to-right. `strategy/` MUST NOT
  import `data/`. `research/` MUST NOT import `execution/`. Enforced by
  module boundaries; if you feel the pull to break this, ask first.
- **Purity rule**: `strategy/` is a function of `(bars, state)`. No I/O, no
  network, no `datetime.now()`, no globals, no randomness unless seeded from
  state. This is THE single most important invariant for a system that will
  eventually manage real money.

---

## 2. Module tour

### `src/algo/data/`
- `schema.py` — canonical OHLCV shape: `ts_open, open, high, low, close, volume, ts_close`.
  Timestamps are UTC tz-aware, always. A `validate_ohlcv` helper enforces this
  at every ingress.
- `binance.py` — public-API klines client. Paginates in chunks of `limit=1000`,
  retries transient HTTP errors with exponential backoff, honors `Retry-After`
  on 429.
- `storage.py` — Parquet store partitioned as
  `symbol=<X>/timeframe=<Y>/<year>.parquet`. Dedup on `ts_open` keeps writes
  idempotent; gap detection finds missing-bar windows.
- `pipeline.py` — orchestrates fetch → persist. Resumes from the last stored
  bar on every run, which is how idempotency is achieved end-to-end.

### `src/algo/research/`
- `models.py` — immutable dataclasses: `Swing`, `BOS`, `CHoCH`, `OrderBlock`,
  `FVG`, `FibZone`, `StructureReport`. All carry their source bar index and
  timestamp so downstream code can correlate them with candle data.
- `swings.py` — fractal pivots with a configurable lookback. Strict `>` / `<`
  tie-breaking avoids plateau noise.
- `structure.py` — walks bars chronologically; emits BOS on a close beyond
  the most recent opposing swing; classifies the first counter-trend BOS
  as a CHoCH.
- `order_blocks.py` — last opposing candle before the impulsive move that
  caused a BOS. Cheap mitigation flag: set once post-BOS bars re-enter the
  OB zone.
- `fvg.py` — 3-candle imbalance detection (`high[i-1] < low[i+1]` bullish,
  mirror for bearish). Size filter via `min_size_pct`.
- `fibonacci.py` — golden-pocket zone (0.618–0.65 by default) between each
  consecutive opposing swing pair.
- `parser.py` — top-level `parse_structure(bars, settings) -> StructureReport`.

### `src/algo/strategy/`
- `base.py` — `Strategy` Protocol + `StrategyState` dataclass.
- `signals.py` — `Signal`, `OrderIntent`, `Side`, `SignalKind`.
- `sma_cross.py` — wiring-test strategy only. NOT meant to be profitable.

### `src/algo/execution/`
- `broker.py` — `Broker` Protocol + `BacktestBroker`. The backtest broker
  fills at the NEXT bar's open — the loop is what enforces no-lookahead.
- `portfolio.py` — equity accounting, fixed-fractional sizing, trade log.
- `backtest.py` — the 200-line event loop. Each bar:
    1. execute signals emitted on prior bars at this bar's open
    2. mark equity on this bar's close
    3. ask strategy for new signals using history `[0 .. i]`
- `report.py` — HTML report (Plotly) — equity curve, per-trade PnL, trade table.

### `src/algo/viz/`
- `charts.py` — Plotly candlesticks with every structure overlay. The only
  "presentation" code in the project; isolated here so it can be swapped
  without touching the parser.

### `src/algo/cli.py`
Typer-based entry point, exposing three command groups: `data`, `backtest`,
`validate`. The CLI is a thin adapter — business logic lives in the four
layers above.

---

## 3. Data flow for the dummy backtest

```
algo backtest run --symbol BTCUSDT --timeframe 15m
    |
    v
config.get_settings() ──► BacktestConfig.from_settings()
    |
    v
ParquetStorage.load("BTCUSDT", "15m")   [from data/ohlcv/...]
    |
    v
SmaCrossover(fast=20, slow=50)          [strategy — pure function]
    |
    v
run_backtest(bars, strategy, cfg)       [execution — event loop]
    |
    v
BacktestResult  ──►  write_html_report()  ──►  reports/*.html
```

Every arrow is a function call; no globals, no side effects except the
final file write.

---

## 4. Configuration

All configuration is typed (`pydantic-settings`) and env-var driven with the
prefix `ALGO_`. See `.env.example` for the full list. Pattern:

- In code, always read via `get_settings()`. Never instantiate `Settings()`
  directly except in tests that want a mutated copy.
- In tests, `conftest.py` clears the settings cache per-test and points
  `ALGO_DATA_DIR` at `tmp_path`.
- On Railway, set env vars on the service; there is no baked-in `.env`.

---

## 5. Glossary (ICT / SMC / Wyckoff short-form)

| Term | Used here to mean |
|---|---|
| Swing high/low | Fractal pivot: bar whose high/low exceeds N neighbors on each side. |
| BOS — Break of Structure | A close beyond the most recent unbroken opposing swing. Continuation. |
| CHoCH — Change of Character | The first BOS in the opposite direction of the prior trend. Reversal marker. |
| Order Block (OB) | Last opposite-colored candle before an impulsive BOS move. |
| FVG — Fair Value Gap | 3-candle price imbalance (`high[i-1] < low[i+1]` bullish, mirror for bearish). |
| Golden Pocket | Fibonacci retracement zone between 0.618 and 0.65 of a price leg. |
| Mitigation | Price revisiting a prior OB or FVG zone, "filling" it. |

Formal ICT/SMC definitions vary; the implementation here uses the most widely
accepted "retail" conventions, which match the mentor's examples closely
enough for Day 1. Ambiguity will be resolved with mentor specs in a later task.

---

## 6. Testing strategy

- **Unit tests** (`tests/<layer>/`): per-layer correctness, edge cases.
- **Parser tests** (`tests/research/test_structure.py`): ≥10 scenarios
  including flat data, inside bars, close-vs-wick BOS, CHoCH on stitched
  trends, OB mitigation, FVG direction + size filter, Fib zone math,
  deterministic re-runs, and custom-settings overrides.
- **Integration**: the backtest test uses a deterministic toy strategy to
  assert no-lookahead fills, PnL math, and final-bar flat-close.
- **HTTP**: Binance client mocked via `respx` — no real network in tests.
- **Settings isolation**: every test gets its own `tmp_path` as
  `ALGO_DATA_DIR` via an `autouse=True` fixture.

Run:

```bash
pytest                                 # everything
pytest tests/research -v               # parser only
pytest --cov=algo --cov-report=term    # with coverage
ruff check .
mypy src/algo
```

---

## 7. What is intentionally absent

See `day1_plan.md` section 12 for the full list. Summary:

- No pattern-specific entry strategies.
- No Binance testnet / live broker.
- No multi-timeframe or multi-symbol backtests.
- No risk management beyond fixed-fractional + flat stop.
- No slippage model, no funding, no spread modeling.
- No XAUUSD data source (requires a non-Binance adapter).

When mentor specs arrive, add a new detector in `research/` and a new
strategy in `strategy/`. Do not modify `data/` or `execution/` unless the
specs demand it — that is how this layering earns its keep.
