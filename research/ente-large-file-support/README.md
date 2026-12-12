# Ente large-file support: problem definition and engineering plan

Status: draft 0.2. As of 2026-12-11. Pinned subject: `github.com/ente/ente` at commit `2179381ba0170be7c5bdfb1bdaaa52e33f492f7b`.

## Problem

Ente Photos rejects every file of 10 GiB or more (20 GiB for internal accounts). A self-hosting household that wants end-to-end-encrypted storage for 50 GB+ HDR videos cannot use it. Three constants and four server call sites create the cap. The multipart protocol itself allows about 195 GiB per file.

This directory scopes the problem so that contributors can split the work and check each other. It holds verified evidence, a parameter catalog, a gated delivery plan, a draft upstream proposal and the registration material for XKCL (the owner's planning system).

## Start here

| To do this | Read |
|---|---|
| See what is verified and what is not | [EVIDENCE.md](EVIDENCE.md) |
| See the 33 requirements the work must satisfy | [CRITERIA.md](CRITERIA.md) |
| Read the plan as tables: epochs, lines of effort, packages, gates, risks | [MATRIX.md](MATRIX.md) |
| Try the smallest change | [patches/](patches/) |
| Pick up a work package | [manifest/](manifest/) (single source of truth) |
| Add or challenge a parameter, failure mode or test | [parameter-catalog/](parameter-catalog/) |
| Translate a catalog identifier into a plan identifier | [parameter-catalog/CROSSWALK.md](parameter-catalog/CROSSWALK.md) |
| Propose the change upstream | [rfc/](rfc/) |
| Register the effort in XKCL | [xkcl/](xkcl/) |
| Choose a way to get large videos into Ente, with options and an effort estimate | [lofbridge/docs/OPTIONS.md](lofbridge/docs/OPTIONS.md) |
| Run the splitter and uploader on a Mac, step by step | [lofbridge/docs/RUNBOOK.md](lofbridge/docs/RUNBOOK.md) |
| Read the tool's full specification, parameters and failure modes | [lofbridge/docs/SPEC.md](lofbridge/docs/SPEC.md) |
| Hand the last coding to a local model, then evaluate and merge it | [lofbridge/kit/README.md](lofbridge/kit/README.md) |
| Read what GitHub and the articles say about the limit and the workarounds | [continuity/](continuity/) |

## Evidence labels

Every factual claim carries one label: [V] verified by reading source, [A] agent-reported and not re-read, [I] inferred, [U] unverified assumption. Definitions live in [EVIDENCE.md](EVIDENCE.md).

## Ground rules

- State claims with units, a label and a source. Do not present an unmeasured number as fact.
- Keep this material public-safe: no personal data, no secrets, no private hostnames.
- Follow upstream's `CONTRIBUTING.md`: discuss behavior changes before sending code, and report the tests you ran.
- Cite work by ID: requirements `R01`-`R33`, epochs `E0`-`E5`, lines of effort `L1`-`L12`, work packages `WP-nn`, gates `G0`-`G4`, risks `RK-nn`, owner questions `Q-nn`, decisions `ADR-nnn`, tests `T-nnn`, parameters `P-nnn`. The catalog numbers its own risks `RK-nn` and questions `Q-nn`; the plan writes those as `CR-nn` and `CQ-nn`.
