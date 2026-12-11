# Parameter catalog specification

Purpose. Turn "Ente must accept, store, play and export 50 GB+ HDR videos" into a complete, testable parameter space. A reviewer who asks "what about X?" must find X in the catalog or in the not-applicable register with a stated reason. Nothing may surface as a surprise during implementation.

Audience. Engineers who will build, test, operate and upstream the fix; maintainers who will judge the scope; the household owner who will fund and accept it.

## 1. Inputs

Read these first, in order:

1. `../README.md`, `../EVIDENCE.md`, `../CRITERIA.md`.
2. `../patches/*.patch`, the minimal change under study.
3. `SEED-HYPOTHESES.md`, a list of gotchas to confirm or refute.
4. Ente source at the pinned commit `2179381ba0170be7c5bdfb1bdaaa52e33f492f7b` of `github.com/ente/ente`. Clone with `git clone --depth 1`, then `git fetch --depth 1 origin <sha>`, or read through `raw.githubusercontent.com`. Cite `file:line` at that commit.
5. Public Ente documentation under `docs/docs/` in that repository, plus the self-hosting guide.

## 2. Method

Work in the order below. Commit after each step.

1. **System model.** Name the actors, components, trust boundaries and data flows. Model the upload, download, playback, export, recovery and deletion flows as sequences or state machines (Mermaid). Mark every point where file size, duration, throughput or storage footprint enters a decision, buffer, timeout, counter or limit. Record the result as a size-sensitivity table.
2. **Factor identification.** Apply every lens in section 5 to the system model. Each factor becomes one entry in `parameters.yaml`.
3. **Levels and boundaries.** Give each numeric factor boundary values: 0, 1, 2^31-1, 2^31, 2^32-1, 2^32, 10 GiB-1, 10 GiB, 10 GiB+1, 20 GiB-1, 20 GiB, 50 GB (decimal), 50 GiB, 100 GiB, 194 GiB-1, 194 GiB, 194 GiB+1, 195.3125 GiB, 200 GiB. Give categorical factors every supported level plus one unsupported level.
4. **Interactions.** Generate a pairwise (2-way) covering array across the factors that can interact, and add hand-picked 3-way cases where the system model shows a coupling. Record the generator, its version, the seed and the resulting row count. Define three tiers: smoke (under 12 cases), gate (under 60 cases) and soak (long-running).
5. **Failure modes.** Produce an FMEA (severity, occurrence, detectability on 1-10 scales, and the risk priority number), an STPA list of unsafe control actions for the upload controller and the download controller, a STRIDE table per trust boundary, and a pre-mortem of at least 25 ways the project fails.
6. **Verification.** Map each parameter and each failure mode to at least one test ID (`T-nnn`), or write a "not tested because" justification. Specify fixtures, oracles (what proves pass) and observability (which log line or metric shows the result).
7. **Operability.** Define service level indicators and objectives, alerts, runbooks and capacity formulas for the TrueNAS deployment and the client fleet.
8. **Completeness audit.** Run every checklist in section 6. Record each item as `covered: <id>`, `n/a: <reason>` or `gap: <issue>`. Close every gap or escalate it in `11-open-questions.md`.

## 3. Output files

All outputs live in this directory. Do not edit files outside it.

| File | Content |
|---|---|
| `00-README.md` | Method summary, taxonomy, how to extend, status per step, final hand-off. |
| `01-system-model.md` | Actors, components, trust boundaries, flows, size-sensitivity table. |
| `parameters.yaml` | Machine-readable catalog; schema below. |
| `02-factor-interactions.md` | Interaction hypotheses, covering-array design, tier definitions. |
| `03-failure-modes.md` | FMEA, STPA, pre-mortem. |
| `threat-model.md` | STRIDE per trust boundary; abuse cases; privacy and telemetry inventory. |
| `04-test-plan.md` | Test cases `T-nnn`, oracles, fixtures, environments, entry and exit criteria. |
| `fixtures/` | Scripts and notes that generate or verify test media (checksums, ffmpeg recipes, size ladders). |
| `05-adrs/` | One decision record per file, MADR format (`NNNN-title.md`). |
| `06-risk-register.csv` | Columns: `id,title,category,likelihood,impact,detectability,score,owner,trigger,mitigation,contingency,gate,evidence`. |
| `07-traceability.csv` | Columns: `requirement,parameter_ids,failure_mode_ids,test_ids,work_package_hint,evidence`. One row per R01-R33. |
| `08-competitor-watch.md` | Candidates, evidence, kill criteria, re-check cadence and sources to re-read. |
| `09-governance.md` | Contribution workflow, definitions of ready and done, review checklist, security policy, RACI. |
| `10-upstream-discussion-draft.md` | A discussion post that follows Ente's `CONTRIBUTING.md`. |
| `11-open-questions.md` | Questions only the owner or the maintainers can answer, each with options and a default. |
| `12-glossary.md` | Terms, acronyms, units. |
| `13-completeness-audit.md` | Results of section 6. |

### `parameters.yaml` schema

```yaml
- id: P-001                # stable, never reused
  name: multipart_part_size
  domain: transport        # one of the domains in section 5
  description: One sentence in active voice.
  unit: MiB
  type: integer            # integer | float | enum | boolean | duration | text
  levels:                  # nominal first; mark forbidden levels
    - {value: 20, role: nominal}
    - {value: 5, role: low-edge}
    - {value: 5120, role: high-edge}
  default: 20
  where_set: mobile/apps/photos/lib/core/constants.dart:38
  size_sensitive: true     # does the value or its effect scale with file size?
  size_formula: parts = ceil(encrypted_bytes / part_size)
  failure_signature: "multipart upload cannot exceed 10000 parts"
  observability: museum log line or metric that shows the effect
  tests: [T-014, T-015]
  requirements: [R10, R14]
  evidence: V              # V | A | I | U
  owner: unassigned
  notes: ""
```

## 4. Quality bars

- Write in active voice with exact technical nomenclature. Keep sentences under 25 words.
- Tag every factual claim with an evidence label: [V], [A], [I] or [U] as defined in `../EVIDENCE.md`. Never present an unverified number as fact.
- Express numbers with units and show the arithmetic for derived values.
- Cite `file:line` at the pinned Ente commit for every code claim.
- Write requirements as single, verifiable statements. Test each against ISO/IEC/IEEE 29148 attributes: necessary, unambiguous, complete, singular, feasible, verifiable, correct.
- Keep the catalog independent of the proposed solution: record the problem space first, then note which options each parameter constrains.
- Use only public information. Include no personal data, names, e-mail addresses, secrets or private hostnames.

## 5. Lenses (the seed taxonomy)

Cover every lens. Add new lenses when the work reveals them.

| Domain | Examples of factors to enumerate |
|---|---|
| size | File-size classes and boundaries; encrypted-size overhead; part counts; chunk counts; library size; item count; per-user and per-device totals. |
| media | Containers and codecs (HEVC Main10 HLG, HDR10, Dolby Vision profiles 5 and 8.x, ProRes variants, H.264, MV-HEVC spatial video); bitrates; durations; audio tracks; Live Photo pairs; ProRAW; bursts; cinematic mode; slow motion; time-lapse; edited versus original assets. |
| source-device | iPhone, iPad, Mac, Android, GrapheneOS, Linux; OS versions; free storage; Optimized Storage state; battery, thermal state, Low Power Mode; lock state; background modes. |
| client-runtime | Flutter isolates, memory limits, temporary-file location and protection class, hashing and encryption throughput, SQLite state, HTTP client timeouts, retry policy, platform background APIs. |
| transport | LAN and VPN topology; MTU; latency; loss; roaming; HTTP/1.1 versus HTTP/2; TLS trust (private CA); DNS (split horizon); reverse proxies, buffering, timeouts and body limits; presigned-URL host binding. |
| object-store | Backend (Garage, RustFS, SeaweedFS, Silo, MinIO, Ceph RGW); version; multipart limits; checksum and ETag semantics; CORS; path-style versus virtual-host addressing; versioning; object lock; server-side copy limits. |
| server | Museum configuration; memory and file-descriptor behavior under large transfers; background jobs (replication, cleanup, deletion); admin flags; quotas and subscriptions; database types (int64 sizes); API compatibility and client-version gates. |
| database | Postgres version and settings; WAL and backup; schema size columns; consistency between rows and objects. |
| platform-truenas | TrueNAS version; Custom App deployment; pool layout; dataset properties (recordsize, compression, sync, atime, quotas); snapshots and replication; scrubs and resilvers; ARC memory; UPS; native encryption; permissions. |
| crypto | Secretstream framing; chunk counters; key hierarchy; recovery key; password change; device enrollment; hash used for deduplication; post-quantum posture; key rotation. |
| time | Token lifetime; presigned-URL validity (7 days for multipart); clock skew; certificate expiry; retention periods; transfer duration versus throughput (for 50 GB and 194 GiB at 20, 100 and 1000 Mbps). |
| lifecycle | Create, read, update, delete, trash, restore, archive, migrate, export, recover, destroy. |
| privacy | Telemetry hosts; crash reporting; update checks; ML model downloads; map tiles; push services; DNS leaks; log contents. |
| security | STRIDE per boundary; admin API exposure; abuse of the raised limit (disk exhaustion by a family account); share-link behavior. |
| supply-chain | Fork strategy; build reproducibility; dependency pinning; SBOM; signing; update channel integrity; provenance. |
| distribution | iOS: provisioning, TestFlight, ad hoc, alternative marketplaces, renewal; Android: APK signing, F-Droid or Obtainium, verification; desktop packages. |
| legal | AGPL section 13 duties for a modified network service; trademark and logo use; Apple Developer Program terms; Google and F-Droid policies; export controls on cryptography. |
| operations | Monitoring, alerting, capacity planning, upgrades, rollbacks, runbooks, support load, bus factor. |
| human | Family users' behavior; operator error; owner decisions; cost and time budget; skills needed. |
| upstream | Maintainer policy, discussion etiquette, feature-flag design, compatibility promises, release cadence, merge conflicts. |

## 6. Completeness checklists

Apply each one and record the result in `13-completeness-audit.md`.

1. **Requirements.** Every criterion R01-R33 appears in `07-traceability.csv` with at least one parameter, failure mode and test, or an explicit reason it is unaffected by the file-size work.
2. **Lifecycle.** Every verb in the lifecycle lens has a parameter, a failure mode and a test.
3. **STRIDE.** Spoofing, Tampering, Repudiation, Information disclosure, Denial of service and Elevation of privilege are each assessed at every trust boundary.
4. **Mobile security.** Map findings to the OWASP Mobile Application Security Verification Standard categories: storage, crypto, authentication, network, platform, code quality, resilience.
5. **Operability.** Map to a production-readiness checklist: monitoring, alerting, capacity, change management, rollback, backup and restore, documentation, on-call equivalent for a household.
6. **Supply chain.** Map to SLSA build levels and name the target level for the fork.
7. **Privacy.** Inventory every outbound host the clients and server contact, with purpose, default state and removal method.
8. **Time and scale.** For each limit, timeout and counter, state the largest file at which it still holds.
9. **Environment matrix.** Every supported device, OS, network and backend combination appears in the test plan or in the not-applicable register.
10. **Negative space.** List what the project deliberately does not do, and why.

## 7. Process rules

- Work only inside `research/ente-large-file-support/parameter-catalog/`.
- Use conventional commits (`docs:`, `test:`, `feat:`). Commit after each output file group. Push to the assigned branch at least every 30 minutes so partial results survive.
- Run `npx markdownlint-cli '<your files>'` with the repository's `.markdownlint.json` before each commit. Validate YAML and CSV syntax.
- Do not change Ente source, do not post to GitHub issues or discussions, do not contact third parties, and do not install heavy toolchains unless a claim needs them.
- Prefer breadth first. Produce a stub for every output file, then deepen in order of risk.
- Send the parent session one short message at each milestone: M1 system model complete; M2 first full pass of `parameters.yaml`; M3 FMEA and test plan complete; M4 completeness audit complete.
- Finish by writing the hand-off section of `00-README.md`: what is complete, what is thin, and the five highest risks the catalog exposed.

## 8. Non-goals

- Implementing the fix.
- Choosing the final option; record the decision drivers in the ADRs instead.
- Fabricating measurements. Mark every unmeasured number [U] and define the spike that would measure it.
