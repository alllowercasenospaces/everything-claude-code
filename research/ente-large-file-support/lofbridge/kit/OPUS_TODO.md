# Work for a deeper model

One item is open. OT-1 to OT-6 of the first evaluation are done (see `kit/EVALUATION.md`); their numbers are not
used again. All paths are relative to the `lofbridge` folder, and every command runs from there. Use
`kit/OPUS_TODO.template.md` for a new item. When this file lists no item, say so here in one line and keep the file.

## OT-7: Keep the incoming folder of a puller bounded

- **Why it is not a quick fix:** it needs a design choice about when lofbridge may delete a pulled copy that it did
  not process itself, it touches the puller gating and the `discard` rule (safety rule S3 territory), and its tests
  need a stand-in puller that pulls the same file twice.
- **Where:** `src/lofbridge/pipeline.py` (`_pull`, `_waiting`, `_release`), `src/lofbridge/adapters/folder.py`
  (`FolderSource.present`, `FolderSource.release`), `src/lofbridge/recipes/icloudpd_pull.py`, `docs/SPEC.md`
  sections 7 and 11, `README.md` ("Known limits"), `docs/RUNBOOK.md` (the `icloudpd` variant).
- **Problem:** three kinds of file stay in a puller's folder with nothing to remove them, and none of them holds
  the puller back, so each pass may pull another window on top of them. Only `disk.reserve_bytes` ends the growth,
  and the reserve is checked before a pull, not during it.
  1. A released asset that the puller downloads again. `icloudpd` stops partway, the window is pulled again, and a
     video that was already released and discarded comes down a second time. Its asset id is known and RELEASED,
     so lofbridge never touches the new copy.
  2. A photo when `pipeline.include_photos` is false. `_wanted` skips it; `release` never runs for it.
  3. A FAILED asset past its budget, or a QUARANTINED one. This is intended (a human must look), but with a failing
     confirm command every asset of every window ends there, and the puller keeps pulling.
  Evidence for 1: `README.md`, "Known limits", states it. Evidence for 2 and 3: `Pipeline._waiting` counts only new
  and in-progress assets, and `FolderSource.release` runs only for an asset that reached CONFIRMED.
- **Wanted behaviour:** the bytes that a puller's folder holds beyond the asset in work stay below a stated bound,
  and `lofbridge status` names what waits there and why. A pulled copy of an already released asset is discarded
  only when it provably equals the released original (same size and SHA-256 as recorded in the asset's state),
  only under `release: discard`, and never in a folder that no puller fills. A streak of assets that end FAILED
  holds the puller back and says so.
- **Acceptance:** `python3 -m pytest -q tests/test_pipeline.py -k "incoming_folder"` exits 0 with new tests for the
  three cases; plus the checks below.
  - [ ] the default suite passes
  - [ ] each new behaviour has a test that fails without the change, and each new delete has a mutant in
        `kit/mutation_check.py` that a test kills
  - [ ] `README.md`, `docs/SPEC.md` and `docs/RUNBOOK.md` match the behaviour
- **Must not:** delete a file whose content was not compared with the released original; delete anything when
  `release` is `leave` or `move`; weaken a test or a mutant; change safety rules S1 to S11; loosen `judge` in
  `src/lofbridge/confirm_ente.py`; pass a new option to `icloudpd` outside the allow-list of the recipe.
- **Size and risk:** medium. The risk is a delete rule that is too generous; keep it to copies in a puller's folder
  that match a released asset byte for byte.
