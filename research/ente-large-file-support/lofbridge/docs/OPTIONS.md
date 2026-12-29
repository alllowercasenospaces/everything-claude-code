# Options and effort estimate

Ente rejects any file of 10 GiB or more. This page compares five ways to store your large HDR videos anyway,
estimates the work for each, and names the one to start with.

**Bottom line.** Start tonight with two cheap tests: cut one real large file with `lofbridge split`, and flip the
`internalUser` flag on your self-hosted account to see whether Ente accepts files up to 20 GiB and streams them.
Then run lofbridge (Option A) for everything the flag does not cover. Hold the patched build (Option B) and the
custom uploader (Option C) in reserve.

Evidence labels: **[V]** read in primary source or reproduced in this repository's tests; **[A]** reported by a
research agent from secondary sources; **[I]** inference; **[U]** unknown until tested on your hardware.

## What the research settled

| Question | Answer |
|----------|--------|
| Who enforces the cap? | Both sides. The server refuses stored objects of 10 GiB or more (20 GiB when the account carries the `internalUser` flag). Web and desktop check the plaintext size at `upload-service.ts:527-529`. Mobile has the same two constants. [V at commit 2179381] |
| Can a script clear the iCloud Photos cache? | No. An Apple Frameworks engineer said in June 2026 that no supported call purges downloaded Photos resources; macOS frees them when disk space runs low. [A] So the design never depends on eviction: it downloads to a scratch folder and deletes that copy. |
| Does any Ente CLI upload files? | No. The Rust CLI (0.4.8) and the Go CLI have no upload command. "Pending uploads" in the Rust CLI means guest uploads awaiting approval. [V] |
| What does the desktop app do with a watched folder? | It polls every 5 s on macOS and waits for writes to finish. Deleting or renaming a synced local file removes it from the album and parks it in Uncategorized; the file stays in Ente. [V] |
| Will the desktop app upload a 9.8 GB clip? | Probably not on the stock path. Without the `internalUser` flag it reads every encrypted part into memory, and Ente's own FAQ blames Electron's 4 GB ceiling for crashes. [V in code, U in practice] |
| How do you prove an upload landed? | `ente photos file list --album NAME --json` lists `name`, `hash` and `sizeBytes`. The hash is a base64 BLAKE2b-512 of the plaintext; `sizeBytes` is `n + 17 × ceil(n / 4 MiB)`. [V] |
| Does a stream-copy cut lose anything? | Video packets stay bit-identical, and so do the HDR colour tags, rotation and HDR10 metadata. Apple's location and capture-date keys survive only with `-movflags +use_metadata_tags`. ffmpeg always drops the container `creation_time` unless you set it. It never writes the Dolby Vision box into a MOV file, so a clip of an iPhone Dolby Vision video plays as plain HLG HDR, and ffmpeg older than 7.0 also drops the ambient viewing box. [V in ffmpeg's source; V, reproduced here, for the rest] |
| Can you glue the clips back together? | Yes, exactly. `lofbridge join` rebuilds the source and `--compare` proves every video and audio packet equals the original. A naive ffmpeg concat duplicates packets at each seam. [V, reproduced here] |
| Can a Mac work with the screen locked? | Yes, with the lid open (or in Apple's closed-display mode), on AC power, under a LaunchAgent wrapped in `caffeinate`. A closed lid without an external display sleeps the Mac whatever `caffeinate` says. [A] |
| Does anyone else store 50 GB HDR videos reliably? | No source shows one. Immich has no documented cap but users report failures from 2.4 GB up; Nextcloud, PhotoPrism and Cryptee set low defaults. [A] |

## The options

| | What it is | Who benefits | Main risk |
|-|-----------|--------------|-----------|
| **0. `internalUser` flag** | One admin call on your own server raises the cap to 20 GiB and switches web and desktop to a streaming upload. No code. | Every file under 20 GiB, from every client. | Undocumented flag [V in code]; side effects on the clients are [U]. |
| **A. lofbridge** | Cut with ffmpeg stream copy at keyframes, 2 s overlap, verify, hand to Ente, confirm, free space, repeat. Built and tested in this repository. | Every file, any size. | Desktop-app memory use and watch-folder semantics [U]. Clips of an iPhone Dolby Vision file play as plain HLG HDR, because ffmpeg never writes the Dolby Vision box [V in source]; the rest of the HDR signalling survives and is checked. |
| **B. Patched Ente** | Raise the cap to 194 GiB in server, web, desktop and mobile (patch 0001 in this pack). | Files up to 194 GiB with no cutting. | You must build and sign every client you use, including iOS. Merge conflicts with upstream forever. |
| **C. Custom uploader** | A small Rust program on the `ente-core` crate that encrypts and uploads clips directly, then lists the album to confirm. | Unattended uploads with exact confirmation and no desktop app. | About 400 to 700 lines of crypto-adjacent code that has never run end to end [I]. |
| **D. Leave Ente** | Move to Immich or another host. | — | No candidate handles 50 GB HDR video reliably [A]. Not recommended. |

## What the history says about the limit

Read the full record in `../../continuity/` (reports and research notes). In short:

- The cap is hard-coded in five places on the *encrypted* size: server constants and `isFileSizeAllowed`, the mobile
  uploader, the web and desktop uploader, the public-album upload path, and Locker. It has no configuration key. [V,
  commit `2179381`]
- It was 5 GiB until 2025-05-21 (#5995), became 10 GB on web and desktop on 2025-06-16 (#6273) and on mobile about
  2025-07-03 [A for the date].
- 2026-08-07 (#12027): users with the `internalUser` flag may upload 20 GiB; everyone else stays at 10 GiB.
- 2026-12-04: three pull requests, "Allow 20 GiB uploads for all users" (#15190, #15191, #15193), were opened and closed
  unmerged on the same day, with no explanation.
- The maintainers have never said why the limit is 10 GiB. The only stated link is video streaming (discussion #583).
  For self-hosters, a maintainer answered in 2024 that you can edit `maxFileSize` in three places, and warned that this
  is "uncharted territory" (discussion #2215).
- The closest public prior art is a Photos-library-to-Ente pipeline from July 2026 that exports in count-based chunks
  and deletes on confirmation. It does not mention the cap and does not split videos.

**Plan on the cap staying at 10 GiB.** That is why the leading solution cuts files instead of waiting for a change.

## Effort estimate

Agent-hours are hours of AI-agent wall-clock time; most of it runs unattended and several agents work in parallel.
Owner-hours are your hands-on time. Each cell is *optimistic / likely / pessimistic*.

| Work | Agent-hours | Owner-hours | Status |
|------|-------------|-------------|--------|
| **0.** Flip the flag and upload a 12 GiB test file | 0 | 0.5 / 1 / 3 | Ready to try |
| **A1.** Core: plan, cut, verify, join, state machine, pipeline, folder and command adapters, CLI, launchd | done | 0 | Built and tested here |
| **A2.** Real-file calibration: cut one iPhone HDR original, check HLG and Dolby Vision signalling, import a clip in Ente, compare the hash | 0.5 / 1 / 4 | 1 / 2 / 5 | Needs your Mac |
| **A3.** Photos source recipes (osxphotos size filter plus PhotoKit fetch) | done | 0.5 / 1 / 3 | Built and tested against a stand-in tool; needs your library |
| **A3b.** iCloud-window fallback (icloudpd) | 0 / 0.5 / 2 | 0.5 / 1 / 2 | Built by hand (WP-Q1) and tested against a stand-in `icloudpd` only; the agent hours are fixes after the first pull from your real iCloud account |
| **A4.** `doctor` command, plus pull-request packaging in your fork | 0.5 / 1 / 2 | 0.25 / 0.5 / 1 | `doctor` built by hand (WP-Q2), tested on Linux, never on a Mac; the fork and pull request (WP-Q3) need your GitHub account |
| **A5.** First unattended run: install, LaunchAgent, power settings, one overnight batch | 0.5 / 1 / 3 | 1.5 / 3 / 8 | Needs your Mac |
| **B.** Patch server, web, desktop, Android and iOS builds | 4 / 8 / 20 | 6 / 16 / 40 | Patch exists; iOS needs Xcode and an Apple developer account |
| **C.** Custom uploader with crypto tests against a local museum | 16 / 32 / 80 | 2 / 4 / 10 | Not started |

**Best leading solution = 0 plus A.** Owner total for the first working overnight run: about 4 / 8 / 21 hours across
two or three evenings (rows 0, A2, A3, A3b and A5). Agent total for what remains: about 1.5 / 3.5 / 11 hours (rows A2,
A3b, A4 and A5), mostly fixes after your first runs on real hardware.

## How long a run takes

Only files at or above the cap need lofbridge; smaller files go through the Ente apps as usual. For one 50 GB video
on a 500 Mbit/s line [I]:

| Step | Time |
|------|------|
| Download from iCloud | 13 min |
| Hash, probe, cut, hash clips (about five local passes at 1 GB/s) | 5 to 10 min |
| Upload to a NAS over gigabit Ethernet, with Ente's encryption | 8 to 12 min |
| Confirmation listing | under 1 min |
| **Total** | **about 35 to 45 min** |

One terabyte of oversize videos (twenty such files) takes about 12 to 15 hours at 500 Mbit/s and about 30 hours at
100 Mbit/s, where the download alone takes 67 minutes per file [I]. The download line sets the pace. The LaunchAgent
takes one file per start and starts every 15 minutes, which adds up to 15 minutes of waiting per file.

Scratch need stays near the source size plus one clip: about 60 GB for a 50 GB video. The disk guard also keeps
`disk.reserve_bytes` (30 GB) free, so it wants 90 GB free before it fetches that video. When the folder the desktop
app watches lies on the same disk, the guard counts the copy of the clip there too (about 100 GB free for that video),
and lofbridge deletes that copy once Ente confirmed the clip. With `sink.withdraw: false` the copies stay, and the
watched folder needs room for every clip you upload.

## Recommended order for tonight

1. Run `lofbridge split` on one real iPhone HDR original that is larger than the cap. Check the clips play, keep
   HDR, and show correct capture times. This is the largest unknown.
2. Try Option 0. If a 12 GiB file uploads and streams, set the 20 GiB profile in `parameters.yaml` and most of your
   large files need no cutting at all.
3. Install the Rust Ente CLI, log it in, and run `python -m lofbridge.confirm_ente --print --file CLIP` against one
   test upload to confirm that the hash and stored size match what Ente lists.
4. Point `lofbridge run --once --limit 0` at a folder holding two or three real files. Inspect the manifests.
5. Install the LaunchAgent and run one overnight batch on AC power with the lid open.

## Questions that change the plan

- Is Advanced Data Protection on for your Apple account? icloudpd supports it only experimentally.
- Does your Ente server answer on your local network or a public name? A LaunchAgent can lose local-network
  access (macOS Local Network privacy) [A]; a Terminal session does not.
- Which Ente client will do the uploading: the desktop app, or the custom uploader of Option C?
