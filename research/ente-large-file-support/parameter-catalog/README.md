# Parameter catalog

This folder holds the parameter space for lifting Ente's per-file size limit: 150 parameters in 20 lenses, a 58-row FMEA, 69 tests and the hypotheses that led to them. A contributor can challenge any row, add a missing one, or take a test and run it.

Status: snapshot of 2026-12-11. Subject: `github.com/ente/ente` at commit `2179381ba0170be7c5bdfb1bdaaa52e33f492f7b`. Every score is an estimate [I], and no test has run.

## What is here

| File | What it holds |
|---|---|
| [SPEC.md](SPEC.md) | The specification the catalog follows: method, output schemas, quality bars, the 20 lenses, completeness checklists and process rules |
| [00-README.md](00-README.md) | The catalog's own index, method summary and hand-off notes |
| [01-system-model.md](01-system-model.md) | Actors, components, trust boundaries, flows and the size-sensitivity table |
| [parameters.yaml](parameters.yaml) | The 150 parameters, P-001 to P-150, with levels, defaults and evidence labels |
| [02-factor-interactions.md](02-factor-interactions.md) | 24 interaction hypotheses, a 58-row pairwise array and 10 three-way cases |
| [03-failure-modes.md](03-failure-modes.md) | The FMEA (58 rows), 24 unsafe control actions and 32 pre-mortem rows |
| [04-test-plan.md](04-test-plan.md) | 69 tests with fixtures, oracles and environments |
| [05-adrs/](05-adrs/) | Decision records ADR-0001, 0002, 0003, 0006 and 0008 |
| [07-traceability.csv](07-traceability.csv) | Requirements R01 to R33 mapped to parameters, failure modes and tests |
| [11-open-questions.md](11-open-questions.md) | Questions for the owner (Q-01 to Q-14) and for the maintainers (Q-15 to Q-20) |
| [SEED-HYPOTHESES.md](SEED-HYPOTHESES.md) | Hypotheses H-01 to H-45 that started the work |
| [SEED-HYPOTHESES-ADDED.md](SEED-HYPOTHESES-ADDED.md) | Hypotheses H-46 to H-63 found while reading the source |
| [CROSSWALK.md](CROSSWALK.md) | Generated map from catalog identifiers to plan identifiers |
| [CORRECTIONS.md](CORRECTIONS.md) | Ledger of every change made since the import, the evidence behind each, and the open clean-up tasks |

## How the catalog connects to the plan

The delivery plan in [`../manifest/lof.manifest.json`](../manifest/lof.manifest.json) is the single source of truth for work packages, gates, risks, questions and decisions. The catalog feeds it. Both number their risks `RK-nn` and their questions `Q-nn`, so [CROSSWALK.md](CROSSWALK.md) maps one to the other. Read it before you cite an identifier.

## What this snapshot omits

The catalog's `00-README.md` lists files that this snapshot does not include: the threat model, the fixture scripts, the risk-register CSV, the competitor watch, the governance file, the upstream draft, the glossary, the completeness audit and ADRs 0004, 0005, 0007 and 0009. The plan carries their substance. [CROSSWALK.md](CROSSWALK.md) records the known differences.

## How to chip in

1. **Challenge a parameter.** Edit its entry in `parameters.yaml`. Keep the identifier. State the evidence label and, for [V], the file and line at the pinned commit.
2. **Add a parameter.** Append it at the end of `parameters.yaml` with the next free identifier, P-151 onward. Never reuse or renumber an identifier. Edit the YAML directly; the generator scripts of the generating session are not part of this repository.
3. **Add a failure mode.** Append a row to `03-failure-modes.md`. Score severity, occurrence and detection from 1 to 10 and compute RPN as their product. Name the test that detects it.
4. **Add a test.** Append it to `04-test-plan.md`. Name the fixture, the oracle and what you observe.
5. **Add a hypothesis.** Append it to `SEED-HYPOTHESES-ADDED.md` as H-64 onward, with a label and a pointer.
6. **Log the change.** Add a row to [CORRECTIONS.md](CORRECTIONS.md) when you change an existing value. Name the file and line you read, the label and the files you edited.
7. **Reach the plan.** Open a pull request with the change. The plan owner then updates `../manifest/lof.manifest.json` (the `xref` fields), runs `node tools/lof.js check` and `node tools/lof.js render`, and commits the regenerated files.

## Ground rules

- Label every claim [V], [A], [I] or [U]. A [V] claim cites a file and line that you read.
- Keep the material public-safe: no personal data, no secrets, no private hostnames.
- Do not present an unmeasured number as a result.

## Good first tasks

- Reconcile the 19 failure-mode and test links that run one way ([CORRECTIONS.md](CORRECTIONS.md), "Not changed").
- Add a test, or mark "not testable", for P-007, P-135, P-136 and P-143.
- Re-score FM-024 and FM-050 after the playback and download baseline (WP-40) produces measurements.
