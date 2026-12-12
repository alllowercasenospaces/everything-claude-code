# lofbridge specification

Version 0.1. This document defines what lofbridge must do. The tests in `tests/` are the executable form of every
rule marked with a test name; if the text and a test disagree, fix the one that is wrong and say so in the commit.

Evidence labels: **[V]** verified in primary source or reproduced here; **[A]** agent-reported from secondary
sources; **[I]** inference; **[U]** unknown until tested on real hardware.

## 1. Purpose and non-goals

lofbridge moves videos that Ente refuses (10 GiB or more) into Ente. It cuts a large source into clips under the cap
without re-encoding, proves each clip against the source, hands the clips to a sink, confirms that Ente holds each
one, and frees local space before it takes the next source.

Non-goals: lofbridge does not transcode, does not edit, does not manage Ente albums, does not delete anything from a
photo library or cloud account, and does not replace the Ente apps for files under the cap.

## 2. Definitions and units

- **GB** is 10^9 bytes. **GiB** is 2^30 bytes. Every size in this document and in the configuration is in bytes
  unless it carries a unit. The configuration accepts `9.8GB` and `10GiB`.
- **Source**: the original file. **Clip**: one output file. **Plan**: the list of clips for a source.
- **Keyframe**: a video packet flagged as a random-access point (K). A **seam** is the keyframe where a clip starts.
- **Stored range** of clip k: `[start_k, end_k)` where `end_k = min(D, start_(k+1) + overlap)`; the last clip ends at
  the duration D. **Authoritative range**: `[start_k, start_(k+1))`. Authoritative ranges tile `[start_1, D]` with no gap
  and no overlap. The part of a stored range beyond its authoritative range is the **overlap tail**.
- **Scratch**: the directory where originals and clips are staged. **Sink**: where clips go. **Confirm**: proof that
  the destination holds a clip.

## 3. Safety invariants

| # | Invariant | Test |
|---|-----------|------|
| S1 | lofbridge never deletes from a photo library or cloud account. Folder sources may only leave an original or move it; command adapters run only the arguments the owner configured. | `test_folder_source_never_deletes_originals` |
| S2 | A clip file is deleted only after its upload is CONFIRMED. | `test_a_clip_can_never_be_purged_before_it_is_confirmed`, `test_nothing_is_purged_or_released_until_ente_confirms` |
| S3 | The original is never deleted unless it is a scratch copy lofbridge made itself. | `test_folder_source_can_copy_to_scratch_and_clean_up` |
| S4 | A clip that fails verification is deleted and never uploaded; the asset is QUARANTINED. | `test_a_clip_that_fails_verification_quarantines_the_asset_and_is_not_uploaded` |
| S5 | A crash at any point resumes without repeating a confirmed upload. | `test_resume_after_a_crash_between_upload_and_confirm_confirms_without_uploading_again` |
| S6 | A drop file that is already in place is never rewritten, so a watcher cannot upload it twice. | `test_folder_sink_publishes_atomically_idempotently_and_outside_the_watched_tree` |
| S7 | Free space is checked before every fetch and every cut; the run stops instead of filling the disk. | `test_the_disk_guard_stops_the_run_before_anything_changes` |
| S8 | Only one run holds the lock at a time. | `test_the_run_lock_is_exclusive` |
| S9 | A sink that cannot confirm is refused unless `confirm.required` is false. | `test_a_sink_that_cannot_confirm_is_refused_unless_the_risk_is_accepted` |
| S10 | Commands are argument lists; placeholders fill one argument and are never parsed by a shell. | `test_command_templates_are_arguments_not_shell_strings` |
| S11 | A destination file with the clip's name but a different hash or size stops the asset for a human. | `test_judge_confirms_only_when_name_hash_and_size_all_match`, `test_command_sink_maps_exit_codes` |

## 4. Cut policy and planning

**Policy by source size.** Let `B` be the source's file size in bytes.

| Condition | Policy | Result |
|-----------|--------|--------|
| `B < passthrough_below_bytes`, or the asset is not a video | PASSTHROUGH | one clip: the source itself, never copied or probed |
| `B <= halves_up_to_bytes` | HALVES | two clips |
| otherwise | CHUNKS | as many clips as the video needs |

`B` equal to `passthrough_below_bytes` is HALVES; `B` equal to `halves_up_to_bytes` is HALVES. [`test_policy_boundaries_follow_the_owners_rules`]

**Byte accounting.** The planner works from a packet index: `cum_bytes(t)` is the sum of the sizes of all packets of
all streams whose presentation time is below `t`, plus `packet_overhead_bytes` per packet. Packets before the first
keyframe count toward clip 1. A clip's estimated size is `cum_bytes(end) - cum_bytes(start)`.

**HALVES.** A keyframe `kf` (not the first, before the end) is a feasible seam when clip 1, `[first, kf + overlap)`,
and clip 2, `[kf, D)`, both estimate at or under `clip_max_bytes`. Choose the feasible seam whose `cum_bytes(kf)` is
nearest half the total. If no seam is feasible, plan as CHUNKS and record `policy_requested = halves`.

**CHUNKS.** From seam `s`, if the rest `[s, D)` estimates at or under `chunk_target_bytes`, stop. Otherwise take the
latest keyframe `kf > s` such that `[s, min(D, kf + overlap))` estimates at or under `chunk_target_bytes`; that is the
next seam. If not even the first keyframe after `s` fits, raise `PlanError`; the asset is QUARANTINED (one group of
pictures plus the overlap exceeds the target).

Worked example: a 50 GB video at a constant bit rate with one keyframe per second, target 9.8 GB and overlap 2 s,
yields six clips: five of about 9.78 GB each and a last clip of about 1.1 GB. [`test_chunks_fill_greedily_and_count_exactly_for_constant_rate`]

**Plan properties** (checked for every plan, including 300 random ones in `test_fuzz_invariants_hold_for_random_videos`): the first seam is the first
keyframe; seams strictly increase and are keyframes; authoritative ranges tile with no gap; each clip overlaps the next
by at least `min(overlap, remaining)`; every estimate is at or under its limit; the plan is deterministic and
serialises to JSON.

**Naming.** One clip keeps the source's name. Otherwise `<stem>.part<NN>of<MM><ext>` with width `max(2, digits of MM)`:
`IMG_0042.part03of07.MOV`. [`test_part_names`, `test_part_names_sort_in_playback_order`]

iPhone names repeat, so two sources can share a file name. At plan time lofbridge looks up every clip name of the
asset in the state database, ignoring letter case as the Mac's file system does. If another asset already has a clip
of one of those names, every clip of this asset carries the asset's tag, the first 8 hex digits of the SHA-256 of its
asset id, after the stem: `IMG_0001-1a2b3c4d.part01of03.MOV`, or `IMG_0001-1a2b3c4d.MOV` for one clip. The first
asset keeps the plain names; the tag is added only when a name is taken. If even the tagged names are taken, the asset
is QUARANTINED. The names are stored with the clip rows and in the manifest, so a resume never renames a clip and
`lofbridge join` reads them from the manifest. [`test_two_sources_with_the_same_file_name_both_reach_ente`,
`test_clip_names_are_stored_once_and_a_tagged_asset_keeps_its_names_on_resume`,
`test_a_tag_goes_after_the_stem_and_keeps_playback_order`, `test_join_rebuilds_from_a_manifest_with_tagged_clip_names`]

**Capture time.** The clip's capture time is the source's capture time plus the clip's start, so the clips sort in
order on Ente's timeline. Clip 1 keeps the source time. The Apple `com.apple.quicktime.creationdate` key keeps its UTC
offset style (`+0100`). [`test_shift_timestamp_keeps_the_offset_style`, `test_apple_metadata_and_capture_times_follow_the_clips`]

## 5. Splitting

Each clip is one ffmpeg run with stream copy:

```text
ffmpeg -nostdin -hide_banner -loglevel error -y [-ss START] -i SOURCE [-t END-START]
       -map 0:v? -map 0:a? -map 0:s? -c copy -movflags +use_metadata_tags
       -metadata creation_time=... [-metadata com.apple.quicktime.creationdate=...] -f CONTAINER OUT.partial
```

[`test_data_tracks_are_not_copied_by_default`] With `split.data_tracks: true` the mapping is `-map 0 -copy_unknown`
and a failure retries without the data tracks. [`test_data_tracks_are_tried_first_when_asked_and_dropped_when_ffmpeg_cannot_write_them`,
`test_cut_command_is_pinned`]

Why data tracks are off by default: iPhone files carry Apple `mebx` timed-metadata tracks, and ffmpeg writes such a track
into a MOV file without the key table that gives it meaning [V, research note on splitting]. A clip is cleaner without it;
the capture time and location live in the container's metadata keys, which are kept.

- The output is written under a `.partial` name and renamed into place, so a crash never leaves a half-written clip
  under its final name. A failed run leaves nothing behind. [`test_a_failed_cut_raises_and_leaves_no_partial_file`]
- A clip is never written over its own source: a one-clip result keeps the source's name, so an output folder that
  is the source's own folder is refused. [`test_a_clip_is_never_written_over_its_own_source`]
- `-movflags +use_metadata_tags` is required: without it ffmpeg 6.1 drops Apple's location and creation-date keys.
  [V, reproduced]
- ffmpeg never copies the container `creation_time` on a stream-copy cut, so lofbridge always sets it. [V, reproduced]
- The seek lands on the planned keyframe because seams are keyframe presentation times. Verification (section 6)
  proves it. If a data track cannot be muxed, the cut retries with video, audio and subtitles only.
- The container follows the source's extension: `.mov`, `.mp4`, `.m4v`, `.mkv`, `.webm`, `.ts`, `.mts`, `.m2ts`,
  `.avi`, `.3gp`. Any other extension is refused. [`test_an_unknown_container_is_refused`]
- Each clip is hashed once while it is written to scratch: SHA-256 for the manifest and BLAKE2b-512 (base64) because
  that is the hash Ente stores. Hashing the source happens once, after the fetch.

## 6. Verification

`verify.check_clip` probes the written clip and compares it with the source index. Every problem it returns blocks
the upload. [`test_every_clip_verifies_and_the_plan_tiles`]

| # | Check |
|---|-------|
| C1 | The clip is at or under `clip_max_bytes` and under `ente_cap_bytes`. |
| C2 | Its duration is within `duration_tolerance_s` of the plan. |
| C3 | Its first video keyframe is at clip time 0. |
| C4 | The number of video packets in its authoritative range equals the source's. |
| C5 | The sizes of the first 64 and last 64 authoritative video packets equal the source's. This catches a clip cut one group of pictures late, which counts alone cannot. [`test_a_clip_cut_at_the_wrong_place_is_caught`] |
| C6 | Audio and subtitle streams have the same count, and packet counts within `audio_seam_tolerance_packets`. |
| C7 | The HDR signature equals the source's: codec, tag, profile, pixel format, range, colour space, transfer, primaries, rotation, and the HDR10 static metadata. A lost rotation or lost HDR10 metadata blocks the clip. [`test_hdr_loss_is_detected`, `test_a_lost_or_changed_rotation_blocks_the_clip`] |
| C8 | `check_tiling` on the plan: no gap, enough overlap, the last clip reaches the end. |
| C9 | Extra signalling that stream copy is known to drop, such as the Dolby Vision box or the ambient viewing box, is compared last. With `verify.on_signalling_loss: warn` (the default) a loss is recorded as a note in the manifest and the event log; with `quarantine` it blocks the clip. [`test_a_lost_dolby_vision_box_is_a_warning_by_default_and_a_problem_when_strict`] |

**What "lossless" means here.** Video packets of all clips, taken over their authoritative ranges in order, equal the
source's video packets byte for byte, in presentation order, for closed-GOP and for open-GOP video (iPhone HEVC)
[`test_video_packets_tile_bit_exactly_across_the_overlaps`]. Audio
packets tile at packet granularity; the packet that straddles a seam belongs to the earlier clip.

**Join.** `lofbridge join` rebuilds the source from the clips and the manifest, and `--compare SOURCE` proves that every
video and audio packet equals the source's. [`test_join_reproduces_every_video_and_audio_packet`] A naive ffmpeg concat
is not exact: with `outpoint` set to the authoritative length it duplicates 2 video packets and about 4 audio packets per
seam [V, reproduced]. The exact method cuts each clip's video by decode time at the midpoint just before the next
keyframe packet, cuts the other streams at the authoritative length while dropping packets that precede the seam
(`-ss 0 -copypriorss 0` after the first clip), joins each kind with the concat demuxer, and muxes the two results with
the first clip's metadata. It refuses a clip whose size or SHA-256 differs from the manifest
[`test_join_refuses_a_clip_that_was_altered`], and it never overwrites an existing file, so the output can never
replace the original [`test_join_never_overwrites_an_existing_file`].

## 7. Adapters

```python
class Source:                 # where originals come from
    uses_scratch: bool        # True when fetch copies into scratch
    def prepare(self) -> str                        # optional: pull the next batch; see "Puller" below
    def discover(self) -> Iterable[AssetRef]        # id, filename, size_bytes, kind, created_at, meta
    def fetch(self, ref, scratch) -> Fetched        # (path, owned)
    def release(self, ref, fetched) -> None         # free local space; never touch the library

class Sink:                   # where clips go
    can_confirm: bool
    def upload(self, path, clip) -> str             # hand over; returns an opaque reference
    def confirm(self, ref, clip) -> bool            # True only when Ente verifiably holds the clip
    def withdraw(self, ref, clip, keep) -> None     # optional; after CONFIRMED only: remove what upload left
```

**Folder source.** Scans a directory for media; skips hidden files, `.partial`, `.part`, `.icloud` placeholders and
files modified within `settle_seconds`. The asset id is `<relative path>#<size>`. `release` leaves the file, moves it to `done_dir`, or
`discard`s it. `discard` is accepted only together with `prepare_cmd`: then a puller such as icloudpd fills the folder
with copies and iCloud still holds the originals. It deletes a file only after Ente confirmed every clip, and only
if the file's size still equals the size announced at discovery.
[`test_a_folder_filled_by_a_puller_can_discard_its_copy_after_release_but_not_a_changed_file`, `test_folder_source_never_deletes_originals`] [`test_folder_source_finds_media_and_skips_unfinished_or_hidden_files`]

**Puller.** A source whose folder a puller fills (`prepare_cmd` of a folder source, `prepare` of a command source)
is pulled only when nothing in its folder is new or in progress (DISCOVERED to CONFIRMED, or not yet in the
database, which includes files still being written) and the free space where it writes is at or above
`disk.reserve_bytes`. A FAILED asset does not hold the puller back. Exit 10 means "nothing to pull" and is not an
error. Any other failure is logged and counted, and the pass goes on with the local files; from the third failure in
a row every pass logs an error, and `lofbridge status` shows the streak until a pull succeeds. A dry run never pulls.
[`test_a_waiting_asset_is_processed_although_the_puller_has_nothing_to_pull`,
`test_a_failing_puller_does_not_stop_the_pass_and_is_reported_until_it_works`,
`test_the_puller_does_not_start_while_files_wait_even_unsettled_ones`, `test_the_puller_does_not_start_below_the_disk_reserve`]
A stop request (`lofbridge stop`) holds the puller back as well. [`test_a_stop_request_holds_the_puller_back`]

**Folder sink.** Stages the clip beside the watched folder, then renames it into place so a watcher never sees a
partial file; never rewrites a file already in place. A file of another size under the clip's name is an integrity
error: the asset is QUARANTINED and the file stays as it is
[`test_folder_sink_never_replaces_a_different_file_that_holds_the_clips_name`]. `confirm_cmd` answers confirmation;
`trust_handover: true` accepts presence in the folder as proof and is unsafe. Once a clip is CONFIRMED, `withdraw`
deletes `dest/<clip name>`, but only when that file still has the clip's size and is not a path the pipeline asked it
to keep (the original, or lofbridge's own clip file); a file that is already gone is not an error. The desktop app
then moves the stored file from its album to Uncategorized (F13), which is why the album listing must confirm first.
`withdraw: false` keeps every confirmed copy in `dest` and so keeps the album placement; the drop folder then grows
by the size of everything uploaded, and the disk guard stops the run with `no room` when its volume fills
[`test_withdraw_false_keeps_every_confirmed_clip_in_the_drop_folder`].
[`test_the_drop_folder_is_empty_again_after_release`, `test_a_drop_file_stays_while_its_clip_is_not_confirmed`,
`test_folder_sink_withdraws_only_a_drop_file_that_still_has_the_clips_size`]

**Command adapters.** The owner binds any tool with argument lists. Placeholders: `{id}`, `{filename}`, `{dest}`,
`{size}`, `{path}`, `{root}` (folder source `prepare_cmd`) for sources; `{ref}`, `{path}`, `{name}`, `{original_name}`, `{asset_id}`, `{sha256}`, `{blake2b}`,
`{bytes}`, `{stored_size}`, `{index}`, `{count}`, `{creation_time}`, `{source_creation_time}` for sinks.
`discover` prints one JSON object per line: `{"id", "filename", "size", "kind", "created_at", "meta"}`. `fetch` writes
`{dest}/{filename}`; `filename` must be a bare file name, and a line that carries a folder part is refused
[`test_command_source_refuses_a_file_name_that_carries_a_path`]. A confirm command exits 0 confirmed, 1 not yet,
2 mismatch (a human must look), other: error. No shell runs a command, so lofbridge expands a template argument that
is `~` or starts with `~/` to the home folder; substituted values are never expanded.
[`test_a_tilde_at_the_start_of_a_template_argument_is_the_home_folder`] A command sink removes nothing by itself after confirmation, because
lofbridge cannot know what an upload command left behind; an optional `withdraw` command (same placeholders, exit 0
or an error) runs once the clip is CONFIRMED. [`test_command_sink_withdraws_only_through_its_own_optional_command`]

**Recipes.** `lofbridge.recipes.osxphotos_discover` lists the videos at or above a size from the Photos library, and
`lofbridge.recipes.osxphotos_fetch` exports one asset through PhotoKit. Both build their argument lists from an allow-list
and run only the `query` and `export` subcommands. [`test_discover_runs_only_the_query_subcommand`,
`test_fetch_refuses_flags_outside_the_allow_list`] `lofbridge.recipes.icloudpd_pull` (WP-Q1, section 14) pulls one
date window from iCloud.com with `icloudpd` and moves the window only after `icloudpd` exits 0. It builds the
argument list from an allow-list, never passes a password or a delete option, refuses a value that starts with `-`,
stays `--lag-days` behind today, and runs `icloudpd` with standard input on `/dev/null`, so an expired session ends
in an error (exit 5) instead of a password prompt that nobody answers. The recipe itself stops an `icloudpd` that
runs longer than `--max-seconds` (5 hours by default, exit 5, window unchanged); keep that below the source's
`prepare_timeout_s`, because lofbridge's own timeout can stop only the recipe, not the `icloudpd` it started.
[`tests/test_icloudpd_pull.py`,
`test_icloudpd_runs_without_a_terminal_so_an_expired_session_cannot_wait_for_a_password`,
`test_a_pull_that_runs_too_long_is_stopped_with_icloudpd_itself_and_the_window_stays`]

## 8. State machine

Asset states: `DISCOVERED -> FETCHED -> PLANNED -> PROCESSING -> CONFIRMED -> RELEASED`, with `FAILED` (retryable) and
`QUARANTINED` (needs a human) as side exits.

| From | To |
|------|----|
| DISCOVERED | FETCHED, FAILED, QUARANTINED |
| FETCHED | PLANNED, FAILED, QUARANTINED |
| PLANNED | PROCESSING, FAILED, QUARANTINED |
| PROCESSING | CONFIRMED, FAILED, QUARANTINED |
| CONFIRMED | RELEASED, FAILED |
| FAILED, QUARANTINED | only `retry`: to PLANNED if a plan exists, otherwise DISCOVERED |

CONFIRMED needs at least one clip and every clip CONFIRMED or PURGED; RELEASED needs at least one clip and every clip
PURGED, so an asset without clip rows can never be released
[`test_an_asset_without_clips_can_never_be_confirmed_or_released`]. A plan can be set only in FETCHED or
PLANNED. Clip states: `PENDING -> CUT -> UPLOADED -> CONFIRMED -> PURGED`; a clip may return from UPLOADED or CUT to
PENDING or CUT to be cut or uploaded again, and PURGED is reachable only from CONFIRMED. Every transition is logged
with a timestamp. [`tests/test_state.py`]

**Resume rules.** On a new run: PROCESSING assets resume first, then PLANNED, CONFIRMED, FETCHED, DISCOVERED, then
FAILED assets whose backoff has elapsed and that are within both budgets. A clip in UPLOADED is
confirmed again, not uploaded again. A clip in CUT whose file is missing or changed is cut again. When the local
original of a PROCESSING asset is missing (the scratch folder was cleared), the next cut fetches it again, after the
same disk check as a first fetch, and keeps every confirmed clip; the new copy must have the recorded SHA-256, or the
asset is QUARANTINED. A pass-through clip whose scratch original vanished is fetched again the same way.
[`test_a_lost_scratch_original_is_fetched_again_and_confirmed_clips_are_not_uploaded_twice`,
`test_an_original_that_differs_when_fetched_again_quarantines_the_asset`] Re-discovering an
asset never changes its state or its backoff timer. [`test_rediscovery_does_not_touch_the_updated_stamp`]

**Failure budgets.** Every move to FAILED adds one to the asset's failure count. A confirmation wait that runs out
(`confirm.timeout_s`) also adds one to its timeout count, sends the clip back to CUT (a folder sink finds the drop file
in place and does not write it again) and logs the confirm command's last output. An asset is retried by itself while
its other failures (failures minus timeouts) stay below `pipeline.max_failures` and its timeouts stay below
`confirm.max_timeouts`; past either, it waits for `lofbridge retry`. A slow upload line therefore costs waits, not the
failure budget, and the wait stays bounded: at most `max_timeouts × timeout_s` plus the backoffs.
[`test_a_slow_upload_with_more_timeouts_than_max_failures_is_released_without_a_manual_retry`,
`test_other_failures_still_use_the_failure_budget`, `test_an_asset_that_keeps_failing_waits_for_a_manual_retry`]

**Stop.** A stop request (`lofbridge stop`, SIGTERM) during a confirmation wait is not a failure: the clip stays
UPLOADED, the asset stays PROCESSING, and the next run confirms it again.
[`test_a_stop_request_during_confirmation_is_not_a_failure_and_keeps_the_clip_uploaded`]

**Purge order.** A CONFIRMED clip is purged in three steps: the sink withdraws its copy, lofbridge deletes its scratch
clip, then the clip becomes PURGED. Each step is safe to repeat, so a crash between two of them resumes at the first
step without error. Purge refuses a clip that is not CONFIRMED. The sink withdraws only after a proof: with
`confirm.required: false`, or a sink that trusts its own hand-over (`trust_handover: true` and no confirm command),
nothing shows that Ente holds the clip, so the sink's copy stays where the uploader finds it.
[`test_withdraw_comes_before_the_scratch_delete_and_a_crash_between_them_resumes`,
`test_an_unproven_confirmation_never_clears_the_drop_folder`,
`test_a_confirm_command_wins_over_trust_handover_so_the_proof_counts`]

**Streaming.** Each clip is cut, uploaded, confirmed and purged before the next is cut, so scratch holds the source
plus one clip.

## 9. Confirmation

Ente's server answers `POST /files` with 200 only after it has bound the staged object, matched its stored size and
passed the quota check; that does not prove the ciphertext decrypts. [V] The confirmation lofbridge accepts:

1. At cut time, compute the clip's BLAKE2b-512 (base64) and its stored size `n + 17 × ceil(n / 4 MiB)`.
2. After the upload, list the album with `ente photos file list --album NAME --json`.
3. The clip is confirmed when an entry has the clip's file name, the same `hash` and the same `sizeBytes`.
   `python -m lofbridge.confirm_ente` does this and returns the exit codes of section 7. A usage error or a listing
   it cannot read is exit 3, never 1 or 2.
   [`test_a_usage_error_or_a_broken_listing_is_exit_3_never_not_yet_or_mismatch`]
4. A name with a different hash or size is exit 2: the asset is QUARANTINED and nothing is purged.
5. Exit 1 ("not yet") keeps the wait going. When the wait times out, the command's last output goes to the event log and
   to the asset's last error, so a command that cannot even start (Python exits 1 when it cannot import lofbridge)
   shows why. [`test_the_confirm_commands_last_answer_reaches_the_event_log_after_a_timeout`]

Calibrate once on a test file before trusting step 3 (RUNBOOK step 5). A spot-check by downloading a clip and
re-hashing it proves the ciphertext decrypts; do it for the first clip of each source in a first run. [I]

`confirm.required: false` lets an upload count as confirmed unproven. Use it only for a dry rehearsal.

## 10. Unattended operation on macOS

- Run the job as a **LaunchAgent**, not a daemon: agents run in the user's session and keep running while the screen is
  locked. [A] Generate it with `lofbridge launchd`. Wrap the run in `caffeinate -i -m -s`.
- Keep the Mac on **AC power with the lid open** and the display asleep or locked. With the lid closed, `caffeinate`
  cannot keep a laptop awake; Apple's closed-display mode needs AC power plus an external display and keyboard or
  mouse. `pmset disablesleep` is a last resort with conflicting reports. [A]
- After a reboot with FileVault on, nothing runs until the password is typed at the pre-boot screen. Use
  `sudo fdesetup authrestart` for planned restarts. [A]
- A launchd agent that calls a server on the local network may be refused (macOS Local Network privacy, "no route to
  host"). If the confirm step cannot reach your Ente server, run `lofbridge run --loop` from Terminal. [A]
- Access to the Photos library needs a permission that only an interactive session can grant. Run the source tool once
  from Terminal and approve it before the first unattended run. [A]
- Name the scratch folder with the suffix `.noindex` so Spotlight skips it (the default does).
- A LaunchAgent starts a run every `start_interval_s`; the run lock makes overlapping starts harmless.
- SIGTERM stops the run after the current step; state stays consistent.

## 11. Disk and batching

Scratch need for one source of size `B` with clips up to `M`: `B + M` (one clip in flight) for a source that copies to
scratch, `B` when that source is PASSTHROUGH; `M` for an in-place folder source, `0` when that source is PASSTHROUGH.
The pipeline requires `need + reserve_bytes` free before every fetch and `1.05 × estimated clip size + reserve_bytes`
before every cut. A 50 GB source needs about 60 GB of scratch, and with the default reserve of 30 GB the guard wants
90 GB free before the fetch. One asset is processed at a time; `batch_size` limits assets per run.

A folder sink in `copy` or `move` mode writes a second copy of each clip into the drop folder and withdraws it once the
clip is confirmed. When the drop folder lies on the same device as scratch (same `st_dev`), the guard counts that copy:
`M` more before the fetch (`B` for a PASSTHROUGH source) and twice the clip estimate before a cut. A `hardlink` sink
costs no second copy. [`test_the_disk_guard_counts_the_drop_copy_on_the_scratch_volume`]

A puller starts only at or above the reserve and only when its folder holds nothing to work on (section 7), but one
pull is not size-bounded: an `icloudpd` window brings every photo and video of its days. Keep the window small.

## 12. Parameters

All keys are optional in a user file. A misspelled key is an error that suggests the right one. The `source` and
`sink` sections take the options of their adapter (section 7). The scratch folder, a folder sink's `dest` and a
folder source's `root` must be three separate folders, none inside another; `lofbridge run` refuses an overlap,
because a drop folder or scratch inside a scanned source would make every clip a new source.
[`test_the_scratch_drop_and_source_folders_must_not_lie_inside_each_other`]

| Key | Default | Meaning |
|-----|---------|---------|
| `policy.passthrough_below_bytes` | `9900000000` | Sources smaller than this upload unchanged. |
| `policy.halves_up_to_bytes` | `19800000000` | Sources up to and including this size are cut in half; larger ones are chunked. |
| `policy.chunk_target_bytes` | `9800000000` | Chunking fills each clip up to this size, overlap tail included. |
| `policy.clip_max_bytes` | `10000000000` | Hard ceiling for any clip, measured on the written file. Verification fails above it. |
| `policy.overlap_seconds` | `2.0` | Seconds of the next clip's start that each clip also stores. |
| `policy.ente_cap_bytes` | `10737418240` | The server's per-file cap. A clip at or above it fails verification. |
| `split.ffmpeg` | `ffmpeg` | Path or name of ffmpeg. |
| `split.ffprobe` | `ffprobe` | Path or name of ffprobe. |
| `split.packet_overhead_bytes` | `24` | Container index bytes added per packet to size estimates, so plans track real file sizes. |
| `split.movflags` | `+use_metadata_tags` | ffmpeg movflags. `+use_metadata_tags` keeps Apple's `com.apple.quicktime.*` keys. |
| `split.data_tracks` | `False` | Copy video, audio and subtitles only. `True` also copies timed-metadata and other data tracks. |
| `split.copy_unknown` | `True` | With `split.data_tracks`: pass `-copy_unknown` so tracks of an unknown type are copied when the container allows. |
| `split.set_clip_creation_time` | `True` | Give each clip a capture time of source time plus clip start. |
| `split.set_file_mtime` | `True` | Stamp each clip file's modification time with its capture time. |
| `split.extra_input_args` | `[]` | Extra ffmpeg arguments placed before `-i`. |
| `split.extra_output_args` | `[]` | Extra ffmpeg arguments placed before the output name. |
| `split.retry_without_data_streams` | `True` | With `split.data_tracks`: if muxing a data track fails, retry with video, audio and subtitles only. |
| `split.sha_chunk_bytes` | `8388608` | Read size when hashing files. |
| `verify.enabled` | `True` | Probe every clip and compare it with the source. Turn off only for debugging. |
| `verify.duration_tolerance_s` | `0.5` | Allowed difference between planned and actual clip duration. |
| `verify.audio_seam_tolerance_packets` | `1` | Allowed audio packet count difference near a seam. |
| `verify.require_hdr_signature` | `True` | Codec, pixel format, colour tags, rotation and HDR10 static metadata must equal the source. |
| `verify.on_signalling_loss` | `warn` | What to do when ffmpeg drops the Dolby Vision box or another extra: `warn` records it in the manifest, `quarantine` stops the asset. |
| `paths.state_dir` | `~/.lofbridge` | Holds the database, lock, stop file, manifests, logs and scratch. |
| `paths.scratch_dir` | `''` | Where originals and clips are staged. Empty means `<state_dir>/scratch.noindex`. |
| `paths.manifest_dir` | `''` | Where manifests are written. Empty means `<state_dir>/manifests`. |
| `disk.reserve_bytes` | `30000000000` | Free space that must remain after the scratch need is met. |
| `pipeline.batch_size` | `1` | Assets processed per run. 0 means no limit. |
| `pipeline.max_failures` | `3` | After this many failures an asset waits for `lofbridge retry`. |
| `pipeline.retry_backoff_s` | `[300, 1800, 7200]` | Seconds to wait after the 1st, 2nd, 3rd failure (the last value repeats). |
| `pipeline.include_photos` | `True` | Upload photos unchanged along with videos. |
| `pipeline.require_size_match` | `True` | A fetched file must have the size the source announced. |
| `confirm.required` | `True` | False lets an upload count as confirmed without proof. Unsafe. |
| `confirm.timeout_s` | `3600.0` | How long one confirmation wait lasts before the asset fails and retries after its backoff. |
| `confirm.poll_s` | `30.0` | Seconds between confirmation checks. |
| `confirm.max_timeouts` | `24` | Confirmation waits that may time out before the asset waits for `lofbridge retry`. Not counted in `pipeline.max_failures`. |
| `sink.withdraw` | `True` | Folder sink only. Delete the clip's copy in `dest` once Ente confirmed it by proof. `False` keeps the copies and their album placement; they need the disk space. (A command sink takes a `withdraw` command instead.) |
| `macos.label` | `local.lofbridge` | LaunchAgent label. |
| `macos.start_interval_s` | `900` | Seconds between LaunchAgent starts. |
| `macos.keep_awake` | `True` | Wrap the run in `caffeinate`. |
| `macos.caffeinate_flags` | `['-i', '-m', '-s']` | Flags for `caffeinate`: idle, disk idle, system sleep (AC power only). |
| `macos.nice` | `10` | Process niceness for the job. |
| `macos.run_at_load` | `True` | Start the job when the agent loads. |
| `macos.exit_timeout_s` | `60` | Seconds launchd waits after SIGTERM before SIGKILL. |
| `macos.path` | `/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin` | PATH for the job; launchd's own is minimal. |
| `macos.env` | `{}` | Extra environment variables. Never put secrets here. |
| `logging.level` | `INFO` | Log level. |
| `logging.file` | `''` | Log file. Empty means `<state_dir>/logs/lofbridge.log`. |

Profiles (set these keys together):

| Profile | passthrough_below_bytes | halves_up_to_bytes | chunk_target_bytes | clip_max_bytes | ente_cap_bytes |
|---------|-------------------------|--------------------|--------------------|----------------|----------------|
| Default (your rules) | 9.9GB | 19.8GB | 9.8GB | 10GB | 10GiB |
| `internalUser` flag set (cap 20 GiB, streamed upload) | 19.8GB | 39.6GB | 19.6GB | 20GB | 20GiB |
| Stock desktop app (memory-bound uploads) | 3.5GB | 7GB | 3.4GB | 3.6GB | 10GiB |

## 13. Failure modes

| # | Failure | Effect | Detection | Response |
|---|---------|--------|-----------|----------|
| F1 | ffmpeg drops metadata | wrong capture time or location in Ente | `test_apple_metadata_and_capture_times_follow_the_clips` | set tags explicitly; keep `+use_metadata_tags` |
| F2 | clip starts at the wrong keyframe | a gap or a repeat in the video | check C5 | quarantine; keep the original |
| F3 | HDR or Dolby Vision signalling lost | clip plays as SDR | check C7 | quarantine; report the `ffprobe` output |
| F4 | scratch disk fills | cuts fail mid-way | guard S7 | stop the run; resume after space returns |
| F5 | crash or reboot mid-run | partial state | state machine S5 | resume; confirmed clips are not repeated |
| F6 | confirmation cannot reach the server, the upload line is slow, or the confirm command cannot start | asset waits | `confirm.timeout_s`; the command's last output in the event log | FAILED with backoff, counted against `confirm.max_timeouts`; clip kept; fix reach, then retry |
| F7 | a rewritten drop file | duplicate upload | S6 | the sink never rewrites a file in place |
| F8 | hash or size formula differs from Ente's | confirmation never matches | RUNBOOK step 5 calibration | stop; investigate before any batch |
| F9 | iCloud sign-in expires (about two months) [A] | the puller fails | exit 5 of `icloudpd_pull`; the failure streak in the log and in `lofbridge status` | local files are still processed; sign in again from Terminal |
| F10 | the Mac sleeps | the run pauses | none needed | resumes on the next interval |
| F11 | Local Network access denied to the LaunchAgent | confirm fails with "no route to host" | confirm error text | run from Terminal |
| F12 | desktop app runs out of memory on a large clip | the app crashes or stalls | confirm timeout | use the stock-desktop profile, or the `internalUser` flag |
| F13 | deleting the watched copy | Ente moves the file out of its album | documented behaviour [V] | expected; add clips to an album by name |
| F14 | the source changes while it is processed | wrong clips | size check at fetch and at upload [`test_a_cut_clip_that_changed_on_disk_is_cut_again_not_uploaded`] | FAILED; a changed clip is cut again |
| F14b | two sources share a file name (`IMG_0001.MOV` of two years) | their clips would share names in the drop folder and in the album | the clip-name lookup at plan time | the later asset's clips carry its tag (section 4); a file of another size in the drop folder still quarantines |
| F15 | a destructive flag reaches a library tool | data loss in the owner's library | `test_fetch_refuses_flags_outside_the_allow_list` and the WP-Q1 oracle | recipes build their argument lists from an allow-list |
| F16 | Ente holds a different file under the clip's name | silent corruption | exit code 2 | quarantine; nothing purged |
| F17 | one group of pictures plus the overlap exceeds the target | no valid plan | `PlanError` | quarantine; raise `chunk_target_bytes` or cut by hand |
| F18 | unsupported container | no cut | `SplitError` | quarantine |
| F19 | two runs overlap | double work | lock S8 | the second exits quietly |
| F20 | a time zone is lost in a capture time | clips sort wrongly | `test_shift_timestamp_keeps_the_offset_style` | offset style preserved |
| F21 | ffmpeg's stream copy drops the Dolby Vision box (`dvvC`) of an iPhone file [V in ffmpeg source and tests with injected boxes; not yet seen on a real iPhone file] | each clip plays as plain HLG HDR; the Dolby Vision data inside the packets stays | C9 note in the manifest | accepted by default; set `verify.on_signalling_loss: quarantine` to stop instead; keep the original until you have judged one clip |
| F22 | ffmpeg older than 7.0 drops the ambient viewing box (`amve`) [V] | Apple devices may show the clip too bright | C9 note | use ffmpeg 7 or newer (Homebrew installs a current one) |
| F23 | open-GOP video: a clip starts at a keyframe whose leading pictures need the previous GOP | a player skips a few frames at the very start of a clip | none needed; the overlap keeps them decodable in the earlier clip | expected; the joined file has every packet |

## 14. Work packages

A work package is a deliverable with an oracle: a test file that states its contract. While a package is open, its
oracle lives in `tests/wp/` next to a stub in `src/lofbridge/`, and the default `pytest` run skips that folder; run one
with `pytest tests/wp/test_<name>.py`. A package is done when its oracle passes, the rest of the suite still passes,
and no unused import or bare `except` remains. Its oracle then moves into `tests/` and runs by default.
`kit/workpackages.json` lists the packages for the build loop in `kit/qwen_loop.py`; a package marked
`"status": "built"` is skipped by the loop and its oracle guards later packages.

| WP | Deliverable | Acceptance | State |
|----|-------------|-----------|-------|
| WP-Q1 | `recipes/icloudpd_pull.py`: pull the next date window with icloudpd, advance the window only after a good pull, never pass a delete option or a password | oracle `tests/test_icloudpd_pull.py` | Built by hand in the review, not by the build loop. Tested against a stand-in `icloudpd` only; never run against a real iCloud account. [U] |
| WP-Q2 | `doctor.py` and `lofbridge doctor`: check the machine before a run (ffmpeg, disk, folders, adapter programs, power) | oracle `tests/test_doctor.py` | Built by hand in the review, not by the build loop. Tested on Linux with fakes and a real ffmpeg; never run on a Mac. [U] |
| WP-Q3 | Fork Ente into the owner's account, apply `patches/0001` and `0002`, run the server tests, open a pull request inside the fork | `kit/check_fork_patches.sh` passes on the fork checkout | Open: needs the owner's GitHub account |

Beyond their oracles, the two built packages check what the contracts left open: the puller expands `~`, refuses a
value that starts with `-` and runs `icloudpd` without a terminal (`tests/test_recipes.py`); `doctor` fails a confirm
command whose Python cannot import lofbridge and passes a source folder that its puller has yet to create
(`tests/test_doctor_more.py`).

Built and tested in the default run: the planner, naming, manifest, state machine, disk guard, probe, split, verify,
join, pipeline, adapters, Ente confirmation helper, launchd renderer, CLI, the two `osxphotos` recipes, the `icloudpd`
puller and `doctor`.

## 15. Acceptance

The work is accepted when: the whole default suite passes; the oracle of each work package passes; RUNBOOK steps 2 to 6
pass on a real iPhone HDR original above the cap; and the Fable evaluation in `kit/FABLE_EVALUATOR.md` finds no
blocking issue.

## 16. Evidence and open questions

Research notes are in `../../continuity/research_notes/`. The open questions that only your hardware can answer:

- Does a PhotoKit export of a 20 GB original leave a second copy in the Photos library? [U]
- Does the Ente desktop app stream a 9.8 GB clip under the stock path, or only with the `internalUser` flag? [U]
- Does a real iPhone Dolby Vision original carry `dvvC` or `dvcC`, and how does Apple software treat a clip without it?
  ffmpeg is known not to write it into a MOV file [V in source and in tests with injected boxes]; the real file is [U].
- Does `ente photos file list` need a prior sync to show a fresh upload? [U]
- Does a LaunchAgent reach the Ente server on your local network? [U]
