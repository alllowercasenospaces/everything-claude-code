# Cross-check matrices: Ente large-file support

Generated from `manifest/lof.manifest.json` by `tools/lof.js render`. As of 2026-12-11. Do not edit by hand. Day 0 is 2026-12-11; offsets are elapsed days and are estimates [I].

## 1. Schedule

| Gate | Name | Finish (day) | Date | Critical chain |
|---|---|---|---|---|
| G0 | Path decision | 3.25 | 2026-12-15 | WP-01 > WP-03 > WP-40 > G0 |
| G1 | First round trip | 5.25 | 2026-12-17 | WP-01 > WP-03 > WP-40 > G0 > WP-05 > G1 |
| G2 | iOS acceptance | 10.25 | 2026-12-22 | WP-01 > WP-03 > WP-40 > G0 > WP-05 > WP-13 > WP-14 > G2 |
| G3 | HDR playback and export | 9.25 | 2026-12-21 | WP-01 > WP-03 > WP-40 > G0 > WP-05 > G1 > WP-15 > WP-43 > G3 |
| G4 | Operate and recover | 11.75 | 2026-12-23 | WP-01 > WP-03 > WP-40 > G0 > WP-05 > WP-90 > WP-66 > G4 |

## 2. Epoch by line of effort

`*` marks a stretch package that does not block its gate. `†` marks a conditional package that runs only if a gate triggers a pivot.

| Line of effort | E0 Spikes and baselines · day 0-3.25 | E1 Minimal fork and first round trip · day 3.25-5.25 | E2 iOS acceptance and failure handling · day 5.25-10.25 | E3 Playback, download and export at scale · day 5.25-9.25 | E4 Operate, recover and sustain · day 5.25-11.75 | E5 Upstream convergence · rolling |
|---|---|---|---|---|---|---|
| L1 Server and object store | WP-01 WP-02 WP-03 | WP-04 WP-05 | WP-06 WP-08 | - | - | WP-07 |
| L2 iOS client | WP-10 WP-11 | WP-12 | WP-13 WP-14 | WP-15 | WP-16 | - |
| L3 Android and GrapheneOS client | WP-20 | WP-21 | WP-22 | WP-23 | - | - |
| L4 Desktop, web and CLI | WP-30 | WP-31 WP-32 | WP-33 | WP-34 | - | - |
| L5 Playback, download and export | WP-40 | - | - | WP-41* WP-42 WP-43 WP-44 | - | - |
| L6 Privacy, telemetry and crypto statement | WP-50 | WP-51 | WP-52 WP-84 | - | WP-53 | - |
| L7 Verification and validation | WP-60 WP-61 WP-67 | WP-62 | WP-63 WP-64 WP-68 | - | WP-65 WP-66 | - |
| L8 Build, release and supply chain | WP-70 | WP-71 | WP-72 | - | WP-73 | - |
| L9 Legal, licensing and governance | WP-80 WP-81 | WP-82 WP-83 | - | - | - | - |
| L10 Operations, recovery and capacity | - | - | WP-90 WP-91 | - | WP-92 WP-93 WP-94 | - |
| L11 Upstream and community | WP-100 | WP-101 | - | - | WP-103 | WP-102 WP-104 |
| L12 Contingency and competitor watch | WP-110† WP-111 | - | WP-112 | - | - | WP-113 |
| Exit gate | G0 Path decision | G1 First round trip | G2 iOS acceptance | G3 HDR playback and export | G4 Operate and recover | rolling |

## 3. Work packages

| ID | Epoch | Line | Type | Lead | Days | Start | Finish | Depends on | Requirements | Title |
|---|---|---|---|---|---|---|---|---|---|---|
| WP-01 | E0 | L1 | spike | both | 1.5 | 0 | 1.5 | - | R01 R09 R10 R25 | Object-store rig and multipart limits |
| WP-02 | E0 | L1 | spike | agent | 1 | 0 | 1 | - | R10 R25 R27 | Museum size-sensitive flow audit |
| WP-03 | E0 | L1 | spike | both | 0.25 | 1.5 | 1.75 | WP-01 | R10 | Execute the internalUser stopgap |
| WP-10 | E0 | L2 | spike | owner | 1.5 | 0 | 1.5 | - | R18 R29 | iOS build, signing and install feasibility |
| WP-11 | E0 | L2 | spike | owner | 1 | 1.75 | 2.75 | WP-03 WP-60 | R10 R14 R18 | Stock iOS app, 15 GiB upload via stopgap |
| WP-20 | E0 | L3 | spike | both | 1.5 | 0 | 1.5 | - | R07 R19 | Android F-Droid flavor build and egress check |
| WP-30 | E0 | L4 | spike | both | 1 | 1.75 | 2.75 | WP-03 WP-60 | R10 R20 | Desktop 15 GiB upload and memory profile |
| WP-40 | E0 | L5 | spike | owner | 1.5 | 1.75 | 3.25 | WP-03 WP-60 | R10 R11 | Playback and download baseline at 3, 10 and 20 GiB |
| WP-50 | E0 | L6 | spike | both | 1 | 1.5 | 2.5 | WP-01 | R06 R07 | Egress inventory by packet capture |
| WP-60 | E0 | L7 | build | both | 1 | 0 | 1 | - | R10 R11 | Fixture ladder and hash manifests |
| WP-61 | E0 | L7 | doc | agent | 1.5 | 0 | 1.5 | - | R10 R14 | Test plan and oracles |
| WP-67 | E0 | L7 | audit | agent | 1.5 | 0 | 1.5 | - | audit set | Conformance triage of stock Ente against R01-R33 |
| WP-70 | E0 | L8 | decision | agent | 0.5 | 0 | 0.5 | - | R29 | Fork strategy decision |
| WP-80 | E0 | L9 | doc | agent | 0.5 | 0 | 0.5 | - | R02 | AGPL section 13 compliance plan |
| WP-81 | E0 | L9 | doc | agent | 0.5 | 0 | 0.5 | - | R02 | Trademark and branding plan |
| WP-100 | E0 | L11 | doc | agent | 0.5 | 0 | 0.5 | - | R10 | Upstream discussion draft |
| WP-110† | E0 | L12 | spike | both | 2 | 0 | 2 | - | R10 | Stingle and c2FmZQ contingency spike |
| WP-111 | E0 | L12 | doc | agent | 1 | 0 | 1 | - | R03 R10 | Re-verify unreachable competitor sources |
| WP-04 | E1 | L1 | build | agent | 0.5 | 0 | 0.5 | - | R10 | Server limit patch, tests and image digest |
| WP-05 | E1 | L1 | build | both | 2 | 3.25 | 5.25 | WP-01 | R01 R05 R08 R09 | TrueNAS deployment as a Custom App |
| WP-12 | E1 | L2 | build | both | 1 | 3.25 | 4.25 | WP-10 | R07 R10 R18 | Patched iOS build on a test device |
| WP-21 | E1 | L3 | build | both | 1.5 | 3.25 | 4.75 | WP-20 | R19 R29 | Signed Android APK and distribution channel |
| WP-31 | E1 | L4 | build | agent | 1 | 0 | 1 | - | R10 R20 | Web and desktop patch and packages |
| WP-32 | E1 | L4 | test | both | 1.5 | 3.25 | 4.75 | WP-04 WP-31 WP-60 WP-01 | R03 R10 R11 R26 | G1 round trip: 50 GB desktop upload, kill, resume, export, hash |
| WP-51 | E1 | L6 | build | both | 1.5 | 3.25 | 4.75 | WP-50 | R06 R07 | Telemetry patch, model mirror and DNS sinkhole |
| WP-62 | E1 | L7 | build | agent | 1.5 | 3.25 | 4.75 | WP-60 | R10 R14 | Upload, interrupt and export harness |
| WP-71 | E1 | L8 | build | agent | 2 | 3.25 | 5.25 | WP-70 | R02 R29 | CI and reproducible builds |
| WP-82 | E1 | L9 | doc | agent | 0.5 | 3.25 | 3.75 | - | R18 R19 | Platform terms review |
| WP-83 | E1 | L9 | doc | agent | 0.5 | 3.25 | 3.75 | - | R29 | Governance for the fork |
| WP-101 | E1 | L11 | doc | owner | 0.25 | 3.25 | 3.5 | WP-100 | R10 | Maintainer outreach |
| WP-06 | E2 | L1 | test | both | 2 | 5.25 | 7.25 | WP-05 WP-32 | R10 R14 R28 | Server soak: concurrent 50 GB uploads, disk full, restarts |
| WP-08 | E2 | L1 | test | agent | 1 | 5.25 | 6.25 | WP-05 | R10 R22 | Shared-file copy at size |
| WP-13 | E2 | L2 | test | owner | 3 | 5.25 | 8.25 | WP-12 WP-05 | R13 R14 R18 | iCloud-optimized 50 GB ingest test and guards |
| WP-14 | E2 | L2 | build | both | 2 | 8.25 | 10.25 | WP-13 | R14 R18 | Upload robustness fixes |
| WP-22 | E2 | L3 | test | owner | 1.5 | 5.25 | 6.75 | WP-21 WP-05 | R10 R14 R19 | Android 50 GB upload with resume |
| WP-33 | E2 | L4 | build | both | 3 | 5.25 | 8.25 | WP-31 WP-05 | R13 R20 | Bulk import path for a 12 TB library |
| WP-52 | E2 | L6 | test | both | 1 | 5.25 | 6.25 | WP-05 WP-51 | R07 R08 | Offline LAN test, 24 hours |
| WP-63 | E2 | L7 | test | both | 2 | 5.25 | 7.25 | WP-62 WP-05 | R14 | Fault-injection matrix |
| WP-64 | E2 | L7 | test | owner | 1 | 8.25 | 9.25 | WP-13 | R33 | R33 rehearsal and evidence protocol |
| WP-68 | E2 | L7 | audit | both | 2 | 5.25 | 7.25 | WP-12 WP-05 | audit set | Hands-on conformance audit of stock behavior |
| WP-72 | E2 | L8 | build | agent | 1 | 5.25 | 6.25 | WP-71 | R29 | Provenance and reproducibility checks |
| WP-84 | E2 | L6 | doc | agent | 1 | 5.25 | 6.25 | - | R05 R32 | Encryption coverage and server-visibility statement |
| WP-90 | E2 | L10 | build | both | 1.5 | 5.25 | 6.75 | WP-05 | R28 | Monitoring and dashboards |
| WP-91 | E2 | L10 | doc | agent | 1 | 5.25 | 6.25 | WP-05 | R09 R28 | Capacity model |
| WP-112 | E2 | L12 | doc | agent | 0.5 | 5.25 | 5.75 | - | R10 | Hybrid vault fallback design |
| WP-15 | E3 | L2 | test | owner | 2 | 5.25 | 7.25 | WP-12 WP-32 | R10 R11 R12 R21 | iOS HDR original playback and downloads at 3, 10 and 50 GB |
| WP-23 | E3 | L3 | test | both | 2 | 5.25 | 7.25 | WP-21 WP-32 | R10 R21 | Android playback failure at 3 GB and above |
| WP-34 | E3 | L4 | build | agent | 2 | 5.25 | 7.25 | WP-32 | R11 R12 R26 | Export tool with manifest and hash verification |
| WP-41* | E3 | L5 | build | agent | 4 | 7.25 | 11.25 | WP-15 | R10 R11 R21 | Ranged-decrypt streaming of originals (stretch) |
| WP-42 | E3 | L5 | decision | agent | 0.5 | 5.25 | 5.75 | - | R11 R21 | HDR derivative decision |
| WP-43 | E3 | L5 | build | agent | 2 | 7.25 | 9.25 | WP-15 | R10 R14 | Resumable download with disk preflight |
| WP-44 | E3 | L5 | test | owner | 2 | 7.25 | 9.25 | WP-12 WP-34 | R12 R33 | Live Photo and Apple media-type matrix |
| WP-53 | E4 | L6 | build | both | 1 | 5.25 | 6.25 | WP-51 | R07 | Continuous egress monitoring |
| WP-65 | E4 | L7 | test | owner | 2 | 9.25 | 11.25 | WP-64 WP-92 WP-15 WP-44 | R03 R04 R07 R22 R27 R33 | Final R33 acceptance |
| WP-66 | E4 | L7 | test | both | 5 | 6.75 | 11.75 | WP-90 WP-05 | R09 R28 | Five-day soak |
| WP-73 | E4 | L8 | drill | agent | 0.5 | 5.25 | 5.75 | WP-71 | R29 | Rebase drill |
| WP-92 | E4 | L10 | build | both | 3 | 5.25 | 8.25 | WP-05 | R04 R27 | Backup and disaster recovery |
| WP-93 | E4 | L10 | doc | agent | 2 | 8.25 | 10.25 | WP-92 | R25 R29 | Runbooks |
| WP-94 | E4 | L10 | drill | both | 1.5 | 8.25 | 9.75 | WP-92 | R25 | Storage-migration drill |
| WP-16 | E4 | L2 | doc | agent | 1 | 10.25 | 11.25 | WP-14 | R14 R18 R29 | iOS operations guide |
| WP-103 | E4 | L11 | doc | agent | 0.5 | 11.25 | 11.75 | WP-65 | R10 | Evidence update to the upstream discussion |
| WP-07 | E5 | L1 | build | agent | 1.5 | 0.5 | 2 | WP-04 | R10 R29 | Server flag for the maximum file size |
| WP-102 | E5 | L11 | build | agent | 3 | 4.75 | 7.75 | WP-07 WP-32 | R10 R29 | Upstreamable client and server design |
| WP-104 | E5 | L11 | doc | agent | 0.5 | 0 | 0.5 | - | R29 | Track upstream releases and advisories |
| WP-113 | E5 | L12 | doc | agent | 0.5 | 0 | 0.5 | - | R10 | Competitor re-check cadence |

Lead split (excluding conditional packages): agent 31, owner 10, both 23.

## 4. Requirement by gate

`V` = the gate verifies the requirement. `R` = the gate reports a stock-behavior verdict. Impact: direct (this effort changes it), guard (must not regress; tested here), baseline (stock behavior only; audited).

| ID | Requirement | Impact | Stock verdict | Lead | G0 | G1 | G2 | G3 | G4 | Required work packages |
|---|---|---|---|---|---|---|---|---|---|---|
| R01 | Hosting | guard | unknown | L1 | V | - | - | - | - | WP-01 WP-05 |
| R02 | Open source | guard | meets | L9 | R | V | - | - | - | WP-80 WP-81 WP-71 |
| R03 | Zero-knowledge storage | guard | meets | L7 | R | V | - | - | V | WP-111 WP-32 WP-65 |
| R04 | Key custody | guard | unknown | L10 | R | - | - | - | V | WP-65 WP-92 |
| R05 | Encryption coverage | guard | unknown | L6 | R | - | V | - | - | WP-05 WP-84 |
| R06 | Private processing | guard | partial | L6 | R | V | - | - | - | WP-50 WP-51 |
| R07 | Offline operation | guard | partial | L6 | R | V | - | - | V | WP-20 WP-50 WP-12 WP-51 WP-52 WP-53 WP-65 |
| R08 | Remote access | guard | unknown | L1 | R | V | - | - | - | WP-05 WP-52 |
| R09 | Library scale | guard | unknown | L10 | R | - | - | - | V | WP-01 WP-05 WP-91 WP-66 |
| R10 | Individual file size | direct | gap | L1 | V | V | V | V | - | WP-01 WP-02 WP-03 WP-11 WP-30 WP-40 WP-60 WP-61 WP-100 WP-111 WP-04 WP-12 WP-31 WP-32 WP-62 WP-101 WP-06 WP-08 WP-22 WP-112 WP-15 WP-23 WP-43 WP-103 WP-07 WP-102 WP-113 |
| R11 | Original fidelity | direct | unknown | L5 | R | V | - | V | - | WP-40 WP-60 WP-32 WP-15 WP-34 WP-42 |
| R12 | Apple media types | direct | unknown | L5 | R | - | - | V | - | WP-15 WP-34 WP-44 |
| R13 | iCloud ingest | direct | unknown | L2 | R | - | V | - | - | WP-13 WP-33 |
| R14 | Unattended transfer | direct | partial | L2 | R | - | V | - | - | WP-11 WP-61 WP-62 WP-06 WP-13 WP-14 WP-22 WP-63 WP-43 WP-16 |
| R15 | Completeness | baseline | unknown | L7 | R | - | R | - | - | (audit only) |
| R16 | Deduplication | baseline | unknown | L7 | R | - | R | - | - | (audit only) |
| R17 | Metadata | baseline | unknown | L7 | R | - | R | - | - | (audit only) |
| R18 | iOS and iPadOS | direct | partial | L2 | V | - | V | - | - | WP-10 WP-11 WP-12 WP-82 WP-13 WP-14 WP-16 |
| R19 | GrapheneOS | guard | unknown | L3 | R | V | - | - | - | WP-20 WP-21 WP-82 WP-22 |
| R20 | macOS and Linux | guard | unknown | L4 | R | V | - | - | - | WP-30 WP-31 WP-33 |
| R21 | Gallery | direct | unknown | L5 | R | - | R | V | - | WP-15 WP-23 WP-42 |
| R22 | Family access | guard | unknown | L7 | R | - | - | - | V | WP-08 WP-65 |
| R23 | Device attribution | baseline | unknown | L7 | R | - | R | - | - | (audit only) |
| R24 | Deletion semantics | baseline | unknown | L7 | R | - | R | - | - | (audit only) |
| R25 | Storage migration | guard | unknown | L10 | R | - | - | - | V | WP-01 WP-02 WP-93 WP-94 |
| R26 | Exit path | direct | partial | L4 | R | V | - | V | - | WP-32 WP-34 |
| R27 | Disaster recovery | guard | unknown | L10 | R | - | - | - | V | WP-02 WP-65 WP-92 |
| R28 | Operations | guard | unknown | L10 | R | - | - | - | V | WP-06 WP-90 WP-91 WP-66 |
| R29 | Maintenance | guard | unknown | L8 | R | - | - | - | V | WP-10 WP-70 WP-21 WP-71 WP-83 WP-72 WP-73 WP-93 WP-16 WP-07 WP-102 WP-104 |
| R30 | Existing album membership | baseline | unknown | L7 | R | - | R | - | - | (audit only) |
| R31 | Apple Photos parity | baseline | unknown | L7 | R | - | R | - | - | (audit only) |
| R32 | Cryptographic longevity | guard | partial | L6 | R | - | V | - | - | WP-84 |
| R33 | Acceptance | direct | gap | L7 | R | - | V | V | V | WP-64 WP-44 WP-65 |

## 5. R10 decomposition

| ID | Statement | Gates |
|---|---|---|
| R10.1 | The server accepts an encrypted object of at least 194 GiB. | G1 |
| R10.2 | The iOS client uploads a 50 GB+ asset, including an iCloud-optimized one. | G2 |
| R10.3 | An interrupted upload resumes mid-file after app kill, network loss or server restart. | G1 G2 |
| R10.4 | The item appears in the normal timeline with a thumbnail and metadata. | G2 |
| R10.5 | The original plays with HDR intact on iOS, macOS and Android. | G3 |
| R10.6 | The original downloads resumably and exports with a matching hash. | G1 G3 |
| R10.7 | The whole path runs over LAN or VPN with no vendor egress. | G1 G4 |
| R10.8 | A 50 GB object restores from backup and verifies by hash. | G4 |

## 6. Gates

### G0 Path decision

Decision: GO to E1 if C1, C3 and C4 pass. PIVOT to Option E if C4 fails with no alternate iOS route in 3 days, or if C7 finds two or more hard gaps unrelated to file size. HOLD if C1 fails.

| Criterion | Metric | Pass threshold | Method |
|---|---|---|---|
| G0.C1 | 10,000-part multipart upload (5 MiB parts, about 48.8 GiB) on at least one S3 backend with museum-issued URLs | CompleteMultipartUpload returns 200 and the object hash equals the source | WP-01 log and SHA-256 |
| G0.C2 | Stock iOS app uploads 15 GiB through the internalUser stopgap | Outcome recorded with logs (information gate) | WP-03, WP-11 |
| G0.C3 | Museum flows that scale with object size | 0 unclassified flows at 5 GiB or more; each flow marked safe or unsafe with evidence | WP-02 table |
| G0.C4 | iOS build with own bundle ID installs and logs in to the test server on one device | Pass; renewal path documented | WP-10 |
| G0.C5 | Foreground upload baseline at 15 GiB | Wall-clock, temporary space and thermal events recorded; after force-quit, fewer than 5% of completed parts re-send | WP-11 |
| G0.C6 | Playback and download matrix at 3, 10 and 20 GiB | Every cell filled with pass, fail or HDR flag | WP-40 |
| G0.C7 | Conformance triage of stock Ente | All 33 criteria carry a verdict with evidence; hard gaps counted | WP-67 |

### G1 First round trip

Decision: Pass opens E2, E3 and E4. Fail returns to E1 with a root-cause note.

| Criterion | Metric | Pass threshold | Method |
|---|---|---|---|
| G1.C1 | Synthetic 50 GB (decimal) 10-bit HLG HEVC file uploads through the desktop app on the LAN | Completes; interrupted at 40-60% by killing the client; resumes without re-sending more than 10% of completed parts | WP-32 museum logs |
| G1.C2 | Exported copy of the same file via CLI and desktop download | SHA-256 equals the source | WP-32 |
| G1.C3 | Stored object content | Object bytes differ from plaintext and decrypt only with client keys | WP-32 inspection |
| G1.C4 | Vendor-host connections during a first-run capture | 0 connections outside the allowlist | WP-50, WP-51 capture |
| G1.C5 | Server build reproducibility | Two builds from the same commit give the same image digest | WP-04, WP-71 |
| G1.C6 | Museum memory during the upload | Peak resident memory does not grow with object size [threshold set after WP-01] | WP-32 metrics |
| G1.C7 | Machine-learning model downloads on first run | Models load from the LAN mirror; 0 requests reach the vendor model host | WP-51 capture |
| G1.C8 | Deployment topology on TrueNAS | Museum and the S3 endpoint answer at one address from LAN and VPN clients; an external scan finds 0 open public ports | WP-05 |
| G1.C9 | Android build without Google services | APK builds from source, signs with the owner-held key, installs on GrapheneOS and logs in | WP-21 |
| G1.C10 | Source availability and build provenance | Patched source is published to network users; an SBOM accompanies each artifact | WP-71 |

### G2 iOS acceptance

Decision: Pass proves the iOS half of R33. Fail triggers a root-cause review and the Mac-ingest alternative route.

| Criterion | Metric | Pass threshold | Method |
|---|---|---|---|
| G2.C1 | Real 50 GB+ HDR video that exists only in iCloud on an Optimized-Storage iPhone | Uploads to the TrueNAS server and appears in the timeline with a thumbnail | WP-13, WP-64 |
| G2.C2 | Interruptions: app kill, 5 minutes of airplane mode, server restart, VPN reconnect, process restart after 4 hours of upload on a throttled uplink | Each survived; upload completes without data loss | WP-13, WP-63 |
| G2.C3 | Hash of the exported file | Equals SHA-256 of the unmodified original exported from Photos on a Mac | WP-64 |
| G2.C4 | Temporary space and foreground time | Measured and documented for 50 GB | WP-13, WP-14 |
| G2.C5 | Fault-injection matrix | At least 90% of cases pass; no case loses data | WP-63 |
| G2.C6 | Stock-behavior audit of R15-R17, R21, R23, R24, R30, R31 | Every item carries a verdict with reproduction steps | WP-68 |
| G2.C7 | Encryption coverage and server-visibility statement | Lists every field the server stores in plaintext, checked against a database dump; names the algorithms, key hierarchy and rotation path | WP-84 |

### G3 HDR playback and export

Decision: Pass proves the playback half of R33. Fail files upstream issues and picks the streaming stretch WP-41.

| Criterion | Metric | Pass threshold | Method |
|---|---|---|---|
| G3.C1 | Original plays with HDR on an HDR display from iPhone or iPad and Mac | ffprobe shows PQ or HLG transfer; display indicator shows HDR; no tone-mapped derivative used | WP-15 screen recording |
| G3.C2 | 3 GB, 10 GB and 50 GB originals download and play on iOS, desktop and Android | All 9 cells pass, or each failure has a filed upstream issue and a workaround | WP-15, WP-23 |
| G3.C3 | Live Photo round trip | Still and video hashes equal the source components | WP-44 |
| G3.C4 | Interrupted download | Resumes and completes with a matching hash | WP-43 |
| G3.C5 | Export manifest | Sidecar lists every file with SHA-256 and album relationships | WP-34 |

### G4 Operate and recover

Decision: Pass completes R33 and declares the build operational. Fail blocks retirement of iCloud.

| Criterion | Metric | Pass threshold | Method |
|---|---|---|---|
| G4.C1 | Disaster-recovery drill on a fresh host | Database and objects restore; a fresh client signs in with the recovery key; 3 random files of 10 GiB or more verify by hash | WP-65, WP-92 |
| G4.C2 | Second-account denial | Account B cannot list, fetch or decrypt account A's large file | WP-65 |
| G4.C3 | 24-hour offline LAN run | Login, upload, browse, search, play and export pass with the internet blocked | WP-52, WP-65 |
| G4.C4 | Upstream rebase drill | Patch queue rebased onto the newest upstream tag within 1 hour; tests green | WP-73 |
| G4.C5 | Storage-migration drill | Bucket moved; clients continue; sampled hashes equal | WP-94 |
| G4.C6 | Five-day soak | No unexplained alert; scrub and restore succeed | WP-66 |
| G4.C7 | Shared-file copy at size | A contributor saves a shared 6 GiB video and a shared 50 GB video into a private library; the copies hash equal to the source | WP-08 |

## 7. Options

Weights: Satisfies R10 30, Time to first proof 15, Low maintenance 15, Privacy and control 10, iOS feasibility 15, Upstream alignment 5, Low delivery risk 10. Scores are expert judgments from 1 (poor) to 5 (strong) [I]. A knockout option fails R10 or R21 as a final answer and serves only as an interim step.

| Option | Name | Satisfies R10 | Time to first proof | Low maintenance | Privacy and control | iOS feasibility | Upstream alignment | Low delivery risk | Weighted % | Knockout |
|---|---|---|---|---|---|---|---|---|---|---|
| A | Constants patch | 5 | 5 | 3 | 5 | 3 | 2 | 3 | 81 | no |
| B | Administrator stopgap | 1 | 5 | 5 | 4 | 5 | 3 | 4 | 70 | yes |
| C | Configurable limit | 5 | 3 | 4 | 5 | 3 | 5 | 3 | 81 | no |
| D | Maintained fork | 5 | 3 | 2 | 5 | 3 | 2 | 3 | 72 | no |
| E | Alternative stack | 2 | 2 | 2 | 3 | 3 | 1 | 2 | 44 | no |
| F | Hybrid vault lane | 2 | 4 | 3 | 4 | 3 | 1 | 3 | 57 | yes |

## 8. Risks

| ID | Risk | Category | L | I | D | Score | Band | RPN | Gate | Mitigating packages | Label | Catalog |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RK-02 | Foreground-only upload forces babysitting for 50 GB transfers | client | 4 | 4 | 2 | 16 | High | 32 | G2 | WP-11 WP-14 WP-16 WP-33 | A | CR-01 |
| RK-13 | Ente fails other hard criteria regardless of file size (R13, R22, R23, R24) | product | 3 | 5 | 3 | 15 | High | 45 | G0 | WP-67 WP-68 WP-110 WP-112 | U | - |
| RK-01 | iOS build cannot be signed, installed or renewed | distribution | 3 | 5 | 2 | 15 | High | 30 | G0 | WP-10 WP-12 WP-82 | I | CR-16 |
| RK-03 | Playback or download fails above 3 GB on iOS, as reported on Android | client | 3 | 5 | 2 | 15 | High | 30 | G3 | WP-40 WP-15 WP-23 WP-41 WP-43 | I | CR-04 |
| RK-05 | A server flow breaks above 5 GiB (copy, replication or cleanup) | server | 3 | 4 | 4 | 12 | Medium | 48 | G0 | WP-02 WP-06 | U | - |
| RK-06 | TrueNAS S3 backend fails at 10,000 parts or behind HTTP/2 | platform | 3 | 4 | 3 | 12 | Medium | 36 | G0 | WP-01 WP-05 | A | CR-07 CR-08 |
| RK-07 | Fork maintenance outpaces the owner (API removals, version gates) | sustainment | 4 | 3 | 3 | 12 | Medium | 36 | G4 | WP-70 WP-71 WP-73 WP-102 WP-104 | I | CR-14 |
| RK-10 | iCloud download of a 50 GB original restarts after interruption | client | 3 | 4 | 3 | 12 | Medium | 36 | G2 | WP-13 WP-33 | U | CR-02 |
| RK-25 | The upload-lock sweep frees locks older than 4 hours, so a long transfer can lose its lock before commit | client | 3 | 4 | 3 | 12 | Medium | 36 | G2 | WP-13 WP-14 | V | CR-23 |
| RK-29 | A network error during the commit call discards a finished upload, so a 50 GB transfer restarts from zero | client | 3 | 4 | 3 | 12 | Medium | 36 | G2 | WP-13 WP-14 WP-63 | V | CR-24 |
| RK-30 | Download or playback needs about 2 times the file size in free space on the viewing device, and the video cache keeps originals with no byte cap | media | 4 | 3 | 3 | 12 | Medium | 36 | G3 | WP-40 WP-15 WP-43 | I | CR-30 |
| RK-09 | Phone runs out of temporary space (about 2x the file size) | client | 4 | 3 | 1 | 12 | Medium | 12 | G2 | WP-13 WP-14 | I | CR-03 |
| RK-12 | Data loss through DR gaps (database and objects mismatch, lost recovery key) | operations | 2 | 5 | 4 | 10 | Medium | 40 | G4 | WP-92 WP-93 WP-65 | I | CR-09 CR-10 |
| RK-26 | Uploaded bytes differ from the iCloud original (an edited or transcoded rendition reaches the server) | client | 2 | 5 | 4 | 10 | Medium | 40 | G2 | WP-13 WP-64 WP-44 | U | CR-06 |
| RK-31 | Assets, albums or metadata go missing in migration and nobody notices before iCloud is retired | operations | 2 | 5 | 4 | 10 | Medium | 40 | G4 | WP-65 WP-68 WP-34 | I | CR-28 |
| RK-27 | Free up space removes the only copy of a large video before the server holds a verified object | client | 2 | 5 | 3 | 10 | Medium | 30 | G2 | WP-68 WP-14 | I | - |
| RK-20 | Single-owner knowledge loss | sustainment | 3 | 3 | 3 | 9 | Medium | 27 | G4 | WP-83 WP-93 | I | - |
| RK-23 | Dolby Vision, ProRes or spatial video fail in client players | media | 3 | 3 | 3 | 9 | Medium | 27 | G3 | WP-44 WP-60 | U | - |
| RK-11 | Vendor egress persists (models, updates, maps, crash reports) | privacy | 3 | 3 | 2 | 9 | Medium | 18 | G1 | WP-50 WP-51 WP-52 WP-53 | V | CR-18 CR-19 |
| RK-15 | Provisioning-profile expiry locks family devices out | distribution | 3 | 3 | 2 | 9 | Medium | 18 | G2 | WP-10 WP-16 | I | - |
| RK-18 | Schedule or token budget overruns | programme | 3 | 3 | 2 | 9 | Medium | 18 | G0 | - | I | CR-27 |
| RK-24 | Saving a shared file into a private library issues one CopyObject call, which AWS S3 caps at a 5 GiB source | server | 3 | 3 | 2 | 9 | Medium | 18 | G4 | WP-08 WP-02 | V | CR-26 |
| RK-28 | Size gates disagree on basis and operator: web compares plaintext with >=, mobile and server compare encrypted size | client | 3 | 3 | 2 | 9 | Medium | 18 | G1 | WP-04 WP-62 | V | CR-22 |
| RK-04 | HDR lost because playback uses the SDR derivative | media | 2 | 4 | 3 | 8 | Medium | 24 | G3 | WP-15 WP-42 | I | CR-05 |
| RK-14 | AGPL, trademark or platform terms block distribution to family devices | legal | 2 | 3 | 3 | 6 | Low | 18 | G1 | WP-80 WP-81 WP-82 | I | CR-20 CR-21 |
| RK-21 | Pool capacity and scrub time at 20 TB; snapshots retain deleted objects | platform | 2 | 3 | 3 | 6 | Low | 18 | G4 | WP-91 WP-92 | I | CR-12 CR-13 |
| RK-22 | GrapheneOS builds cannot be verified or arrive late | distribution | 2 | 3 | 3 | 6 | Low | 18 | G1 | WP-20 WP-21 | I | CR-17 |
| RK-16 | Raised limit lets one account exhaust the pool | security | 2 | 3 | 2 | 6 | Low | 12 | G2 | WP-06 WP-90 WP-91 | I | CR-11 |
| RK-32 | The account's storage quota refuses a valid 50 GB upload | server | 2 | 3 | 2 | 6 | Low | 12 | G1 | WP-05 WP-32 | I | CR-29 |
| RK-33 | Presigned URL issuance for about 9,900 parts is slow or oversized | server | 2 | 3 | 2 | 6 | Low | 12 | G0 | WP-01 | I | CR-25 |
| RK-08 | Upstream declines the change | upstream | 3 | 2 | 1 | 6 | Low | 6 | G4 | WP-100 WP-101 WP-102 WP-103 | A | CR-15 |
| RK-17 | Large fixtures and real HDR media cost disk and time | test | 3 | 2 | 1 | 6 | Low | 6 | G0 | WP-60 | I | - |
| RK-19 | Memory or protocol behavior at 50 GB and above is untested | crypto | 1 | 5 | 4 | 5 | Low | 20 | G1 | WP-32 WP-62 | U | - |

Score = likelihood x impact (1-25). RPN = likelihood x impact x detectability difficulty (1-125). Bands: High 15 or more, Medium 8-14, Low 7 or less.

## 9. Decisions and open questions

| ID | Decision | Status | Decide by | Options | Driver | Catalog |
|---|---|---|---|---|---|---|
| ADR-001 | Limit approach: constants first, configurable limit second | proposed | G1 | A then C; C serves one cap to every client through the feature-flag response | Fastest proof now; least divergence later; one source of truth ends the three-gate mismatch (RK-28). | ADR-0002 |
| ADR-002 | Fork model: patch queue on upstream tags | proposed | G0 | Patch queue versus long-lived branch | Rebase in one hour (G4 C4). | ADR-0001 |
| ADR-003 | iOS distribution: paid account with ad hoc or TestFlight | open | G0 | Free profile, paid ad hoc, TestFlight, alternative marketplace | WP-10 renewal findings; Q-01. | ADR-0005 |
| ADR-004 | S3 backend for TrueNAS | open | G0 | Garage, RustFS, SeaweedFS, Silo | WP-01 matrix. | ADR-0004 |
| ADR-005 | Playback: download-then-play baseline; ranged streaming as stretch | proposed | G3 | Baseline, ranged proxy, HDR HLS derivative | Q-03; WP-15 results. | ADR-0007 |
| ADR-006 | Telemetry: off by default, hosts mirrored or blocked | proposed | G1 | Patch only, patch plus DNS sinkhole | Zero vendor connections (G1 C4). | ADR-0009 |
| ADR-007 | Upstream: discussion first, pull request after agreement | proposed | G0 | Discussion, direct pull request, silent fork | Ente CONTRIBUTING.md. | - |
| ADR-008 | Part size and file-size ceiling | proposed | G0 | 20 MiB parts and 194 GiB; adaptive parts of 64 MiB above 100 GiB (625 GiB); more than 10,000 parts is impossible on S3-class stores | Q-11; R10 wording; per-part retry cost. | ADR-0003 |
| ADR-009 | Background transfer policy for large uploads | proposed | G2 | Foreground only with keep-awake guidance; household push relay; Mac desktop ingest for bulk | WP-11 and WP-13 measurements; Q-02; no silent push on a self-hosted build. | ADR-0006 |
| ADR-010 | Retry, resume and commit rules | proposed | G2 | Backoff on resets and 5xx plus an object check before discard; lock heartbeat instead of the 4 h sweep; leave as is | RK-25, RK-29; small patches that merge upstream. | ADR-0008 |

| ID | Question for the owner | Default | Needed by | Catalog |
|---|---|---|---|---|
| Q-01 | Do you have a Mac with Xcode and an Apple Developer Program membership, or will you get them? | Obtain both; needed by WP-10. | G0 | CQ-02 |
| Q-02 | Do you accept overnight foreground uploads (charging, Wi-Fi, screen on) for 50 GB+ videos? | Yes. | G2 | CQ-04 |
| Q-03 | How long may a 50 GB video take to start playing from the server? | Download first, then play; streaming only as a stretch. | G3 | - |
| Q-04 | Where do encrypted offsite backups go? | A second site on ZFS replication. | G4 | - |
| Q-05 | How many devices, and which models and OS versions, must run the build? | Five or fewer, current iOS. | G0 | - |
| Q-06 | Is a Pixel or other GrapheneOS device available for tests? | Emulator first, device at G1. | G1 | - |
| Q-07 | Which TrueNAS version, pool layout and free capacity will host the rig? | Report before WP-01. | G0 | CQ-06 |
| Q-08 | May the internalUser stopgap run on a test server now? | Yes, on the test server only. | G0 | CQ-13 |
| Q-09 | What name and branding should the fork carry? | A neutral name without Ente marks. | G1 | CQ-14 |
| Q-10 | Who posts the upstream discussion, and under which identity? | The owner. | G1 | - |
| Q-11 | Is 194 GiB a sufficient per-file maximum? | Yes; the largest known video is far smaller. | G0 | CQ-01 |
| Q-12 | Does the household need on-device search and face grouping on day one? | No; machine learning stays off until the LAN model mirror (WP-51) is ready. | G1 | CQ-03 |
| Q-13 | What budget and calendar bound the effort? | Two weeks of agent effort, funded gate by gate. | G0 | CQ-05 |
| Q-14 | The server deletes the client package when an upload commits, so a stored file keeps no uploader identity. Must each file carry a device label for R23? | Yes, as a follow-up design after the stock-behavior audit (WP-68); the first build does not carry it. | G2 | CQ-07 |
| Q-15 | Is import of Apple Photos albums and shared-album membership (R30) in scope? | Deferred; the work is independent of file size. | G2 | CQ-08 |
| Q-16 | Which display and device judge HDR for R33? | The iPhone's own display plus one HDR monitor. | G3 | CQ-09 |
| Q-17 | Can you supply a real 50 GB+ HDR iCloud video for acceptance, and a Mac for the fallback route? | Synthetic files until G1; your real video at G2. | G2 | CQ-10 |
| Q-18 | Which TLS trust model covers LAN and VPN clients? | A public certificate by DNS challenge if you own a domain; otherwise a private CA on every device. | G0 | CQ-11 |
| Q-19 | Who holds the recovery key, and where is the offsite copy? | Two holders; one copy offsite. | G4 | CQ-12 |
