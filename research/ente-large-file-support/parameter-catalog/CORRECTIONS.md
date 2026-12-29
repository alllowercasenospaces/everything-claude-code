# Corrections to the imported catalog

As of 2026-12-11. This ledger lists every change made to the catalog files since they entered the repository. Twelve corrections follow, each with the evidence behind it.

A read-only review checked 18 hypotheses and the 45-row size table against the pinned commit `2179381ba0170be7c5bdfb1bdaaa52e33f492f7b`. The plan author then re-read the source behind corrections C-01 to C-07 before editing. Source paths are relative to the Ente repository root.

## Corrections applied

| ID | Topic | Before | After | Evidence | Files |
|---|---|---|---|---|---|
| C-01 | Download disk peak | Up to 3 x the file size | About 2 x, reached twice: during decrypt and during cache insertion | [V] `mobile/apps/photos/lib/module/download/manager.dart:407-411` deletes each chunk as it joins; `decrypt.dart:251` deletes the encrypted file after decrypt; `file.dart:343-350` copies the decrypted file into the cache, then deletes it. The multiplier is [I]. | `01` SS-25 and the download diagram; `02` IH-15, 3W-06; `03` FM-024, UCA-D1, UCA-D9; `parameters.yaml` P-050 (U to I) |
| C-02 | Video cache limits | Unknown [U] | 50 objects, 3-day stale period, no byte cap | [V] `mobile/apps/photos/lib/core/cache/video_cache_manager.dart:6-8`. Eviction follows the `flutter_cache_manager` library [A]. | `01` SS-26 and section 5; `02` IH-15; `03` FM-050; `SEED-HYPOTHESES-ADDED.md` H-54; `parameters.yaml` P-051 (U to V) |
| C-03 | Client-version gate | HTTP 410 | HTTP 426, from the file-size handler only | [V] `server/pkg/api/file.go:313-319,349-385`. The removed single-request upload still answers 410 (P-086). | `parameters.yaml` P-087; `01` DL-03; `04` T-086; `SEED-HYPOTHESES-ADDED.md` H-60 |
| C-04 | Space return after deletion | At least 75 days | Floor of 45 days; about 75 days only when the trash expires on its own | [V] `server/pkg/repo/trash.go:19,47` (30 days), `server/pkg/repo/queue.go:21,26` (45-day queue; the empty-trash queue has no delay). The end-to-end floor is [I]. | `parameters.yaml` P-078; `01` section 6; `04` T-011; `SEED-HYPOTHESES-ADDED.md` H-56 |
| C-05 | Upload lock release | Only the 4-hour sweep | Init also releases every lock of the same process type at once, and a foreground start clears background-owned locks when the background engine is dead | [V] `mobile/apps/photos/lib/module/upload/service/file_uploader.dart:124-141` | `SEED-HYPOTHESES-ADDED.md` H-47 |
| C-06 | Vendor upload proxy | A fork that keeps the build default endpoint uses the proxy | The proxy applies only while the effective endpoint is the production endpoint; a saved endpoint overrides the build default | [V] `mobile/apps/photos/lib/module/upload/service/multipart.dart:89-93`; `mobile/apps/photos/lib/core/network/endpoint_config.dart:8-24` | `SEED-HYPOTHESES-ADDED.md` H-53 |
| C-07 | Per-file uploader identity | The server records the client package per upload grant | The server also deletes that record when the upload commits, so the stored file keeps no client and no device | [V] `server/migrations/143_pending_upload_metadata.up.sql`; `server/pkg/repo/object_cleanup.go:72-90` | `SEED-HYPOTHESES-ADDED.md` H-61; `11-open-questions.md` escalated gaps |
| C-08 | Evidence tally | 70 V, 22 A, 29 I, 29 U in the README; 71, 21, 29, 29 in the YAML | 72 V, 21 A, 30 I, 27 U, after C-01 and C-02 | Recount of `parameters.yaml` | `00-README.md`; `07-traceability.csv` rows R10, R18, R21 |
| C-09 | Line pointers | `queue.go:23`; `file_uploader.dart:52-53` and `955-958`; `upload.go:20-23`; `crypto.dart:809-813`; `upload_url_limits.go:15-17` | `queue.go:24`; `53-54` and `955-959`; `upload.go:22-24,28-40`; `810-814`; `17-18` | [V] Lines read at the pinned commit | `parameters.yaml`; `01`; `05-adrs/0002`; `SEED-HYPOTHESES-ADDED.md` |
| C-10 | Arithmetic | 194 GiB at 5, 20 and 100 Mbps: 333,289, 83,322 and 16,664 s; 1.9 percent of a 10 TB library; quota cache threshold 100 MB | 333,291, 83,323 and 16,665 s; 2.08 percent; 100 MiB | [V] `server/pkg/controller/usage.go:39`; the rest is arithmetic on 208,306,758,144 B | `01` section 8 and SS-28; `parameters.yaml` P-121 |
| C-11 | Test-plan labels | Header says T-001 to T-069; soak case (c) cites a 30-day idle that T-007 does not run; the top-12 list omits a tie | Header states that identifiers run to T-106 with 69 tests; soak case (c) cites the 13-day and 15-day pauses; the tie of FM-026 and FM-024 at 175 is noted | Read of `04-test-plan.md` and `03-failure-modes.md` | `04`; `02`; `03` |
| C-12 | Provenance and tooling text | Instructions to rebuild from Python scripts and notes on a session with no git | The YAML is edited directly; a short provenance note replaces the session notes; U+2265 characters in P-040 became `>=` | Not applicable | `00-README.md`; `parameters.yaml` header and P-040 |

## Not changed

| Item | Why it stays | Next step |
|---|---|---|
| FMEA scores (S, O, D) and RPNs | They are estimates [I]. C-01 may lower the occurrence of FM-024, and C-02 may raise FM-050. | Re-score after the playback and download baseline (WP-40) |
| 19 failure-mode and test links that run one way | They need a judgment per link, not a mechanical fix. Examples: FM-003 lists T-020, but T-020 omits FM-003; T-005 lists FM-001, but FM-001 omits T-005. | Reconcile each pair in both files |
| P-007, P-135, P-136 and P-143 have no test | Each is out of scope or a decision, not a measurement. | Add a test or mark each "not testable" |
| Identifiers that point outside this snapshot | The files that define them are omitted or live in the plan. | See the table below |
| CRLF line endings in `07-traceability.csv` | RFC 4180 specifies them. | None |

Identifiers that point outside this snapshot:

| Identifier | Where it is defined |
|---|---|
| `T-069` | Nowhere. The test range note in `04-test-plan.md` no longer implies it. |
| `PW-01` to `PW-58` | `fixtures/pairwise-gate.csv`, which this snapshot omits |
| `E0-S1` to `E0-S7` | `../manifest/lof.manifest.json`, `spikes`; each maps to work packages in `CROSSWALK.md` |
| `G0` to `G4` | The plan gates in `../MATRIX.md` |
| `U-01` to `U-12` | `../EVIDENCE.md` section 11 |
| `RK-nn`, `Q-nn`, `ADR-nnnn` | The catalog's own numbering. `CROSSWALK.md` maps them to the plan's `CR-nn`, `CQ-nn` and `ADR-nnn`. |

## How to add an entry

Append a row with the next free `C-nn`. Name the file and line you read at the pinned commit, the label ([V], [A], [I] or [U]) and every file you edited. Run `node tools/lof.js check` from the pack root when a change touches an identifier that the plan maps.
