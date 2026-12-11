# Factor interactions

As of 2026-12-11. This file lists the interactions that the system model (`01-system-model.md`) says matter, the pairwise covering array that samples the rest, hand-picked 3-way cases and the three test tiers.

## 1. Interaction hypotheses

Each hypothesis names coupled factors (parameter IDs from `parameters.yaml`), the mechanism and the test that checks it. Labels describe the mechanism's evidence.

| ID | Coupled factors | Mechanism | Label | Test |
|---|---|---|---|---|
| IH-01 | file_size_plain (P-001) x web_max_file_size (P-006) x mobile_max_file_size (P-005) | Web compares plaintext with `>=`; mobile and server compare encrypted bytes. A value between the two bases flips the decision. | V | T-004 |
| IH-02 | multipart_part_size (P-011) x max_multipart_part_count (P-010) x file_size_plain | Ceiling = part size x 10,000. Shrinking the part size lowers the ceiling proportionally. | V | T-002, T-003 |
| IH-03 | link_throughput x presigned_multipart_validity x file_size_plain | A 194 GiB object needs 2.755 Mbps to finish in 7 d. | I | T-008, T-030 |
| IH-04 | link_throughput x upload_lock_sweep_age x app_lifecycle_state | 50 GB at 20 Mbps takes 5.56 h, longer than the 4 h lock sweep. A restart during the upload frees the lock. | V, I | T-012, T-044 |
| IH-05 | icloud_storage_state x origin_file_timeout x link_throughput | The 15 s timeout fires on any iCloud download; the first call keeps running while a second starts. | V | T-042 |
| IH-06 | device_free_storage x full_file_passes x upload_concurrency | Temp space = 2 x size per upload, times concurrent uploads, plus iCloud staging. | I | T-012, T-041 |
| IH-07 | app_lifecycle_state x push_wakeup_available x family_behavior | Without push and with swipe-away, only foreground time moves bytes. | V, I | T-043 |
| IH-08 | s3_backend x max_multipart_part_count x http_version | Backend part cap, ETag form and HTTP/2 handling vary per backend and proxy. | A | T-020, T-024 |
| IH-09 | presigned_host_binding x dns_split_horizon x vpn_topology | The host in the signature must resolve from every network the phone roams across. | V | T-024, T-034 |
| IH-10 | reverse_proxy_limits x multipart_part_size x link_throughput | A 20 MiB part buffered at the proxy needs 20 MiB of spool and a read timeout above its duration (168 s at 1 Mbps). | I | T-024 |
| IH-11 | temp_object_expiry x s3_incomplete_upload_policy x vpn_topology | Server abort at 14 d; a shorter backend rule or a long outage ends the upload early. | V | T-007, T-023 |
| IH-12 | part_put_max_attempts x vpn_topology x http_send_receive_timeout | Only HTTP 520 retries; a reset or a hung socket exits the loop and relies on resume. | V, U | T-031 |
| IH-13 | per_user_storage_quota x member_storage_limit x file_size_plain | Admission needs usage + size within limit + 50 MiB; both account and member caps apply. | V | T-006 |
| IH-14 | per_account_abuse_cap x dataset_quota x zfs_snapshot_retention | One accepted 194 GiB object plus 105 d retention strains the pool. | I | T-083, T-094 |
| IH-15 | video_format x download_disk_multiplier x video_cache_limits | A 50 GB HDR original downloads, combines, decrypts and is copied into a cache with no byte cap; peak disk use is about 2 x the file size. | V, I | T-060, T-062 |
| IH-16 | video_format x video_preview_auto_limits | HDR original has no derivative above 500 MiB or 60 s; only the original preserves HDR. | V | T-060, T-063 |
| IH-17 | asset_edit_state x asset_subtype x file_hash_algorithm | Edited or special assets may upload a different rendition; the dedup hash then differs from the original resource. | U | T-048 |
| IH-18 | live_photo_pair x export_verification x file_hash_algorithm | Upload zips the pair; export writes two files; the oracle must compare components. | V | T-049 |
| IH-19 | replication_enabled x file_size_plain x s3_copyobject_limit | Replication stages the object on local disk; file copy uses one CopyObject call. | V | T-009, T-010 |
| IH-20 | delete_queue_delay x trash_retention x zfs_snapshot_retention | Space returns after trash 30 d + queue 45 d + snapshot retention. | V, I | T-011 |
| IH-21 | enable_mob_multipart x internal_user_flag x file_size_plain | With multipart off, a single PUT caps at 5 GiB; the flag alone does not lift the 5 GiB cap. | V, A | T-040 |
| IH-22 | clock_skew x presigned_multipart_validity | Skew over 15 min [A] breaks signatures long before the URL expires. | A | T-008 |
| IH-23 | tls_trust_anchor x certificate_expiry x vpn_topology | A private CA must be installed on every device; expiry blocks new connections. | A | T-025 |
| IH-24 | crash_reporting_default x update_check_endpoint x vendor_hosts_contacted | Offline LAN operation fails if any startup path blocks on a vendor host. | V | T-090 |

## 2. Covering-array design

| Item | Value |
|---|---|
| Strength | 2-way (all pairs) across 12 factors |
| Generator | `allpairspy` 2.5.1 (`fixtures/tools/gen_pairwise.py`) |
| Randomness | allpairspy is deterministic. The top-up step uses `random.Random(20261211)`. |
| Factors and levels | file_size (6), video_format (6), client (6), icloud_state (2), free_storage (2), network (5), topology (4), s3_backend (5), interruption (6), app_state (4), quota (3), role (3) |
| Constraints | iCloud-only needs an iOS client; Desktop and Web run foreground-awake only; a viewer cannot have a quota condition |
| Rows | 49 from allpairspy plus 9 top-up rows = 58 (`fixtures/pairwise-gate.csv`, cases PW-01 to PW-58) |
| Pair count | 1,226 level pairs before constraints; 1,215 covered; 11 infeasible |
| Why a top-up step | allpairspy leaves 39 pairs uncovered under constraints. The top-up covered the 28 feasible ones. |

Verification: a script (`fixtures/tools/validate_catalog.py`) recounts coverage from the CSV and fails the build if a feasible pair is uncovered.

Infeasible pairs (constraint-induced, recorded in `fixtures/pairwise-infeasible.json`):

| Factor A | Level A | Factor B | Level B |
|---|---|---|---|
| client | Desktop | app_state | background |
| client | Desktop | app_state | foreground-autolock |
| client | Desktop | app_state | locked |
| client | Desktop | icloud_state | iCloud-only |
| client | GrapheneOS | icloud_state | iCloud-only |
| client | Web | app_state | background |
| client | Web | app_state | foreground-autolock |
| client | Web | app_state | locked |
| client | Web | icloud_state | iCloud-only |
| quota | exact | role | viewer |
| quota | short-1B | role | viewer |

Reading a row: a row is a scenario, not a test ID. Each gate-tier test that takes "an upload under conditions" draws its conditions from a row. The expected result depends on the row: for `194GiB+1` the expected result is a clean rejection; for `Web` with a size above 4 GB the expected result is a documented failure (T-053).

## 3. Hand-picked 3-way cases

Each case covers a coupling that the system model shows and a 2-way array cannot guarantee.

| ID | Factors (3-way) | Scenario | Expected | Test |
|---|---|---|---|---|
| 3W-01 | iCloud-only x 50 GB x free_storage under 2 x | Optimized phone with 80 GB free uploads a 50 GB video | Clear storage error before or during copy; no corrupt state | T-041 |
| 3W-02 | 20 Mbps x app kill at 50 percent x 4 h lock sweep | Kill and relaunch after 5 h | Resume or clean restart; no second concurrent upload | T-044, T-012 |
| 3W-03 | VPN flap 600 s x 194 GiB x URL age near 7 d | Flap on day 6 | New URLs issued; upload completes | T-031, T-008 |
| 3W-04 | Caddy HTTP/2 x Garage x Android | Part PUT through h2 | Stall or signature error documented; h1 path works | T-024 |
| 3W-05 | 9,933 parts x slow backend Complete x proxy timeout 60 s | Complete takes 90 s | Timeout surfaces; retry commits once | T-022, T-033 |
| 3W-06 | HDR10 50 GB x iOS Play original x low free storage | Download needs about 100 GB at peak | Clear storage error; no stuck cache | T-060, T-062 |
| 3W-07 | Live Photo x edited asset x dedup re-import | Edited Live Photo uploaded twice | One asset or two, per documented rule; hashes recorded | T-048, T-049 |
| 3W-08 | contributor x 194 GiB x member limit just above | Family member uploads near the cap | Admission at limit + 50 MiB; refusal 1 B above | T-006, T-094 |
| 3W-09 | pool at 85 percent x 194 GiB upload x snapshot active | Upload during scrub | Clean ENOSPC; alert fires | T-083 |
| 3W-10 | museum restart x Complete in flight x client resume | Restart between last part and Complete | Commit once or restart cleanly | T-032, T-033 |

## 4. Tiers

| Tier | Cases | Budget | Contents |
|---|---|---|---|
| Smoke | 10 | under 30 min | T-001, T-002, T-005, T-090, T-091, T-092, T-095 (all no-device or capture) plus pairwise rows PW-01, PW-02 and PW-52 on a 1 GiB stand-in file |
| Gate | 58 pairwise rows plus the gate-tier tests of `04-test-plan.md` | about 2 days on the lab | All rows run on 1 GiB and 10 GiB stand-ins; rows with 50 GB, 100 GiB or 194 GiB and the four 3W-0x cases that need them run on the production target once per release candidate |
| Soak | 3 scenarios | 72 h each | (a) two 50 GB uploads plus a download plus a scrub; (b) 10,000-part upload through the chosen proxy with 1 percent loss; (c) 13-day and 15-day pause, then resume (T-007) |

Smoke count: 7 tests + 3 pairwise rows = 10, under the 12-case limit.
