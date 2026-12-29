# 0001. Fork strategy: patch series, long-lived fork or upstream flag

Status: proposed. Date: 2026-12-11.

## Context and problem statement

The cap lives in three constants and four server call sites (`01-system-model.md` section 7, SS-01 to SS-04). The household needs a working build before upstream decides. Upstream policy requires a discussion before behavior-changing pull requests [V `CONTRIBUTING.md` per `../EVIDENCE.md` section 9].

## Decision drivers

- Time to a working build (R10, R33)
- Merge cost over a decade (R29)
- Upstream acceptance odds
- Security patch lag (FM-039)

## Considered options

- A. Rebase a small patch series on upstream release tags: Smallest diff (3 files touched [V `patches/0001`]); cheap rebase; conflicts surface early.
- B. Long-lived divergent branch: Fastest to add features; highest drift and patch lag.
- C. Upstream feature (server config cap, client reads it): Best long-term; slowest; depends on maintainers.

## Decision outcome

Proposed: A now, C as the upstream proposal. Default if the owner is silent: A. Consequence: every Ente release needs a rebase and the gate tier (`T-102`) before deployment. Linked: P-122 (fork_strategy), RK-14, RK-15, `10-upstream-discussion-draft.md`.
