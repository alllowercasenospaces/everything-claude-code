# Failure modes: FMEA, STPA and pre-mortem

As of 2026-12-11. Scales run 1 to 10. Severity (S): 10 means silent data loss or exposure. Occurrence (O): 10 means near certain in household use. Detectability (D): 10 means no detection before harm. RPN = S x O x D. Every score is an [I] expert estimate; none is measured. Evidence labels in the last column describe the cause, not the score.

## 1. FMEA

| ID | Failure mode | Effect | Cause | S | O | D | RPN | Control (existing or proposed) | Tests | Cause evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| FM-001 | Server rejects object of 10 GiB or more | R10 fails outright | MaxFileSize constant 10 GiB (file.go:76) | 8 | 10 | 1 | 80 | Patch 0001 sets 194 GiB; unit test T-001 | T-001, T-100 | V |
| FM-002 | Client and server size gates disagree at the boundary | Client accepts, server rejects (or the reverse); user sees a late failure after hashing and encrypting | Web gate uses plaintext >=; mobile and server use encrypted > and <= (upload-service.ts:529, file_uploader.dart:955, file.go:88) | 5 | 6 | 4 | 120 | Server-advertised cap (ADR-0002); T-004 boundary matrix | T-001, T-004 | V |
| FM-003 | Part count exceeds 10,000 | HTTP 400 at URL issuance; or object cannot be committed | Object above 195.3125 GiB, or part size below 20 MiB, or multipart disabled (single PUT 5 GiB) | 7 | 3 | 2 | 42 | Cap at 194 GiB; test at 9,933 and 10,001 parts | T-002, T-003, T-020 | V |
| FM-004 | Presigned URL expires before the transfer ends | Part PUT returns 403; client reissues URLs and resumes | 7 d validity; sustained rate below 2.755 Mbps for 194 GiB | 5 | 3 | 3 | 45 | Resume path regenerates URLs (multipart.dart:170-250); T-008 | T-008, T-031 | V |
| FM-005 | Server aborts the multipart upload at 14 d | NoSuchUpload on Complete; upload restarts from zero | temp_objects expiry 2 x 7 d (object_cleanup.go:222-228); backend lifecycle rule shorter than museum's | 7 | 2 | 4 | 56 | Align backend rule to at least 14 d; T-007, T-023 | T-007, T-023, T-033 | V |
| FM-006 | Client lock sweep lets a second process re-upload the same file | Duplicate 50 GB upload; double space and bandwidth | Locks older than 4 h are released at init (file_uploader.dart:127-130) | 6 | 5 | 6 | 180 | Raise the sweep age above the maximum upload time; heartbeat on the lock | T-012, T-044 | V |
| FM-007 | iCloud original download restarts or runs twice | 50 GB re-downloaded; hours lost; temp space doubles | 15 s timeout then second originFile call, first call not cancelled (upload_data.dart:197-203) | 7 | 6 | 7 | 294 | Spike E0-S3; single awaited fetch with progress | T-041, T-042 | V |
| FM-008 | Device storage fills during copy or encrypt | Upload fails after hours of work; other apps affected | No device free-disk pre-check; need 2 x size plus iCloud staging | 7 | 7 | 5 | 245 | Pre-check at queue time (free >= 2.1 x size); user guidance | T-041, T-047, T-012 | V |
| FM-009 | iOS suspends the app; backup stalls | 50 GB needs 5.56 h at 20 Mbps of foreground time; backup appears stuck | No silent push (push.go needs FCM); BG tasks short; user swipes app away | 6 | 9 | 7 | 378 | Per-device last-sync alert; foreground guidance; keep-awake option | T-043, T-044, T-087 | I |
| FM-010 | Transient part failure is not retried | Part loop aborts; relies on resume | Retry only on HTTP 520 (multipart.dart:367-373) | 4 | 6 | 3 | 72 | Retry with backoff on connection reset and 5xx | T-031, T-032 | V |
| FM-011 | Complete retry loop with NoSuchUpload | Endless retry after server abort (issue #14455 class) | Retry of CompleteMultipartUpload after abort; upstream fix PR #15249 [A] | 6 | 3 | 5 | 90 | Idempotency rule; regression test | T-033 | A |
| FM-012 | Finished upload is discarded and restarted | 50 GB re-encrypted and re-uploaded | Any DioException during commit discards state (multipart.dart:17-27); ciphertext temp file missing | 8 | 4 | 5 | 160 | Commit retry that checks HeadObject first | T-033, T-044 | V |
| FM-013 | Backend fails multipart conformance | Uploads fail above N parts or corrupt silently | Backend part cap, ETag, Content-MD5 or CORS differences | 8 | 5 | 3 | 120 | Conformance suite per backend before selection | T-020, T-021, T-022, T-023 | A |
| FM-014 | Presigned host or signature mismatch | SignatureDoesNotMatch; OBJECT_SIZE_FETCH_FAILED | Proxy rewrite, split-horizon DNS, HTTP/2 (#10501, #10616), localhost endpoint | 6 | 6 | 3 | 108 | Define supported topologies; test each | T-024, T-034 | A |
| FM-015 | Proxy buffers or limits large bodies | 413, 504 or disk fill on proxy | client_max_body_size, request buffering, read timeouts | 6 | 5 | 3 | 90 | Proxy profile in runbook; T-024 | T-024 | A |
| FM-016 | Server-side copy fails above 5 GiB | Copy to another account or collection fails | Single CopyObject (file_copy.go:215-222); AWS cap 5 GiB [A] | 5 | 4 | 5 | 100 | Test per backend; multipart copy if needed | T-009 | V |
| FM-017 | Replication exhausts museum host disk | Replication loops; host disk full | Replication downloads to local disk and needs size + 2 GiB (replication3.go:268) | 6 | 2 | 4 | 48 | Keep replication off; or size scratch disk to 196 GiB | T-010 | V |
| FM-018 | Quota check refuses valid upload or admits overrun | Upload rejected at 50 GB; or pool overrun | usage + size > limit + 50 MiB; family and member caps (usage.go:200-233) | 5 | 5 | 3 | 75 | Quota matrix test | T-006 | V |
| FM-019 | One family account fills the pool | All users blocked | Raised cap allows 194 GiB objects; no per-day cap | 7 | 4 | 5 | 140 | Member storage limit; dataset quota; alert | T-006, T-083, T-094 | I |
| FM-020 | Snapshots and versions hold deleted blocks | Pool reaches 80 percent while data is deleted | Snapshot retention 30 d + queue 45 d + trash 30 d = 105 d | 6 | 6 | 4 | 144 | Retention policy; pool alert at 70 percent | T-011, T-082, T-083 | I |
| FM-021 | Deleted large objects keep space for 45 d or more | Owner expects space back | DeleteObjectQueue 45 d (queue.go:21) | 4 | 8 | 3 | 96 | Document; admin purge runbook | T-011 | V |
| FM-022 | Database and objects disagree after restore | Playback fails for some files | Backup order; no periodic consistency check | 9 | 4 | 6 | 216 | Order runbook; consistency script | T-080, T-081 | U |
| FM-023 | Owner cannot recover (lost recovery key or untested DR) | All data unreadable | Key custody; no rehearsal | 10 | 3 | 8 | 240 | Drill every 6 months; two key holders | T-071, T-081 | A |
| FM-024 | Download needs about 2 x disk on the viewing device | Download or playback fails on phone | Encrypted and decrypted files coexist during decrypt, and the decrypted file and its cache copy coexist at the end (decrypt.dart:251, file.dart:343-350); chunks already delete as they join (manager.dart:407-411) | 5 | 7 | 5 | 175 | Pre-check at 2.1 x the file size; lower the video-cache object limit | T-062 | V, I |
| FM-025 | Playback never starts for large originals | Video downloaded and decrypted but player stays black | Android #14457 for 3.24 GB and 5.12 GB [A]; iOS unknown | 8 | 6 | 6 | 288 | Spike E0-S3; native player path; external player fallback | T-060, T-061 | A |
| FM-026 | HDR lost in playback or export | SDR or tone-mapped output | Derivative is SDR (hable tone map); wrong player path | 7 | 5 | 5 | 175 | Play original path; HDR oracle | T-060, T-063 | V |
| FM-027 | Web or desktop crashes on huge file | Tab or app crash | ffmpeg-wasm loads whole file; Electron near 4 GB | 5 | 8 | 2 | 80 | Client class table: 50 GB uses iOS or desktop native | T-052, T-053 | V |
| FM-028 | Memory pressure kills the app | Upload restarts from last part | jetsam on iOS during hash, encrypt or MD5 | 6 | 4 | 6 | 144 | Memory profile; chunk buffers | T-046 | U |
| FM-029 | Locked device blocks temp file access | Upload stops at lock | File protection class Complete | 5 | 3 | 6 | 90 | Verify class; use UntilFirstUnlock | T-045 | U |
| FM-030 | Thermal or Low Power Mode pauses transfer | Slow or paused upload | OS throttling | 3 | 6 | 4 | 72 | User guidance; progress display | T-043 | U |
| FM-031 | Uploaded bytes differ from the original | Edited rendition stored; R11 violated | asset.originFile semantics in photo_manager 3.11.0 | 9 | 4 | 8 | 288 | Per-subtype hash oracle | T-048, T-072 | U |
| FM-032 | Live Photo round trip breaks | Pair split or hash mismatch | Zip packaging; export as two files | 6 | 4 | 4 | 96 | Round-trip test | T-049, T-054 | V |
| FM-033 | iOS build expires or cannot be signed | App stops launching | Free account 7 d; profile renewal lapse; own bundle ID | 8 | 5 | 3 | 120 | Paid program; renewal calendar | T-050 | A |
| FM-034 | Android distribution cannot be verified | Unverified or lost updates | Signing key custody; channel choice | 7 | 3 | 5 | 105 | Offline signing key; provenance | T-051, T-096 | I |
| FM-035 | Client contacts vendor hosts | Metadata leak; offline LAN failure | Update check, model download, maps, music, payments (EVIDENCE.md section 6) | 6 | 9 | 3 | 162 | Packet capture gate; patch endpoints | T-090, T-092 | V |
| FM-036 | Crash reports leave the LAN | Stack traces and metadata sent to vendor Sentry | Default true (super_logging.dart:528) | 6 | 9 | 2 | 108 | Patch 0002; T-091 | T-091 | V |
| FM-037 | AGPL section 13 source offer missing | Licence breach | Modified network service | 5 | 4 | 6 | 120 | Source link in docs | T-095 | A |
| FM-038 | Trademark or branding conflict | Takedown or confusion | Ente name, logo and bundle ID | 4 | 3 | 4 | 48 | Rename and rebrand | T-095 | A |
| FM-039 | Fork drifts from upstream | Security patches missed; rebase pain | Long-lived branch; API flag drift | 7 | 6 | 5 | 210 | Rebase policy; version matrix | T-086, T-096 | I |
| FM-040 | Scrub or resilver overruns or pool above 80 percent | Degraded performance; risk of second failure | Pool size 20 TB or more | 7 | 4 | 4 | 112 | Maintenance window; alerts | T-082, T-083, T-087 | I |
| FM-041 | Hash plus encrypt wall-clock too long | Backups never finish on a busy phone | At least 3 reads and 2 writes of the file | 4 | 7 | 4 | 112 | Measure; single-pass design proposal | T-047 | I |
| FM-042 | URL issuance for 9,933 parts times out or response is too large | Upload cannot start | Per-part signing loop (file.go:1230-1260); 4 to 6 MB JSON [U] | 5 | 3 | 3 | 45 | Measure signing time and size | T-003 | I |
| FM-043 | Clock skew invalidates signatures | 403 RequestTimeTooSkewed | Device or NAS clock off by more than 15 min [A] | 4 | 3 | 4 | 48 | NTP on NAS | T-008 | A |
| FM-044 | Shared viewer cannot fetch a 50 GB video | Viewer on mobile data fails or pays | Link downloads full ciphertext | 4 | 5 | 3 | 60 | Role guidance; Wi-Fi only | T-064 | I |
| FM-045 | Admin API abused to flip flags or quota | Quota or cap bypass | Admin endpoint reachable | 7 | 2 | 4 | 56 | LAN-only; token custody | T-094 | V |
| FM-046 | VPN flap during a part | Part restarts from its start; 20 MiB wasted | Part PUT has no retry except 520; no send timeout | 3 | 7 | 3 | 63 | Resume test at 60 s, 600 s, 3600 s | T-031 | I |
| FM-047 | Server or object store restarts mid-upload | Parts fail; resume needed | Maintenance, power loss | 4 | 5 | 3 | 60 | Resume test; UPS | T-032 | I |
| FM-048 | Dedup mismatch creates duplicates or skips a distinct file | Duplicate 50 GB or lost edit | Whole-file BLAKE2b; Live Photo and edit handling | 5 | 4 | 6 | 120 | Dedup matrix | T-047, T-049 | V |
| FM-049 | Free-up-space removes the only copy | Data loss | Local deletion before server verification | 10 | 3 | 6 | 180 | Verify-then-delete rule; HeadObject check | T-100, T-011 | I |
| FM-050 | Video cache evicts or bloats | 50 GB re-download or full disk | 50 objects, 3 d stale period, no byte cap (video_cache_manager.dart:6-8) | 4 | 5 | 5 | 100 | Lower the object limit or delete after playback; measure the real behavior | T-060, T-062 | V, I |
| FM-051 | ML indexing of long videos burns battery or leaks | Heat and battery drain | Frame sampling cost scales with duration [U] | 3 | 5 | 5 | 75 | Cap indexing length | T-065 | U |
| FM-052 | Client rejects the TLS certificate | No connection on LAN or VPN | Private CA not installed; expiry | 6 | 4 | 2 | 48 | Trust store test; expiry monitor | T-025 | A |
| FM-053 | Secretstream integrity fails at high chunk counts | Undecryptable file | Counter or nonce handling at 49,664 chunks [U] | 9 | 1 | 7 | 63 | Cross-client decrypt at 194 GiB | T-070 | U |
| FM-054 | Bucket migration changes ETags | Museum or client mismatch | rclone re-uploads with new multipart ETags [A] | 4 | 3 | 5 | 60 | Verify museum uses size only | T-084 | A |
| FM-055 | Upgrade or migration fails and cannot roll back | Downtime; data risk | Schema migration on large tables; image version drift | 7 | 3 | 4 | 84 | Rollback rehearsal | T-085 | I |
| FM-056 | Oversized, failed or skipped item is missing from the completeness report | Owner retires iCloud copy while a 50 GB video never reached the server | Failure reasons shown per item only in the client UI; no server-side inventory | 9 | 4 | 6 | 216 | Reconciliation test and exportable list before iCloud retirement | T-104, T-100 | I |
| FM-057 | Metadata extraction fails or misdates a huge video | Wrong capture time or lost GPS on the 50 GB file | ffprobe and EXIF extraction on 50 GB sources; Apple-only metadata not embedded | 5 | 4 | 6 | 120 | Metadata diff in the export oracle | T-105 | U |
| FM-058 | Uploading device cannot be identified | R23 unmet; cannot trace a bad upload to a phone | Server stores the client package per upload grant, not a device ID per file (file.go:400,451,1157) | 4 | 7 | 5 | 140 | Open question Q-07; per-device label | T-106 | V |

### 1.1 Twelve highest RPN

| Rank | ID | Failure mode | S x O x D = RPN |
|---|---|---|---|
| 1 | FM-009 | iOS suspends the app; backup stalls | 6 x 9 x 7 = 378 |
| 2 | FM-007 | iCloud original download restarts or runs twice | 7 x 6 x 7 = 294 |
| 3 | FM-025 | Playback never starts for large originals | 8 x 6 x 6 = 288 |
| 4 | FM-031 | Uploaded bytes differ from the original | 9 x 4 x 8 = 288 |
| 5 | FM-008 | Device storage fills during copy or encrypt | 7 x 7 x 5 = 245 |
| 6 | FM-023 | Owner cannot recover (lost recovery key or untested DR) | 10 x 3 x 8 = 240 |
| 7 | FM-022 | Database and objects disagree after restore | 9 x 4 x 6 = 216 |
| 8 | FM-056 | Oversized, failed or skipped item is missing from the completeness report | 9 x 4 x 6 = 216 |
| 9 | FM-039 | Fork drifts from upstream | 7 x 6 x 5 = 210 |
| 10 | FM-006 | Client lock sweep lets a second process re-upload the same file | 6 x 5 x 6 = 180 |
| 11 | FM-049 | Free-up-space removes the only copy | 10 x 3 x 6 = 180 |
| 12 | FM-024 | Download needs about 2 x disk on the viewing device | 5 x 7 x 5 = 175 |

FM-026 (HDR lost in playback or export) also scores 7 x 5 x 5 = 175 and ties with rank 12.

Arithmetic example: FM-009 has S = 6, O = 9, D = 7, so RPN = 6 x 9 x 7 = 378.

## 2. STPA: unsafe control actions

Controllers: the upload controller (`FileUploader` plus `MultiPartUploader`, CP-07) and the download controller (`DownloadManager`, CP-08). Control actions and their unsafe forms use the four STPA types: not provided, provided, wrong timing or order, stopped too soon or applied too long.

### 2.1 Upload controller

| UCA | Control action | Type | Unsafe context | Hazard | Linked FM |
|---|---|---|---|---|---|
| UCA-U1 | Start upload | Provided | Device free storage below 2 x file size | Storage exhaustion after hours | FM-008 |
| UCA-U2 | Start upload | Provided | Lock held by another process older than 4 h | Duplicate upload | FM-006 |
| UCA-U3 | Request multipart URLs | Provided | Estimated encrypted size above server cap | Late rejection after hash and encrypt | FM-002 |
| UCA-U4 | Request multipart URLs | Not provided | Resume path with expired URLs and no retry | Upload stalls forever | FM-004 |
| UCA-U5 | Fetch iCloud original | Provided | A second fetch starts while the first still runs | Double download and temp space | FM-007 |
| UCA-U6 | Put part | Too soon | Part PUT before the previous ETag is saved | Lost part status after a crash | FM-012 |
| UCA-U7 | Put part | Not provided | Transient reset (not HTTP 520) | Loop exit, user sees failure | FM-010 |
| UCA-U8 | Complete multipart | Provided | Server already aborted the upload | NoSuchUpload retry loop | FM-011 |
| UCA-U9 | Complete multipart | Wrong order | File row created before Complete confirmed | Row without object | FM-022 |
| UCA-U10 | Discard multipart state | Provided | DioException during commit although object exists | 50 GB re-upload | FM-012 |
| UCA-U11 | Delete local temp file | Too soon | Before server HeadObject confirms size | No resume possible | FM-012 |
| UCA-U12 | Free up space (delete local asset) | Provided | Server copy not verified | Only copy lost | FM-049 |
| UCA-U13 | Stop upload | Too soon | App swiped away or suspended | Silent stall | FM-009 |
| UCA-U14 | Hash file | Provided | File changed during hash | Wrong dedup identity | FM-048 |
| UCA-U15 | Upload edited rendition | Provided | Edited asset | Original lost | FM-031 |

### 2.2 Download controller

| UCA | Control action | Type | Unsafe context | Hazard | Linked FM |
|---|---|---|---|---|---|
| UCA-D1 | Start download | Provided | Free storage below 2 x file size | Storage exhaustion during decrypt or cache insertion | FM-024 |
| UCA-D2 | Fetch chunk | Not provided | Resume skipped after interruption | Truncated file | FM-024 |
| UCA-D3 | Combine chunks | Wrong order | Chunk missing or unvalidated | Corrupt ciphertext | FM-053 |
| UCA-D4 | Decrypt | Provided | Wrong key or header | Garbage plaintext, no hash check | FM-053 |
| UCA-D5 | Open player | Provided | Derivative chosen for an HDR source | HDR lost | FM-026 |
| UCA-D6 | Open player | Not provided | Decrypt done but player never starts | Black screen | FM-025 |
| UCA-D7 | Evict cache | Provided | 50 GB file evicted while playing | Re-download | FM-050 |
| UCA-D8 | Export file | Provided | No hash verification | Silent corruption | FM-032 |
| UCA-D9 | Delete chunk files | Too late | After combine and decrypt (stock code deletes each chunk as it joins, manager.dart:407-411) | 3 x disk use if a fork changes that order | FM-024 |

## 3. Pre-mortem

Scenario: it is mid-2027 and the effort has failed. Each row names one cause. There are 32 rows.

| ID | Way the project fails | Linked FM |
|---|---|---|
| PM-01 | The iOS app could not finish a 50 GB upload because the phone slept, and the owner never noticed a 3-week-old stalled backup. | FM-009 |
| PM-02 | The iCloud download restarted from zero twice, so the first real import took four days. | FM-007 |
| PM-03 | The phone ran out of space at 90 percent of the copy because no pre-check existed. | FM-008 |
| PM-04 | The patched web gate accepted a file that the server rejected at the boundary. | FM-002 |
| PM-05 | A 194 GiB file needed 9,933 parts and the chosen S3 backend capped at 1,000 parts. | FM-013 |
| PM-06 | A reverse proxy buffered every 20 MiB part to disk and timed out. | FM-015 |
| PM-07 | Presigned URLs carried an internal host name and failed from the VPN. | FM-014 |
| PM-08 | A multipart upload sat for 15 days after a trip and the server aborted it. | FM-005 |
| PM-09 | The 4 h lock sweep let the background process upload the same 50 GB twice. | FM-006 |
| PM-10 | HDR videos played as SDR because the player used the tone-mapped derivative. | FM-026 |
| PM-11 | Large originals downloaded and decrypted but never started in the player. | FM-025 |
| PM-12 | The owner lost the recovery key and the DR rehearsal never happened. | FM-023 |
| PM-13 | The database restore was older than the object snapshot and 3 percent of files returned errors. | FM-022 |
| PM-14 | A family member deleted 2 TB, but the NAS pool stayed full for 105 days. | FM-020 |
| PM-15 | A teenager's 194 GiB screen recording filled the pool. | FM-019 |
| PM-16 | The iOS profile expired during a family holiday and nobody could back up. | FM-033 |
| PM-17 | The signing key for the Android build lived in CI and leaked or vanished. | FM-034 |
| PM-18 | A packet capture showed the client still contacted ente.com for model downloads and update checks. | FM-035 |
| PM-19 | Crash reports with file names went to a vendor Sentry. | FM-036 |
| PM-20 | Upstream changed the upload API and the fork could not rebase for six months. | FM-039 |
| PM-21 | Upstream maintainers declined the proposal and the fork became the only path. | FM-039 |
| PM-22 | The AGPL source offer was never published and a contributor complained. | FM-037 |
| PM-23 | A scrub on the 20 TB pool took 28 hours and uploads timed out during it. | FM-040 |
| PM-24 | The backend upgrade changed multipart ETag handling and the migration broke clients. | FM-054 |
| PM-25 | Exported originals did not match hashes because the edited rendition had been uploaded. | FM-031 |
| PM-26 | Live Photos came back as two files and the owner could not re-import them as one asset. | FM-032 |
| PM-27 | The desktop app crashed at 4 GB during the weekly watch-folder import. | FM-027 |
| PM-28 | A CopyObject of a 50 GB shared item failed and left a temp object forever. | FM-016 |
| PM-29 | The TrueNAS app upgrade failed and the rollback lost the Postgres volume mapping. | FM-055 |
| PM-30 | The owner chose a backend whose multipart ETag form made rclone migration re-upload 20 TB. | FM-054 |
| PM-31 | A VPN flap loop caused 20 MiB parts to restart for hours and the upload never finished at 2 Mbps. | FM-046 |
| PM-32 | The time budget ran out because spike E0-S3 needed a 50 GB iCloud asset the owner could not spare. | none (project risk) |
