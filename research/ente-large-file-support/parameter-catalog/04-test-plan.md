# Test plan

As of 2026-12-11. 69 test cases. Identifiers are grouped by area and run from T-001 to T-106; they are not contiguous. No test in this plan has run: every status is "not run" unless a section says otherwise. Section 7 lists the fixture recipes that did run during this catalog work.

## 1. Tiers

| Tier | Size | When | Contents |
|---|---|---|---|
| Smoke | fewer than 12 cases | every commit | tests marked smoke plus T-101 |
| Gate | fewer than 60 interaction rows plus the gate tests | every release candidate | tests marked gate; pairwise rows PW-01 to PW-58 in `fixtures/pairwise-gate.csv` (see `02-factor-interactions.md`) |
| Soak | long-running | before acceptance and quarterly | tests marked soak, T-103 |

## 2. Entry and exit criteria

| Stage | Entry | Exit |
|---|---|---|
| Spike E0 | catalog published; devices and a TrueNAS box available | U-01 to U-12 answered with evidence or re-planned |
| Gate G1 | patches 0001 and 0002 build; smoke green | no vendor host in T-090 capture; T-001 to T-005 green |
| Gate G2 | backend chosen by T-020 results | T-003, T-020 to T-025 green on the chosen topology |
| Gate G3 | iOS build installs (T-050) | T-040 to T-049 green or waived with owner signature |
| Acceptance | G1 to G3 green | T-100 passes all eight R33 clauses with evidence attached |

## 3. Environments

| Code | Environment | Notes |
|---|---|---|
| E-UNIT | Go test and Dart or TypeScript unit runners | CI; no devices |
| E-S3 | Object-store lab with each candidate backend (Garage, RustFS, SeaweedFS, Silo, MinIO) | Docker on any host |
| E-NAS | TrueNAS box with Custom App YAML, Postgres, museum fork, chosen backend | the production target or an equal clone |
| E-IOS | iPhone and iPad with Optimized Storage, own signed build | needs Apple Developer Program |
| E-AND | Android phone and a GrapheneOS phone without Play Services | |
| E-DESK | macOS and Linux desktop apps and Rust CLI | |
| E-WEB | Current browser | |
| E-NET | Network shaping (netem or router rules) and a WireGuard tunnel | |
| E-CI | Container build pipeline | |
| E-PAPER | Document or source audit; no running system | |

## 4. Fixtures

| ID | Fixture | Source | Recipe |
|---|---|---|---|
| F-01 | Size ladder objects for server and object-store tests | generated locally; random bytes | `fixtures/size-ladder.sh` |
| F-02 | HLG 10-bit HEVC videos at 1, 10, 50 and 100 GB | ffmpeg | `fixtures/video-recipes.md` section 1 |
| F-03 | HDR10 (PQ) HEVC videos at the same sizes | ffmpeg | `fixtures/video-recipes.md` section 2 |
| F-04 | Dolby Vision profile 8.4 videos | ffmpeg plus dovi_tool | `fixtures/video-recipes.md` section 3 |
| F-05 | Live Photo pair (HEIC plus MOV with matching content identifier) | real device capture | `fixtures/video-recipes.md` section 5 |
| F-06 | Edited photo and edited video assets | real device | owner-captured |
| F-07 | ProRAW and cinematic clips | real device | owner-captured |
| F-08 | iCloud-only 50 GB HDR video on an Optimized-Storage iPhone | real iCloud library | owner-supplied; no synthetic substitute exists |
| F-09 | 1,000 small files plus one 50 GB file in a watch folder | scripts | `fixtures/size-ladder.sh` mode `mixed` |

## 5. Oracles and observability

Generic oracles apply to every upload test: (1) client reports completion; (2) museum file row exists with `fileSize` equal to the encrypted size computed by `estimate(n)`; (3) `HeadObject` size equals that value; (4) a download then decrypt yields a plaintext whose SHA-256 and BLAKE2b equal the fixture manifest (`fixtures/verify.sh`). Observability points: museum request log, museum Prometheus metrics, client logs (grep strings quoted in the table), backend logs, `zpool iostat`, `zfs list`, packet capture.

## 6. Test table

| ID | Title | Tier | Environment | Fixtures | Oracle (what proves pass) | Observability | Requirements | Failure modes |
|---|---|---|---|---|---|---|---|---|
| T-001 | Size gate ladder: isFileSizeAllowed at every ladder value from 0 to 200 GiB | smoke | E-UNIT | none (integers) | Accepts <= MaxFileSize, rejects MaxFileSize+1; no DB call at or below the limit | go test output; extends patch tests TestIsFileSizeAllowedLargeFiles | R10 | FM-001, FM-002 |
| T-002 | Part count and part length bounds: ValidateMultipartPartLength and calculateMultipartPartCount at 15 MiB, 16 MiB, 5 MiB parts, 9,933, 10,000 and 10,001 parts | smoke | E-UNIT | none | 400 outside bounds; part count equals ceil(len/part) | go test output | R10 | FM-003 |
| T-003 | Issue 9,933 presigned part URLs: response bytes, signing time, client parse time | gate | E-S3,E-IOS | F-01 (declared contentLength only) | Response under 8 MB; museum latency under 5 s; client builds the URL list; count equals ceil(contentLength/partLength) | museum request log duration; client log 'Multipart URL count mismatch' absent | R10 | FM-003, FM-042 |
| T-004 | Three-gate agreement: mobile estimate, web plaintext gate and server gate at each ladder value | gate | E-UNIT,E-WEB,E-IOS | F-01 | All three clients and the server give the same accept or reject, except where DL-05 documents the plaintext/encrypted basis difference | table of decisions per value | R10 | FM-002 |
| T-005 | Integer width audit for sizes above 2^31, 2^32 and 2^53 in Go, Postgres, Dart and JS | smoke | E-UNIT,E-WEB | F-01 | No overflow or truncation; DB round-trips 200 GiB; JS exact below 2^53 | unit and SQL results | R10 | FM-001 |
| T-006 | Quota matrix: free quota, exact quota, quota minus 1 B, member limit, bonus, no-limit admin setting | gate | E-NAS | F-01 | Upload of 50 GB admitted iff usage + size <= limit + 50 MiB | museum log ErrStorageLimitExceeded | R09, R22 | FM-018, FM-019 |
| T-007 | Temp-object expiry: pause an upload for 13 d and 15 d (clock-shifted museum) | soak | E-NAS | F-01 (50 GB) | At 13 d resume succeeds; at 15 d client restarts cleanly with no data loss or loop | cleanup log; client log | R14 | FM-005 |
| T-008 | Presigned URL validity and clock skew: use URL at 6 d 23 h, 7 d + 1 min; skew +/-5, 15, 60 min | gate | E-S3 | F-01 | Expired URL gives 403 and client reissues; skew above 15 min gives RequestTimeTooSkewed | S3 error codes | R14 | FM-004, FM-043 |
| T-009 | CopyObject above 5 GiB per backend: copy a 6 GiB, 20 GiB and 50 GB object via /files/copy | gate | E-S3 | F-01 (random objects) | Copy succeeds or fails with a documented error; no partial object left | museum log 'failed to copy' | R22, R26 | FM-016 |
| T-010 | Replication off and on: temp disk use for a 50 GB and 194 GiB object | gate | E-NAS | F-01 | Off: no local copy. On: needs size + 2 GiB; failure is clean | museum disk metric | R27 | FM-017 |
| T-011 | Deletion of a 50 GB file: trash, queue, ZFS reclaim with and without snapshot | soak | E-NAS | F-01 | Space returns after the 45 d queue (and the 30 d trash wait unless the trash is emptied) plus snapshot expiry; no orphan object | zfs list; queue table | R24, R29 | FM-020, FM-021, FM-049 |
| T-012 | Concurrency and guards: two 50 GB uploads at once; lock sweep at 4 h; pending upload guard | gate | E-IOS,E-NAS | F-01 | No duplicate object; disk need equals 4 x size; guard counts grants | client lock log; S3 object count | R14, R16 | FM-006, FM-008 |
| T-020 | Backend conformance: 10,000-part upload, 5 MiB parts, Content-MD5, ETag form, CORS, path-style, per backend | gate | E-S3 | F-01 | Backend completes 10,000 parts; rejects wrong MD5; returns ETag header; CORS preflight passes | backend and curl output | R01, R10 | FM-013 |
| T-021 | Part edge cases: 5 GiB single part, 5 MiB minimum, 16 MiB object, 5 GiB + 1 B | gate | E-S3 | F-01 | Matches server bounds and backend limits | S3 error codes | R10 | FM-013, FM-003 |
| T-022 | CompleteMultipartUpload latency with 9,933 parts per backend | gate | E-S3 | F-01 | Completes under the proxy timeout; no 504 | backend timing | R10 | FM-013 |
| T-023 | Abandoned multipart cleanup: kill client at part 100; observe backend and museum cleanup at 14 d | soak | E-S3,E-NAS | F-01 | Incomplete upload aborted; no leaked space | backend list-multipart-uploads | R14, R28 | FM-005, FM-013 |
| T-024 | Topology matrix: direct LAN, Caddy, nginx, HTTP/1.1 and HTTP/2, split-horizon DNS, VPN | gate | E-NAS,E-NET | F-01 (1 GiB and 50 GB) | Part PUT and ranged GET succeed through each supported topology; unsupported ones fail with a documented error | proxy and S3 logs | R08 | FM-014, FM-015 |
| T-025 | TLS trust: private CA and public CA on iOS, Android, desktop, web; certificate near expiry | gate | E-IOS,E-AND,E-DESK,E-WEB | none | Handshake succeeds; expiry alert fires 14 d before | client TLS logs | R07, R08 | FM-052 |
| T-030 | Throughput ladder at 5, 20, 100 and 1000 Mbps with 0, 1 and 5 percent loss | gate | E-NET,E-IOS | F-01 (5 GB sample extrapolated) | Measured throughput recorded; extrapolated time for 50 GB and 194 GiB compared to the table in 01-system-model.md section 8 | client progress log | R08, R14 | FM-004, FM-046 |
| T-031 | VPN flap during a part: drop the tunnel for 60 s, 600 s, 3600 s | gate | E-NET,E-IOS | F-01 (5 GB) | Upload resumes at the next unfinished part; no part re-sent beyond the interrupted one; final hash matches | client log 'Resuming multipart upload' | R08, R14 | FM-046, FM-010 |
| T-032 | Restart museum, object store and NAS (power cut) mid-upload | gate | E-NAS,E-IOS | F-01 (5 GB) | Upload resumes; object committed once; no orphan | museum and backend logs | R14, R27 | FM-047 |
| T-033 | CompleteMultipartUpload retry: duplicate Complete, Complete after abort, Complete with lost response | gate | E-S3,E-IOS | F-01 | No loop; either commit once or restart cleanly; regression for #14455 | client log; backend log | R14 | FM-011, FM-012 |
| T-034 | Roaming between Wi-Fi, VPN and cellular mid-upload; DNS change | gate | E-IOS,E-NET | F-01 (5 GB) | Upload continues or resumes; no SignatureDoesNotMatch | client log | R08, R14 | FM-014 |
| T-040 | Stock iOS client with internalUser flag uploads 15 and 20 GiB to a self-hosted server (spike E0-S2) | gate | E-IOS,E-NAS | F-01 (15 GiB, 20 GiB) | Upload completes and plays; flag side effects recorded | client and museum logs | R10, R18 | FM-001, FM-045 |
| T-041 | Optimized-Storage iPhone, iCloud-only 50 GB video: download, temp space, free-space failure (spike E0-S3) | gate | E-IOS | F-08 | Upload completes or fails with a clear storage error; peak temp bytes recorded | device storage graph; client log | R13, R18, R33 | FM-007, FM-008 |
| T-042 | iCloud download interruption: airplane mode at 30 percent; observe resume versus restart and double fetch | gate | E-IOS | F-08 | Resume fraction recorded; only one PhotoKit request active | Instruments or client log | R13, R14 | FM-007 |
| T-043 | Foreground 50 GB upload: auto-lock on and off, charger, Low Power Mode, thermal state, 6 h run | soak | E-IOS | F-08 or F-02 (50 GB) | Completes within the foreground budget; pause causes recorded | progress log; thermal log | R14, R18 | FM-009, FM-030 |
| T-044 | Kill, reboot and swipe-away at 10, 50 and 90 percent; free space between sessions | gate | E-IOS | F-02 (10 GB) | Resume from last completed part; MultiPartFileMissingError path restarts cleanly | client log 'Resuming multipart upload ... parts uploaded' | R14 | FM-006, FM-009, FM-012 |
| T-045 | Locked-device behavior: lock the phone at each upload stage | gate | E-IOS | F-02 (10 GB) | No data-protection error; upload pauses or continues as documented | NSFileReadNoPermissionError absent | R14, R18 | FM-029 |
| T-046 | Memory profile during hash, encrypt and MD5 of 50 GB; entitlement on and off | gate | E-IOS | F-02 (50 GB) | Peak RSS bounded; no jetsam event | Xcode memory graph | R18 | FM-028 |
| T-047 | Pass count and wall-clock per stage (copy, hash, encrypt, upload) on each device class | gate | E-IOS,E-AND | F-02 (10 GB, 50 GB) | Table of stage durations; reads and writes counted | client log timestamps; iostat | R14, R16 | FM-041, FM-048 |
| T-048 | Which bytes upload: edited photo, edited video, ProRAW, cinematic, burst, slow motion | gate | E-IOS | F-06,F-07 | Uploaded SHA-256 equals the original resource, not the edited rendition (or the gap is documented) | export hash vs PhotoKit original resource | R11, R12, R31 | FM-031 |
| T-049 | Live Photo round trip: upload, view, export, re-import | gate | E-IOS,E-DESK | F-05 | Both components present; exported pair hashes equal originals; re-import deduplicates | CLI export log; hash list | R12, R16, R33 | FM-032, FM-048 |
| T-050 | iOS build, sign, install and renew; profile expiry behavior; own bundle ID and App Groups (spike E0-S5) | gate | E-IOS | none | App installs on family devices and relaunches after renewal | Xcode and device logs | R18, R29 | FM-033 |
| T-051 | Android and GrapheneOS: build without Play Services, background upload, 50 GB, verified update channel | gate | E-AND | F-02 (50 GB) | Upload completes in background; APK signature verifies | apksigner output; client log | R19 | FM-034 |
| T-052 | Desktop 50 GB: native ffmpeg metadata, memory peak, watch-folder import of 1,000 files plus one 50 GB file | gate | E-DESK | F-09 | No crash; memory bounded; import resumes | desktop log; memory graph | R20 | FM-027 |
| T-053 | Web client class limits: 1, 4, 10 and 50 GB through the browser; ffmpeg-wasm memory | gate | E-WEB | F-02 | Failure modes recorded; documented rule: files above the web limit use desktop or iOS | browser console | R20 | FM-027 |
| T-054 | CLI export of 50 GB and Live Photo with hash verification | gate | E-DESK | F-02,F-05 | CLI exits 0; exported hash equals original | CLI log | R11, R26 | FM-032 |
| T-060 | Play original at 3, 5, 10 and 50 GB on iOS with HLG, HDR10 and Dolby Vision 8.4 clips on a compatible display (spike E0-S3) | gate | E-IOS | F-02,F-03,F-04 | Player starts; HDR indicator shows; decoded stream matches ffprobe color metadata | screen recording; ffprobe | R10, R11, R21, R33 | FM-025, FM-026, FM-050 |
| T-061 | Android Play original at 3.24, 5.12 and 10 GB: root cause of #14457 | gate | E-AND | F-02 | Root cause named; fix or workaround recorded | logcat | R10, R19 | FM-025 |
| T-062 | Download disk peak and resume: 50 GB download interrupted at 50 percent | gate | E-IOS,E-AND | F-02 (50 GB) | Peak disk recorded; resume re-fetches only failed chunks | df samples; download log | R10, R26 | FM-024, FM-050 |
| T-063 | Manual 'Create stream' on a 50 GB HDR video: time, tone map, upload of derivative | soak | E-IOS | F-02 | Derivative is SDR; time recorded; original stays separate | video_preview_service log | R21 | FM-026 |
| T-064 | Shared-album viewer opens a 50 GB video on Wi-Fi and on cellular; link download | gate | E-IOS,E-WEB | F-02 | Viewer role cannot modify; bandwidth recorded | access log | R22 | FM-044 |
| T-065 | ML and face indexing on a 1 h video: frames sampled, CPU and battery | gate | E-IOS | F-02 | Indexing cap documented; no network call to vendor | ML log; packet capture | R06 | FM-051 |
| T-070 | Cross-client decrypt: mobile encrypts 194 GiB-class object, web, desktop and CLI decrypt; chunk counter at 49,664 | soak | E-IOS,E-DESK | F-01 (194 GiB sparse-derived ciphertext) | Plaintext hash equal on all clients | hash list | R03, R11 | FM-053 |
| T-071 | Fresh-install recovery with the recovery key on the patched build (U-11) | gate | E-IOS,E-NAS | F-02 (10 GB) | Login with recovery key; file list and 10 GB video decrypt and match hash | client log | R04, R27, R33 | FM-023 |
| T-072 | Byte-exact export: SHA-256 and BLAKE2b of original equal exported file for every media type | gate | E-DESK | F-02,F-03,F-04,F-05 | All hashes equal; ffprobe metadata identical | hash manifest | R11, R26, R33 | FM-031, FM-053 |
| T-080 | Backup and restore order: Postgres dump before or after object snapshot; consistency check | gate | E-NAS | F-01 | Check reports zero missing objects after documented order; fails when order is reversed | consistency script | R27 | FM-022 |
| T-081 | Disaster-recovery rehearsal: new NAS, restore DB and objects, owner-held keys, new phone login | gate | E-NAS,E-IOS | F-02 (10 GB) | Library lists and a 10 GB video plays; time recorded | runbook timings | R27, R33 | FM-022, FM-023 |
| T-082 | ZFS tuning: recordsize 128 KiB vs 1 MiB, compression, snapshot growth, scrub duration on a 50 GB object set | gate | E-NAS | F-01 | Recommended settings justified by throughput and used space | zpool iostat; zfs get | R09, R25 | FM-020, FM-040 |
| T-083 | Pool exhaustion drill: fill to 70, 80, 90 percent; alert behavior; one 194 GiB upload at 85 percent | gate | E-NAS | F-01 | Alert fires at 70 percent; upload fails cleanly at ENOSPC | alert log | R09, R28 | FM-019, FM-040 |
| T-084 | Storage migration: zfs send/receive and rclone bucket copy; museum and clients keep working | gate | E-NAS | F-01 | No client rehash or re-upload; HeadObject size check passes | museum log | R25 | FM-054 |
| T-085 | Upgrade and rollback of the museum fork, backend and TrueNAS app with a 50 GB object present | gate | E-NAS | F-01 | Rollback leaves data readable | version report | R29 | FM-055 |
| T-086 | Compatibility matrix: stock client vs fork server; fork client vs stock server; old client vs new server | gate | E-IOS,E-AND,E-NAS | none | Documented working pairs; no 410 or 426 surprises | HTTP status log | R29 | FM-039 |
| T-087 | Monitoring SLIs: upload success ratio, last-sync age per device, pool use, S3 error rate | gate | E-NAS | none | Each SLI is observable and alerts fire in a drill | dashboard | R28 | FM-009, FM-040 |
| T-090 | First-run packet capture: every host contacted by iOS, Android, desktop and web clients | smoke | E-IOS,E-AND,E-DESK,E-WEB | none | Only the household server and object store are contacted; capture attached | pcap host list | R06, R07 | FM-035, FM-036 |
| T-091 | Crash reporting default off; setting persists; no sentry host contacted | smoke | E-IOS,E-AND | none | Default false; toggle works | pcap; unit test | R07 | FM-036 |
| T-092 | Update-check endpoint removed or redirected in the independent flavor | smoke | E-AND | none | No request to ente.com release-info | pcap | R07, R19 | FM-035 |
| T-093 | Second-account access denial: another family account requests the 50 GB object key and the file ID | gate | E-NAS,E-IOS | F-02 | Denied by museum and unusable without the key | HTTP 403 or ciphertext only | R03, R22, R33 | FM-045 |
| T-094 | Abuse cases: family account uploads 194 GiB; admin API reachable from VPN; share link bandwidth | gate | E-NAS | F-01 | Member limit and dataset quota stop the upload; admin API denied outside the allowed network | museum and proxy logs | R08, R22, R28 | FM-019, FM-045 |
| T-095 | Licence and branding audit: AGPL section 13 source offer; string and asset scan for Ente marks | smoke | E-PAPER | none | Source link present; no Ente logo or name in fork UI | audit checklist | R02 | FM-037, FM-038 |
| T-096 | Supply chain: SBOM, pinned toolchain, reproducible build, signature and provenance; upstream rebase dry run | gate | E-PAPER,E-CI | none | SLSA L2 evidence; rebase conflict count recorded | CI attestation | R19, R29 | FM-034, FM-039 |
| T-100 | R33 acceptance: 50 GB+ HDR iCloud video, interrupted transfer, HDR playback, export hash, Live Photo, second-account denial, offline LAN, fresh-install recovery | gate | E-IOS,E-NAS,E-DESK | F-08,F-05 | All eight R33 clauses pass with attached evidence | evidence bundle | R10, R11, R13, R14, R33 | FM-001, FM-049 |
| T-101 | Smoke tier run: T-001, T-002, T-005, T-090, T-091, T-092, T-095 and a 1 GiB end-to-end upload | smoke | E-UNIT,E-NAS | F-01 (1 GiB) | All pass in under 30 min | CI report | R10 | FM-001 |
| T-102 | Gate tier run: every test marked G, once per release candidate | gate | all | all | All pass or have a signed waiver | gate report | R10, R33 | all |
| T-103 | Soak tier: 72 h of concurrent uploads, downloads and scrubs; resource trend | soak | E-NAS,E-IOS | F-01,F-02 | No leak of memory, descriptors or space; no failed commit | metrics | R09, R28 | FM-017, FM-040 |
| T-104 | Inventory reconciliation: PhotoKit asset list (IDs, sizes, hashes) versus museum file list, including skipped, failed, duplicate and oversized items | gate | E-IOS,E-NAS | F-08,F-09 | Every source asset is stored, or appears in a skipped, duplicate, unsupported or failed list with a reason; a 194 GiB + 1 asset lands in 'too large', not silently missing | client upload status screen; export of the list | R15, R16 | FM-056 |
| T-105 | Metadata round trip on large videos: capture time, time zone, GPS, orientation, camera model, filename, caption; ffprobe cost on a 50 GB file | gate | E-IOS,E-DESK | F-02,F-03,F-08 | Metadata after export equals metadata before; ffprobe on the source finishes without reading the whole file | client log; ffprobe diff | R17 | FM-057 |
| T-106 | Device attribution: which phone uploaded each item, independent of EXIF camera | gate | E-IOS,E-AND,E-NAS | F-02 | Server or client shows uploader device per item, or the gap is recorded as an open question | DB query; UI | R23 | FM-058 |

## 7. Fixture recipes that ran

See `fixtures/README.md` for the run log. Status values: ran, not run.

## 8. Backend conformance matrix (H-05)

No backend has been tested. Cells show the value to measure; every cell is [U] until T-020 to T-023 fill it. The reference row is the AWS S3 documented behavior [A].

| Backend | Max parts | Min part (non-last) | Max part | Content-MD5 enforced | Multipart ETag form | CORS preflight with Content-MD5, UPLOAD-URL, X-Auth-Token | Path-style | HTTP/2 behind proxy | CopyObject limit | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| AWS S3 (reference) | 10,000 | 5 MiB | 5 GiB | yes | md5-of-md5s-N | configurable | yes | yes | 5 GiB | [A] reference |
| Garage | [U] | [U] | [U] | [U] | [U] | [U] | [U] | #10501 closed [A] | [U] | not run |
| RustFS | [U] | [U] | [U] | [U] | [U] | [U] | [U] | [U] | [U] | not run |
| SeaweedFS | [U] | [U] | [U] | [U] | [U] | [U] | [U] | [U] | [U] | not run |
| Silo (pgsty/silo) | [U] | [U] | [U] | [U] | [U] | [U] | [U] | [U] | [U] | not run |
| MinIO | [U] | [U] | [U] | [U] | [U] | [U] | [U] | [U] | [U] | not run |
| Ceph RGW | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | not applicable: not a TrueNAS app; revisit only if the pool moves off TrueNAS |
