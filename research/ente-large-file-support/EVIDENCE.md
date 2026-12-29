# Evidence pack: Ente large-file support

As of 2026-12-11. Subject: Ente Photos, repository `github.com/ente/ente` at commit `2179381ba0170be7c5bdfb1bdaaa52e33f492f7b` (committed 2026-12-11 13:55 UTC). Every `file:line` reference below points at that commit.

## 0. Evidence labels

| Label | Meaning |
|---|---|
| [V] | Verified. The author read the cited source and states what it says. |
| [A] | Agent-reported. A research agent read public GitHub pages and reported the fact. Nobody re-read it. Re-verify before relying on it. |
| [I] | Inferred from [V] facts. The inference is stated next to it. |
| [U] | Unverified assumption. A spike (see `manifest/`) must test it. |

## 1. The size cap lives in three constants

[V] Ente rejects any file of 10 GiB or more. Three independent constants enforce the cap, and four server call sites apply the server constant.

| Layer | File and lines | Value | Behavior |
|---|---|---|---|
| Server | `server/pkg/controller/file.go:76` | `MaxFileSize` = 10 GiB | Rejects larger objects at file create, file update and both upload-URL endpoints. |
| Server | `server/pkg/controller/file.go:78` | `InternalUserMaxFileSize` = 20 GiB | Applies only when the account's remote-store flag `internalUser` equals `"true"`. |
| Server | `server/pkg/controller/file.go:87-91` | `isFileSizeAllowed` | Passes `fileSize <= MaxFileSize`; rejects `fileSize > InternalUserMaxFileSize`; otherwise consults the flag. |
| Server call sites | `file.go:206`, `file.go:320`, `file.go:422`, `file.go:1191` | | File create, file update, `GetUploadURLWithMetadata`, `GetMultipartUploadURLWithMetadata`. |
| Mobile | `mobile/apps/photos/lib/module/upload/service/file_uploader.dart:55-56` | `kMaxFileSize10Gib`, `kMaxFileSize20Gib` | Constants. |
| Mobile | `file_uploader.dart:939`, `file_uploader.dart:956-958` | `_checkIfWithinStorageLimit` | Chooses 20 GiB only when `flagService.flags.internalUser`. |
| Web and desktop | `web/packages/gallery/services/upload/upload-service.ts:527-529` | `(isInternalUser ? 20 : 10) GiB` | `fileSize >= maxFileSize` returns `tooLarge`. A file of exactly 10 GiB is rejected. |

[V] The Locker app carries its own 10 GiB constant. It is outside this effort.

## 2. The technical ceiling is about 195 GiB

[V] Multipart upload parameters:

| Parameter | Value | Source |
|---|---|---|
| Mobile part size | 20 MiB | `mobile/apps/photos/lib/core/constants.dart:38` |
| Web part size | 5 chunks of 4 MiB = 20 MiB | `upload-service.ts:95` (`multipartChunksPerPart = 5`) |
| Maximum parts per upload | 10,000 | `server/pkg/controller/file.go:82` (`maxMultipartPartCount`), enforced at `file.go:1126` and `file.go:1205` |
| Server part-length bounds | 5 MiB to 5 GiB; minimum multipart object 16 MiB | `server/ente/upload.go:13-15` |
| Multipart URL validity | 7 days | `server/ente/upload.go:25` |
| Legacy single-request upload | Removed; HTTP 410 | `server/pkg/api/file.go:207` |

[I] 10,000 parts x 20 MiB = 195.3125 GiB. The patch in `patches/0001-raise-file-size-limit-to-194-gib.patch` sets the limit to 194 GiB of encrypted bytes. That leaves about 67 parts (1.3 GiB) of headroom for the encryption overhead (24-byte header plus 17 bytes per 4 MiB chunk).

[I] A single S3 PUT is limited to 5 GiB on AWS S3. Multipart upload therefore stays mandatory for large files. [V] `EnableMobMultiPart` is `true` in the server's flag response (`server/pkg/controller/remotestore/controller.go:107`) and the mobile user toggle gates it (`mobile/apps/photos/lib/module/upload/service/multipart.dart:96-97`). [U] Confirm the toggle's default on a real device.

## 3. Upload path facts

[V] Mobile upload sequence for one asset:

1. `asset.originFile` copies the original into a temporary file. For an iCloud-only asset it first downloads the original. The code waits 15 s, then retries without an upper bound.
2. The client computes a BLAKE2b hash over the whole file.
3. The client encrypts the file into a second temporary file and computes an MD5 per part.
4. The client uploads parts with presigned URLs, directly to the object store.

[V] Per-part resume state lives in SQLite (`upload_locks_db.dart`, `multipart.dart` `putExistingMultipartFile`). Resume requires the encrypted temporary file to still exist. [I] Peak temporary space is therefore about 2 times the file size, plus any iCloud staging. A 50 GB video needs about 100 GB free on the phone.

[V] Live Photos upload as a zipped image-plus-video pair on iOS.

[V] Ente's FAQ (`docs/docs/photos/faq/backup-and-sync.md`) tells users that videos may not upload in the background, that Backup mode needs power, Wi-Fi, the open app and an awake screen, and that swiping the app away stops uploads. [I] The iOS "short backup" wake-up arrives by silent push through Ente's Firebase project, so a self-hosted build probably receives none. `server/pkg/controller/push.go` needs Firebase credentials. [U] WP-11 and WP-13 test foreground-only operation (criteria G0.C5 and G2.C2).

[A] Upstream bug #14455 (404 `NoSuchUpload` retry loop on a 2.7 GB upload) is fixed by PR #15249, merged 2026-12-07. [A] Issue #14579: old clients receive the HTTP 410 above.

[V] More behaviors surfaced while parameterizing the problem (WP-02, WP-06, WP-08, WP-13, WP-14), each read at the pinned commit. Items 4 to 11 carry the catalog hypotheses H-49, H-50, H-53, H-57, H-58, H-60 and H-61 (`parameter-catalog/SEED-HYPOTHESES-ADDED.md`):

1. **Shared-file copy uses one `CopyObject` call.** `POST /files/copy` (`server/cmd/museum/main.go:700`, `server/pkg/api/file.go:94-104`) calls `copyS3Object` (`server/pkg/controller/file_copy/file_copy.go:216-222`), which issues a single `CopyObject`. Both mobile (`collection_files_gateway.dart:76`) and web (`web/packages/new/photos/services/collection.ts:661`) call it when a user saves another user's shared file into a private collection. AWS S3 rejects a `CopyObject` whose source exceeds 5 GiB; [U] other backends differ, so WP-08 tests the chosen one (risk RK-24).
2. **The upload-lock sweep frees locks older than 4 hours.** `FileUploader.init` (`file_uploader.dart:118-141`) runs at every process start. It releases every lock that the same process type holds (`:124-127`) and calls `releaseAllLocksAcquiredBefore(now - 4 h)` (`:128-130`), where `kSafeBufferForLockExpiry` is set at `file_uploader.dart:76`. Before commit, the uploader checks `isLocked` and throws `LockFreedError` if the lock is gone (`:721-727`). [I] A transfer longer than 4 hours that spans a process start can lose its lock; resume state survives in SQLite (risk RK-25, tested in WP-13).
3. **Temporary server objects expire after twice the URL validity.** `AddTempObject` (`server/pkg/controller/object_cleanup.go:221-228`) sets expiry to 2 times the presigned-request validity. Multipart URLs stay valid for 7 days (`server/ente/upload.go:25`), so an uncommitted multipart upload is cleaned up after 14 days.
4. **A network error during the commit call discards a finished upload.** `shouldDiscardMultipartUpload` (`multipart.dart:18-27`) returns true for any `DioException` raised while committing. The handler at `file_uploader.dart:858-866` then deletes the multipart tracking row and the encrypted temporary file. [I] The next attempt re-encrypts the file and re-uploads every part, so one lost commit request restarts a 50 GB transfer from zero (risk RK-29; WP-63 injects the fault; WP-14 and ADR-010 add an object check before the discard).
5. **A part PUT retries only on HTTP 520.** `MultiPartUploader` makes up to three attempts when the status is 520 and rethrows every other `DioException` at once (`multipart.dart:30`, `:366-374`). [I] A reset, a timeout or another 5xx from a self-hosted S3 backend ends the attempt. Before the commit step the saved state survives, so the next upload attempt resumes from SQLite.
6. **Built-in replication stages each object on the museum host.** `ReplicationController3` calls `EnsureSufficientSpace(ob.Size)` (`server/pkg/controller/replication3.go:268`; `server/pkg/utils/file/file.go:41-63`). The check needs the object size plus 2 GiB free on the root filesystem, and the controller then downloads the whole object to temporary storage and uploads it to each replica. [U] Whether a self-hosted configuration enables replication (risk RK-05; WP-02 audits it, WP-06 soak-tests it).
7. **The quota gate adds the new file to current usage.** `canUploadFile` (`server/pkg/controller/usage.go:198-232`) rejects an upload when usage plus file size exceeds the subscription limit plus 50 MiB, and it applies a second limit per family member. [I] A 50 GB upload needs quota headroom first; section 5 names the no-limit command.
8. **The server measures the stored object.** At file creation `getUploadedObjectForCollection` reads the real size with `HeadObject`, making up to three attempts with waits of 500 ms and 1 s (`server/pkg/controller/file.go:905-945`). `isFileSizeAllowed` then checks that measured size (`:204-206`). The upload-URL step checks the declared content length as well (`:422`).
9. **A self-hosted endpoint bypasses the upload proxy.** `_shouldUseCFUploadProxy` requires `endpointConfig.isProduction` (`multipart.dart:89-93`). That property is true only when the effective endpoint equals the default production endpoint; a saved endpoint setting wins over the build-time default (`mobile/apps/photos/lib/core/network/endpoint_config.dart:8-24`). A client pointed at a self-hosted museum therefore sends every part straight to its presigned URL. The catalog's H-53 warns about a build that keeps the production default; that case matters only while the client still talks to the production endpoint.
10. **The only client-version gate rejects Android clients at or below 0.5.35 outside F-Droid** (`server/pkg/api/file.go:313-319,349-385`). It answers HTTP 426 and guards only the file-size handler. A fork keeps its version number above that line.
11. **Each upload grant records the client package, not a device.** `Client` rides on the temporary-object record (`server/pkg/controller/file.go:400,451,1157`); no field names the device that uploaded a file. [V] The commit step deletes the temporary-object row (`server/pkg/repo/object_cleanup.go:72-90`), so the stored file keeps neither the package nor a device. [I] Requirement R23 needs a design decision (Q-14).

[U] No server table lists skipped, failed or oversized source assets; a search of `server/migrations` found none (H-62). Failure reasons live in the client interface, so reconciling a migration against iCloud (R15) needs a client-side export.

[I] A search of the mobile upload code and native iOS and Android sources finds no check of free device storage before the copy to temporary space. RK-09 and WP-14 cover the pre-flight check.

## 4. Download, playback and export facts

[V] Downloads use 40 MiB ranged chunks (`mobile/apps/photos/lib/module/download/manager.dart:15`). The client validates chunks on resume, concatenates them (`_combineChunks`), then decrypts. [V] `_combineChunks` deletes each chunk as it joins the combined file (`manager.dart:407-411`), decryption deletes the encrypted file when it ends (`decrypt.dart:251`), and the client then copies the decrypted file into the video cache and deletes the temporary copy (`file.dart:343-350`). [I] Peak disk use during download is about 2 times the file size, reached twice.

[V] `VideoCacheManager` keeps at most 50 objects for 3 days and sets no byte cap (`mobile/apps/photos/lib/core/cache/video_cache_manager.dart:6-8`). [I] A decrypted original therefore stays on the device after playback. Risk RK-30 covers it; WP-40 measures it and WP-43 limits it.

[V] A remote-only video downloads in full, shows "decrypting video", then plays (`getFileFromServer`). [A] Progressive playback was attempted and reverted (#15353, 2026-12-09).

[V] The streaming derivative is SDR: 720p H.264 at about 2 Mbps with tone mapping (`hable`, `zscale`). The client generates it automatically only for videos under 500 MiB and 60 s or shorter (`mobile/apps/photos/lib/services/video_preview_service.dart:1218`). A manual "Create stream" action bypasses the limit. [V] A "Play original" option exists. [I] HDR therefore plays only from the original file, never from the derivative.

[A] Open upstream issues: #14457 (Android "Play original": 3.24 GB and 5.12 GB files finish download and decrypt, then the player never starts; a 1.18 GB file works) and #12619 (desktop cannot play or download long videos).

[V] The Rust CLI export (`rust/crates/photos-export/src/transfer.rs`) verifies the decrypted hash against the stored BLAKE2b hash, checks Live Photo components separately, and writes Live Photos as two files. The CLI does not upload.

[V] The browser app extracts video metadata by loading the whole `File` into ffmpeg-wasm (`web/packages/gallery/services/ffmpeg/index.ts`, `ffmpegExecWeb`). Use the desktop app, which runs native ffmpeg by path, for huge videos. [V] Desktop docs cite an Electron crash near 4 GB of RAM.

## 5. Stopgap without a fork: the `internalUser` flag

[V, read not run] An administrator sends `POST /admin/user/update-flag` (`server/cmd/museum/main.go:1074`, handler `server/pkg/api/admin.go:410`) with key `internalUser` and value `"true"`. Stock clients and the stock server then allow 20 GiB. The flag also switches on other internal and debug features. Storage quota is separate (`ente admin update-subscription --no-limit True`). [U] WP-03 executes it (criterion G0.C2).

## 6. Telemetry and vendor-hosted endpoints in the mobile client

[V] Crash reporting defaults to enabled and posts to `https://sentry-reporter.ente.com` (`mobile/apps/photos/lib/core/constants.dart:12`; `super_logging.dart:528`, `shouldReportCrashes()` returns `true` when unset; toggle at Settings > Security). The F-Droid configuration nulls the DSN (`super_logging.dart:149`).

| Host | Purpose | Source |
|---|---|---|
| `models.ente.com` | ML model download | `services/remote_assets_service.dart:616` |
| `ente.com/release-info/independent.json` | Update check, independent flavor | `services/update_service.dart:153` |
| `music.ente.com` | Memories soundtrack manifest | `services/memories/memory_music_service.dart:12` |
| `rewind-assets.ente.com` | Rewind assets | `services/rewind/rewind_asset_store.dart:25` |
| `static.ente.com/faq.json` | Billing FAQ | `ui/payment/billing_questions_widget.dart:20` |
| `payments.ente.com` | Payments | `services/account/billing_service.dart:17,22` |
| OpenStreetMap tiles | Map feature | [A] |
| `api.ente.io`, `api.ente.com` | Default API endpoints | [A] |

[V] `patches/0002-disable-crash-reporting-by-default.patch` flips the crash-report default to off. [U] A packet capture on the first-run path must prove that no other vendor host receives traffic. That check belongs to gate G1.

## 7. iOS custom-build constraints

[V] The Runner target carries entitlements `aps-environment`, associated domains for Ente hosts, App Groups `group.io.ente.frame.{EnteMemoryWidget,ShareExtension,NotificationServiceExtension}` and `com.apple.developer.kernel.increased-memory-limit`. The bundle ID is `io.ente.frame`. The project also contains BGTask identifiers, a `GoogleService-Info.plist`, a share extension, widgets and a notification-service extension. The build uses Flutter 3.47.8, Rust (`cargo codegen frb`) and `--dart-define=endpoint=...`.

[I] A self-built iOS app needs its own bundle ID, its own App Groups, its own signing identity and an Apple Developer Program membership. It cannot reuse Ente's team ID. [U] WP-10 proves the build, signing and install path, including how long a provisioning profile stays valid (criterion G0.C4).

[V] Android uses flavors `independent`, `playstore` and `fdroid`. The Google Services plugin applies only when `google-services.json` exists (`mobile/apps/photos/android/app/build.gradle`).

## 8. Self-hosting on TrueNAS

[A] No TrueNAS catalog app exists for Ente (truenas/apps#971 open), so deployment uses Custom App YAML. The catalog offers S3-compatible apps: Garage, RustFS, SeaweedFS and Silo S3 (added 2026-11-11). Ente's official compose file moved from MinIO to `pgsty/silo` (ente#13074).

[A] Presigned URLs embed the S3 endpoint, so clients and museum must reach the object store at the same address. The bucket CORS policy must allow the headers `Content-MD5`, `UPLOAD-URL` and `X-Auth-Token`. Garage with HTTP/2 produced `SignatureDoesNotMatch` on mobile (#10501, closed). Android stalled behind Caddy with HTTP/2 (#10616, fixed in v1.3.54). Issue #4550 ("mismatch in file size" on TrueNAS with nginx, Cloudflare and MinIO) remains unresolved.

[V] Museum requires an S3-compatible store and Postgres. It has no filesystem backend.

## 9. Upstream history

[A] A maintainer wrote in 2024 (photos-app#1716) that removing the cap "would require us to provide resumable uploads and downloads, across all clients". Discussion #2215 (2024-06-19) says the cap sits in "three places (two on the clients, and one on server)" and calls the territory "uncharted". The cap rose from 4 GB to 10 GB in 2025 (server #5995, web #6273). PR #12027 (merged 2026-08-07) added server-side enforcement and the 20 GiB internal-user tier. PRs #15190, #15191 and #15193 ("Allow 20 GiB for all users") opened and closed unmerged on 2026-12-04. Automated reviews on them flagged "a single S3 PUT is limited to 5 GiB" and "Avoid buffering newly allowed uploads in memory".

[V] `CONTRIBUTING.md` in the Ente repository states that behavior changes need a prior discussion on GitHub Discussions or Discord, that large product-change pull requests will not merge, and that contributors must test everything they touch and report the tests. The upstream path therefore starts with a discussion, not a pull request. See `rfc/`.

[A] No fork or sideload that raises the limit was found. No 10 GB to 50 GB Photos success is documented; the only large success is a 7 GB Locker upload through the web app (#10521). One self-hosting write-up reports switching to Immich "due to file size limitation".

## 10. Competitors, in one table

| Candidate | Verdict | Deciding evidence |
|---|---|---|
| Immich | Ruled out | [A] Maintainers call end-to-end encryption "fundamentally incompatible" (#450). Its "E2EE backup" is the hosted FUTO Backups service under a source-available license. Mobile upload is one multipart POST; resumable-upload PR #22385 is open; failures reported at 27 GB (iPhone) and 7 GB (Android). |
| Stingle Photos with c2FmZQ server | Plausible fallback, unproven | [A] iOS app accepts a custom server and encrypts content and thumbnails. S3 path is one PutObject. Resume is undocumented. No audit. iOS import bakes in edits. Live Photo and RAW handling unverified. |
| Peergos | Ruled out | [A] iOS repository is empty. |
| Seafile | Ruled out | [A] Names and sizes are visible to the server; iOS uploads over 2 GB stall (#342). |
| Nextcloud with E2EE | Ruled out | [A] Android auto-upload into E2EE folders is unsupported (#14771). |
| Filen, Internxt | Ruled out | [A] No self-hosting. |
| Cryptomator | Ruled out | [A] No camera backup, no gallery. |
| Syncthing (untrusted devices) | Ruled out | [A] Partial encryption, no gallery. |
| Lomorage | Ruled out | [A] No end-to-end encryption. |
| Mylio | Ruled out | [A] Closed source. |
| PhotoSync with rclone crypt | Partial | [A] Ingest only; no gallery. |
| Newer entrants (cipherfilm, Kerosene and others) | Ruled out | [A] Pre-alpha; no native iOS client. |

[U] The research agents could not reach immich.app, stingle.org, ente.com help pages, Syncthing and Seafile documentation, F-Droid, Reddit, Hacker News or Discord. Re-check those sources before closing Option E.

## 11. Unknowns, each tied to work packages

Each unknown has an owner package and a gate criterion that closes it. The delivery plan (`manifest/lof.manifest.json`, rendered in `MATRIX.md`) is the source of truth for both.

| ID | Unknown | Packages | Criteria |
|---|---|---|---|
| U-01 | Does the stock iOS app, pointed at a self-hosted server with the `internalUser` flag, upload 15 to 20 GiB? | WP-03, WP-11 | G0.C2 |
| U-02 | How does a 50 GB upload behave from an Optimized-Storage iPhone (iCloud download, temporary space, resume)? | WP-11, WP-13 | G0.C5, G2.C1 |
| U-03 | Does iOS play and download originals of 3 GB or more? Android fails at 3.24 GB and above. | WP-40, WP-15 | G0.C6, G3.C2 |
| U-04 | Does "Play original" preserve HDR (HLG, HDR10, Dolby Vision) on iOS? | WP-40, WP-15 | G0.C6, G3.C1 |
| U-05 | How does each TrueNAS S3 backend behave at 9,900 or more parts and with seven-day presigned URLs? | WP-01 | G0.C1 |
| U-06 | Which server flows scale with object size (replication, copy, cleanup, deletion)? | WP-02 | G0.C3 |
| U-07 | Can a self-hosted iOS build finish a 50 GB upload without silent-push wake-ups? | WP-11, WP-13 | G0.C5, G2.C2 |
| U-08 | Can the owner build, sign and install the iOS app, and renew it? | WP-10 | G0.C4 |
| U-09 | Does the desktop app handle 50 GB (native ffmpeg, memory)? | WP-30, WP-32 | G1.C1, G1.C6 |
| U-10 | Does the build run on GrapheneOS without Play Services? | WP-20, WP-21 | G1.C9 |
| U-11 | Does fresh-install recovery with the recovery key work on the patched build? | WP-65, WP-92 | G4.C1 |
| U-12 | Which obligations do the AGPL, the Ente trademarks and Apple and Google terms impose on a fork? | WP-80, WP-81, WP-82 | G1.C10 |

## 12a. Cryptography facts

[V] File content uses the libsodium secretstream (XChaCha20-Poly1305) in 4 MiB chunks (`web/packages/base/crypto/types.ts:6` `streamEncryptionChunkSize`; `web/packages/base/crypto/libsodium.ts`; `rust/crates/core/src/crypto/stream.rs`). [I] An encrypted object of 194 GiB holds exactly 49,664 chunks.

[V] Password-derived keys use Argon2id (`rust/crates/core/src/crypto/argon.rs`, `mobile/apps/photos/plugins/ente_crypto/lib/src/crypto.dart`, `web/packages/base/crypto/libsodium.ts`).

[V] Key wrapping has a hybrid post-quantum path. `server/pkg/utils/crypto/pq.go` seals with HPKE using ML-KEM-768 with X25519, HKDF-SHA256 and ChaCha20-Poly1305. It covers collection keys, recovery keys, file-link secrets, session tokens and account-deletion and legacy-kit challenges. The server stores classical and post-quantum copies of shared keys (`server/pkg/controller/collections/pq_share_test.go`). The desktop changelog `desktop/changes/post-quantum-sharing.md` reads "Added post-quantum encryption to sharing and other flows." [U] Which clients wrap by default, and whether anyone has audited this code, remain open (WP-84, R32).

[V] An earlier draft of this pack said Ente has no post-quantum protection. That was wrong at the pinned commit; the three files above show otherwise.

## 12. How to re-verify

Run these in a clone of `github.com/ente/ente` at the pinned commit.

```bash
git grep -n -E "MaxFileSize|isFileSizeAllowed|InternalUserMaxFileSize" -- server
git grep -n -E "kMaxFileSize|_checkIfWithinStorageLimit" -- mobile/apps/photos/lib
git grep -n -E "maxFileSize|tooLarge" -- web/packages/gallery/services/upload
git grep -n -E "maxMultipartPartCount|multipartPartSize|multipartChunksPerPart"
git grep -n -E "sentry-reporter|models\.ente\.com|release-info" -- mobile
git grep -n -E "MLKEM768X25519|streamEncryptionChunkSize" -- server web
```

Apply and test the patches:

```bash
git apply --check patches/0001-raise-file-size-limit-to-194-gib.patch
git apply --check patches/0002-disable-crash-reporting-by-default.patch
cd server && go test ./pkg/controller/ -run 'TestIsFileSizeAllowedLargeFiles|TestMaxFileSizeFitsInMultipartPartLimit'
```

[V] Both patches apply to the pinned commit and the two new server tests pass (Go 1.26). [U] The Dart and TypeScript edits have not been compiled.
