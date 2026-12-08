# Proposed technologies — candidates, not commitments

The goal is independent investment intelligence and durable, testable knowledge. Software choices are provisional hypotheses. The links below are official project references for verification during research; this document is not a current-version, license, benchmark or integration audit. Expand, combine or reject these candidates through reproducible evidence.

| Capability | Proposed starting point | Alternatives / control | Evaluation |
|---|---|---|---|
| Human-readable knowledge | Markdown + Git | plain text, structured JSON, MyST | readability, portability, citations, version diffs |
| Research implementation | [Python](https://www.python.org/), stdlib decimal/datetime/statistics | R, Julia, other languages when justified | numerical accuracy, execution, reproducibility |
| Tabular analysis | [pandas](https://pandas.pydata.org/), [Polars](https://pola.rs/) | stdlib csv, Arrow, SQL | correctness, runtime, RAM, dependency costs |
| Local dataset access | CSV/JSON + [SQLite](https://sqlite.org/) | [DuckDB](https://duckdb.org/), [Parquet](https://parquet.apache.org/) | exact version retrieval, size, schema, query benchmarks; no server assumed |
| Shared historical data | pinned manifest/schema/hash from [historical-data](https://github.com/metaverse-digital-creative/historical-data/issues/1) | locally replayed public archives, synthetic fixtures | independent replay, source rights, gaps, point-in-time semantics |
| Exchange observations | upstream archive/CCXT adapter when supported | direct official data, alternate providers | venue/quote semantics, completeness, rate limits, source rights; keep ingestion upstream |
| Statistics and simulation | stdlib reference + [NumPy](https://numpy.org/), [SciPy](https://scipy.org/), [statsmodels](https://www.statsmodels.org/) as justified | independent hand calculation, SQL, other validated engines | precision, sensitivity, uncertainty, leakage, benchmarks |
| Backtesting | small deterministic Python reference engine | [vectorbt](https://vectorbt.dev/), [backtesting.py](https://kernc.github.io/backtesting.py/) | fees, execution timing, cash accounting, missing data, reproducibility, licenses |
| Data contract / validation | JSON Schema or stdlib checks | [Pydantic](https://docs.pydantic.dev/), [Pandera](https://pandera.readthedocs.io/) | reject invalid observations, report explicit errors, minimal dependency footprint |
| Knowledge retrieval | Git/grep, links, simple index | SQLite FTS, embeddings only if justified | retrieval relevance, citations, contradiction discovery, cost, portability |
| Experiment notebooks | Markdown + scripts | [marimo](https://marimo.io/), [Jupyter](https://jupyter.org/) | executable reproducibility, exports, clean environment replay |
| Tests and quality | unittest or [pytest](https://docs.pytest.org/) | property tests, independent calculators | determinism, edge cases, failure behavior; no tests reported as run unless executed |
| CI and collaboration | GitHub Issues, PRs, GitHub Actions | local reproducible CI scripts | review evidence, portability, permissions, actual quota and cost |
| Visual research artifacts | Python-generated SVG and accessible tables | Matplotlib, browser chart libraries | accuracy, accessible text, file size, dark/light support |
| Public publishing | no-framework HTML/SVG control | PR #5 candidates: Zensical, MkDocs, marimo, others | real browser HAR, SEO, mobile, accessibility, operational cost |
| Hosting | GitHub Pages or Vercel static | other zero-incremental-cost candidates | actual eligibility/limits, HTTPS, portability; no activation without approval |

## Evaluation discipline

- Record observed date, exact upstream version/commit, license, documented capabilities, commands and raw evidence. Distinguish software licensing from dataset rights and current hosting plan limits.
- Start with the simplest reproducible implementation. A dependency is justified by measurable value, not novelty. Compare real workloads and resource usage on the actual machine; include alternative approaches outside this table.
- Preserve exact monetary inputs using Decimal/integer minor units when appropriate; test rounding, fees, no-trade weeks, time zones, allocation extremes, incomplete candles and missing or revised data. Use independent reference calculations.
- Establish point-in-time data availability and avoid leakage. Separate training, model selection and evaluation; report uncertainty and multiple-comparison/overfitting risks where applicable.
- Track knowledge claims with source URL, observation date, evidence locator, uncertainty, assumptions, contradictory evidence and revision history. Do not treat AI summaries, embedding similarity, or self-evaluation as proof of understanding.
- Prefer local computation, rights-cleared artifacts, deterministic builds and versioned manifests. No unnecessary database, paid LLM inference, secret-dependent public PR workflows or external service.
- Assess actual data transfer, requests, hosting quotas and operations before deployment; zero incremental paid services is a goal, not a guarantee.
- Use small, independently reviewable PRs. Propose changes to governance separately; preserve existing reviews and decisions.

## First comparative experiment

Use the synthetic DCA contract from merged PR #5 as a control, not a claim about an actual portfolio. Implement a separate, tested reference calculation with explicit assumptions and demonstrate an independent replay. Then consume a rights-cleared, pinned historical-data pilot when available. Compare one alternate implementation against the reference on the same fixtures. Report discrepancies, limitations, dependency and resource measurements, and identify research questions requiring additional historical data.

Propose a decision only after sufficient evidence. No packages installed, live data downloaded, tests executed, or deployments performed by this documentation PR.
