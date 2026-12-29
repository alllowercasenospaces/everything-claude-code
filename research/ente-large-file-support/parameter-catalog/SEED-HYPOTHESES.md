# Seed hypotheses

Each item is a suspected gotcha to confirm or refute by reading source or documentation. Label the outcome [V], [A], [I] or [U]. Record each outcome in `parameters.yaml` or `03-failure-modes.md`, and cite the seed ID (H-nn).

## Server and object store

- **H-01** S3 server-side copy (`CopyObject`) caps at 5 GiB on AWS S3. Museum may copy or replicate objects between buckets. Find every such flow and test its behavior above 5 GiB.
- **H-02** The server issues up to 10,000 presigned part URLs in one response. At 194 GiB that is about 9,933 URLs. Check response size, signing cost, timeouts and client parsing.
- **H-03** Abandoned-upload cleanup jobs or lock tables may expire an upload that is merely slow. Find the TTLs and compare them to transfer time at 20 Mbps.
- **H-04** Presigned multipart URLs stay valid for 7 days, but the authentication token and the client's upload-lock record may expire sooner. Trace each lifetime.
- **H-05** Object stores differ on maximum part count, minimum part size, ETag semantics for multipart objects, checksum headers and CORS. Build a per-backend table for Garage, RustFS, SeaweedFS, Silo and MinIO.
- **H-06** Presigned URLs bind to the host name. A reverse proxy, split-horizon DNS or an HTTP/2 hop can break the signature (#10501, #10616). Define the supported topologies.
- **H-07** Database size columns, API integer types and quota accounting may overflow or reject values above 2^31 or 2^32. Check Go, Postgres, Dart, JavaScript, Swift and Kotlin paths.
- **H-08** Storage quota, subscription state and "no limit" administration interact with the raised file-size limit. Confirm that a quota check does not refuse a valid 50 GB upload.
- **H-09** Server deletion of a very large object may run asynchronously and take long. Check retry, orphan-object and trash-retention behavior.
- **H-10** A raised limit lets a family account fill the pool with one upload. Define per-account quota and monitoring.

## Clients

- **H-11** iOS data protection can make temporary files unreadable while the device is locked. Check the protection class of Ente's temporary and encrypted files.
- **H-12** Without silent push, a self-hosted iOS build uploads only in the foreground or in short background windows. Quantify the foreground time a 50 GB upload needs.
- **H-13** Peak temporary space is about 2 times the file size plus iCloud staging. A phone with Optimized Storage may lack that space. Find the free-space pre-check and the failure behavior.
- **H-14** The 15-second iCloud download timeout followed by unbounded retry may restart a 50 GB iCloud download from zero. Confirm how PhotoKit resumes network downloads.
- **H-15** The code path `asset.originFile` may return the edited rendition rather than the original bytes. Confirm which bytes upload for edited assets, Live Photos, ProRAW and cinematic video (R11, R12).
- **H-16** The client reads, hashes, copies and encrypts the file in separate passes. That multiplies flash writes and wall-clock time. Measure passes and propose a single-pass design.
- **H-17** Thermal throttling and Low Power Mode pause long transfers. Document the behavior and the user guidance.
- **H-18** Dart memory, isolate limits and the `increased-memory-limit` entitlement bound chunk buffers. Check peak memory during per-part MD5 and encryption.
- **H-19** HTTP client send and receive timeouts and keep-alive settings apply to each 20 MiB part. Check them at 5 Mbps.
- **H-20** The web app loads the whole file into ffmpeg-wasm and cannot handle multi-GB videos. Define which client each file-size class must use.
- **H-21** The Electron desktop app reportedly crashes near 4 GB of RAM. Find which operations load whole files.
- **H-22** Android playback fails for original files of 3.24 GB and above (#14457). Find the cause and decide whether iOS shares it.
- **H-23** HDR survives only if playback uses the original file. The SDR derivative tone-maps. Define the playback path for each HDR format.
- **H-24** Deduplication hashes the entire file. Estimate hashing time and memory for 50 GB on each device class.
- **H-25** macOS has no PhotoKit-based Ente app. Define how a Mac ingests iCloud originals in bulk and how desktop watch-folder import behaves at 12 TB.

## Resilience and operations

- **H-26** A VPN flap mid-part, a retried `CompleteMultipartUpload` and the `NoSuchUpload` loop (#14455) interact. Specify idempotency and retry rules.
- **H-27** Museum and the object store must stay consistent. Define backup order, restore order and a consistency check (every database row has an object; every object has a row).
- **H-28** A fresh-install restore needs the database, the objects and the owner's recovery key. Define and rehearse it (R27, R33).
- **H-29** ZFS snapshots keep deleted large objects alive and consume pool space. Define snapshot retention against pool capacity.
- **H-30** ZFS dataset properties affect large sequential media: recordsize, compression, sync, special devices. Recommend settings and justify them.
- **H-31** A scrub or resilver of a 20 TB pool takes long. Define the maintenance window and the alert thresholds.
- **H-32** Bucket-to-bucket migration with rclone changes multipart ETags. Check that museum does not depend on them (R25).
- **H-33** Museum rejects clients whose version is too old (#14579, HTTP 410). A fork that lags upstream may lock out its own clients or the server. Define version pinning.

## Distribution, privacy and legal

- **H-34** An iOS build signed with a free account expires after 7 days. A paid account allows longer profiles and TestFlight. Define the household's renewal path (R18, R29).
- **H-35** GrapheneOS needs a verifiable distribution channel: self-hosted F-Droid repository, Obtainium or Accrescent. Define signing-key custody and update verification (R19).
- **H-36** The independent Android flavor self-updates from a vendor URL. Disable or redirect it in the fork.
- **H-37** Map tiles, ML models, music manifests and payments hosts leak metadata. Prove with a packet capture which hosts a first run contacts (R07).
- **H-38** AGPL section 13 obliges anyone who runs a modified server for network users to offer the source. Define the compliance mechanism for a private family server.
- **H-39** Trademarks and logos: a fork must not imply endorsement. Define the naming and branding changes.
- **H-40** Apple Developer Program terms and any App Store or TestFlight review constraints apply to a self-built app. Confirm what the household may distribute to family devices.

## Product semantics

- **H-41** Live Photos upload as a zipped pair and export as two files. Define the round-trip contract and the hash oracle (R12, R33).
- **H-42** Deletion on the phone, in iCloud and on the server interact. Define "free up space" so that it never removes the only copy (R24).
- **H-43** Shared-album viewers must decrypt large videos on their own devices. Define bandwidth, storage and role semantics (R22).
- **H-44** Device attribution depends on session metadata, not EXIF. Find what the server records per upload (R23).
- **H-45** Search, face grouping and ML indexing may sample frames from very long videos. Define the cost and the privacy posture (R06).
