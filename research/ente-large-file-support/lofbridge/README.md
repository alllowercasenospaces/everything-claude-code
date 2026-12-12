# lofbridge

Moves videos that Ente refuses (10 GiB or more) into Ente anyway. It cuts a large file into clips with ffmpeg stream
copy (no re-encoding, no quality loss), overlaps each clip with the next by 2 seconds, proves every clip against the
source, hands the clips to Ente, confirms that Ente holds each one, and then frees its scratch space. It repeats this
for the next file, so a Mac with a small disk can work through a very large library.

| Source size | What lofbridge does |
|-------------|--------------------|
| under 9.9 GB | uploads the file unchanged |
| 9.9 to 19.8 GB | cuts the file in half at the keyframe nearest the middle byte |
| over 19.8 GB | cuts clips of about 9.8 GB, as many as the video needs |

Every number above is a parameter in `parameters.yaml`.

## Safety rules

1. lofbridge never deletes anything from your Photos library or iCloud account. Deleting an asset in Photos removes it
   from iCloud on every device.
2. It never deletes a clip before Ente has confirmed the upload by name, hash and stored size.
3. It never deletes your originals. A folder source leaves them in place or moves them to a folder you name. The one
   exception is a folder that a puller such as `icloudpd` fills with copies: there you may set `release: discard`
   to delete the downloaded copy after Ente confirmed every clip. iCloud keeps the original, and lofbridge refuses
   `discard` for a folder that no puller fills.
4. A clip that fails verification (wrong start, lost HDR colour tags, rotation or HDR10 metadata, over the size limit) is not uploaded.
5. Every step is recorded in a SQLite database, so a crash or reboot resumes where it stopped.

## How it handles "fetch the next batch, then free the Mac"

| You want | What lofbridge does |
|----------|---------------------|
| The next batch of originals to come down from iCloud | Before each pass the source runs a puller. `icloudpd` downloads the next date window straight from iCloud.com into a scratch folder, so the Photos library never holds the file. Or `osxphotos` asks Photos to download one named asset through PhotoKit. |
| Each upload confirmed | After a clip is handed to Ente it asks Ente's album listing for the clip's name, hash and stored size. Nothing is deleted until all three match. |
| The Mac's space freed | The clips and the downloaded copy in scratch are deleted after confirmation, then the next file is fetched. Peak scratch use is about one source plus one clip. The copy of each clip in the folder that the desktop app watches is **not** removed yet; see the known limits. |
| The iCloud Photos cache cleared | **Not possible by script.** No supported call purges what Photos has downloaded; macOS frees it when space runs low. The `icloudpd` route avoids the problem; the `osxphotos` route leaves macOS to reclaim the space. |

## Known limits

Read these before the first batch. `kit/OPUS_TODO.md` describes the work that removes each of the first two.

- **The watched folder is not cleared.** lofbridge deletes its scratch copy of a clip after confirmation, but the
  copy it placed in the folder that the Ente desktop app watches stays. Delete it by hand (RUNBOOK step 6), or a
  small disk fills and the run stops with `no room`. [V, `test_the_drop_folder_is_empty_again_after_release`]
- **Two sources with the same file name collide.** Their clips get the same names. The second asset is quarantined
  and nothing is overwritten. [V, `test_two_sources_with_the_same_file_name_both_reach_ente`]
- **The disk guard keeps 30 GB free** (`disk.reserve_bytes`) on top of the scratch need, so a 50 GB video wants
  90 GB free before its fetch.
- **The `icloudpd` route needs work package WP-Q1**, which is not built, and its puller downloads a whole date
  window before any disk check runs.
- **Nothing here has run on a Mac or against a real Ente server.** [U] The runbook is the test.

## Quick start

```sh
python3 -m pip install -e .[dev]
python3 -m pytest                               # the ffmpeg tests need ffmpeg with libx265 and aac
lofbridge plan  IMG_0001.MOV                    # show the cuts
lofbridge split IMG_0001.MOV --out clips        # cut, verify, write a manifest
lofbridge join  clips/IMG_0001.MOV.clipset.json --out rebuilt/IMG_0001.MOV --compare IMG_0001.MOV   # rebuild and prove it
```

The [runbook](docs/RUNBOOK.md) takes you from there to an unattended run. The [options page](docs/OPTIONS.md) compares
this approach with the alternatives and estimates the effort. The [specification](docs/SPEC.md) defines every rule
and parameter.

## What is inside

| Path | Purpose |
|------|---------|
| `src/lofbridge/plan.py` | choose seams from keyframes and a byte budget |
| `src/lofbridge/split.py`, `verify.py`, `probe.py`, `join.py`, `packets.py` | cut with ffmpeg, prove the cut, read packets with ffprobe, rebuild the source |
| `src/lofbridge/pipeline.py`, `state.py` | the resumable fetch, cut, upload, confirm, purge, release loop |
| `src/lofbridge/adapters/` | folder and command adapters for sources and sinks |
| `src/lofbridge/confirm_ente.py` | ask the Ente CLI whether a clip is stored |
| `src/lofbridge/launchd.py`, `cli.py` | macOS LaunchAgent text and the command line |
| `kit/` | the loop and briefs that drive a local coding model through the remaining work packages |
| `tests/` | the executable specification |
