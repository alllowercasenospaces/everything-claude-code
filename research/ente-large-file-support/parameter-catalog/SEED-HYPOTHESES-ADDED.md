# Added hypotheses (H-46 onward)

Gotchas found while reading Ente at commit `2179381ba0170be7c5bdfb1bdaaa52e33f492f7b`. Format follows `SEED-HYPOTHESES.md`. Outcomes use evidence labels. Outcomes for H-01 to H-45 are in `13-completeness-audit.md` section 11.

## Client

- **H-46** The iCloud fetch calls `asset.originFile` with a 15 s timeout; on timeout it calls `originFile` a second time without cancelling the first. Two PhotoKit requests may run together. [V `mobile/apps/photos/lib/module/upload/upload_data.dart:197-203`] Effect: FM-007, P-044, T-042.
- **H-47** At app init, upload locks older than 4 h are released. A 50 GB upload at 20 Mbps takes 5.56 h, so a restart or a second process can start the same file again. [V `mobile/apps/photos/lib/module/upload/service/file_uploader.dart:76,127-130`] Init also releases every lock held by the same process type at once, whatever its age, and a foreground start clears background-owned locks when the background engine is dead (`file_uploader.dart:124-127,131-141`) [V]. Whether the sweep hits a live upload depends on process model [U]. Effect: FM-006, P-046, T-012, T-044.
- **H-48** Three size gates use different bases: web compares plaintext with `>=`, mobile compares estimated encrypted bytes with `>`, the server compares encrypted bytes with `<=`. [V `upload-service.ts:529`, `file_uploader.dart:955-959`, `file.go:88`] At the boundary one client may accept what another rejects. Effect: FM-002, P-004 to P-006, T-004.
- **H-49** A part PUT retries only on HTTP 520, three attempts. A connection reset exits the part loop. [V `multipart.dart:30,367-373`] Effect: FM-010, P-043, T-031.
- **H-50** Any `DioException` during commit discards the whole upload state, even when the object exists on the server. [V `multipart.dart:17-27`] Effect: FM-012, T-033.
- **H-51** Client concurrency is 4 uploads and 2 video uploads. Temp space needed is the sum of 2 x size over active uploads. [V `file_uploader.dart:53-54`] Effect: FM-008, P-021, T-012.
- **H-52** The client has no device free-disk pre-check; storage-full errors (errno 28 and 69) are handled after the write fails. [V grep for disk-space APIs found none; `mobile/apps/photos/lib/utils/device_storage_error.dart`] This refines H-13 and adds the concurrency effect. Effect: FM-008, P-031.
- **H-53** The upload proxy `uploader.ente.com` is used only when the configured endpoint equals `https://api.ente.com`. A saved endpoint setting overrides the build default, so a household that points the app at its own server never uses the proxy, while a build that talks to the production endpoint does. [V `mobile/apps/photos/lib/module/upload/service/multipart.dart:89-93`, `core/network/endpoint_config.dart:8-24`] Effect: FM-035, P-114, T-090.
- **H-54** The video cache manager keeps 50 objects for 3 days and sets no byte cap, so decrypted originals stay on the device after playback. [V `mobile/apps/photos/lib/core/cache/video_cache_manager.dart:6-8`; used at `module/download/file.dart:185-200,343-349`] Effect: FM-050, P-051, T-060, T-062.

## Server and object store

- **H-55** Temp objects expire after 2 x validity = 14 d for multipart. A backend lifecycle rule that aborts incomplete uploads earlier than 14 d kills slow uploads. [V `server/pkg/controller/object_cleanup.go:222-228`] Effect: FM-005, P-072, P-075, T-007, T-023.
- **H-56** A deleted object stays 45 d in the delete queue, after 30 d in trash; ZFS snapshots add more. Space returns after 45 d at the earliest, because emptying the trash skips the 30 d wait, and after about 75 d when the trash expires on its own, plus snapshot retention. [V `server/pkg/repo/queue.go:21`, `trash.go:19`] Effect: FM-020, FM-021, T-011. This extends H-09 and H-29.
- **H-57** Replication stages each object on the museum host's disk and needs size + 2 GiB free. It is off by default on self-hosted installs. [V `replication3.go:268`, `server/pkg/utils/file/file.go:40-63`] Effect: FM-017, T-010.
- **H-58** museum does not read multipart ETags; it verifies size with `HeadObject`. [V grep for `etag` in non-test server code found nothing; docs describe the `HeadObject` step in `docs/docs/self-hosting/administration/object-storage.md`] This resolves H-32 in favor of bucket migration. Effect: FM-054, T-084.
- **H-59** Reverse-proxy defaults can break 20 MiB part PUTs (body-size limit, buffering, read timeout). nginx defaults to a 1 MiB body limit [A]. Effect: FM-015, P-059, T-024.
- **H-60** The only museum client-version gate rejects Android clients at or below 0.5.35 outside F-Droid. [V `server/pkg/api/file.go:313-319,349-385`] It answers HTTP 426 and guards only the file-size handler. Fork version numbers must stay above it. This narrows H-33. Effect: P-087, T-086.

## Product semantics

- **H-61** The server records the client package per upload grant (`Client` on temp objects) but no device identifier per file, and it deletes the temp-object row when the upload commits, so the stored file keeps neither. [V `server/pkg/controller/file.go:400,451,1157`, `server/migrations/143_pending_upload_metadata.up.sql`, `server/pkg/repo/object_cleanup.go:72-90`] R23 needs a design decision. Effect: FM-058, P-150, T-106, Q-07.
- **H-62** There is no server-side inventory that lists skipped, failed and oversized source assets; failure reasons live in the client UI. [U; no such table found by grep of `server/migrations`] R15 reconciliation needs a client export. Effect: FM-056, P-148, T-104.
- **H-63** Encrypted size excludes the 24 B header; the object holds only 17 B per 4 MiB chunk. [V `crypto.dart:816-831`] The maximum plaintext that fits in 194 GiB is 208,305,069,568 B (193.9992 GiB). Effect: P-009, T-001.
