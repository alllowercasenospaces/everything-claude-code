# Work for a deeper model: TEMPLATE

Copy this file to `kit/OPUS_TODO.md`, keep one section per item, and hand the file to the session that will do the
work. Delete this paragraph. Each item must stand alone: the session that reads it has not seen the review.

## OT-1: <short imperative title>

- **Why it is not a quick fix:** <it needs a design choice, touches more than three files, changes a safety rule, or
  needs a test that does not exist yet>
- **Where:** `<path>:<line>` and `<path>`
- **Problem:** <what is wrong, with the evidence: the failing command and its output, or the reasoning>
- **Wanted behaviour:** <the observable result, in one or two sentences>
- **Acceptance:** `<one command that exits 0 when the item is done>`; plus the checks below.
  - [ ] the default suite passes
  - [ ] the new or changed behaviour has a test that fails without the change
  - [ ] documentation in `docs/` matches the behaviour
- **Must not:** <changes that are out of scope; for example, weakening a test, editing an oracle, or touching the
  safety invariants S1 to S11 in `docs/SPEC.md`>
- **Size and risk:** <small, medium or large; what could go wrong>
