# Selection criteria (R01 to R33)

A household replaces iCloud for family photo and HDR video storage. These 33 criteria define "done". Each carries a stable ID (R01 to R33) that the manifest, the traceability matrix and the test plan reference. Criterion R10 (individual file size) is the one this effort exists to satisfy; R33 is the acceptance proof.

Priority: items R01 to R29 are required; R30 to R32 are preferred and rank separately; R33 is the selection proof.

## Required: privacy, hosting and control

| ID | Name | Criterion |
|---|---|---|
| R01 | Hosting | Self-hosted on TrueNAS; independent of vendor infrastructure. HPC: not required. |
| R02 | Open source | Auditable server, clients and encryption implementation; documented protocols, APIs and export formats. |
| R03 | Zero-knowledge storage | Encrypt originals, videos, thumbnails and previews on trusted clients. The NAS, NAS administrators, vendors and relay operators cannot view them. |
| R04 | Key custody | Owner-controlled client keys; long password-manager-generated passphrases; off-NAS recovery material; unlock on authorized devices. No vendor key escrow. |
| R05 | Encryption coverage | Encrypt in transit and at rest. Operate over TrueNAS-encrypted storage. Document what remains visible to the server, including filenames, sizes, timestamps, GPS, album names and sharing relationships. |
| R06 | Private processing | Generate previews, search indexes, face recognition or AI tags on trusted clients wherever plaintext is required. No third-party media processing, scanning or training. |
| R07 | Offline operation | Local login, upload, browse, search, playback and export continue when the NAS has no internet access. No mandatory vendor account, telemetry, analytics, activation or relay. |
| R08 | Remote access | Office LAN always available to authorized devices. Remote access independently switchable through an owner-controlled VPN compatible with the office gateway. No public NAS ports required. |

## Required: scale, originals and migration

| ID | Name | Criterion |
|---|---|---|
| R09 | Library scale | Support 12 TB immediately, about 20 TB within a year, and continued growth. No application-imposed total-library, item-count or per-user ceiling that prevents expansion. |
| R10 | Individual file size | No application-imposed per-file ceiling. HDR videos exceeding 50 GB must upload, appear in the normal timeline, play and download intact. This applies to the iOS client as well as the server. |
| R11 | Original fidelity | Preserve the exact original bytes, resolution, codec, HDR and color metadata, audio tracks and embedded metadata. Store playback derivatives separately. Permit byte-for-byte verification after export. |
| R12 | Apple media types | Handle HEIC/HEIF, JPEG, RAW/ProRAW, MOV/HEVC, Live Photo still/video pairs, portraits, bursts, slow motion and time-lapse. Disclose which Apple-specific effects survive import, playback and export. |
| R13 | iCloud ingest | Import full-resolution iCloud originals with optimized device storage enabled. A 1 TB iPhone or iPad must be able to migrate a 12 TB library without staging all 12 TB locally. |
| R14 | Unattended transfer | Initial import and ongoing backup need minimal supervision. Persist progress across app restarts, device reboots, Wi-Fi interruptions and server downtime. Disclose iOS foreground requirements and whether an interrupted 50 GB+ file resumes mid-file. |
| R15 | Completeness | Report completed, pending, skipped, duplicate, unsupported and failed items. Retry individual failures. Reconcile the source inventory against stored originals before retiring iCloud. |
| R16 | Deduplication | Recognize the same original across repeated imports and devices. Preserve distinct edits, Live Photo components, ownership and source-device associations. |
| R17 | Metadata | Preserve capture time, time zone, GPS, orientation, camera details, filenames, captions and keywords. Distinguish embedded metadata from information held only in Apple Photos. |

## Required: clients, gallery and family access

| ID | Name | Criterion |
|---|---|---|
| R18 | iOS and iPadOS | Native automatic camera-roll backup; access to iCloud-only originals; local library optimization; full-resolution retrieval on demand. Document background sync, temporary-space needs and behavior while locked. |
| R19 | GrapheneOS | Automatic photo and video backup and gallery access without a Google account, Google Play Services or Play Store installation. Support a verifiable app distribution and update channel. |
| R20 | macOS and Linux | Browse, search, upload, download and bulk-export originals from either platform. Support large imports without manually selecting each file. |
| R21 | Gallery | Unified photo and video timeline, albums, fast thumbnails, full-screen viewing, search and playback. Identify where the replacement app integrates with native iOS Photos and where users must open its own gallery. |
| R22 | Family access | Separate accounts and private libraries; selectively shared albums or folders; viewer versus contributor permissions; device-specific access restrictions and revocation. |
| R23 | Device attribution | Identify which phone, tablet or computer uploaded an item, independently of the camera named in its EXIF data. |
| R24 | Deletion semantics | Explicit behavior for deleting from the phone, iCloud, shared albums or server. Local space reclamation must preserve the backed-up original. Provide recoverable deletion and a defined retention period. |

## Required: portability, recovery and longevity

| ID | Name | Criterion |
|---|---|---|
| R25 | Storage migration | Move the library to larger drives or replacement NAS hardware while preserving originals, catalog, metadata, permissions and client associations. Document whether clients must rescan, rehash or re-upload. |
| R26 | Exit path | Bulk-export originals in their native formats, with documented sidecars or manifests for metadata and relationships. Recovery must remain possible if the project or vendor disappears. |
| R27 | Disaster recovery | Back up and restore encrypted media, catalog and database, configuration, and owner-held keys. Support independent encrypted offsite copies and a documented fresh-install restore. |
| R28 | Operations | Show storage usage and growth, thumbnail and transcode overhead, per-device backup progress, last successful sync and actionable failures. Provide logs or an API suitable for a local dashboard. |
| R29 | Maintenance | Active security updates, documented upgrades, database migrations, rollback and recovery procedures, and sustainable operating costs. Assess long-term maintainability against a decade of use. |

## Preferred: rank separately from hard requirements

| ID | Name | Criterion |
|---|---|---|
| R30 | Existing album membership | Preserve Apple Photos albums, nested folders, shared-album membership, and one photo's membership in multiple albums. High value, lower priority than privacy, original fidelity and dependable 50 GB+ transfers. |
| R31 | Apple Photos parity | Preserve favorites, hidden status, edited appearance alongside originals, people labels and shared-library organization. Assess maps, private face and object search, and offline favorites individually. |
| R32 | Cryptographic longevity | Document algorithms, key rotation, device enrollment and the ability to upgrade encryption over time. Prefer audited post-quantum protection where available. |

## Selection proof

| ID | Name | Criterion |
|---|---|---|
| R33 | Acceptance | Demonstrate a real 50 GB+ HDR iCloud video moving from an optimized iOS device to the private server, surviving an interrupted transfer, playing with HDR on a compatible display, and exporting with a matching original-file hash. Also demonstrate a Live Photo round trip, second-account access denial, offline LAN operation, and recovery on a fresh installation using owner-held material. |
