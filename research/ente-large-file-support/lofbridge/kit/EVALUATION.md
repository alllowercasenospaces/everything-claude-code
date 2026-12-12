# Evaluation

Verdict: ACCEPT WITH FOLLOW-UPS

The library, its tests and the kit are sound, and every gate passes. Two reviews stand behind this verdict: the first
evaluation of the delivered code, and a final review after a deeper model closed its six items and built the two
remaining packages by hand. No path was found that deletes an original, or a clip that Ente has not confirmed, or a
file outside lofbridge's own folders. The follow-ups are one open item (OT-7 in `kit/OPUS_TODO.md`) and the first
runs on real hardware, which no test here can replace.

**Scope.** The coding loop of the kit has never run: the local-model run could not happen, so there is no
`STATUS/summary.json` and no agent log to check. WP-Q1 (the `icloudpd` puller) and WP-Q2 (`doctor`) were built by
hand. Neither has met a real iCloud account or a real Mac.

Evidence labels: [V] verified here, [A] attested by a source, [I] inferred, [U] unknown until tested on the owner's
hardware.

## Final review

The final review read the seven commits after the tag `pre-opus` (OT-1 to OT-6, WP-Q1, WP-Q2) as claims, attacked
them with probes outside the repository, and rehearsed the documents on synthetic video.

**Verified here [V].**

- Every delete in the changed code: `FolderSink.withdraw` (only `dest/<clip name>`, only at the clip's size, never a
  path the pipeline keeps), `Pipeline._purge` (only a CONFIRMED clip, only inside lofbridge's clip folder),
  `release: discard` (only with a puller, only after RELEASED is reachable, only at the announced size), and
  `_refetch` (deletes nothing; a copy with another SHA-256 quarantines the asset).
- The README quick start and RUNBOOK steps 2, 4, 5 and 6, run literally with ffmpeg 6.1 and a stand-in `ente`
  command that lists what the watched folder received: `plan`, `split`, `join --compare`, `params`, `doctor`,
  `run --dry-run`, `run --once`, `status`. Clips cut by the pipeline had the same BLAKE2b hashes as clips cut by
  `split`.
- A scratch folder wiped in the middle of an asset, with a real cut: the unconfirmed clip stayed in the watched
  folder, the original was fetched again, and the asset was released with every clip confirmed.
- The `icloudpd` example configuration against a stand-in `icloudpd`: two windows pulled, cut, confirmed and
  discarded; the window file advanced only after exit 0; a failing pull was reported in the log and in `status`
  and left the window where it was; `~` was expanded in the template arguments only.

**Found and fixed in the final review.**

- With `trust_handover: true` or `confirm.required: false`, the new withdraw step deleted each clip from the watched
  folder the moment it arrived, before the desktop app could upload it. A test had asserted that behaviour. The sink
  now withdraws only after a proof (mutant W7).
- A pull that outran `prepare_timeout_s` killed the recipe and left `icloudpd` running unseen. The recipe now stops
  `icloudpd` itself after `--max-seconds` (mutant R7).
- After `lofbridge stop`, the next start still ran the puller. A stop request now holds it back (mutant P9).
- `doctor` passed a machine whose folders overlap, which `run` refuses. The doctor oracle's own fixture had that
  layout; it now uses three separate folders (mutant D9).
- RUNBOOK step 6 promised that one `run --once` releases every file; with the default `pipeline.batch_size` it takes
  one. The step now uses `--limit 0` and names `source.settle_seconds`.
- New owner's choice: `sink.withdraw: false` keeps confirmed clips in the watched folder and in their album
  (mutant W8).

**Still unverified [U].**

- A real iPhone HDR or Dolby Vision original, a real Ente server and its album listing, the desktop app's watcher,
  and anything on macOS (launchd, `caffeinate`, `pmset`, privacy prompts).
- A real `icloudpd`: its exit code when the session has expired, the modification time it gives a download, and its
  behaviour without a terminal. The window advances on exit 0, so an `icloudpd` that exits 0 without downloading
  would skip a window.
- The build loop of the kit against a real model.

## Commands run and their results

All on Linux with Python 3.13 and ffmpeg 6.1, from the `lofbridge` folder, at the last commit of the final review.
Python 3.11, the declared minimum, was not available here.

- `python3 -m pytest -q`: every test passed; no test is skipped or expected to fail.
- `python3 kit/mutation_check.py`: every mutant killed, none survived or timed out.
- `python3 -m pyflakes src kit tests`: no output, exit 0.
- `npx markdownlint-cli 'research/ente-large-file-support/**/*.md' --ignore node_modules`: no output, exit 0.
- The hygiene search (personal paths, mail addresses, session links) over the whole research folder: no hit outside
  the hygiene test's own patterns.
- `bash kit/check_fork_patches.sh`: not run; no Ente checkout was at hand.

## Quick fixes made

First evaluation:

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

Final review (each is a commit titled as shown):

- `fix(lofbridge): never clear the drop folder after an unproven confirmation`
- `feat(lofbridge): let the owner keep confirmed clips in the drop folder (sink.withdraw)`
- `fix(lofbridge): stop icloudpd itself when a pull runs too long`, and
  `fix(lofbridge): point mutant R5 at the icloudpd call as it now reads`
- `fix(lofbridge): doctor fails folders that overlap, as run does`
- `fix(lofbridge): a stop request holds the puller back`
- `docs(lofbridge): final review, runbook rehearsal and the open item`

## Opus items

Done, one commit each, and checked in the final review:

- OT-1 `41aae6b`: a confirmed clip leaves the drop folder, and the disk guard counts that copy.
- OT-2 `817f3c5`: a stop request during confirmation is not a failure; timeouts have their own budget
  (`confirm.max_timeouts`); the confirm command's last words reach the event log.
- OT-3 `a89cf77`: clips of same-named sources get distinct, stored names; `join` works with them.
- OT-5 and WP-Q1 `330f7d4`: the `icloudpd` puller, gated by local work and the disk reserve.
- WP-Q2 `410df7c`: `lofbridge doctor`.
- OT-4 `deea6b9`: an asset without clips cannot be confirmed; a lost scratch original is fetched again and must have
  the same SHA-256; overlapping folders are refused.
- OT-6 `c90f92a`: the build loop removes ignored files before an oracle run and refuses code that names the test
  machinery.

Open, in `kit/OPUS_TODO.md`:

- OT-7: keep the incoming folder of a puller bounded (a released video that is pulled again, skipped photos, and a
  streak of failed assets stay there, and only the disk reserve ends the growth).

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
  are documented, and no example uses them. In both modes the copy in the watched folder stays.
- [V] A puller's folder can grow up to the disk reserve (OT-7). One pull is not size-bounded.
- [V] The build loop runs `git clean -fdX` inside its work folder, which removes ignored files such as a virtual
  environment kept there. `kit/README.md` asks for a clean clone.
- [U] `icloudpd_pull` trusts exit code 0 of `icloudpd` as "the window is complete".
- [V] The loop cannot contain an agent that has a shell. The kit's own agent only writes allowed files.
- [V] One slip in the final review: the commit that added the `icloudpd` time limit left mutant R5 pointing at a
  line that had changed, so one test failed for one commit; the next commit corrects it.
- [V] One slip in the first evaluation: a bare `git stash` ran once in the worktree. The entry was this review's own; it was
  applied again by its hash and dropped at once, and no other entry was touched.

## Safe to run on real data

Yes, for RUNBOOK steps 2 to 6 with `release: leave` or `release: move`: no code path deletes an original, and a clip
is deleted only after confirmation by name, hash and stored size. The first test to run is RUNBOOK step 2,
`lofbridge split` on one real iPhone HDR original into an empty folder, then step 5 (calibrate the confirmation).

Yes, with a watch on the first night, for an unattended batch (step 7) once steps 2 to 6 passed on real files. The
watched folder now empties itself after each confirmation, so a small disk is freed between files. What remains [U]
is the Mac itself: whether the LaunchAgent reaches the Ente command-line tool's vault key and the local network.
Read the log after the first two starts.

With care, for the `icloudpd` route: its safety rests on what was verified (no delete option and no password can
reach `icloudpd`; `discard` removes only a downloaded copy after every clip is confirmed; iCloud keeps the
original), but the puller has never met a real account. Run the first windows by hand with `--window-days 1`,
compare what arrived with iCloud.com, and do not leave it unattended before OT-7 is done or the disk has room for
several windows.
