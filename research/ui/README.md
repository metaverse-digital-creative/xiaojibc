# Python-first publishing and UI — comparative experiment

Status: proposed research, not a framework decision. Canonical intended URL: https://xiaojibc.be-passive.com/. Independent of PRs #1–#4; compatible with their goals but not dependent on their unmerged code.

## Research question

Can one canonical Markdown/Python/JSON/SVG corpus produce a GitHub-readable knowledge base, a public static knowledge site and optional interactive financial research tools, without a paid service, persistent Python server or duplicated content? Compare actual results, not popularity. No production deployment, paid plan, DNS change, live market data redistribution or trade authorization.

## Documented capability screening (2026-12-09)

The table is a provisional architecture classification, NOT measured benchmark results. Verify exact versions, licensing, plugin support and compatibility before selecting.

| Candidate | Primary role | Execution | Static-only fit | Reference |
|---|---|---|---|---|
| Plain HTML/SVG + small browser JS | Baseline | Build-time Python, browser JS | Yes | Existing PR #4 pattern |
| Zensical | Markdown knowledge UI | Build-time generator | Yes | https://zensical.org/docs/get-started/ |
| MkDocs Material | Markdown knowledge UI | Build-time Python | Yes | https://squidfunk.github.io/mkdocs-material/ |
| Jupyter Book / MyST | Scientific publishing | Build-time, optional interactive extensions | Yes for static exports | https://jupyterbook.org/ |
| Pelican | Article archive | Build-time Python | Yes | https://getpelican.com/ |
| HonKit | GitBook-style control | Build-time Node.js | Yes | https://honkit.netlify.app/ |
| GitBook Open | GitBook rendering control | GitBook content service + web frontend | Not a standalone local Markdown generator by default | https://github.com/GitbookIO/gitbook |
| marimo | Reactive research UI | Static HTML or browser WASM | Yes, compatible packages only | https://docs.marimo.io/guides/exporting/webassembly_html/ |
| Flet | Cross-platform Python UI | Browser Pyodide/Flutter or server | Yes in static mode | https://flet.dev/docs/publish/web/static-website/ |
| PyScript | Python browser components | Browser Python interpreter | Yes | https://docs.pyscript.net/ |
| Reflex | Python-authored React UI | Frontend + Python state backend | Static shell only for typical Python handlers | https://reflex.dev/docs/hosting/self-hosting/ |
| NiceGUI | Python UI | Python backend + browser | Not typical interactive mode | https://nicegui.io/documentation/section_foundations |
| Streamlit | Research app | Python server + browser | Not typical interactive mode | https://docs.streamlit.io/develop/concepts/architecture/architecture |

Do not exclude new candidates that meet the goal. Separate Python-authored UI from Python executing in a browser, and from Python running on a server. Browser WASM is not zero-bandwidth; dependencies may load from CDNs. Static exports are not automatically interactive.

## Common workload

Use the included README-compatible fixture and deterministic DCA contract. Add an identical light/dark SVG derived from the synthetic fixture (or PR #4 once merged), shared navigation, two language variants (zh-TW/en first), source/evidence links and a search task. Expand to six languages only after validating the architecture. Do not copy private holdings or copyrighted articles.

1. Knowledge page: headings, table, code, link, SVG, multilingual text, mathematical expression with graceful GitHub fallback.
2. DCA calculator: weekly USD budget 50, BTC allocation 70%, 52 weeks; expected BTC 35/week, BNB 15/week, principal 2600. No predictions, fees or trading. Verify zero and 100% allocations, invalid inputs, decimal money, keyboard access and change propagation.
3. Navigation/search: locate a research topic, return to canonical source, follow issue contribution link, switch language.
4. Serve via local static HTTP server, including subpath deployment. Test JS-disabled readability for knowledge pages; mobile and desktop screenshots. For interactive tools test initial load, repeated interaction and no Python server. For server-based comparators document required runtime and do not pretend static-only compatibility.

## Reproducible benchmark protocol

- Pin dependency and runtime versions; record upstream commit/release, license, install command, OS, CPU/RAM, browser/version and exact build/serve commands. Separate setup from build; run three clean builds and report raw values plus median. No destructive changes to the project.
- Use identical fixtures and feature coverage; disclose missing features, manual glue and external dependencies. Capture output hashes; distinguish deterministic bytes from functional equivalence.
- Use measure_static.py to measure local build output size and gzip proxy. This is not actual CDN billing. Capture cold/warm browser HAR on the same network profile; include third-party scripts/WASM/fonts, request counts, compressed transferred bytes, LCP, interaction latency and memory. Redact credentials and private data.
- Verify crawlable HTML, metadata, canonical URL, sitemap, language/hreflang behavior, mobile layout, accessibility, SVG correctness, link integrity, search quality, ability to run without GitBook cloud or other proprietary services.
- Check Python package support (including decimal and network restrictions) in WASM. CCXT and API keys belong at build/collection time, never in browser code. Test with network denied after assets load; note any unavailable functions.
- Measure hosting using both GitHub Pages and Vercel static targets; verify current plans, organization-repo eligibility, request quotas, bandwidth and existing team capacity. Do not buy or enable anything. Estimate FDT from measured transferred bytes, page views and cache assumptions; distinguish first-party Vercel bytes from external CDN bytes. Include requests and build costs; zero incremental paid services is a target, not a guarantee.
- Record security/maintenance risks: dependency pinning, active releases, license obligations, untrusted Markdown/HTML and supply-chain exposure. Preserve human-readable Markdown and source evidence independently of chosen UI.

## Proposed acceptance gates

- One canonical content source and one data snapshot; no duplicated research logic between README and public site. Shared SVG byte equality where reused.
- Public knowledge pages render as readable HTML without server or browser Python; interactive tools load only when needed. Baseline target <=50 KiB compressed first-party cold transfer per knowledge page and <=5 requests; treat these as proposed budgets and explain deviations, not measured facts.
- No private data, API secrets, live trading, mandatory paid runtime or database. All numbers source-labeled; missing/stale data explicit.
- All fixtures and calculation tests pass. Run browser tests and attach reproducible evidence; include failed candidates and limitations.
- Present Pareto trade-offs rather than an arbitrary weighted ranking: cost, maintainability, UI quality, portability, research ergonomics, accessibility and measured performance. Compare a single-framework approach with a hybrid (knowledge generator + lazy interactive tool).
- Reviewer may reject all candidates or propose alternatives. No migration or deployment until owner review.

## Expected evidence structure

```
research/ui/
  fixtures/
  candidates/<name>/   # isolated configs and code
  results/<run-id>/    # commands, versions, measurements, screenshots, redacted HAR
  decision.md         # evidence-linked recommendation and dissent
```

This PR supplies the experiment protocol and common fixtures, not installed candidates or completed performance measurements. Review with @0xfreeoffical. Reference: #3 collector, #4 SVG renderer, OpenClaw Faith reusable widget approach.
