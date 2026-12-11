# System model and size-sensitivity table

As of 2026-12-11. Source: `github.com/ente/ente` at `2179381ba0170be7c5bdfb1bdaaa52e33f492f7b`, shallow-cloned and read for this catalog. Labels follow `../EVIDENCE.md`: [V] verified in source, [A] agent-reported, [I] inferred, [U] unverified. Paths are relative to the Ente repository root unless stated.

## 1. Actors

| ID | Actor | Role in the size problem |
|---|---|---|
| AC-01 | Owner (household administrator) | Deploys TrueNAS, museum, Postgres, object store, VPN. Holds the recovery key and the admin token. |
| AC-02 | Family contributor | Uploads from own iPhone, iPad, Android or desktop. Can consume pool space with one upload (H-10). |
| AC-03 | Family viewer | Views shared albums. Decrypts large videos on a personal device (H-43). |
| AC-04 | iOS client (Flutter, bundle ID of the fork) | Reads PhotoKit assets, hashes, encrypts, uploads, downloads, plays. Runs under iOS background limits. |
| AC-05 | Android and GrapheneOS client (Flutter) | Same role. No Google Play Services on GrapheneOS (R19). |
| AC-06 | Desktop client (Electron) | Watch-folder import, native ffmpeg, export. |
| AC-07 | Web client (browser) | Uploads in the browser with ffmpeg-wasm for metadata. |
| AC-08 | Rust CLI | Export with hash verification. Does not upload [V `EVIDENCE.md` section 4]. |
| AC-09 | Apple Photos and iCloud (PhotoKit) | Supplies original bytes. Downloads iCloud-only originals on demand. |
| AC-10 | Attacker or curious bystander | Network observer on the LAN, a stolen family device, a malicious family member. |

## 2. Components

| ID | Component | Notes |
|---|---|---|
| CP-01 | museum (Go server) | Stateless API. Issues presigned URLs, verifies objects with `HeadObject`, runs cleanup and deletion queues [V `docs/docs/self-hosting/administration/object-storage.md`]. |
| CP-02 | Postgres | Holds file rows, `object_keys`, `temp_objects`, queues, quota data. Size columns are `BIGINT` [V `server/migrations/18_update_size_column.up.sql:2`, `27_consolidate_files_table.up.sql:8`, `89_file_data_table.up.sql:10`]. |
| CP-03 | S3-compatible object store | Garage, RustFS, SeaweedFS, Silo or MinIO. Holds encrypted objects. museum has no filesystem backend [V `EVIDENCE.md` section 8]. |
| CP-04 | Reverse proxy and TLS terminator | Caddy or nginx. Must pass presigned URLs unchanged [A]. |
| CP-05 | VPN gateway | Owner-controlled. Remote access only (R08). |
| CP-06 | TrueNAS pool and datasets | ZFS. Snapshots, scrub, ARC, native encryption, quotas. |
| CP-07 | Client upload engine | `FileUploader`, `MultiPartUploader`, `UploadLocksDB` (SQLite) [V `mobile/apps/photos/lib/module/upload/service/`]. |
| CP-08 | Client download manager | 40 MiB ranged chunks, `_combineChunks`, decrypt [V `module/download/manager.dart:15,236,403`]. |
| CP-09 | Client crypto | libsodium secretstream XChaCha20-Poly1305, 4 MiB chunks, BLAKE2b file hash [V `mobile/apps/photos/plugins/ente_crypto/lib/src/crypto.dart:15-18,810-814`]. |
| CP-10 | Replication controller | Copies objects to other buckets. Disabled by default on self-hosted instances [V `docs/docs/self-hosting/administration/object-storage.md`, "Replication"]. |
| CP-11 | File-copy controller | `CopyObject` for the `/files/copy` endpoint [V `server/pkg/controller/file_copy/file_copy.go:215-222`, `server/cmd/museum/main.go:700`]. |
| CP-12 | Video preview service | Optional SDR HLS derivative [V `mobile/apps/photos/lib/services/video_preview_service.dart:1218`]. |
| CP-13 | Remote store and feature flags | `internalUser`, `EnableMobMultiPart` [V `server/pkg/controller/remotestore/controller.go:107`]. |

## 3. Trust boundaries

| ID | Boundary | Crossing data |
|---|---|---|
| TB-1 | Client device to museum (HTTPS API) | Auth token, encrypted metadata, presigned URLs, part MD5 list. |
| TB-2 | Client device to object store (presigned PUT and GET) | Ciphertext parts, ETags. museum never proxies these bytes [V object-storage.md, flow step 3]. |
| TB-3 | museum to object store (S3 API with credentials) | `CreateMultipartUpload`, `HeadObject`, `CopyObject`, `DeleteObject`, `AbortMultipartUpload`. |
| TB-4 | museum to Postgres | Rows, queues, locks. |
| TB-5 | LAN or VPN to NAS | Network path, DNS, TLS trust anchor. |
| TB-6 | Client to PhotoKit and iCloud | Plaintext original bytes, iCloud network download. |
| TB-7 | Client to vendor-hosted hosts | Telemetry, model downloads, update checks (see `threat-model.md`). |
| TB-8 | Admin plane (admin API, SSH, TrueNAS UI) | Flags, quota, user deletion. |
| TB-9 | NAS to offsite backup | Encrypted dataset replication. |

## 4. Upload flow

```mermaid
sequenceDiagram
    participant PK as PhotoKit (iCloud)
    participant C as Client upload engine
    participant M as museum
    participant S as Object store
    participant D as Postgres
    C->>PK: asset.originFile (15 s timeout, then unbounded retry)
    PK-->>C: original copied to temp file (iCloud download if needed)
    C->>C: BLAKE2b over whole file (streamed, 4 MiB reads)
    C->>C: encrypt to second temp file, MD5 per 20 MiB part
    C->>C: client size gate (estimated encrypted bytes vs max)
    C->>M: POST multipart-upload-url with contentLength, partLength, partMd5s
    M->>M: size gate, part count gate (<=10000), quota gate
    M->>S: CreateMultipartUpload
    M->>D: temp_objects row, expiry = now + 2 x 7 d
    M-->>C: N presigned part URLs + CompleteURL (valid 7 d)
    loop each 20 MiB part
        C->>S: PUT part with Content-MD5
        S-->>C: ETag
        C->>C: SQLite part status updated
    end
    C->>S: CompleteMultipartUpload (XML of ETags)
    C->>M: create file row (fileSize, header, metadata)
    M->>S: HeadObject (size check)
    M->>D: file row, object_keys row, temp_objects row cleared
```

Source anchors: part loop and ETag handling `multipart.dart:277-410` [V]; part MD5 header `multipart.dart:336` (inside `_uploadParts`, lines 277-410) [V]; server flow `server/pkg/controller/file.go:1186-1260` [V]; temp object expiry `server/pkg/controller/object_cleanup.go:222-228` [V].

### 4.1 Upload state machine (client)

```mermaid
stateDiagram-v2
    [*] --> Queued
    Queued --> LockAcquired: tryAcquireLock
    LockAcquired --> SourceCopied: originFile
    SourceCopied --> Hashed
    Hashed --> Encrypted
    Encrypted --> UrlsIssued
    UrlsIssued --> PartsUploading
    PartsUploading --> PartsUploading: part PUT ok
    PartsUploading --> Completing: all ETags stored
    Completing --> Registered: file row created
    Registered --> [*]
    PartsUploading --> UrlsIssued: 401/403/404 on resume (new URLs, same ciphertext)
    PartsUploading --> Discarded: MultiPartError, BadDigest, size mismatch
    Completing --> Discarded: DioException during commit
    Discarded --> Queued: restart from zero (re-hash, re-encrypt)
    LockAcquired --> Queued: lock swept (older than 4 h at init)
```

[V] `shouldDiscardMultipartUpload` discards the whole upload on `MultiPartFileMissingError`, `MultiPartError`, `EncSizeMismatchError`, `BadMD5DigestError`, and on any `DioException` during commit (`multipart.dart:17-27`). [V] A resume that gets HTTP 401, 403 or 404 requests new URLs and reuses the same encrypted file (`multipart.dart:170-250`). [V] The code retries a part PUT only on HTTP 520, at most 3 attempts (`multipart.dart:30,367-373`). Every other part failure surfaces to the caller.

## 5. Download, playback and export flow

```mermaid
sequenceDiagram
    participant U as User
    participant C as Client
    participant S as Object store
    U->>C: Play original (video)
    C->>C: VideoCacheManager lookup
    loop 40 MiB chunks (1,193 at 50 GB)
        C->>S: GET Range bytes
        S-->>C: chunk (validated on resume)
    end
    C->>C: _combineChunks into one file (each chunk deleted as it joins)
    C->>C: decrypt (4 MiB + 17 B frames) to second file
    C-->>U: player opens decrypted file (HDR only from this path)
```

[V] Chunk size `manager.dart:15`; combine `manager.dart:236,403`. [V] A video enters `VideoCacheManager` (`module/download/file.dart:185-200`). [V] `VideoCacheManager` keeps at most 50 objects for 3 days and sets no byte cap (`core/cache/video_cache_manager.dart:6-8`). [V] After decryption the client copies the file into that cache and deletes the temporary copy (`file.dart:343-350`). [I] Decrypted originals therefore stay on the device after playback, and peak disk use is about 2 x the file size. Spike E0-S3 measures it.

[V] Export through the Rust CLI verifies the decrypted hash against the stored BLAKE2b hash and writes Live Photos as two files (`EVIDENCE.md` section 4).

## 6. Recovery and deletion flows

```mermaid
flowchart TD
    A[Fresh NAS or fresh phone] --> B[Restore Postgres dump]
    B --> C[Restore object store data]
    C --> D[Run consistency check: every file row has an object]
    D --> E[Start museum fork]
    E --> F[Client login with password or recovery key]
    F --> G[Client decrypts master key, lists files]
    G --> H[Play or export a 50 GB sample, compare hash]
```

[I] Backup order matters: a database dump newer than the object snapshot references missing objects, an object snapshot newer than the dump leaves orphans. H-27 and test T-080 specify the order.

```mermaid
stateDiagram-v2
    [*] --> Active
    Active --> Trash: user deletes
    Trash --> Active: restore
    Trash --> DeleteQueued: trash empty or 30 d
    DeleteQueued --> ObjectsDeleted: DeleteObjectQueue (45 d delay)
    ObjectsDeleted --> SpaceFreed: ZFS releases blocks (no snapshot holds them)
    SpaceFreed --> [*]
```

[V] The delete queue waits 45 days before it removes objects (`server/pkg/repo/queue.go:21`, `DeleteObjectQueue: 45 * 24 * 60` minutes). [V] The outdated-object queue waits 24 days (`queue.go:24`). [V] A trashed file waits 30 days before permanent deletion (`server/pkg/repo/trash.go:19,47`); emptying the trash skips that wait (`TrashEmptyQueue` has no delay, `queue.go:26`). [I] A deleted 50 GB video therefore keeps 50 GB in the pool for at least 45 days, about 75 days when the trash expires on its own, and longer while ZFS snapshots reference the blocks.

## 7. Size-sensitivity table

Each row marks a place where file size, duration, throughput or footprint enters a decision, buffer, timeout, counter or limit. "Holds up to" names the largest file for which the value still works, with the arithmetic.

| ID | Decision point | Location | Scales with | Value | Holds up to | Label |
|---|---|---|---|---|---|---|
| SS-01 | Server file-size gate | `server/pkg/controller/file.go:76-91` | encrypted bytes | 10 GiB, or 20 GiB for `internalUser` | 10 GiB = 10,737,418,240 B inclusive (`<=`) | V |
| SS-02 | Server gate call sites | `file.go:206,320,422,1191` | encrypted bytes | same | same | V |
| SS-03 | Mobile size gate | `file_uploader.dart:55-56,955-959` | estimated encrypted bytes | 10 or 20 GiB | encrypted size `>` max rejects (max inclusive) | V |
| SS-04 | Web size gate | `upload-service.ts:527-529` | plaintext bytes | 10 or 20 GiB | plaintext `<` 10 GiB (exactly 10 GiB rejected, `>=`) | V |
| SS-05 | Part count cap | `file.go:82,1126,1205` | encrypted bytes / part size | 10,000 parts | 10,000 x 20 MiB = 209,715,200,000 B = 195.3125 GiB | V |
| SS-06 | Part length bounds | `server/ente/upload.go:13-15,65-76` | part length | 5 MiB to 5 GiB; object at least 16 MiB | single part up to 5 GiB | V |
| SS-07 | Part size (client) | `core/constants.dart:38`; `upload-service.ts:95` | fixed | 20 MiB (mobile), 5 x 4 MiB (web) | n/a | V |
| SS-08 | Parts at 194 GiB | derived | encrypted bytes | ceil(208,306,758,144 / 20,971,520) = 9,933 | 67 spare parts of 10,000 | I |
| SS-09 | Encryption overhead | `crypto.dart:15-18,816-831` | chunk count | 17 B per 4 MiB chunk | 194 GiB object holds at most 208,305,069,568 B plaintext (193.9992 GiB) | V |
| SS-10 | Presigned multipart URL validity | `server/ente/upload.go:25` | transfer duration | 7 d | at sustained rate r, max object = r x 604,800 s; 194 GiB needs at least 2.755 Mbps (208,306,758,144 x 8 / 604,800) | V, I |
| SS-11 | Single-PUT URL validity | `upload.go:22-24,28-40` | content length | 24 h (default) | n/a, multipart is mandatory above 5 GiB | V |
| SS-12 | Temp-object expiry | `object_cleanup.go:222-228` | time | now + 2 x 7 d = 14 d, then abort | uploads older than 14 d lose their multipart state | V |
| SS-13 | Client lock sweep | `file_uploader.dart:76,127-130` | process restarts | locks older than 4 h released at init | a 50 GB upload at 20 Mbps (5.56 h) outlives the sweep; see H-04 | V, I |
| SS-14 | Long-upload log threshold | `file_uploader.dart:58,288` | duration | 50 min log only | none; informational | V |
| SS-15 | iCloud fetch timeout | `module/upload/upload_data.dart:197-203` | iCloud download time | 15 s, then a second unbounded `originFile` call | the first call is not cancelled; two PhotoKit requests can run together | V |
| SS-16 | Asset lookup timeout | `upload_data.dart:167` | n/a | 3 s then retry | independent of size | V |
| SS-17 | Dio connect timeout | `core/network/network.dart:25-26,73` | latency | 15 s | independent of size | V |
| SS-18 | Dio send and receive timeout | `network.dart` (only `connectTimeout` set) | part PUT duration | not set | part of 20 MiB at 1 Mbps = 20 x 1,048,576 x 8 / 1e6 = 168 s | I, U |
| SS-19 | Part PUT retry | `multipart.dart:30,367-373` | failures | 3 attempts, HTTP 520 only | no retry on 5xx other than 520, resets, timeouts | V |
| SS-20 | Hash pass | `crypto.dart:810-814` | file size | 4 MiB reads, worker isolate | memory flat; time linear [U] | V, U |
| SS-21 | Encryption pass | `crypto.dart:103-114` | file size | 4 MiB reads | memory flat; time linear [U] | V, U |
| SS-22 | Temp space, upload | `EVIDENCE.md` section 3 | file size | source copy + ciphertext = 2 x | 50 GB needs 100 GB plus iCloud staging | I |
| SS-23 | Client free-space check | `file_uploader.dart:946-952`; `utils/device_storage_error.dart` | quota only | checks account free storage; grep finds no device free-disk pre-check | storage-full (errno 28, 69) is handled after the write fails, at `file_uploader.dart:302` | V |
| SS-24 | Download chunk count | `manager.dart:15` | encrypted bytes / 40 MiB | 1,193 at 50 GB; 4,967 at 194 GiB | linear | I |
| SS-25 | Download disk use | `manager.dart:407-411`; `decrypt.dart:251`; `file.dart:343-350` | file size | each chunk is deleted as it joins the combined file; the encrypted and decrypted files coexist during decrypt; the decrypted file and its cache copy coexist at the end | peak about 2 x file size, reached twice | V, I |
| SS-26 | Video cache | `core/cache/video_cache_manager.dart:6-8`; `module/download/file.dart:185-200,343-349` | cache limits | 50 objects, 3 d stale period, no byte cap | cached originals stay on the device; five 50 GB videos hold 250 GB | V, I |
| SS-27 | SDR derivative auto-generation | `video_preview_service.dart:1218` | size, duration | only below 500 MiB and 60 s or shorter | HDR never plays from derivative | V |
| SS-28 | Quota check | `server/pkg/controller/usage.go:68-87,200-203` | `size` argument | cache skipped at 100 MiB and above; 50 MiB overflow allowance | per-account storage and member limit | V |
| SS-29 | Pending-upload guard | `server/pkg/controller/upload_url_limits.go:17-18` | upload count | 1,000 pending per hour | counts uploads, not bytes | V |
| SS-30 | Cleanup abort | `object_cleanup.go:317` | time | `AbortMultipartUpload` after expiry | see SS-12 | V |
| SS-31 | Delete queue delay | `server/pkg/repo/queue.go:21` | time | 45 d | space returns 45 d after deletion at the earliest | V |
| SS-32 | Replication staging | `server/pkg/controller/replication3.go:268`; `fileutil.EnsureSufficientSpace` | object size | local temp file of object size + 2 GiB | 194 GiB object needs 196 GiB free on museum host `/`; disabled by default | V |
| SS-33 | Replication part cap | `replication3.go:154-155` | object size | `MaxUploadParts = 1000` | SDK raises part size to fit; backend-dependent [U] | V, U |
| SS-34 | Server-side copy | `file_copy.go:215-222` | object size | one `CopyObject` call, no multipart copy | AWS S3 caps `CopyObject` at 5 GiB [A]; other backends [U] | V, A |
| SS-35 | Postgres size columns | `migrations/18,27,89,99` | bytes | `BIGINT` | 2^63 - 1 B | V |
| SS-36 | Go sizes | `server/ente/file.go:56,57,110,153,164` | bytes | `int64` | 2^63 - 1 B | V |
| SS-37 | JavaScript sizes | web client | bytes | IEEE double | 2^53 B = 8 PiB exactly representable | I |
| SS-38 | Dart sizes | mobile client | bytes | 64-bit `int` on Android and iOS | 2^63 - 1 B; Dart-to-JS web build limited to 2^53 | I |
| SS-39 | Presign response size | `file.go:1258-1266` | part count | one URL per part | 9,933 URLs; at 400 to 600 B each, 4.0 to 6.0 MB of JSON | I, U |
| SS-40 | SQLite part table | `upload_locks_db.dart` | part count | row per part with URL | 9,933 rows | I |
| SS-41 | Dedup hash | `upload_data.dart:53-60,101,337` | file size | one whole-file BLAKE2b | linear | V |
| SS-42 | Backup flow (iOS) | `ios/Runner/Info.plist:94-100` | wall-clock | `audio`, `fetch`, `processing`, `remote-notification` modes | 50 GB at 20 Mbps = 20,000 s = 5.56 h of foreground time (50e9 x 8 / 20e6) | V, I |
| SS-43 | Push wake-up | `server/pkg/controller/push.go:34,59` | n/a | FCM client with Google scope | needs vendor credentials; self-hosted gets none | V, I |
| SS-44 | Stream generation (manual) | `video_preview_service.dart` | duration | transcodes full file on device | 50 GB source on phone: hours [U] | U |
| SS-45 | Upload concurrency | `file_uploader.dart:53-54` | count | 4 uploads, 2 videos | two 50 GB uploads share bandwidth and disk | V |

## 8. Derived arithmetic

All encrypted sizes use `estimate(n) = floor(n / 4 MiB) x (4 MiB + 17) + (n mod 4 MiB + 17 if the remainder is non-zero)`, taken from `crypto.dart:816-831` [V].

| File | Plain bytes | Encrypted bytes | Overhead | 20 MiB parts | 4 MiB chunks | 40 MiB download chunks |
|---|---|---|---|---|---|---|
| 10 GiB | 10,737,418,240 | 10,737,461,760 | 43,520 B | 513 | 2,560 | 257 |
| 50 GB (decimal) | 50,000,000,000 | 50,000,202,657 | 202,657 B | 2,385 | 11,921 | 1,193 |
| 50 GiB | 53,687,091,200 | 53,687,308,800 | 217,600 B | 2,561 | 12,800 | 1,281 |
| 100 GiB | 107,374,182,400 | 107,374,617,600 | 435,200 B | 5,121 | 25,600 | 2,561 |
| 194 GiB | 208,305,913,856 | 208,306,758,144 | 844,288 B | 9,933 | 49,664 | 4,967 |

Transfer time = encrypted bytes x 8 / link rate [I]:

| Link | 50 GB | 194 GiB |
|---|---|---|
| 5 Mbps | 80,000 s = 22.2 h | 333,291 s = 92.6 h |
| 20 Mbps | 20,000 s = 5.56 h | 83,323 s = 23.1 h |
| 100 Mbps | 4,000 s = 1.11 h | 16,665 s = 4.63 h |
| 1000 Mbps | 400 s = 0.11 h | 1,666 s = 0.46 h |

These are line-rate floors. Real throughput [U] is lower. Spike E0-S2 measures it.

## 9. Deltas against `../EVIDENCE.md`

| ID | Delta | Effect |
|---|---|---|
| DL-01 | [V] `estimateEncryptedSize` adds 17 B per 4 MiB chunk and no 24 B header (`crypto.dart:816-831`). The header travels in file metadata [I]. | EVIDENCE.md section 2 overstates overhead by 24 B. No practical effect. |
| DL-02 | [V] The iCloud retry runs one second `originFile` call without a timeout and without cancelling the first call (`upload_data.dart:197-203`). | Two concurrent PhotoKit requests are possible. New hypothesis H-46. |
| DL-03 | [V] The only client-version gate in museum rejects Android clients at or below 0.5.35 outside F-Droid (`server/pkg/api/file.go:313-319,349-385`). It answers HTTP 426 and guards only the file-size handler. | H-33 narrows: a fork cannot lock out clients through this gate. Compatibility risk comes from API feature flags (`ServerApiFlag`, `remotestore/controller.go:107-110`). |
| DL-04 | [V] `releaseAllLocksAcquiredBefore(now - 4 h)` runs at `FileUploader.init` (`file_uploader.dart:127-130`). | A lock older than 4 h dies on the next app start, while the upload may still progress in a background process. New hypothesis H-47. |
| DL-05 | [V] Web gate uses plaintext `>=`, mobile and server use encrypted `>` and `<=`. | Three gates disagree at the boundary. New hypothesis H-48. |
| DL-06 | [V] Temp objects expire after 2 x validity = 14 d (`object_cleanup.go:222-228`). | Uploads that stall for more than 14 d lose server-side multipart state, though URLs lapse at 7 d. |
| DL-07 | [V] `file_copy.go` uses single `CopyObject`. | H-01 confirmed: file copy of an object above 5 GiB fails on AWS S3 [A]; behavior on self-hosted backends [U]. |
| DL-08 | [V] The part PUT retries only on HTTP 520 (`multipart.dart:367-373`). | Transient resets at 20 Mbps abort the part loop and rely on resume. |
