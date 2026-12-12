# Evaluation

Verdict: ACCEPT WITH FOLLOW-UPS

The library, its tests and the kit are sound and every check is green. No path was found that deletes an original, a
clip or anything in iCloud or the Photos library before Ente confirmed it. Two commands could overwrite an original
with a rebuilt or re-muxed file; both are fixed. One promise is not kept yet: nothing clears the folder that the Ente
desktop app watches, so the tool does not free a small disk on its own (OT-1). Start an unattended batch only after
OT-1.

**Scope.** The coding loop has not run. There is no `STATUS/summary.json`, no agent log and no build commit, so step 3
of the brief (cheating in build commits) has nothing to check. This evaluation covers the delivered state: the
library, the tests, the kit and the documents. The oracles of WP-Q1 and WP-Q2 are red by design.

Evidence labels: [V] verified here, [A] attested by a source, [I] inferred, [U] unknown until tested on the owner's
hardware.

## Commands run and their results

All on Linux with Python 3.13.18 and ffmpeg 6.1.1, from the `lofbridge` folder, at the last commit of this review.
Python 3.11, the declared minimum, was not available here.

- `python3 -m pytest -q`: 286 passed, 4 expected failures (the four open holes below), 0 failed. Before the review:
  267 passed.
- `python3 -m pytest -q tests/wp/test_icloudpd_pull.py`: 6 failed, all `NotImplementedError("WP-Q1")`. Red by design.
- `python3 -m pytest -q tests/wp/test_doctor.py`: 11 failed, all `NotImplementedError`. Red by design.
- `python3 -m pyflakes src kit tests`: no output, exit 0.
- `python3 kit/mutation_check.py`: 65 mutants, 65 killed, 0 survived, in 48 s. Before the review: 51 of 51.
- `npx markdownlint-cli 'research/ente-large-file-support/**/*.md' --ignore node_modules`: no output, exit 0.
- The hygiene search of the task (personal paths, mail addresses, session links) over the whole research folder:
  only the hygiene test's own patterns, and one unrelated parameter name in the parameter catalogue.
- `bash kit/check_fork_patches.sh`: not run; no Ente checkout was at hand.

## Quick fixes made

- `6aab0c5` `lofbridge split FILE --out <the file's own folder>` replaced an original below the cut threshold with a
  stream-copied remux. A clip is no longer written over its source.
- `e3c4541` The README quick start ran `join --out IMG_0001.MOV --compare IMG_0001.MOV`, which replaced the original
  with the rebuilt file and then compared that file with itself. `join` never overwrites a file; the examples are
  corrected.
- `6936c39` The folder sink replaced any file of another size under a clip's name, against rule S6. It now refuses
  and the asset is quarantined.
- `8a53ffe` A discover line with an absolute or `../` file name, or a Photos id with `../` parts, could point the
  fetch, the later delete of the scratch copy, or an `rmtree` outside the scratch folder. Both are refused.
- `c9e7b4e` Only a comparison of two path strings kept purge from deleting an in-place original. Purge now also
  requires the file to lie inside the clip folder.
- `688820f` `confirm_ente` exited 2 ("mismatch") on a usage error and 1 ("not yet") on an unexpected exception. Both
  are exit 3 now.
- `cbaf571` The build loop did not see an edit that the agent committed itself, so an agent that commits could
  change an oracle. The loop undoes such a commit. It also rolls back a blocked package, whose edits used to be
  reported as the next package's violations. `kit/README.md` states what the loop guarantees.
- `00d411e` Fourteen new mutants. One survived (a clip that changed on disk after the cut was not covered by any
  test); a test now kills it.
- `2438acf` Four tests that state the wanted behaviour for OT-1 to OT-4, marked as strict expected failures.
- `99053b2` Documents: the watch folder is not cleared; the disk guard wants 90 GB free for a 50 GB video, not 60;
  a terabyte at 100 Mbit/s takes about 30 hours by the page's own figures, not three days; the install step; the
  confirm timeout on a slow line; `~` in the `icloudpd` example.
- `e2040b2` A `done_dir` inside the source folder made every moved original a new asset on each run. Refused.
- `75b0c32` `lofbridge launchd` without `--config` wrote a plist that named a file which does not exist. It now
  asks for `--config`.

## Opus items

Details and acceptance commands are in `kit/OPUS_TODO.md`.

- OT-1 (blocking for an unattended batch): remove a confirmed clip from the drop folder and count that copy in the
  disk guard.
- OT-2: a stop request or a slow upload during confirmation counts as a failure; three of them park the asset; the
  confirm command's own error text is lost.
- OT-3: two sources with the same file name produce clips with the same name; the second asset is quarantined.
- OT-4: an asset without clips can be confirmed; a lost scratch original is never fetched again; the drop folder may
  lie inside the source folder.
- OT-5 (blocking for the `icloudpd` route): the puller's exit code 10 stops the pass, `~` is not expanded, and the
  pull runs before any disk check.
- OT-6: the build loop cannot see ignored files or import-time tampering in the file a package may edit.

## Accepted risks

- [V] At run time a clip is checked by packet counts and by the sizes of the first and last 64 video packets, not by
  a hash of every packet. Full equality is proven only by `lofbridge join --compare`.
- [U] No real iPhone file was cut. The Dolby Vision box, the first-keyframe limit of 0.25 s for open-GOP video and
  the `mebx` tracks were tested with ffmpeg-made stand-ins. A wrong guess quarantines a clip; it does not lose data.
- [A] The claims that `ente photos file list --album NAME --json` exists and lists `name`, `hash` and `sizeBytes`,
  and the stored-size formula, were not checked again here. RUNBOOK step 5 settles them on one test file.
- [I] A matching hash and size prove that Ente stored the clip, not that it decrypts. SPEC section 9 says so.
- [V] `release: discard` checks the file's size before it deletes the downloaded copy, not its content.
- [A] The statements about sleep, a closed lid, FileVault and Local Network access are attested, not tested. They
  are labelled so in SPEC section 10.
- [U] Whether the Ente command-line tool reaches its vault key from a LaunchAgent.
- [V] `trust_handover: true` and `confirm.required: false` release without proof. Both are named unsafe where they
  are documented, and no example uses them.
- [V] The loop cannot contain an agent that has a shell. The kit's own agent only writes allowed files.
- [V] One slip in this review: a bare `git stash` ran once in the worktree. The entry was this review's own; it was
  applied again by its hash and dropped at once, and no other entry was touched.

## Safe to run on real data

Yes, for RUNBOOK steps 2 to 6 with `release: leave` or `release: move`: no code path deletes an original, and a clip
is deleted only after confirmation by name, hash and stored size. The first test to run is RUNBOOK step 2,
`lofbridge split` on one real iPhone HDR original into an empty folder, then step 5 (calibrate the confirmation).

No, not yet, for an unattended batch (step 7): the watch folder fills the disk until OT-1 is done. No, for the
`icloudpd` route: WP-Q1 is not built, and OT-5 must come with it.
