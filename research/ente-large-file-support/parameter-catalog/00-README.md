# Parameter catalog: Ente large-file support

As of 2026-12-11. Subject: `github.com/ente/ente` at commit `2179381ba0170be7c5bdfb1bdaaa52e33f492f7b` (default-branch head at clone time; the pinned commit was reachable). Specification: `SPEC.md` in the evidence pack. Evidence labels: [V] verified, [A] agent-reported, [I] inferred, [U] unverified (`../EVIDENCE.md`).

## Purpose

Turn "Ente must accept, store, play and export 50 GB+ HDR videos" into a complete, testable parameter space so that no gotcha appears after development starts.

## Contents

| File | What it holds |
|---|---|
| `01-system-model.md` | Actors, components, trust boundaries, flows (Mermaid), 45-row size-sensitivity table, derived arithmetic, 8 deltas against the evidence pack |
| `parameters.yaml` | 150 parameters P-001 to P-150 across 20 lenses (generated from `fixtures/tools/params_a.py` and `params_b.py`) |
| `02-factor-interactions.md` | 24 interaction hypotheses, 58-row pairwise array, 10 three-way cases, tiers |
| `03-failure-modes.md` | 58-row FMEA, 24 STPA unsafe control actions, 32-row pre-mortem |
| `threat-model.md` | STRIDE for 9 boundaries, 8 abuse cases, MASVS map, SLSA target, privacy inventory |
| `04-test-plan.md` | 69 tests, tiers, environments, fixtures, oracles, backend matrix |
| `fixtures/` | Size ladder, ffmpeg recipes (HLG, HDR10, Dolby Vision 8.4, Live Photo), checksum oracle, build and validation scripts |
| `05-adrs/` | 9 decision records (MADR), all proposed |
| `06-risk-register.csv` | 30 risks with likelihood x impact x detectability scores |
| `07-traceability.csv` | R01 to R33 mapped to parameters, failure modes and tests |
| `08-competitor-watch.md` | Candidates, kill criteria, re-check cadence |
| `09-governance.md` | Workflow, definitions of ready and done, review checklist, security policy, RACI, operability |
| `10-upstream-discussion-draft.md` | Draft discussion post (not posted) |
| `11-open-questions.md` | 20 questions with options and defaults |
| `12-glossary.md` | Terms, acronyms, units |
| `13-completeness-audit.md` | Results of the ten checklists and outcomes for H-01 to H-45 |
| `SEED-HYPOTHESES-ADDED.md` | H-46 to H-63 found during the work |

## Method summary

1. System model from source reading: upload, resume, download, playback, export, recovery and deletion; every size-sensitive decision recorded with a file and line.
2. Factor identification: each of the 20 lenses in SPEC.md section 5 produced parameters; the audit found four requirements without coverage and added parameters P-148 to P-150, failure modes FM-056 to FM-058 and tests T-104 to T-106.
3. Levels: numeric factors carry the boundary ladder from SPEC.md (0 to 200 GiB); categorical factors carry every supported level plus an unsupported one.
4. Interactions: `allpairspy` 2.5.1 plus a seeded top-up (seed 20261211); 58 rows cover all 1,215 feasible pairs; 11 pairs are infeasible by constraint.
5. Failure analysis: FMEA, STPA, STRIDE, pre-mortem.
6. Verification: every parameter and failure mode maps to tests; every test names fixture, oracle and observability.
7. Operability: SLIs, alerts, runbook outlines and capacity formulas in `09-governance.md` section 7.
8. Audit: `13-completeness-audit.md`; `fixtures/tools/validate_catalog.py` enforces cross-references.

## Taxonomy

IDs: requirements `R01-R33`, parameters `P-nnn`, failure modes `FM-nnn`, tests `T-nnn`, risks `RK-nn`, size-sensitivity rows `SS-nn`, deltas `DL-nn`, interaction hypotheses `IH-nn`, three-way cases `3W-nn`, pairwise cases `PW-nn`, abuse cases `AB-nn`, decisions `ADR-nnnn`, questions `Q-nn`, hypotheses `H-nn`, fixtures `F-nn`, runbooks `RB-nn`, kill criteria `KC-nn`.

## How to extend

Edit the Python data under `fixtures/tools/` (never the generated files), rebuild with `build_parameters.py`, `build_docs.py`, `build_tables.py` and `build_audit.py`, then run `validate_catalog.py` and markdownlint with `fixtures/tools/markdownlint.json`. Append new parameters at the end of `params_b.py` so IDs stay stable. Details: `09-governance.md` section 1.

## Status per step

| Step | Status |
|---|---|
| 1 System model | complete (M1) |
| 2 Factors | complete; 150 parameters; 29 are [U] and wait for spikes |
| 3 Levels | complete for the numeric ladder; unmeasured levels flagged [U] |
| 4 Interactions | complete; array verified by script |
| 5 Failure modes | complete; scores are [I] estimates |
| 6 Verification | complete as plan; no test has run; fixture recipes for HLG and HDR10 ran at 2 s scale |
| 7 Operability | outline level |
| 8 Audit | complete (M4) |

## Deviations from SPEC.md in this run

- No git repository and no push. The tree is a local directory published as an artifact. Commits were not made; the process rule on commit cadence did not apply.
- The tools `list_files`, `read_file` and `publish_files` named in the task did not exist in this session. The pack was read with the Artifact tool and the catalog was published with it. `index.html` is a plain linked list; the Artifact tool adds the document skeleton, so the file itself carries a `<title>` and the `claude:search` meta tag but no DOCTYPE of its own. Files with `.yaml`, `.py` and `.sh` extensions ship as `text/plain`.
- The pinned commit equaled the default-branch head, so no checkout detour was needed.
- Mermaid diagrams were written but not rendered.

## Hand-off

### Complete

- System model with 45 size-sensitivity rows, each with the largest file at which it holds.
- 150 parameters over 20 lenses; 70 [V], 22 [A], 29 [I], 29 [U].
- 58 failure modes with RPN arithmetic, 24 unsafe control actions, 32 pre-mortem rows, STRIDE over 9 boundaries.
- 69 tests with oracles; 58 pairwise rows verified; traceability for R01 to R33 (R30 explicitly unaffected).
- Source findings that go beyond the evidence pack (see `01-system-model.md` section 9 and `SEED-HYPOTHESES-ADDED.md`): 4 h lock sweep, 14 d temp-object expiry, 15 s double iCloud fetch, no device free-disk pre-check, single `CopyObject`, three disagreeing size gates, retry only on HTTP 520, vendor upload proxy tied to the default endpoint.

### Thin

- Everything marked [U] and [A]: no measurement of throughput, hash time, memory, iCloud behavior, backend conformance, HDR playback or Android failure cause was possible here.
- Dolby Vision 8.4 and Live Photo fixture recipes did not run (`dovi_tool` and a device were absent). Multi-gigabyte fixtures were not generated.
- FMEA scores, SLO values and the ZFS recommendations are expert estimates [I].
- Runbooks are outlines; the backend conformance matrix is empty; the maintainer-side answers (Q-15 to Q-20) are unknown.
- Apple, Google and F-Droid policy details come from secondary sources.

### Top five risks

| Rank | Risk | Evidence | Why it ranks |
|---|---|---|---|
| 1 | The iOS client cannot finish a 50 GB upload because iOS suspends it and a self-hosted build gets no silent push (RK-01, FM-009) | FMEA RPN 378 = 6 x 9 x 7; 5.56 h of foreground time at 20 Mbps; `push.go` needs FCM [V] | Highest RPN; threatens R14, R18, R33 |
| 2 | The iCloud original downloads twice or restarts, and the phone runs out of space with no pre-check (RK-02, RK-03, FM-007, FM-008) | RPN 294 and 245; 15 s double `originFile` call and no free-disk check [V] | The 1 TB phone with Optimized Storage is the exact household case (R13) |
| 3 | Uploaded bytes are not the original (edited rendition), or Live Photo and metadata round trips break (RK-06, FM-031, FM-032) | RPN 288; `asset.originFile` semantics unread [U] | Violates R11 silently; export hash would fail only at R33 |
| 4 | Large originals never start playing, or HDR is lost (RK-04, RK-05, FM-025, FM-026) | RPN 288; Android fails at 3.24 GB [A]; derivative is SDR [V] | R10 and R33 require playback with HDR |
| 5 | The owner cannot recover: lost recovery key, untested DR, or database and objects disagree (RK-09, RK-10, FM-023, FM-022) | RPN 240 and 216 | Severity 10 data loss; cheap to prevent with a drill |

Next actions: run spikes E0-S2 to E0-S5 first (they answer risks 1 to 4), answer Q-01, Q-02 and Q-10, and pick the object-store backend with T-020 before any large import.
