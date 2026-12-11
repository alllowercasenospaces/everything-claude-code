# Catalog crosswalk

Generated from `manifest/lof.manifest.json` by `node tools/lof.js render`. Do not edit by hand.

The parameter catalog in this directory and the delivery plan in `../MATRIX.md` both number their risks `RK-nn` and their questions `Q-nn`. The plan keeps its own numbers. This file maps each catalog identifier to the plan identifier that carries it. Plan text writes the catalog identifiers as `CR-nn` (risk), `CQ-nn` (question) and `ADR-nnnn` (decision).

## Risks (30)

| Catalog | Plan alias | Plan | Plan risk | Band |
|---|---|---|---|---|
| RK-01 | CR-01 | RK-02 | Foreground-only upload forces babysitting for 50 GB transfers | High |
| RK-02 | CR-02 | RK-10 | iCloud download of a 50 GB original restarts after interruption | Medium |
| RK-03 | CR-03 | RK-09 | Phone runs out of temporary space (about 2x the file size) | Medium |
| RK-04 | CR-04 | RK-03 | Playback or download fails above 3 GB on iOS, as reported on Android | High |
| RK-05 | CR-05 | RK-04 | HDR lost because playback uses the SDR derivative | Medium |
| RK-06 | CR-06 | RK-26 | Uploaded bytes differ from the iCloud original (an edited or transcoded rendition reaches the server) | Medium |
| RK-07 | CR-07 | RK-06 | TrueNAS S3 backend fails at 10,000 parts or behind HTTP/2 | Medium |
| RK-08 | CR-08 | RK-06 | TrueNAS S3 backend fails at 10,000 parts or behind HTTP/2 | Medium |
| RK-09 | CR-09 | RK-12 | Data loss through DR gaps (database and objects mismatch, lost recovery key) | Medium |
| RK-10 | CR-10 | RK-12 | Data loss through DR gaps (database and objects mismatch, lost recovery key) | Medium |
| RK-11 | CR-11 | RK-16 | Raised limit lets one account exhaust the pool | Low |
| RK-12 | CR-12 | RK-21 | Pool capacity and scrub time at 20 TB; snapshots retain deleted objects | Low |
| RK-13 | CR-13 | RK-21 | Pool capacity and scrub time at 20 TB; snapshots retain deleted objects | Low |
| RK-14 | CR-14 | RK-07 | Fork maintenance outpaces the owner (API removals, version gates) | Medium |
| RK-15 | CR-15 | RK-08 | Upstream declines the change | Low |
| RK-16 | CR-16 | RK-01 | iOS build cannot be signed, installed or renewed | High |
| RK-17 | CR-17 | RK-22 | GrapheneOS builds cannot be verified or arrive late | Low |
| RK-18 | CR-18 | RK-11 | Vendor egress persists (models, updates, maps, crash reports) | Medium |
| RK-19 | CR-19 | RK-11 | Vendor egress persists (models, updates, maps, crash reports) | Medium |
| RK-20 | CR-20 | RK-14 | AGPL, trademark or platform terms block distribution to family devices | Low |
| RK-21 | CR-21 | RK-14 | AGPL, trademark or platform terms block distribution to family devices | Low |
| RK-22 | CR-22 | RK-28 | Size gates disagree on basis and operator: web compares plaintext with >=, mobile and server compare encrypted size | Medium |
| RK-23 | CR-23 | RK-25 | The upload-lock sweep frees locks older than 4 hours, so a long transfer can lose its lock before commit | Medium |
| RK-24 | CR-24 | RK-29 | A network error during the commit call discards a finished upload, so a 50 GB transfer restarts from zero | Medium |
| RK-25 | CR-25 | RK-33 | Presigned URL issuance for about 9,900 parts is slow or oversized | Low |
| RK-26 | CR-26 | RK-24 | Saving a shared file into a private library issues one CopyObject call, which AWS S3 caps at a 5 GiB source | Medium |
| RK-27 | CR-27 | RK-18 | Schedule or token budget overruns | Medium |
| RK-28 | CR-28 | RK-31 | Assets, albums or metadata go missing in migration and nobody notices before iCloud is retired | Medium |
| RK-29 | CR-29 | RK-32 | The account's storage quota refuses a valid 50 GB upload | Low |
| RK-30 | CR-30 | RK-30 | Download or playback needs 2 to 3 times the file size in free space on the viewing device | Medium |

## Questions for the owner (14)

| Catalog | Plan alias | Plan | Plan question | Needed by |
|---|---|---|---|---|
| Q-01 | CQ-01 | Q-11 | Is 194 GiB a sufficient per-file maximum? | G0 |
| Q-02 | CQ-02 | Q-01 | Do you have a Mac with Xcode and an Apple Developer Program membership, or will you get them? | G0 |
| Q-03 | CQ-03 | Q-12 | Does the household need on-device search and face grouping on day one? | G1 |
| Q-04 | CQ-04 | Q-02 | Do you accept overnight foreground uploads (charging, Wi-Fi, screen on) for 50 GB+ videos? | G2 |
| Q-05 | CQ-05 | Q-13 | What budget and calendar bound the effort? | G0 |
| Q-06 | CQ-06 | Q-07 | Which TrueNAS version, pool layout and free capacity will host the rig? | G0 |
| Q-07 | CQ-07 | Q-14 | Is one client package per upload grant enough for device attribution (R23), or must each file carry a device label? | G2 |
| Q-08 | CQ-08 | Q-15 | Is import of Apple Photos albums and shared-album membership (R30) in scope? | G2 |
| Q-09 | CQ-09 | Q-16 | Which display and device judge HDR for R33? | G3 |
| Q-10 | CQ-10 | Q-17 | Can you supply a real 50 GB+ HDR iCloud video for acceptance, and a Mac for the fallback route? | G2 |
| Q-11 | CQ-11 | Q-18 | Which TLS trust model covers LAN and VPN clients? | G0 |
| Q-12 | CQ-12 | Q-19 | Who holds the recovery key, and where is the offsite copy? | G4 |
| Q-13 | CQ-13 | Q-08 | May the internalUser stopgap run on a test server now? | G0 |
| Q-14 | CQ-14 | Q-09 | What name and branding should the fork carry? | G1 |

Catalog questions Q-15 to Q-20 ask the maintainers, not the owner. They have no plan entry; the upstream discussion draft in `../rfc/` carries them.

## Decisions (9)

| Catalog | Plan | Plan decision | Status |
|---|---|---|---|
| ADR-0001 | ADR-002 | Fork model: patch queue on upstream tags | proposed |
| ADR-0002 | ADR-001 | Limit approach: constants first, configurable limit second | proposed |
| ADR-0003 | ADR-008 | Part size and file-size ceiling | proposed |
| ADR-0004 | ADR-004 | S3 backend for TrueNAS | open |
| ADR-0005 | ADR-003 | iOS distribution: paid account with ad hoc or TestFlight | open |
| ADR-0006 | ADR-009 | Background transfer policy for large uploads | proposed |
| ADR-0007 | ADR-005 | Playback: download-then-play baseline; ranged streaming as stretch | proposed |
| ADR-0008 | ADR-010 | Retry, resume and commit rules | proposed |
| ADR-0009 | ADR-006 | Telemetry: off by default, hosts mirrored or blocked | proposed |

## Spike names

The catalog and the first evidence pack call the epoch 0 spikes E0-S1 to E0-S7. The plan splits them into work packages.

| Spike | Subject | Work packages |
|---|---|---|
| E0-S1 | Object-store limits | WP-01 Object-store rig and multipart limits |
| E0-S2 | The internalUser stopgap on a stock iOS app | WP-03 Execute the internalUser stopgap; WP-11 Stock iOS app, 15 GiB upload via stopgap |
| E0-S3 | Playback, download and desktop baselines | WP-40 Playback and download baseline at 3, 10 and 20 GiB; WP-15 iOS HDR original playback and downloads at 3, 10 and 50 GB; WP-30 Desktop 15 GiB upload and memory profile |
| E0-S4 | iOS upload without silent-push wake-ups | WP-11 Stock iOS app, 15 GiB upload via stopgap; WP-13 iCloud-optimized 50 GB ingest test and guards |
| E0-S5 | iOS build, signing and install | WP-10 iOS build, signing and install feasibility |
| E0-S6 | Museum size-sensitive flows | WP-02 Museum size-sensitive flow audit |
| E0-S7 | Android build without Play Services | WP-20 Android F-Droid flavor build and egress check; WP-21 Signed Android APK and distribution channel |

## Known differences

- The catalog README tallies evidence labels as 70 verified, 22 agent-reported, 29 inferred and 29 unverified. `parameters.yaml` holds 71, 21, 29 and 29. The plan quotes the YAML counts.
- Hypothesis H-53 warns that a build keeping the production default endpoint sends parts through the vendor upload proxy. The proxy applies only while the effective endpoint equals the production endpoint, and a saved endpoint setting overrides the build default. See `../EVIDENCE.md` section 3, item 9.
- `parameters.yaml` says Python scripts under `fixtures/tools/` generate it. Those scripts are not part of this snapshot. Edit the YAML directly, append new parameters at the end and never reuse an identifier.
- `00-README.md` lists catalog files that this snapshot omits: the threat model, the fixtures, the risk-register CSV, the competitor watch, the governance file, the upstream draft, the glossary, the completeness audit and ADRs 0004, 0005, 0007 and 0009. The plan carries their substance through the tables above and through `../EVIDENCE.md`. The outcomes of hypotheses H-01 to H-45 sat in the omitted audit, so `SEED-HYPOTHESES.md` lists those hypotheses without outcomes.
