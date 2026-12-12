# Runbook: iCloud originals to Ente on a Mac

Follow these steps in order. Each step ends with a check. Stop at the first check that fails and read the matching
entry in the troubleshooting table.

## 1. Install the tools

1. Install Python 3.11 or newer, ffmpeg and PyYAML: `brew install python ffmpeg` then `python3 -m pip install pyyaml`.
   Use ffmpeg 7.0 or newer: older builds drop the ambient viewing box of iPhone HDR files (`ffmpeg -version` shows it).
2. Install lofbridge from this folder: `python3 -m pip install -e .`
3. Install the Ente command-line tool (the Rust build, version 0.4.8 or newer) and log in with the headless method in
   its automation guide. It needs `ENTE_CLI_HOME` and a vault key.
4. Install the Ente desktop app and sign in to your server.

**Check.** `lofbridge --version`, `ffmpeg -version` and `ente --version` all print a version.

## 2. Cut one real file by hand

```sh
lofbridge plan  /path/to/IMG_0001.MOV
lofbridge split /path/to/IMG_0001.MOV --out ~/lofbridge-test
```

`plan` shows the cuts without writing anything. `split` writes the clips, verifies each one against the source,
and writes `IMG_0001.MOV.clipset.json`.

**Check.** Every clip line ends in `OK`. Open two neighbouring clips in QuickTime Player: each plays, each starts on
a clean frame, and the last two seconds of one repeat the first two seconds of the next. In `ffprobe` the clips keep
`color_transfer=arib-std-b67` (HLG), the rotation, and the HDR10 metadata if the source has any.

**Read the notes.** `split` prints a `note:` line for everything the cut cannot carry. An iPhone Dolby Vision file
normally produces this one: ffmpeg keeps the picture data and the per-frame Dolby Vision metadata but never writes the
Dolby Vision box into a MOV file, so each clip plays as plain HLG HDR [V in ffmpeg's source; not yet seen on a real
iPhone file]. The manifest keeps the original Dolby Vision record. Decide before the first batch whether that loss is
acceptable; your originals stay in iCloud until you delete them yourself. To stop on it instead, set
`verify.on_signalling_loss: quarantine`.

## 3. Try the 20 GiB flag (Option 0)

Ask your server's admin for the `internalUser` flag on your account: `POST /admin/user/update-flag` with
`{"userID": <your id>, "key": "internalUser", "value": "true"}`. Sign out and in again in the desktop app. Upload
one file between 10 and 20 GiB by hand.

**Check.** The upload completes and the file plays. If it does, copy the 20 GiB profile from the comments in
`parameters.yaml` into your own file. If it fails, keep the default profile and cut to 3.4 GB clips (see step 4).

## 4. Write your configuration

Copy `parameters.yaml` to `~/.lofbridge/config.yaml` and change only what differs:

- `source.root`: the folder that holds your originals (an export folder, or the folder your puller fills).
- `sink.dest`: the folder the Ente desktop app watches. Add it in the app under Settings, Watch folders.
- `sink.confirm_cmd`: leave the shipped command and set `--album` to the album that folder maps to. Its `python3`
  must be the Python that has lofbridge installed. Another Python exits 1 ("No module named lofbridge"), which
  lofbridge reads as "not yet" until `confirm.timeout_s` runs out.
- `confirm.timeout_s`: one hour by default. A 9.8 GB clip needs longer than that on an upload line below about
  22 Mbit/s. A timeout is not lost work: the asset waits out its backoff and then waits for the same upload again.
  `confirm.max_timeouts` (24) bounds how many such waits an asset gets before it needs `lofbridge retry`; it does not
  use up `pipeline.max_failures`.
- `policy`: the stock desktop path reads a whole upload into memory, so choose the 3.5 GB profile from the comments
  unless step 3 worked.

**Check.** `lofbridge params --config ~/.lofbridge/config.yaml` prints your values with no error, and
`lofbridge doctor --config ~/.lofbridge/config.yaml` prints no `FAIL` line. `doctor` checks ffmpeg (including a
one-second test cut that must keep Apple's capture time), the folders, free space, the commands, whether the confirm
command's Python can import lofbridge, and the power source. It was built by hand and has not run on a Mac yet. [U]

### Variant: pull originals straight from iCloud with icloudpd

Use this when you want the originals to come down from iCloud.com into a scratch folder, so that the Photos library
never holds them and nothing needs clearing there. The puller (`recipes/icloudpd_pull.py`) was built by hand and has
been tested only against a stand-in for `icloudpd`, so watch its first runs. [U]

1. `python3 -m pip install icloudpd`, then sign in once from Terminal and answer the two-factor prompt:
   `icloudpd --directory /tmp/icloudpd-test --username YOUR_APPLE_ID --recent 1`. The session lasts about two months.
   Advanced Data Protection must be off for `icloudpd` to work (it has only experimental support otherwise).
2. Start from `docs/examples/icloudpd-window.yaml`: it pulls one date window at a time (`--start`, `--window-days`)
   and never the newest days (`--lag-days`), then lets lofbridge cut and upload what arrived. Set `ICLOUD_USERNAME`
   under `macos.env` (or add `--username`). `~` in the arguments is expanded by lofbridge. The puller waits while
   the incoming folder still holds new or unfinished files, while free space is below `disk.reserve_bytes`, or
   after `lofbridge stop`. The recipe stops an `icloudpd` that runs longer than `--max-seconds` (five hours by
   default; keep it below `prepare_timeout_s`) and pulls the same window again on the next pass.
3. The example sets `release: discard`, which deletes the downloaded copy after Ente confirmed every clip. iCloud keeps
   the original. lofbridge refuses `discard` for a folder that no puller fills, so it cannot delete your own files.

**Check.** Run `lofbridge run --once` with one small window, then again until `status` shows every asset `RELEASED`.
A video lands in the incoming folder, goes to Ente, and the incoming copy disappears. The log line of each run ends
with `puller: pulled`, `puller: nothing to pull` or `puller: held back: ...`. Your iCloud library is unchanged.
The window moves on whenever `icloudpd` exits 0, and nobody has yet seen how a real `icloudpd` exits when its
session has expired [U]. For the first windows, compare what arrived with what iCloud.com shows for those days.

## 5. Calibrate the confirmation once

Upload one small clip through the watch folder by hand. Then run:

```sh
python3 -m lofbridge.confirm_ente --print --file /path/to/that/clip
ente photos file list --album "Videos" --json
```

**Check.** The `hash` Ente lists for that file equals the `hash` printed by the first command, and `sizeBytes`
equals `stored_size`. If they differ, stop: confirmation cannot work until you settle why.

## 6. Run a small batch

Put two or three real files in `source.root`, then:

```sh
lofbridge run --dry-run        --config ~/.lofbridge/config.yaml     # shows what would happen
lofbridge run --once --limit 0 --config ~/.lofbridge/config.yaml     # does it, for every file
lofbridge status               --config ~/.lofbridge/config.yaml
```

A file that changed in the last two minutes (`source.settle_seconds`) is not picked up yet: if the dry run lists
nothing, wait and run it again. Without `--limit 0`, one pass takes `pipeline.batch_size` files (one by default),
which suits the LaunchAgent of step 7.

**Check.** `status` shows every asset as `RELEASED`, the originals are untouched (or moved to `done_dir`), the scratch
folder holds no clip, the watch folder is empty again, and `~/.lofbridge/manifests/` holds one manifest per asset.

**The watch folder empties itself.** Once Ente's album listing confirms a clip, lofbridge deletes the clip's copy in
the watch folder, then its own scratch copy, before it cuts the next clip. It deletes a watched file only if that file
still has the clip's size. The desktop app then moves the stored file out of its album into Uncategorized [V]; add
the clips to an album by name if you want them grouped. A clip that is not confirmed stays in the watch folder.

To keep the clips in their album, set `sink.withdraw: false`. lofbridge then leaves every confirmed copy in the watch
folder, so that folder grows to the size of everything you upload: choose it only when the watch folder sits on a
volume with that much room (a large disk or a NAS share), and delete the copies yourself when you no longer want them.

## 7. Run it unattended

```sh
lofbridge launchd --config ~/.lofbridge/config.yaml > ~/Library/LaunchAgents/local.lofbridge.plist
lofbridge launchd --script --config ~/.lofbridge/config.yaml     # prints the install commands
```

Run the printed `mkdir`, `plutil` and `launchctl bootstrap` lines; skip the `cp` line, because the first command
above already wrote the plist. If the Ente command-line tool needs `ENTE_CLI_HOME`, add it under `macos.env` (it is a
path, not a secret); whether the tool reaches its vault key from a LaunchAgent is [U], so watch the first confirmation.
Keep the Mac on AC power with the lid open. Lock the screen; do not
close the lid unless an external display and keyboard are attached. Stop a batch at any time with
`lofbridge stop`; the current step finishes and the run ends.

**Check.** `launchctl print gui/$(id -u)/local.lofbridge` shows the job, and `~/.lofbridge/logs/lofbridge.log` gains a
line every 15 minutes.

## Reconstitute a video

Download the clips and the manifest (`~/.lofbridge/manifests/<asset>.clipset.json`) into one folder, then:

```sh
lofbridge join IMG_0001.MOV.clipset.json --dir ./clips --out rebuilt/IMG_0001.MOV --compare /path/to/original/IMG_0001.MOV
```

`join` never overwrites a file: `--out` must name a file that does not exist yet. It refuses a clip whose size or
SHA-256 differs from the manifest. With `--compare` it proves that every video and
audio packet equals the original; without the original, it still checks every clip against the manifest.

## Troubleshooting

| Symptom | Cause and fix |
|---------|---------------|
| `status` shows `QUARANTINED` with "HDR or codec signalling differs" | The cut lost the colour tags, the rotation or the HDR10 metadata. Keep the original. Keep the `ffprobe` output of source and clip. |
| `QUARANTINED` with "the clip lost 'DOVI configuration record'" | You set `verify.on_signalling_loss: quarantine`. Set it back to `warn` to accept clips that play as plain HLG, or keep the original. |
| `FAILED` with "ffmpeg failed" and a codec message | ffmpeg cannot write a track of this file (an unusual audio codec, for example). Run `ffprobe -show_streams` on the original and keep the output; the file stays where it is. |
| `FAILED` with "not confirmed in 3600 s" | The desktop app is closed, asleep, or the watch folder is not mapped; or the upload takes longer than `confirm.timeout_s`; or the confirm command cannot start. The message ends with what the confirm command last said (for example "No module named lofbridge": fix the `python3` in `confirm_cmd`). lofbridge waits again by itself up to `confirm.max_timeouts` times; after that, fix the cause and run `lofbridge retry --all`. |
| `QUARANTINED` with "already exists and is not this clip" | A file that lofbridge did not place there, or one from before this version, holds the clip's name in the watch folder. lofbridge never replaces it. Clips of two sources with the same name no longer collide: the later source's clips carry a tag such as `IMG_0001-1a2b3c4d.part01of03.MOV`. Move the stray file out of the watch folder, then `lofbridge retry` the asset. |
| `FAILED` with "no route to host" from the confirm command | The LaunchAgent cannot reach your local network. Run `lofbridge run --loop` from Terminal inside `caffeinate -i`. |
| `PULLER: 3 failure(s) in a row` in `status`, or `puller: failed` in the log | `icloudpd` cannot pull: usually the iCloud session expired (about every two months). Files already in the incoming folder are still processed. Sign in again from Terminal with the `icloudpd` command of the Variant section. |
| `puller: held back: ... bytes free` in the log | Free space where `icloudpd` writes is below `disk.reserve_bytes`. Free space; the next pass pulls. |
| `configuration problem: ... overlap; one lies inside the other` | `source.root`, `sink.dest` and the scratch folder (under `paths.state_dir`) must be three separate folders. Move one of them. |
| `QUARANTINED` with "the original fetched again ... differs" | The local original vanished mid-asset and the copy fetched again is not the file the confirmed clips came from. Compare the two by hand before you `retry`. |
| `no room` in the run summary | Free space is below the scratch need plus `disk.reserve_bytes`. Free space or lower the reserve. |
| Ente shows a clip in Uncategorized | Expected: deleting the watched copy removes the album link. The file is stored. |
| A file reached Ente twice | A run was interrupted between the copy and the confirmation and the watcher saw a rewritten file. Delete the duplicate in Ente; lofbridge never rewrites an existing drop file. |
