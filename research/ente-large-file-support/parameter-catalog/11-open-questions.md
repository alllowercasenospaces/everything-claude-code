# Open questions

As of 2026-12-11. Only the owner or the Ente maintainers can answer these. Each has options and a default that the effort will apply if nobody answers. The catalog does not wait for answers; "blocks" names the work that stays provisional.

## Owner questions

| ID | Question | Options | Default | Blocks |
|---|---|---|---|---|
| Q-01 | Is a ceiling of 194 GiB acceptable, or must the limit disappear (R10 says "no application-imposed per-file ceiling")? | (a) 194 GiB with 20 MiB parts; (b) adaptive part size, ceiling 625 GiB at 64 MiB; (c) no ceiling (needs a multi-object file format) | (a) for the first build; (b) as follow-up | ADR-0003, T-002, T-003 |
| Q-02 | Which iOS distribution path and annual budget? | (a) paid Developer Program, ad hoc or TestFlight; (b) free sideload; (c) alternative marketplace | (a) | ADR-0005, T-050, RK-16 |
| Q-03 | Does the household need on-device search and face grouping at first run? | (a) yes, host models locally; (b) no, ML off | (b) ML off until models are hosted | P-117, T-065, T-090 |
| Q-04 | What wall-clock time is acceptable for one 50 GB upload? | 6 h, 24 h, overnight only | 6 h of foreground time at 20 Mbps (5.56 h) | P-109 transfer budget, T-043 |
| Q-05 | Budget and calendar for the effort? | gate-by-gate funding; fixed total | staged by gate G0 to G4 | RK-27 |
| Q-06 | Pool design: raw capacity, parity, snapshot retention? | 40 TB usable with 30-day snapshots; 80 TB; other | 40 TB usable, 30-day snapshots | P-097, P-098, T-082, T-083 |
| Q-07 | Is "client package per upload grant" enough for R23 (device attribution), or must each file carry a device label? | (a) enough; (b) add a device label to session or file metadata | (b) as a follow-up design | P-150, T-106 |
| Q-08 | Is import of Apple Photos albums and shared-album membership (R30) in scope for this effort? | in scope; deferred | deferred (size-independent) | `07-traceability.csv` R30 |
| Q-09 | Which display and device will judge HDR for R33? | named TV or monitor; iPhone display | the iPhone's own display plus one HDR monitor | T-060, T-100 |
| Q-10 | Can the owner supply a real 50 GB+ HDR iCloud video for fixture F-08 and a Mac for the fallback path? | yes; no (use synthetic) | synthetic for E0, real for acceptance | T-041, T-100 |
| Q-11 | TLS trust model for LAN and VPN? | public CA with DNS challenge; private CA on every device | public CA with DNS challenge | P-062, T-025 |
| Q-12 | Who holds the recovery key and where is the offsite copy? | one holder; two holders; escrow service | two holders, one offsite | P-104, T-081, RK-09 |
| Q-13 | Run the `internalUser` stopgap (20 GiB) first as spike E0-S2? | yes; no | yes: reversible and non-destructive | T-040 |
| Q-14 | Rename the fork and bundle ID? | new name; keep Ente marks | new name (H-39) | P-133, T-095 |

## Maintainer questions

| ID | Question | Options | Default | Blocks |
|---|---|---|---|---|
| Q-15 | Would upstream accept a server-configured maximum file size that clients read from the feature-flag response? | yes; no; later | proceed as fork | ADR-0002 |
| Q-16 | Is the 10 GiB cap a product decision or a safety measure pending resumable downloads? (#1716 says the cap needs resumable uploads and downloads [A].) | product; safety; mixed | treat as safety | `10-upstream-discussion-draft.md` |
| Q-17 | Is the current behavior of `/files/copy` and replication above 5 GiB intentional? | intended; bug | assume bug above 5 GiB on AWS S3 | T-009, T-010 |
| Q-18 | Will progressive playback of encrypted originals return after #15353? | planned; not planned | not planned | ADR-0007 |
| Q-19 | Is a per-account byte quota per day acceptable as an optional museum setting? | yes; no | optional, off by default | P-121 abuse cap |
| Q-20 | Which upload and download issues (#14455, #14457, #12619) are scheduled? | list | unknown | RK-04 |

## Escalated checklist gaps

Gaps that `13-completeness-audit.md` could not close appear here with a Q number. At the time of writing the audit escalates:

| Gap | Question |
|---|---|
| R23 device attribution has no per-file device identifier in the server schema, and the client package is deleted when the upload commits (H-61) | Q-07 |
| R30 album membership not covered by the size work | Q-08 |
| No server-side inventory for R15 reconciliation | Q-07 (extend to inventory) and T-104 |
| Backend conformance values unknown (H-05) | answered only by T-020; no owner action |
| Apple, Google and F-Droid policy details not read from primary sources | Q-02, Q-14 |
