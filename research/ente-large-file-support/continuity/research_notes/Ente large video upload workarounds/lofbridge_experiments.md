# Experiments run while building the splitter (lofbridge)

Labels: **[V]** verified here by a run you can repeat (`python3 -m pytest -q` in `lofbridge/`, or the command shown);
**[I]** inference; **[U]** unknown until tested on real hardware. All media is synthetic: 10-bit HEVC (HLG, BT.2020),
B-frames, 2 s groups of pictures, AAC audio, Apple-style metadata keys, made with ffmpeg 6.1.1 and libx265. No real
iPhone file, Dolby Vision file, Mac or Ente server was available.

## 1. What a keyframe cut keeps and loses

- [V] A stream-copy cut (`-ss` before `-i`, `-t`, `-c copy`) starting on a keyframe keeps every video packet
  byte-identical to the source's packet at that position (compared with ffmpeg's `framemd5` muxer).
- [V] The written clip is the estimate from the packet listing plus about 18 bytes per packet of container index. The
  planner adds 24 bytes per packet, so plans over-estimate slightly.
- [V] Without `-movflags +use_metadata_tags`, ffmpeg 6.1 drops `com.apple.quicktime.creationdate` and
  `com.apple.quicktime.location.ISO6709`. With it they survive.
- [V] ffmpeg strips the container `creation_time` on a stream copy unless it is set explicitly, so every clip is given
  one. Clip *k* gets the source time plus the clip's start, so a timeline sorts the clips in order.
- [V] The first clip's audio may start slightly before the seam (about 0.1 s); seam checks therefore allow one audio
  packet of difference.

## 2. Overlap, verification and exact reconstruction

- [V] Counting packets cannot tell a clip cut one group of pictures late from the right clip: both hold the same number
  of packets. Comparing the sizes of the first and last 64 video packets of the owned range does.
- [V] A naive concat of the clips with `outpoint` at the seam duplicates 2 video and about 4 audio packets per seam.
  The exact join (video cut by decode time at the midpoint just before the next keyframe packet, the other streams cut
  at the owned length, each kind concatenated, then muxed with the first clip's metadata) reproduces **all 1,440 video
  and all 2,814 audio packets** of the closed-GOP test file. `lofbridge join --compare SOURCE` proves it.
- [V] Open-GOP video, which is how iPhone HEVC is built (keyframes are CRA pictures whose leading pictures follow in
  decode order and precede in display order, so a clip that starts there carries pictures it cannot decode): the same
  split, verification and join pass, and `join --compare` reports that every packet equals the source. The overlap keeps
  those pictures decodable in the earlier clip. A clip's own packets are the ones in a presentation-time range, not a
  prefix of its packet list.
- [V] Verification also catches a clip that lost HDR colour tags, its rotation or its HDR10 static metadata.
  Extra signalling that ffmpeg is known to drop (the Dolby Vision box, the ambient viewing box) is recorded as a note
  in the manifest by default, or blocks the clip when the owner asks (`verify.on_signalling_loss`). [V] by unit tests
  on synthetic facts; the box experiments themselves come from the splitting research note.

## 3. Do the tests really guard the safety rules?

- [V] 51 deliberate faults ("mutants") were injected one at a time into a copy of the library: purge before
  confirmation, trust without confirmation, delete the original, drop the metadata flag, disable the verifier's
  checks, drop the overlap, break the disk guard, ignore the stop file, and others. The first run left **8 of 36**
  undetected (the verifier's anchors and count, the size cap, the quarantine on an integrity mismatch, the retry
  limit, the join's size check). Tests were added for each. A second set of 9 mutants found 2 more gaps (the state
  transition tables) and one redundant line of code that no test can tell apart, which was dropped from the set. Five
  more mutants guard the Dolby Vision policy and the stream mapping. All 51 are now caught
  (`python3 kit/mutation_check.py`, under a minute).

## 4. The Ente patch check

- [V] The two patches in this pack apply cleanly to Ente at commit `2179381` (the commit the ingestion note pins). The
  server's `go vet` and the new file-size test pass (`bash kit/check_fork_patches.sh <checkout>`, about 47 s). The web
  file carries the new limit.

## 5. Still unknown

- [U] Behaviour on a real iPhone original: the exact boxes, audio codec and keyframe structure.
- [U] Whether the Ente desktop app streams a 9.8 GB clip, or only does so for an account with the `internalUser` flag.
- [U] Whether a PhotoKit export of a 20 GB original leaves a second copy in the Photos library.
- [U] Mac behaviour: LaunchAgent access to the local network, privacy prompts, power settings on a locked machine.
- [U] The coding model that will finish the last two small packages was never run; the build loop is tested with a
  stand-in agent.
