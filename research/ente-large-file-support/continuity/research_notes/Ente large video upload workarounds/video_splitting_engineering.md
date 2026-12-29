# Lossless splitting of very large iPhone videos into overlapping clips, and verifiable reconstitution

**Scope, evidence rules, builds tested.** Research date 2026-12-11/12. Goal: split a 10-60+ GB iPhone video (HEVC 10-bit HLG, Dolby Vision 8.4, 4K60; also ProRes, Cinematic, spatial, slow-mo, time-lapse) into clips under about 9.8 GB with 2 s of overlap, without re-encoding, then rebuild or play the set in order. Labels: **[V]** I opened the primary source (URL given) or ran the command shown; **[A]** a secondary source or search snippet whose page I did not open; **[I]** my inference; **[U]** unknown after searching. All experiments ran on synthetic media in a scratch folder of a Linux container: no Apple hardware, no real iPhone files, no Dolby Vision or MV-HEVC camera samples. Two ffmpeg builds were used: the distro build 6.1.1 (released 2023-12-30) and **n9.1**, the newest release at research time (tag commit dated 2026-11-19), which I compiled from the [official tag](https://github.com/FFmpeg/FFmpeg) with `--disable-autodetect --disable-doc --disable-ffplay --disable-x86asm --disable-network`. A result holds for both builds unless marked "6.1.1 only" or "n9.1 only".

Synthetic sources (HEVC ones: Main10, BT.2020 and arib-std-b67 tags, `hvc1`, AAC, `com.apple.quicktime.*` keys, `creation_time`, display rotation 90): **A** 1280x720@60, 40 s, 1 s closed GOP (IDR), 4 B-frames, noise burst at 15-25 s; **B** same with open GOP (CRA keyframes with RASL pictures); **C** 10 s GOP; **D** ProRes 422 HQ 640x360@30, 20 s, PCM; **E_tc** (tmcd track), **E_vfr** (random frame drops), **F_2aud** (two audio tracks). Generation: `ffmpeg -f lavfi -i "testsrc2=size=1280x720:rate=60:duration=40,format=yuv420p10le,noise=alls=25:allf=t:enable='between(t,15,25)'" ... -c:v libx265 -preset ultrafast -crf 24 -pix_fmt yuv420p10le -tag:v hvc1 -x265-params "keyint=60:min-keyint=60:open-gop=0|1:scenecut=0:bframes=4:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc" -c:a aac -movflags +use_metadata_tags`. My scripts (packet listing, planner, cutter, verifier, joiner, box dumper, box injector) stayed in the scratch folder and are described, not reproduced.

**Access report.** Reachable: raw.githubusercontent.com and git over HTTPS (FFmpeg, GPAC, LosslessCut, Ente, Immich), developer.apple.com (technote, PDF, documentation JSON). Not reachable (`getaddrinfo ENOTFOUND`, host outside the allowed list): ffmpeg.org, trac.ffmpeg.org, gpac.io, mkvtoolnix.download, manpages.debian.org, mid.mail-archive.com, losslesscut.app, forum.makemkv.com, exiftool.org, bugzilla.mozilla.org. Those hosts need to be allowed to read the primary web docs and bug trackers; mkvmerge documentation could not be obtained by any route. The WebSearch budget (200 per turn) ran out, so remaining web claims are [A] from earlier snippets or [U].

## 1. Stream-copy cut behavior on iPhone-style HEVC and ProRes

### Takeaway
`ffmpeg -ss <keyframe PTS> -i SRC -to <clip-relative cut> -map 0:v:0 -map 0:a? -c copy ...` produced clips whose video packets are bit-identical to one contiguous packet range of the source in every test (A, B, D, E, F on 6.1.1; A, B, D on n9.1). It holds only under three rules: give `-ss` the exact keyframe PTS, put the end cut between two DTS values (`-t`/`-to` compare DTS), and map streams explicitly (default mapping silently drops data tracks; `-map 0` mishandles Apple timed-metadata tracks).

### Cited Findings
- [V] Input `-ss` seeks to the closest seek point before the target; `-t` and `-to` are mutually exclusive (`-t` wins); `-copyts`, `-start_at_zero`, `-copyinkf`, `-accurate_seek`, `-shortest`, `-fs` are documented — [ffmpeg.texi at n9.1](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/doc/ffmpeg.texi).
- [V] In the stream-copy path a packet is dropped once `dts >= recording_time + start_time`; the first copied packet must be a keyframe unless `-copyinkf`; packets before the start are copied by default (`copy_prior_start` -1) — [ffmpeg_mux.c at n9.1](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/fftools/ffmpeg_mux.c).
- [V] MOV, MP4, 3GP, iPod and ISMV muxers carry `AVFMT_TS_NEGATIVE`, so `avoid_negative_ts auto` means disabled and negative timestamps go to an edit list — [mux.c](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/libavformat/mux.c), [formats.texi](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/doc/formats.texi).
- [V] Option matrix on source A (keyframe at packet 600, PTS 10.000 s, DTS 9.9667 s; 240 packets per 4 s), shape `ffmpeg -ss 10 -i A.mov <opts> -c copy`:

| Options | Result (video packets from index 600) |
|---|---|
| `-t 4` | 242: next IDR plus one more (`-t` is DTS-based) |
| `-to 3.9583` (midpoint of last included DTS and next key DTS, clip-relative) | 240, exact |
| `-t 3.99` | 242 |
| `-frames:v 240 -shortest` | 240, exact, but needs a frame count |
| `-ss 10 -to 14` both as input options | absolute end, 242 |
| `-ss 10.2` | starts at key 10.0; the 0.2 s is hidden by the edit list (media_time 3584 ticks) |
| `-ss 9.99` | starts one GOP early on A (previous IDR); on B lands on the CRA |
| `-ss 10.03` | starts at key 10.0, first 2 frames hidden |
| `-avoid_negative_ts make_zero` | adds an empty edit of 37-101 ms: timeline no longer identical |
| `-copyts -ss 10 -to 14` | absolute time kept as a 10 s empty edit |
| `-copyts -ss 10 -t 4` | empty output (absolute DTS never reaches the window) |
| `-noaccurate_seek`, `-copyinkf`, `-copypriorss 0` | video unchanged (`-copypriorss 0` shifts the audio start) |

- [V] Open GOP (source B): a clip that starts at a CRA keeps the RASL pictures that follow it in decode order. They have no references inside the clip, so FFmpeg's decoder skips them (240 packets decode to 236 frames); the same pictures decode fine in the previous clip thanks to the overlap. An end cut placed before the next CRA in decode order leaves that CRA's RASL pictures to the next clip. ffmpeg's edit list hides the leading pictures (media_time 1536 ticks). Check command: `ffmpeg -i CLIP -f framemd5 -fps_mode passthrough -`.
- [V] FFmpeg commit "fix seeking with HEVC open GOP files" (2022-03-04, tested with iPhone XR and 13) states that iPhone keyframes are CRA, no IDR appears again in a 30 s+ sample, FFmpeg's decoder skips the leading frames and VideoToolbox shows glitching — [commit ab77b87](https://github.com/FFmpeg/FFmpeg/commit/ab77b878f1205225c6de1370fb0e998dbcc8bc69) (message read through a git fetch; the iPhone statements are the author's observation).
- [V] Audio start rule: each clip's audio begins with the last audio packet whose DTS is at or before the video keyframe DTS, so it can precede the first video packet (e.g. DTS -2048 ticks); the audio edit list compensates and the AAC priming offset (-1024) is kept. Audio packets matched the source byte for byte at a constant shift (compared with `ffmpeg -i CLIP -map 0:a:0 -c copy -f framemd5 -` against the same listing of the source).
- [V] Metadata, tested with `ffmpeg -ss 10 -i A.mov -t 2 -map 0:v:0 -map 0:a? -c copy -f mov plain.mov` and the same plus `-tag:v hvc1 -map_metadata 0 -movflags +use_metadata_tags`: display rotation (tkhd matrix, ffprobe `rotation=90`) and the `hvc1` entry survive plain stream copy; creation times (mvhd/tkhd created=0) and mdta keys are lost unless `-map_metadata 0 -movflags +use_metadata_tags` is given. `-map_metadata 0` alone keeps `creation_time` but not the Apple keys; `use_metadata_tags` alone keeps the keys but not `creation_time` — [muxers.texi](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/doc/muxers.texi) (`use_metadata_tags`: "use mdta atom for metadata").
- [V] Timecode: a tmcd track is regenerated from the video stream's `timecode` tag, so every clip keeps the source start value (01:00:00:00). `-map 0` ignores `-timecode`; with `-map 0:v -map 0:a -timecode 01:00:10:00` it is regenerated; `-write_tmcd 0` drops it.
- [V] Apple timed-metadata (mebx) track, injected into A: ffprobe shows `data / mebx`; default mapping drops it silently; `-map 0` to MOV "succeeds" with a degenerate track (warning "Unknown hdlr_type for mebx, writing dummy values", track becomes `data / stts`); `-map 0` to MP4 fails ("Could not find tag for codec none ... not currently supported in container"). Same on both builds; n9.1 `movenc.c`, `isom.c`, `mov.c` contain no `mebx` string.
- [V] Two audio tracks and their language tags survive `-map 0:a?` (F_2aud, 5 clips, verified). ProRes to MP4 fails ("Could not find tag for codec prores"): use MOV.
- [V] An edit list patched (by a small box editor, on a copy of A) to `media_rate` 0.5 comes out of `ffmpeg -i patched.mov -c copy out.mov` with rate 1.0: speed-ramp edits are silently lost.
- [V] Build differences seen on identical commands: n9.1 writes mvhd timescale 384000 (6.1.1: 1000); the single-pass concat offset is -328 ticks on n9.1 (-323 on 6.1.1); n9.1 has a new `trim` bitstream filter (section 2); `amve` handling differs (section 4); creation_time duplicate handling differs (section 6).

### Inferences
- [I] `-ss` set to the key packet's PTS rounded to a microsecond is safe, because the demuxer rescales it to the stream time base (1/600 or coarser for MOV), so sub-microsecond rounding cannot cross a tick. Still check after cutting that the first output packet is the planned one (my verifier did this for about 60 clips with no mismatch).
- [I] Do not use `-copyts`, `-avoid_negative_ts make_zero`, `-fs`, `-map 0`, `-ss` after `-i`, or `-t` with a keyframe time for this job.
- [I] Because iPhone keyframes are CRA, each clip starts with a few undisplayable leading pictures; ffmpeg-based players ignore them, Apple decoders are untested (Gaps).

### Gaps
- [U] Real iPhone files: none available; the CRA/RASL pattern, edit lists and chunk layout of real files are known only from the commit message above.
- [U] QuickTime/VideoToolbox behavior for a clip that starts at a CRA with RASL pictures. Search snippets [A] (pages not opened, hosts blocked) say CRA+RASL streams fail in a VideoToolbox-based decoder with OSStatus -17694 ([Mozilla bug 2065822](https://bugzilla.mozilla.org/show_bug.cgi?id=2065822)) and that remuxed iPhone HEVC MOV misbehaves in some Apple software ([FFmpeg ticket 8632](https://trac.ffmpeg.org/ticket/8632)); [FFmpeg ticket 11055](https://trac.ffmpeg.org/ticket/11055) was reported as open-GOP missing frames.
- [U] Chapters; real slow-mo and time-lapse structure; whether current iPhones write audio codecs other than AAC (stream copy of an unknown audio tag is untested; FFmpeg's "APAC" is Marian's A-pac, not Apple's spatial codec — `ffmpeg -codecs` on n9.1 shows "Marian's A-pac audio").

## 2. Byte-budget cut planning from a packet listing

### Takeaway
One `ffprobe` packet listing is enough. Choose clip ends on keyframes with a binary search over predicted size, where predicted size = payload bytes plus a per-sample container overhead model (fixed 16 KiB + 32 B per video sample + 12 B per audio packet + 4 B per keyframe). The prediction was an upper bound for every clip tested, over by 0.03-0.22% (0.99% on tiny VFR clips). A 9.8 GB limit leaves 937,418,240 bytes (9.6%) below 10 GiB, so size error is not the risk; the risk is a budget too small for overlap plus one GOP.

### Cited Findings
- [V] Listing: `ffprobe -v error -show_entries packet=stream_index,pts,dts,duration,size,pos,flags -of csv=p=0 SRC`; flag `K` marks keyframes. It reads the whole file: 34k packets of a 608 MB file took 0.59 s in the container.
- [V] Planner (my code, tested; pseudo-code):
```
bytes(a,b) = 16384 + sum_{video i in [a,b)} (size_i + 32) + 4*keys[a,b) + sum_{audio j in window(a,b)} (size_j + 12)
             (audio window padded by one packet each side)
a = 0
loop: b = largest keyframe index (or N) with bytes(a,b) <= limit      # monotone, binary search
      if b <= a: fail "budget below one GOP"
      emit [a,b); stop if b == N
      e  = min PTS of the leading pictures decoded after key b         # PTS(b) for closed GOP
      a2 = last keyframe with PTS <= e - overlap
      if a2 <= a: fail "budget below overlap + one GOP"
      a = a2
cut:  ss = PTS(a) to 6 decimals;  to = (DTS(b-1)+DTS(b))/2 - ss (6 decimals; omit when b == N)
```
- [V] Results on synthetic sources (all `ok`: the output packet range equals the plan; sizes at or below the limit; both builds identical):

| Source, limit | Clips | Actual overlap | Predicted minus actual |
|---|---|---|---|
| A, 26 MB | 5 (25.03-25.57 MB) | 2.0000 s, 120 shared packets | 15.8-28.6 KB (0.06-0.11%) |
| B open GOP, 26 MB | 9 (19.3-25.8 MB) | 2.9333 s, 180 packets | 16-28 KB (0.06-0.14%) |
| C 10 s GOP, 60 and 26 MB | error | whole GOP | budget below overlap + GOP (GOP up to 32.6 MB) |
| D ProRes, 12 MB | 7 | 2.0000 s, 60 packets, arbitrary start frames | within limit |
| E_vfr, 9 / 3 MB | 1 / 4 | 2.13-2.47 s | up to 0.99% on 3 MB clips |
| A balanced, 40 MB | 3 (31.7/37.6/31.8 MB) | 2.0000 s | bisection on the budget equalizes clips |
| 4.98 GB ProRes MOV, 4.6e9 | 2 (4,598,611,352 and 386,399,731 bytes) | 2.0000 s, 60 packets | 1,361,129 B (0.03%) |

  The 4.98 GB source was built with `ffmpeg -stream_loop 99 -i D_prores.mov -c copy -map 0 -f mov BIG.mov` (4 s to write); its content repeats every 20 s, so audio location-by-content checks are ambiguous there and were not used; video packets were compared at the planned indices.
- [V] Initial constants underestimated the moov by 0.008-0.033%; raising them gave prediction at or above actual in all runs. Worst measured moov cost for VFR was about 37 B per video sample, so use 40 B or a flat 1% (at most 64 MiB) reserve.
- [V] `-fs` is not a size planner: `ffmpeg -i SRC -c copy -fs 20000000` wrote 20,276,875 bytes (1.4% over) and stopped 50 packets short of a GOP boundary; the docs say the file is "slightly more than" the request — [ffmpeg.texi](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/doc/ffmpeg.texi).
- [V] n9.1 only: the new `trim` bitstream filter (Changelog 9.1) gives an exact packet-count end: `ffmpeg -ss 16.0 -i A.mov -map 0:v:0 -c copy -bsf:v "trim=start_type=pkt_index:start=0:end_type=pkt_index:end=240:trim_packets=0" -f mov out.mov` wrote 240 video packets (`end` is exclusive), first and last packet md5 equal to the planned clip. It trims one stream only (audio untouched) and does not stop reading, so keep a loose `-to` — [Changelog](https://raw.githubusercontent.com/FFmpeg/FFmpeg/master/Changelog); options from `ffmpeg -h bsf=trim`.

### Inferences
- [I] Overlap cost is 2 s x bitrate: 25 MB at 100 Mb/s (0.26% of a 9.8 GB clip). Clip count = ceil((F - L) / (L - overlap_bytes)) + 1, so a 50 GB file needs 6 clips; balanced mode gives about 8.4 GB each, which avoids a tiny last clip and adds headroom.
- [I] Use limit 9,800,000,000 bytes (decimal), not 9.9 GB: 10 GiB is 10,737,418,240 bytes, so decimal 9.9 GB would still leave 837 MB, but 9.8 GB leaves 937 MB for a wrong overhead guess or an unexpectedly large moov.
- [I] Fail closed: if the planner reports "budget below overlap + one GOP" (long-GOP or very high-bitrate material), do not shrink the overlap silently; flag the file.

### Gaps
- [U] Real iPhone GOP length and bitrate, real moov size for 100k+ samples with ctts, and ffprobe listing time for a 50 GB file on a Mac SSD (I expect it to be read-bandwidth bound).

## 3. Overlap semantics, manifest, exact reconstitution, verification

### Takeaway
Define the next clip's start as the last keyframe with PTS at or before (previous clip's decodable end minus 2 s). Measured overlap is 2.000 s on closed-GOP and all-intra material and 2.933 s on the 1 s open-GOP source (one GOP of leading pictures is added); a tight budget degrades it to a whole GOP. A set can be rebuilt with bit-identical video and audio packets and zero timestamp offset by a two-pass concat join, and checked by per-packet md5, coverage counts and decoded-frame md5 across seams.

### Cited Findings
- [V] concat demuxer: `outpoint` is compared with packet DTS and is exclusive, for all streams; entry duration precedence is `duration` directive, then outpoint minus inpoint, then file duration; `inpoint` seeks in the input — [concatdec.c at n9.1](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/libavformat/concatdec.c), [demuxers.texi](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/doc/demuxers.texi).
- [V] Two-pass join (A and B on both builds; D and E3 on 6.1.1): for each seam key packet K (the first source packet not taken from clip i), the video list gives clip i an `outpoint` = DTS of K in clip i's own timeline (floored to a microsecond, exclusive) and clip i+1 an `inpoint` = DTS of K in its own timeline, plus a `duration` = distance between seam PTS; a separate audio list uses `outpoint` = DTS of the first audio packet of clip i+1 as seen in clip i, which lies up to one AAC packet (about 21 ms) before K; then `ffmpeg -i video.mov -i audio.mov -map 0:v -map 1:a -c copy`. Result: 2400/2400 video packets identical, dts/pts offset 0, 1876/1876 audio packets identical, none missing or duplicated, decoded-frame md5 sequence identical for all 2400 frames (including RASL pictures at seams), no ffmpeg warnings.
- [V] Single-pass join (one concat list, one outpoint): video identical but a constant offset of -323 ticks (6.1.1) or -328 (n9.1) and one duplicated AAC packet per seam (4 on A, 8 on B), none lost. A single outpoint cannot be exact for both streams because audio starts at the last packet at or before the key DTS.
- [V] Verification procedure that passed on every plan:
  1. Packet identity: `ffmpeg -i CLIP -map 0:v:0 -c copy -f framemd5 -` (per-packet size and md5; the `#tb` header gives the time base) compared with the same listing of the source at the planned index: all packets equal, `dts - src_dts` and `pts - src_pts` constant, same for audio.
  2. Coverage: union of clip ranges covers 100% of source packets (A: 480 packets covered twice, 0 uncovered).
  3. Decode identity: `ffmpeg -i CLIP -f framemd5 -fps_mode passthrough -` converted to seconds with `#tb`; every decodable frame equals the source frame at that PTS; A 240/240 per clip; B 236/240 (4 RASL not decodable at clip start) with none missing for PTS at or after the keyframe; D 146/146.
  4. Join check: two-pass join as above, then packet and decode md5 against the source.
  5. Size: file size at or below the limit; `ffprobe` opens the file; duration within a frame of the plan.
- [V] Per-clip hashing: `sha256sum` ran at 1.4-1.5 GB/s in the container (4.98 GB in 3.25 s, cache-warm).

### Inferences
- [I] Three levels of "lossless" should be named in the manifest: L1 packet identity (verified here), L2 decoded-frame identity (verified), L3 byte-identical original file. ffmpeg cannot give L3: container bytes, mebx tracks, edit lists and boxes are rewritten. If L3 matters, store the original's non-sample bytes (ftyp, moov, any free or unlisted data) and the SHA-256 of the whole original in a sidecar, keep the original in iCloud, or fall back to plain `split -b` archive parts.
- [I] Sidecar manifest (JSON, kept locally and also embedded as a tag such as `-metadata comment="clipset=<uuid> part=2/6"` so it survives loss of the file):

```json
{ "schema": "clipset/1", "set_id": "<uuid>",
  "source": { "name": "IMG_1234.MOV", "bytes": 53687091200, "sha256": "...", "container": "mov",
              "video": {"codec":"hevc","tag":"hvc1","timescale":600,"packets":432000,"keyframes":7200},
              "audio": [{"codec":"aac","packets":0}], "duration_s": 7200.0,
              "creation_time": "...Z", "creationdate": "2026-05-01T10:00:00+0200", "dropped_streams": ["mebx:2"] },
  "tool": {"ffmpeg":"n9.1","planner":"1"},
  "params": {"limit_bytes": 9800000000, "overlap_s": 2.0, "overhead": {"fixed":16384,"video":32,"audio":12,"key":4}},
  "clips": [ { "n":1, "of":6, "name":"IMG_1234_p01of06.MOV", "bytes":0, "sha256":"...",
               "src_v_first":0, "src_v_end":55406, "ss_s":0.0, "to_s":1846.866667,
               "dts_shift_ticks":0, "pts_shift_ticks":0, "overlap_prev_s":null, "overlap_prev_packets":null,
               "packets_v":55406, "packets_a":86618, "v_packet_md5_chain":"...", "a_packet_md5_chain":"...",
               "join": {"in_dts":0, "out_dts":0}, "creation_time":"...Z", "creationdate":"..." } ] }
```
  Fields needed to rebuild without the source: clip order, source packet ranges, per-clip shift in ticks, join in/out DTS per stream, md5 chain per stream, set id and total count.
- [I] "Absolute-timestamp trim" (cut by timestamps, not packets) is workable because the clip-to-source shift is constant per clip; the manifest should hold it in ticks of the stream time base, not seconds.

### Gaps
- [U] Gapless playlist playback across clip seams in Ente, Photos or QuickTime was not testable.

## 4. HDR, Dolby Vision, spatial video and Cinematic under stream copy; ffmpeg versions; AVFoundation

### Takeaway
HLG/BT.2020 `colr`, `mdcv` and `clli` survive ffmpeg copy on both builds, and the in-band DV RPU data travels inside the copied packets. The DV configuration box (`dvvC`) is never written to MOV by any ffmpeg through n9.1 and to MP4 only with `-strict unofficial`; the `amve` ambient-viewing box is dropped by 6.1.1 and kept by n9.1 (support arrived in 7.0). Apple's note says DV 8.4 needs `dvvC` and `amve`, so ffmpeg clips of DV 8.4 iPhone files are valid HLG HEVC but lose the DV signalling, and spatial, Cinematic and mebx data are not preserved or not tested.

### Cited Findings
- [V] Apple TN3145: DV 8.4 requires sample entry `hvc1`, Main10, a `dvvC` box, `colr` (primaries 9, transfer 18, matrix 9) and an `amve` box; iPhone 12 and later captures include `amve`; dropping `amve` during transcoding makes video look too bright; DV 8.4 arrived with iOS 14 / macOS 11; first published 2023-03-07, revised 2023-12-12 — [TN3145](https://developer.apple.com/documentation/technotes/tn3145-hdr-video-metadata).
- [V] Apple's 2021 PDF: iPhone 12 DV is profile 8 with cross-compatibility ID 4 (HLG), HEVC 10-bit, camera output is QuickTime `.mov`; AVAssetExportSession HEVC presets keep the source's DV 8.4; H.264 presets convert to SDR; per-frame DV metadata is discarded when an AVVideoComposition is used — [Apple PDF](https://developer.apple.com/av-foundation/Incorporating-HDR-video-with-Dolby-Vision-into-your-apps.pdf).
- [V] n9.1 writer: box named `dvcC` for profile 7 or lower, `dvvC` for 8-10, `dvwC` above 10, written only for MP4 output when `-strict` is unofficial or lower (otherwise warning "Not writing 'dvcC'/'dvvC' box. Requires -strict unofficial."); `amve` is written for MOV and MP4 when ambient side data exists — [movenc.c at n9.1](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/libavformat/movenc.c); reader handles `amve`, `dvcC/dvvC`, `vexu`, `hfov`, `lhvC` — [mov.c](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/libavformat/mov.c).
- [V] Box experiment: a clip of A with injected sample-entry boxes `dvvC` (profile 8, level 9, rpu 1, bl 1, compat id 4), `amve`, `mdcv`, `clli` (ffprobe read the DOVI record, mastering display and light level), cut with `-ss 10 -i X -t 3 -map 0:v:0 -map 0:a? -c copy -tag:v hvc1 -map_metadata 0 -movflags +use_metadata_tags [-strict unofficial] -f mov|mp4`; the same with a `dvcC` source:

| Output | 6.1.1 | n9.1 |
|---|---|---|
| MOV | `dvvC` and `amve` dropped; `colr` nclc, `mdcv`, `clli`, `pasp`, `fiel` kept | `dvvC` dropped; `amve` kept; rest kept |
| MOV + `-strict unofficial` | same as MOV | same as MOV (`dvvC` still not written) |
| MP4 | `dvvC` dropped, `amve` dropped | `dvvC` dropped with the warning above; `amve` kept; `colr` becomes nclx |
| MP4 + `-strict unofficial` | `dvvC` written (also from a `dvcC` source), `amve` dropped | `dvvC` written, `amve` kept |

- [V] Changelog: 7.0 added "Ambient Viewing Environment metadata in MP4/ISOBMFF" and HDR10 passthrough with libx265; 7.1 MV-HEVC decoding and MP4/MOV cropping metadata; 8.0 ProRes RAW decoder; 8.1 ProRes Vulkan; 9.0 a bitstream filter that splits Dolby Vision multi-layer HEVC; 9.1 the `trim` filter. Release tags, commit dates: n6.1.1 2023-12-30, n7.1 2024-09-29, n8.0 2025-08-22, n8.1 2026-03-16, n9.0 2026-08-03, n9.1 2026-11-19 — [Changelog](https://raw.githubusercontent.com/FFmpeg/FFmpeg/master/Changelog), tags read with `git ls-remote` on the [FFmpeg repository](https://github.com/FFmpeg/FFmpeg). A LosslessCut source comment notes that ffmpeg 8.1 and later rejects a negative `-t` — [useFfmpegOperations.ts](https://github.com/mifi/lossless-cut/blob/717376c/src/renderer/src/hooks/useFfmpegOperations.ts).
- [V] Spatial video, source reading only: n9.1 reads `vexu`/`hfov` and `lhvC` (multilayer disposition) and writes `lhvC` for multilayer streams and `vexu`/`hfov` from stereo 3D data (MOV: "Apple vexu eyes only"; MP4 needs `-strict unofficial`) — [movenc.c](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/libavformat/movenc.c), [muxers.texi](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/doc/muxers.texi).
- [V] AVFoundation documentation: `AVAssetExportPresetPassthrough` is "export the asset in its current format, unless otherwise prohibited" ([page](https://developer.apple.com/documentation/avfoundation/avassetexportpresetpassthrough)); `AVAssetExportSession.fileLengthLimit` is the length the output "must not exceed", and `estimateOutputFileLength` and `estimateMaximumDuration` exist ([page](https://developer.apple.com/documentation/avfoundation/avassetexportsession/filelengthlimit)); `timeRange` is documented without any statement about passthrough or sync samples ([page](https://developer.apple.com/documentation/avfoundation/avassetexportsession/timerange)). For `AVAssetWriterInput`, a nil `outputSettings` passes buffers through unaltered, unrestricted only for QuickTime `.mov` output; other file types need a non-nil `sourceFormatHint` ([page](https://developer.apple.com/documentation/avfoundation/avassetwriterinput/init(mediatype:outputsettings:)), [hint page](https://developer.apple.com/documentation/avfoundation/avassetwriterinput/init(mediatype:outputsettings:sourceformathint:))); `AVAssetReaderTrackOutput` with nil `outputSettings` vends samples "in their storage format" ([page](https://developer.apple.com/documentation/avfoundation/avassetreadertrackoutput/init(track:outputsettings:))). The fetch tool relayed these pages through a summarizer, so wording is paraphrase.
- [A] Apple Developer Forums report imprecise or keyframe-snapped trims with passthrough exports ([thread 130409](https://developer.apple.com/forums/thread/130409), [thread 739067](https://developer.apple.com/forums/thread/739067)); not re-opened.
- [V] GPAC source defines boxes for `mebx`, `amve` and `dvvC` (searched the checked-out tree at commit 2d66883) — [GPAC repository](https://github.com/gpac/gpac/tree/2d66883); not executed.

### Inferences
- [I] For DV 8.4 iPhone MOV files, ffmpeg gives HLG-compatible HEVC (the base layer plays everywhere) but without `dvvC`: Apple devices may treat the clip as plain HLG, and with ffmpeg below 7.0 also lose `amve` (over-bright rendering risk per TN3145). With n9.1 the `amve` loss is gone; the `dvvC` loss remains. Whether that matters depends on whether anyone will play clips on Apple devices as Dolby Vision; for an Ente archive the in-packet RPU data is preserved.
- [I] Passthrough via `AVAssetReader` (nil output settings) plus `AVAssetWriter` (nil output settings or format hint from the track) would carry the source's format description, including `dvvC` and `amve`, because the samples and their format description are handed over unaltered; the planner could still come from ffprobe and the writer could cut at planned sample indices. Pros: Apple-native, preserves DV signalling and mebx tracks that ffmpeg cannot; cons: needs Mac code, sync-sample and edit-list behavior for time-range reads is undocumented in the fetched pages, forum reports of snapped trims, and no way to test it here. Use it as the fallback for files whose probe shows `dvvC`/spatial/mebx, and cross-check with a box dump.
- [I] Always dump boxes of one clip per source class (MediaInfo or the equivalent) before a large run; fail the batch if the hdr-relevant boxes of the clip differ from the source's.

### Gaps
- [U] Cinematic-mode structure (depth/disparity tracks, edit data) and whether ffmpeg's explicit mapping drops it: no source found before the search budget ran out; mebx and extra tracks are dropped by `-map 0:v:0 -map 0:a?` by design.
- [U] Real spatial (MV-HEVC) iPhone MOV copy fidelity; Dolby ISOBMFF specification text (not retrieved); whether real iPhone DV files carry `dvvC` as TN3145 says or `dvcC` (a forum snippet, page not opened, suggested `dvcC`).
- [U] AVFoundation passthrough trimming behavior was not documented in any page I could open, and was not run.
- [U] Whether Apple devices treat HLG HEVC without `dvvC` or `amve` as acceptable (brightness) was not testable.

## 5. Container and I/O at 10-60 GB

### Takeaway
Write MOV: it keeps mdta keys, tmcd and ProRes, and ffmpeg switches to a 64-bit `mdat` header and `co64` automatically once a clip passes 4 GiB (verified on a 4.6 GB clip). `+faststart` costs one extra full rewrite and does not change the byte count, so it can be left to the final step or skipped. A killed writer leaves an unreadable file (no moov), which is easy to detect.

### Cited Findings
- [V] n9.1 muxer: `mov_write_mdat_size` rewrites the placeholder into a 64-bit header when the mdat grows past 32 bits; `co64_required` triggers when the last chunk offset plus data offset exceeds UINT32_MAX; MOV reserves `wide`, MP4 reserves `free` — [movenc.c](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/libavformat/movenc.c). `faststart` is a "second pass moving the index (moov atom) to the beginning ... can take a while" — [muxers.texi](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/doc/muxers.texi).
- [V] 4.6 GB test, `ffmpeg -ss 0 -i BIG.mov -to <cut> -map 0:v:0 -map 0:a? -c copy -map_metadata 0 -movflags +use_metadata_tags -f mov clip.mov` on the 4.98 GB ProRes MOV: first 36 bytes are `ftyp` (20 bytes) then `00 00 00 01 'mdat'` plus the 64-bit size 4,596,920,021 (the `wide` slot is consumed); moov 1,691,311 bytes at the end (55,406 video and 86,618 audio packets); both tracks use `co64`. The 386 MB second clip keeps `wide`, a 32-bit mdat and `stco`. File size 4,598,611,352 = ftyp 20 + mdat 4,596,920,021 + moov 1,691,311.
- [V] Same cut with `-movflags +use_metadata_tags+faststart`: moov at offset 20, mdat after it, identical file size, `co64` kept, 7.84 s against 4.92 s (+2.9 s, one rewrite of 4.6 GB) in the container.
- [V] MOV against MP4 for source A: sizes within 127 B of each other (headers 36 against 44 B, moov 127 B smaller in MP4); `+faststart` bytes identical to non-faststart for the small clips. MP4 cannot hold ProRes here; MP4 writes `nclx` colr.
- [V] Crash test: SIGKILL of a 600 MB copy 0.25 s after start left `ftyp + wide + mdat` with no moov; `ffprobe` reported "moov atom not found / Invalid data found when processing input". A completed file always has a moov, so "ffprobe opens it and packet counts match the plan" detects partial output.
- [V] Throughput in the container (virtual disk, cache-warm; not representative of a Mac): copy MOV to MOV 608 MB in 0.84 s (about 725 MB/s); the 4.6 GB clip in 4.92 s (about 0.93 GB/s); `sha256sum` 1.4-1.5 GB/s; framemd5 copy pass 608 MB in 1.46 s; plan load plus planning of 19,200 video packets 0.56 s; verification pass over a 4.98 GB source and its clips 20 s.

### Inferences
- [I] Scaling to 50 GB at the container's rates: cut about 1 min, faststart +30 s, SHA-256 about 35 s, packet md5 pass about 2 min. Mac SSD and iCloud-cache numbers are unknown; the job is read-bandwidth bound, with SHA-256 and md5 CPU-bound on top.
- [I] Atomic-write recipe: write to `NAME.part` in the same directory, run the packet-range check and `ffprobe`, hash the file by re-reading it, `fsync` the file (on macOS `F_FULLFSYNC`, to bypass the drive cache), rename to the final name, `fsync` the directory, then record the hash in the manifest. Never hash from a stream while writing.
- [I] Peak local space per file is the source plus one clip (two if the next clip is cut while the previous uploads); faststart is believed to work in place (not confirmed in source).

### Gaps
- [U] Real Mac sequential speeds, iCloud-cache read behavior, `F_FULLFSYNC` cost; faststart behavior when free space is tight; co64 plus faststart at 10 GB (tested only at 4.6 GB).

## 6. Gallery apps: duration, thumbnails, HDR, capture time; per-clip metadata, names, sidecar

### Takeaway
Ente derives a video's capture time from `com.apple.quicktime.creationdate` (with its UTC offset), else `creation_time`, so each clip should carry its own start-shifted creationdate; otherwise all clips of a set share one timestamp. Ente thumbnails come from an ffmpeg frame at 1 s with HDR tone mapping, which works from a clip that starts at its first keyframe; the size cap is enforced by the server (HTTP 413), not a client constant. Immich reads dates with exiftool and transcodes HDR video when its policy is "required".

### Cited Findings
- [V] Ente metadata: `ffmpeg -i IN -c copy -map_metadata 0 -f ffmetadata OUT`; parse `com.apple.quicktime.creationdate` first (with offset), else `creation_time`; location from `com.apple.quicktime.location.ISO6709` or `location`; thumbnail `-i IN -ss 00:00:01 -vframes 1 -vf scale=-2:'min(720,trunc(ih/2)*2)'`, with zscale and tonemap (hable) for HDR input and a fallback at 0 s — [ffmpeg/index.ts at d8ba126 (2026-12-12)](https://github.com/ente-io/ente/blob/d8ba126/web/packages/gallery/services/ffmpeg/index.ts).
- [V] Ente upload: creation time priority is Takeout JSON `creationTime`, else the parsed video date, else a filename epoch or earliest filesystem time; "File too large" is mapped from HTTP 413 — [upload-service.ts](https://github.com/ente-io/ente/blob/d8ba126/web/packages/gallery/services/upload/upload-service.ts).
- [V] Immich date tag order: SubSecDateTimeOriginal, SubSecCreateDate, DateTimeOriginal, CreationDate, CreateDate, MediaCreateDate, DateTimeCreated, GPSDateTime, DateTimeUTC, SonyDateTime2, SourceImageCreateTime; time zone from the exiftool zone, or UTC if the raw value ends in Z or +00:00 — [metadata.service.ts at faaed44](https://github.com/immich-app/immich/blob/faaed44/server/src/services/metadata.service.ts). Transcode policy "required" transcodes when the video is HDR, not yuv420p, or the codec is not accepted — [system-settings.md](https://github.com/immich-app/immich/blob/faaed44/docs/docs/administration/system-settings.md).
- [V] Per-clip override on both builds: `-metadata creation_time=2026-01-02T03:04:21Z -metadata com.apple.quicktime.creationdate=2026-01-02T04:04:21+0100` set mvhd/tkhd/mdhd created times and the mdta key.
- [V] n9.1 gotcha: a clip written by ffmpeg with `+use_metadata_tags` stores `creation_time` in both mvhd and an mdta key; n9.1's reader appends duplicate keys with ";" so ffprobe shows `2026-01-02T03:04:21.000000Z;2026-01-02T03:04:21Z`; any n9.1 pass over such a clip logs "Failed to parse creation_time ..." and writes mvhd created=0 unless `-metadata creation_time=` is given again, while the Apple keys survive — [mov.c lines about `itunes_metadata` appends](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/libavformat/mov.c), run with `ffmpeg -i clip -c copy -map 0 -map_metadata 0 -movflags +use_metadata_tags out.mov`.

### Inferences
- [I] Clip metadata recipe: `creation_time` = source UTC capture time + clip start offset, `com.apple.quicktime.creationdate` = same instant with the source's local UTC offset; keep location keys; always pass these explicitly on every ffmpeg pass (also the join). Ente reads creationdate first, so the duplicate `creation_time` quirk does not hurt it.
- [I] Clip names: `<stem>_pNNofMM.<ext>` with the source's extension (e.g. `IMG_1234_p02of06.MOV`), set id and ranges in the manifest, not the name. Each clip appears as a separate video with its own duration (about 13 min at 100 Mb/s for 9.8 GB); only the start offset and the overlap tell a viewer where it sits.

### Gaps
- [U] Apple Photos' capture-date precedence and rendering for imported videos (one ExifTool-forum snippet, not opened, said QuickTime CreationDate needs an offset); browser and player handling of CRA-start HEVC clips; Ente playback of multi-GB HEVC HLG in browsers (not tested).

## 7. Prior art and alternative tools

### Takeaway
No tool does size-bounded, overlapping, keyframe-aware, metadata-preserving splitting of iPhone MOV in one step. ffmpeg's `-fs` and segment muxer lack the overlap and size guarantees; MP4Box has size-based splitting with keyframe handling but the HDR boxes and mebx support were not run; LosslessCut shows the common ffmpeg pattern and its known pitfalls. The planner plus ffmpeg stream copy used here is the tested path.

### Cited Findings
- [V] ffmpeg segment muxer (`-f segment -segment_times 16,18,20 -segment_format mov -reset_timestamps 1` on B): cut exactly at keyframe packets in decode order (src[0:956), [956:1076), [1076:1196), [1196:2400)), no overlap option — [segment.c at n9.1](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/libavformat/segment.c), [formats.texi](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/doc/formats.texi).
- [V] MP4Box (GPAC) split modes from `mp4box.c`: `-split`, `-splitr`/RAP, `-splits` (maximum size in KB with M/G suffix), `-splitx` (start moved to the closest RAP, end as requested), `-splitz` (consecutive ranges share their boundary; start at or after the RAP, end moved to the frame before a RAP), `-splitg`, `-splitf` (inserts edits for exact ranges); needs at most one non-RAP track; output pattern like `-out split$num%04d$.mp4` — [mp4box.c at 2d66883](https://github.com/gpac/gpac/blob/2d66883/applications/mp4box/mp4box.c). Not installed or run here.
- [V] LosslessCut (HEAD 717376c, 2026-12-10): uses `-ss` before `-i` plus `-t`, `-avoid_negative_ts` only when the cut start matters, with a comment that removing `make_zero` otherwise avoids a blank first frame in QuickLook; `-itsoffset` compensation for Matroska B-frames; `-map_metadata 0`; `-movflags use_metadata_tags` when preserving MOV data; `-map 0 -ignore_unknown`; experimental smart cut (re-encodes only cut point to next keyframe, then concatenates) — [useFfmpegOperations.ts](https://github.com/mifi/lossless-cut/blob/717376c/src/renderer/src/hooks/useFfmpegOperations.ts); troubleshooting notes cuts "normally (but not always)" round to a keyframe and smart cut "does not work for all files" — [troubleshooting.md](https://github.com/mifi/lossless-cut/blob/717376c/docs/troubleshooting.md); setting the `hvc1` tag is a feature — [features.md](https://github.com/mifi/lossless-cut/blob/717376c/docs/features.md).
- [A] Public scripts for "split by size" use keyframes plus bisection and state that results are approximate, e.g. [gist](https://gist.github.com/arpruss/067db7bb41a792c0ed2f870f94036fa1); a Subler issue reports remuxing strips Dolby Vision ([issue 611](https://github.com/SublerApp/Subler/issues/611)); neither page was opened.
- [V] Cautionary list from tests: `-fs` overshoots and cuts mid-boundary; `-copyts` yields empty or offset output; `make_zero` adds an empty edit; `-map 0` breaks on mebx; ffmpeg copy loses `media_rate` edits and the DV config box (always in MOV; in MP4 without `-strict unofficial`); mvhd creation time can be lost on a second pass in n9.1.

### Inferences
- [I] mkvmerge (`--split size:`) and Matroska output are not suitable: Matroska does not carry QuickTime mdta keys, tmcd, display-matrix semantics or Apple boxes the same way (documentation unreachable, so unverified); use MOV.
- [I] Recommended command pattern, per clip, tested on both builds:

```
ffmpeg -nostdin -v error -ss <PTS(a), 6 decimals> -i SRC [-to <(DTS(b-1)+DTS(b))/2 - PTS(a), 6 decimals>] \
  -map 0:v:0 -map 0:a? -c copy -tag:v hvc1 -map_metadata 0 -movflags +use_metadata_tags \
  -metadata creation_time=<UTC> -metadata com.apple.quicktime.creationdate=<local with offset> -f mov NAME.part
```
  then: check packet range equals the plan and size at or below the limit, hash, `fsync`, rename, append to the manifest. Refuse and flag a source when `ffprobe` shows extra video tracks, a non-AAC/PCM/ALAC audio codec, a DOVI configuration record (side data), spatial layers or a mebx track the user cares about; send those to the AVFoundation path.
- [I] Order of work for confidence: (1) run the planner dry, (2) cut one clip of each source class and compare boxes, (3) full verification and a two-pass join on the first real file, (4) then batch.

### Gaps
- [U] mkvmerge split semantics (docs unreachable); MP4Box behavior on iPhone HLG/DV files and mebx (not run); LosslessCut issue history for iPhone files (not searched); other prior art (a Python splitter and a blog post seen only as snippets).

## Synthesis: shortest safe procedure
1. Probe streams and one packet listing; refuse unsupported streams (list in section 7).
2. Plan with limit 9.8e9, overlap 2 s, the overhead constants above, balanced last clip; fail closed on budget errors.
3. Cut with the section 7 pattern; verify packet range, size, `ffprobe`.
4. Seal: hash, `fsync`, rename, write the manifest (section 3) before upload.
5. After upload confirmation delete the local clip; keep the manifest.
6. On the first file of each class, run the two-pass concat rebuild and compare packet and decode md5 with the source.
