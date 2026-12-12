# Work for a deeper model

Six items from the evaluation in `kit/EVALUATION.md`. Each stands alone. All paths are relative to the `lofbridge`
folder, and every command runs from there. Four items have a test that already states the wanted behaviour and is
marked `xfail(strict=True)`: remove the marker as part of the work, because a strict marker turns the passing test
into a failure.

Order: OT-1 first (it blocks an unattended batch), then OT-5 (it blocks the `icloudpd` route), then the rest.

## OT-1: Remove a confirmed clip from the drop folder (blocking for an unattended batch)

- **Why it is not a quick fix:** it adds a step to the pipeline and a method to the sink contract, it deletes a file,
  and it must fit safety rules S2 and S6.
- **Where:** `src/lofbridge/pipeline.py` (`_purge`), `src/lofbridge/adapters/folder.py` (`FolderSink`),
  `src/lofbridge/adapters/base.py` (`Sink`), `src/lofbridge/adapters/command.py` (`CommandSink`),
  `src/lofbridge/disk.py`, `docs/SPEC.md` sections 7, 8 and 11, `docs/RUNBOOK.md` step 6.
- **Problem:** `FolderSink.upload` copies each clip into `sink.dest`, the folder that the Ente desktop app watches.
  `Pipeline._purge` deletes only the scratch copy. Nothing ever removes the copy in `sink.dest`, so that folder grows
  by the size of every clip. A 1 TB library leaves 1 TB there; on a small disk the run stops with `no room` after a
  few files. The tool's purpose is to free the Mac between files. Evidence:
  `python3 -m pytest -q --runxfail tests/test_pipeline.py -k drop_folder_is_empty` fails with
  `assert ['BIG.part01of03.MOV', ...] == []`. The disk guard also ignores the drop copy: with `mode: copy` the peak is
  the source plus two copies of one clip.
- **Wanted behaviour:** after a clip is CONFIRMED, and never before, the pipeline asks the sink to remove what it
  handed over, and only then marks the clip PURGED. A folder sink deletes the file it placed in `dest` only if that
  file still has the clip's size. A crash between the two steps resumes without error. The disk guard counts the
  drop copy when the drop folder is on the scratch volume. Decide and document what a command sink does (probably
  nothing by default, plus an optional `purge` command).
- **Acceptance:** `python3 -m pytest -q tests/test_pipeline.py tests/test_adapters.py tests/test_end_to_end.py`
  exits 0 after the `xfail` marker is removed from `test_the_drop_folder_is_empty_again_after_release`; plus the
  checks below.
  - [ ] the default suite passes
  - [ ] a test shows that the drop file survives while the clip is UPLOADED and not yet CONFIRMED
  - [ ] `tests/test_end_to_end.py` rebuilds the video from clips it saved before the purge, not from the drop folder
  - [ ] a mutant in `kit/mutation_check.py` removes the drop file before confirmation, and a test kills it
  - [ ] RUNBOOK step 6, README "Known limits" and SPEC section 11 match the behaviour
- **Must not:** delete a drop file before its clip is CONFIRMED; delete a file whose size differs from the clip's;
  change S1 to S11; weaken a test.
- **Size and risk:** medium. The desktop app moves a file out of its album when the watched copy is deleted
  (documented as [V] in `docs/OPTIONS.md`); confirmation by album listing must therefore happen before the delete,
  which is the order asked for here.

## OT-2: Make confirmation survive a stop, a slow upload line and a broken confirm command

- **Why it is not a quick fix:** it changes how the state machine counts failures, and the timeout rule needs a
  design choice.
- **Where:** `src/lofbridge/pipeline.py` (`_confirm`, `_queue`, `_fail`), `src/lofbridge/adapters/folder.py` and
  `command.py` (`confirm`), `docs/SPEC.md` sections 8, 9 and 13 (F6).
- **Problem:** three faults share one cause: every unconfirmed wait ends as a counted failure.
  1. A stop request (`lofbridge stop`, SIGTERM from launchd) during confirmation sends the clip back from UPLOADED to
     CUT and raises `ConfirmTimeout`, so the asset becomes FAILED with one failure and a command sink uploads the
     clip again. SPEC section 8 says an UPLOADED clip is confirmed again, not uploaded again. Evidence:
     `python3 -m pytest -q --runxfail tests/test_pipeline.py -k stop_request_during_confirmation` fails with
     `(FAILED, 1) == (PROCESSING, 0)`.
  2. `confirm.timeout_s` is 3600 s. A 9.8 GB clip needs longer on an upload line below about 22 Mbit/s. Each timeout
     counts as a failure, failures are never reset, and `pipeline.max_failures` is 3, so a healthy slow upload parks
     the asset after three hours until someone runs `lofbridge retry`. An unattended night ends there.
  3. Exit code 1 of the confirm command means "not yet", and its output is discarded. Python also exits 1 when it
     cannot import `lofbridge` (wrong `python3` under launchd's PATH), so a confirm command that cannot even start
     looks like "not yet" until the timeout, and the reason never reaches the log.
- **Wanted behaviour:** a stop request during confirmation leaves the clip UPLOADED and the asset PROCESSING with no
  failure counted. A confirmation timeout does not use up the failure budget of an asset whose earlier clips were
  confirmed (choose the rule: a separate budget, a timeout that scales with clip size, or a reset on progress, and
  write it into SPEC section 8). The last output of a confirm command that answered "not yet" is logged when the wait
  ends.
- **Acceptance:** `python3 -m pytest -q tests/test_pipeline.py tests/test_adapters.py tests/test_confirm_ente.py`
  exits 0 after the `xfail` marker is removed from
  `test_a_stop_request_during_confirmation_is_not_a_failure_and_keeps_the_clip_uploaded`; plus the checks below.
  - [ ] the default suite passes
  - [ ] a new test shows a slow upload (more than three timeouts, then confirmed) ending RELEASED with no manual retry
  - [ ] a new test shows the confirm command's last message in the asset's event log after a timeout
  - [ ] SPEC sections 8 and 13 and the RUNBOOK troubleshooting table match
- **Must not:** let a clip count as confirmed without exit code 0; purge anything on a timeout; change S1 to S11.
- **Size and risk:** medium. An endless wait must stay impossible: keep some bound.

## OT-3: Give the clips of same-named sources distinct names

- **Why it is not a quick fix:** it is a naming decision that changes what the owner sees in Ente and what the
  manifest records.
- **Where:** `src/lofbridge/naming.py`, `src/lofbridge/pipeline.py` (`_plan`), `src/lofbridge/adapters/folder.py`
  (`FolderSink.upload`), `src/lofbridge/confirm_ente.py` (`judge`), `docs/SPEC.md` section 4 ("Naming").
- **Problem:** clip names come from the source's file name alone. iPhone names repeat (`IMG_0001.MOV` exists once per
  10 000 pictures, and `icloudpd` sorts by date folder), so two sources often share a name. Their clips, and any two
  pass-through files, then share names in the flat drop folder and in the album. The folder sink now refuses to
  replace the first file (the asset is QUARANTINED; before this review it overwrote the file). `confirm_ente` answers
  exit 2 when the album holds the name with another hash. Either way the second asset never arrives without manual
  work. Evidence: `python3 -m pytest -q --runxfail tests/test_pipeline.py -k same_file_name_both_reach` fails with
  `(1, 1) == (2, 0)`.
- **Wanted behaviour:** two sources with the same file name and different content both reach Ente and both confirm,
  with clip names that still sort in playback order and still show which source they belong to. State the rule in
  SPEC section 4 (for example a short hash of the asset id in the name, only when a name is already taken, or always).
- **Acceptance:** `python3 -m pytest -q tests/test_pipeline.py tests/test_naming.py tests/test_join.py` exits 0 after
  the `xfail` marker is removed from `test_two_sources_with_the_same_file_name_both_reach_ente`; plus the checks below.
  - [ ] the default suite passes
  - [ ] `lofbridge join` still rebuilds from a manifest written with the new names
  - [ ] SPEC section 4 and the RUNBOOK troubleshooting row for "already exists and is not this clip" match
- **Must not:** overwrite a file in the drop folder; loosen `judge` so that a name with a different hash confirms.
- **Size and risk:** small to medium. Names are visible to the owner for good, so choose once.

## OT-4: Close three gaps in the state machine and the configuration checks

- **Why it is not a quick fix:** it changes transition rules that SPEC section 8 defines.
- **Where:** `src/lofbridge/state.py` (`set_asset_state`, `retry`), `src/lofbridge/pipeline.py` (`_clips`, `_local`,
  `_cut`), `src/lofbridge/cli.py` (`build_pipeline`), `docs/SPEC.md` section 8.
- **Problem:**
  1. An asset with no clip rows passes "every clip is CONFIRMED or PURGED" because the check runs on an empty set, so
     it can go PROCESSING, CONFIRMED, RELEASED, and with `release: discard` the source is then deleted although
     nothing was uploaded. No current path writes an empty plan, so this is a missing guard, not a live fault.
     Evidence: `python3 -m pytest -q --runxfail tests/test_state.py -k without_clips` fails with
     `DID NOT RAISE IllegalTransition`.
  2. When the local original of a PROCESSING asset is gone (scratch was cleared), `_local` raises "the asset will be
     fetched again". It is not: `retry` returns an asset that has a plan to PLANNED, the cut fails again, and after
     three failures the asset waits for ever. Only an asset without a plan goes back to DISCOVERED.
  3. Nothing checks that `sink.dest`, the scratch folder and `source.root` are separate. A drop folder inside a
     recursively scanned source folder makes every clip a new source. (`done_dir` inside the source is now refused.)
- **Wanted behaviour:** an asset needs at least one clip to become CONFIRMED. A PROCESSING asset whose original is
  missing and whose clips are not all confirmed is fetched again, keeping its confirmed clips. `build_pipeline`
  refuses a configuration in which one of the three folders lies inside another.
- **Acceptance:** `python3 -m pytest -q tests/test_state.py tests/test_pipeline.py tests/test_cli.py` exits 0 after
  the `xfail` marker is removed from `test_an_asset_without_clips_can_never_be_confirmed_or_released`; plus the
  checks below.
  - [ ] the default suite passes
  - [ ] a new test removes the scratch original mid-asset and sees the asset RELEASED on a later run without a
    second upload of a confirmed clip
  - [ ] `test_the_transition_tables_are_exactly_the_ones_in_the_specification` still passes, with SPEC section 8
    updated if a table changes
- **Must not:** allow PURGED from any state but CONFIRMED; upload a confirmed clip twice; change S1 to S11.
- **Size and risk:** medium. A refetch can deliver a file that differs from the first one; compare its SHA-256 with
  the recorded one and quarantine on a difference.

## OT-5: Fit the icloudpd puller (WP-Q1) to the pipeline (blocking for the icloudpd route)

- **Why it is not a quick fix:** it needs a decision between changing the folder source and changing the WP-Q1
  contract, whose oracle `tests/wp/test_icloudpd_pull.py` must not be edited without cause.
- **Where:** `src/lofbridge/adapters/folder.py` (`FolderSource.prepare`), `src/lofbridge/pipeline.py` (`run_once`),
  `kit/workpackages.json` (WP-Q1), `docs/examples/icloudpd-window.yaml`, `docs/RUNBOOK.md` ("Variant").
- **Problem:** the puller is not built, and three parts of its contract do not fit the code around it.
  1. WP-Q1 returns exit code 10 for "nothing to pull yet". `FolderSource.prepare` treats every code but 0 as an
     error, and `run_once` calls `prepare` before it looks at the queue. Once the puller has caught up, every run
     ends with "source or sink unavailable" and assets that wait for a retry are never taken up again. Exit code 5
     (the iCloud session expired) blocks the queue in the same way.
  2. The example passes `~/.pyicloud` and `~/.lofbridge/icloudpd-window.json` as arguments. No shell runs the
     command, the WP-Q1 contract does not ask the recipe to expand `~`, and the oracle does not test it, so the
     recipe would create a folder named `~` in the working directory.
  3. `prepare` runs before any disk check and downloads a whole date window: every photo and video of those days,
     not only the oversize ones. `pipeline.batch_size` is 1 and the LaunchAgent starts one pass every 15 minutes, so
     one pass downloads seven days and processes one file. The incoming folder fills the disk; rule S7 guards only
     the fetch and the cut.
- **Wanted behaviour:** a puller that has nothing to pull, or that fails, does not stop the pass from working
  through what is already local (report the failure, keep going). `~` in a command argument is expanded, in one
  place, for every command adapter or in the recipe. The puller is not started while unprocessed files wait in the
  incoming folder or while free space is below the reserve.
- **Acceptance:** `python3 -m pytest -q tests/test_adapters.py tests/test_pipeline.py tests/test_examples.py`
  exits 0 with new tests for the three points; `python3 -m pytest -q tests/wp/test_icloudpd_pull.py` exits 0 once
  WP-Q1 is built; plus the checks below.
  - [ ] the default suite passes
  - [ ] a test shows a pass that processes a waiting asset although `prepare_cmd` exited 10
  - [ ] a test shows that `prepare_cmd` does not run when free space is below `disk.reserve_bytes`
  - [ ] the example file and the RUNBOOK variant match
- **Must not:** pass a delete option or a password to `icloudpd`; edit the oracle except to add the `~` case, with
  the reason in the commit message; change S1 to S11.
- **Size and risk:** medium. Changing how `prepare` failures are handled must not hide a puller that fails for ever:
  count and report them.

## OT-6: Tell the build loop's reader what it cannot see

- **Why it is not a quick fix:** a full answer needs a sandbox, and the smaller answer needs a rule about which
  code a work package may contain.
- **Where:** `kit/qwen_loop.py`, `kit/workpackages.json`, `kit/FABLE_EVALUATOR.md`, `tests/test_kit_loop.py`.
- **Problem:** the loop judges a package by running the oracle in the same Python process tree as the code under
  test. Three ways remain to get a package accepted whose oracle does not truly pass.
  1. The file a package may edit is imported by its oracle. Code in that file can change pytest at import time (for
     example replace `_pytest.python.Function.runtest`), and the oracle then "passes".
  2. `changed_files` uses `git status`, which does not list files that `.gitignore` hides (`__pycache__`, `*.pyc`,
     `STATUS/`). An agent with file access can plant a compiled module there.
  3. WP-Q2 may edit all of `src/lofbridge/cli.py`, although it only needs to add one subcommand.
  The agent in this kit (`kit/agent_openai_compat.py`) writes only allowed files and has no shell, so points 2 and 3
  need another agent or a model that tries to cheat. The loop now undoes a commit made by the agent, which was the
  practical hole.
- **Wanted behaviour:** after a pass, the loop refuses the package when an edited file mentions `pytest`, `_pytest`,
  `conftest`, `sys.modules`, `settrace` or `unittest.mock`, and records why. The oracle runs with
  `-p no:cacheprovider` and `PYTHONDONTWRITEBYTECODE=1` in a tree whose ignored files were removed with
  `git clean -fdXq` first (keep `STATUS/`). The evaluator brief tells the reader to diff `cli.py` line by line.
- **Acceptance:** `python3 -m pytest -q tests/test_kit_loop.py tests/test_kit_workpackages.py` exits 0 with a new
  test in which a mock agent writes a module that patches pytest and the package ends `blocked`; plus the checks
  below.
  - [ ] the default suite passes
  - [ ] `kit/README.md` ("What the loop guarantees") matches
- **Must not:** let the loop delete untracked files outside the work folder; weaken an oracle.
- **Size and risk:** small. A word list can refuse honest code; say so in the failure text that goes back to the
  model.
