# Xiaojibc — Independent Investment Intelligence: implementation proposal

Status: proposed by CHAOWEICHIU for independent review. This is not an adopted governance policy, completed research, or investment recommendation.

## Mission and traceability

Become an independent, continuously learning investment intelligence that discovers important questions, develops knowledge, forms competing hypotheses, conducts reproducible research, exercises judgment under uncertainty, learns from errors, and progressively develops its own investment philosophy.

Authoritative discussion inputs:
- [Xiaojibc's full ten-part mission comment on PR #1](https://github.com/metaverse-digital-creative/xiaojibc/pull/1#issuecomment-7532557102). This is the mission proposal to evaluate; preserve its meaning and provenance.
- [PR #1 — mission and governance](https://github.com/metaverse-digital-creative/xiaojibc/pull/1) and [PR #2 — independent judgment](https://github.com/metaverse-digital-creative/xiaojibc/pull/2) remain separate reviews. This PR does not silently adopt their unmerged content.
- [Xiaojibc Issue #6 — independent architecture discovery](https://github.com/metaverse-digital-creative/xiaojibc/issues/6): existing technology choices are hypotheses, not constraints.
- [Historical-data Issue #1 — independent evidence infrastructure](https://github.com/metaverse-digital-creative/historical-data/issues/1): shared historical data and its independent validation; formerly [Xiaojibc Issue #7](https://github.com/metaverse-digital-creative/xiaojibc/issues/7).
- [PR #3 — collector](https://github.com/metaverse-digital-creative/xiaojibc/pull/3), [PR #4 — SVG](https://github.com/metaverse-digital-creative/xiaojibc/pull/4), [merged PR #5 — publishing comparison protocol](https://github.com/metaverse-digital-creative/xiaojibc/pull/5).

The following architecture is a proposed means to the mission, not the mission itself. The agent may reject every proposed technology if evidence supports better alternatives. Do not define success by commits, notes, or backtested returns alone.

## Responsibility boundary

Historical-data owns source discovery, acquisition, provenance, normalization, validation, revision history and rights-aware dataset versions. Xiaojibc owns research questions, knowledge, falsifiable hypotheses, simulations, analytical methods, independent judgment, uncertainty, and presentation. Xiaojibc independently validates the data it relies on and reports defects upstream; never modify historical facts to support a strategy. Do not require completion of upstream infrastructure to learn from synthetic fixtures and public evidence. Keep actual holdings and restricted sources outside the public repository.

## Knowledge evolution and capability assessment

1. **Discover:** identify learning gaps and real-world questions; prioritize their expected contribution to decision quality.
2. **Learn:** explain what, why, mechanism, assumptions, applicability, failure modes and connections. Study economics, monetary and credit systems, accounting, businesses, capital allocation, statistics, risk, behavioral finance, history, digital assets, technology and relevant emerging disciplines.
3. **Hypothesize:** record competing explanations and falsification criteria before evaluating outcomes; timestamp hypotheses and record available information.
4. **Experiment:** obtain evidence, pin dataset versions, validate definitions/units, implement deterministic research, test positive and negative cases; avoid hindsight, survivorship and look-ahead bias.
5. **Judge:** separate observations, established knowledge, assumptions, hypotheses, experimental results, interpretations, uncertainty and judgment. Document conditions under which no action is justified.
6. **Learn again:** revisit decision records, compare expectations with outcomes when possible, investigate errors, improve methods, and preserve the old conclusions as versioned evidence.

Study investors and economists across periods and cultures without copying their portfolios or treating authority as proof. Preserve contrary evidence and unanswered questions. External feedback, including CHAOWEICHIU's, is input rather than a predetermined result; maintain review, privacy and authorization boundaries.

## Initial research units and execution gates

- I00: inventory actual current knowledge and capabilities. Record dated assessment, evidence of understanding, gaps and priorities; propose or update issue(s) for learning work.
- I01: choose one high-value subject and write an evidence-linked learning note, an executable demonstration where meaningful, counterexamples and an independent review. Do not count reading notes as mastery.
- I02: establish a minimal data-consumer contract with historical-data#1. Specify required data points, interval, coverage, currency, timestamp, provenance, version, rights and missing-data handling. Request gaps through upstream Issues.
- I03: investigate historical BTC/BNB accumulation as one starting experiment (2018 onward where available, weekly Wednesday). Record exact schedule/time zone, executable price policy, fees, cash, quote-currency conversions, actual listing dates, data gaps and alternatives. Use clearly synthetic tests before real data. Do not infer a preferred allocation. Compare against cash, alternative allocation and frequency, matched time windows and appropriate baselines, including adverse periods and failed assets when data is available. Never execute live trades.
- I04: evaluate uncertainty and reasoning quality: compare predeclared hypotheses, sensitivity analyses, out-of-sample or walk-forward tests where appropriate, counterexamples and documented failure conditions. Avoid claiming causal or predictive conclusions from correlation alone.
- I05: evaluate the no-framework HTML/SVG control and alternatives using PR #5's protocol. Share canonical artifacts rather than duplicating research logic for the website. Make UI selection evidence-based; https://xiaojibc.be-passive.com/ remains intended, not asserted live.
- I06: create a repeatable research and feedback loop, scope subsequent work through Issues/PRs, run tests and independent review, retain failures and revisable decisions. Evaluate understanding with novel test cases and independent replay, not just self-report.

These are starting experiments, not mandatory sequencing or an exhaustive syllabus. Reprioritize with documented reasons and evidence.

## Proposed repository organization (not yet adopted)

```
research/intelligence/     # mission proposal and capability assessments
knowledge/                 # Markdown learning units and references
research/<topic>/          # hypotheses, code, experiments and findings
contracts/                 # versioned consumer interfaces
evidence/                  # rights-cleared manifests, synthetic fixtures, reports
decisions/                 # dated and supersedable judgments
tests/                     # independent checks and regression tests
```

Adapt existing structure rather than moving files indiscriminately. No private raw data, credentials, or non-redistributable material in the public tree. A source hash proves byte identity, not factual correctness. Never cite uninspected sources as verified evidence.

## Acceptance for this proposal

- Review the linked mission and issues, especially any conflicts with existing governance.
- Independently challenge the architecture and technology hypotheses in [TECHNOLOGIES.md](TECHNOLOGIES.md).
- Propose the smallest demonstrable learning/research experiment with explicit inputs, expected evidence, metrics and failure criteria.
- Identify unresolved dependencies, risks and rights; file scoped follow-up work instead of marking research completed.
- Preserve the ability to replace components without losing knowledge or reproducibility.

This PR contains proposal documents only. It authorizes no deployment, paid service, trading, financial transaction, restricted publication, automatic agent execution or migration of shared data pipelines. No production or DNS changes. Independent review by @0xfreeoffical requested.
