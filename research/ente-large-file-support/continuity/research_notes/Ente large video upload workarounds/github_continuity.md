# Ente per-file size limit and large-file uploads: GitHub continuity (2022 to 2026-12-11)

Scope: a dated inventory of GitHub issues, pull requests, discussions, commits, releases, forks and code-search hits about (a) the per-file cap, (b) failures when uploading very large files, (c) workarounds, (d) multipart and S3-backend behaviour, and (e) upload tooling beyond the apps. Snapshot taken 2026-12-11/12 (UTC). Repository: github.com/ente/ente (renamed from ente-io/ente; old URLs redirect). Newest first inside each section; dates are GitHub UTC dates. Sources from 2024 to 2026 are preferred; older items are marked as history.

Legend: [V] opened primary source (GitHub page, API metadata, or `path:line` in the pinned source tree); [A] secondary report; [I] my inference; [U] unknown after searching (what was searched is stated). "vc" marks a quote I re-fetched with a copy-exactly prompt. Comment-level paraphrases come from WebFetch summaries of github.com pages, not raw HTML, so they are reliable in substance but not word-for-word unless marked vc. "Team" means accounts that act as Ente staff in the threads (merging server PRs, shipping releases) [I]; "community" means everyone else.

Pinned source: commit `2179381ba0170be7c5bdfb1bdaaa52e33f492f7b` (2026-12-11 13:55 UTC, "Share one capture-time rule across mobile and CLI (#15431)"). Every `path:line` below refers to it. I read it from the git object store, not from the web; permalinks use GitHub's standard blob form and were not fetched. Upstream check on 2026-12-12 UTC: main head was d8ba126 (2026-12-11, "[rust] Decode JPEGs without restart markers in parallel bands (#15436)"); none of the 12 newest commit titles concern size limits, and code search still lists `InternalUserMaxFileSize` in `server/pkg/controller/file.go` at d8ba126 ([commits page](https://github.com/ente/ente/commits/main), [blob at d8ba126](https://github.com/ente/ente/blob/d8ba1261f7190e4c93b69abfe99a8ac3dc981a52/server/pkg/controller/file.go)).

Access and coverage notes: GitHub REST access to repository objects was not enabled for this session and plain HTTP fetches of github.com HTML were refused, so I used the issue/PR/commit/code/repository search endpoints plus WebFetch of github.com pages; I did not try to bypass either refusal. The hosted help site was unreachable from the sandbox, so docs were read from `docs/` in the pinned tree. The local clone is shallow (no blame or history), so history comes from commit search and PR metadata. Searches run: about 110 issue/PR query strings (each as issue and as PR; about 480 distinct items harvested), 31 repository searches, 14 commit-message searches and 18 code searches. GitHub code search covers default branches and generally skips forks that do not out-star their parent, so fork absence is weak evidence [I].

## 1. Where does the per-file limit live, what have maintainers said about why, and what changed on main since 2026-01-01?

### Takeaway
The cap is hard-coded (not configurable) in the server, mobile, web/desktop, public-album web and Locker code, and it is checked against the encrypted object size: 10 GiB (10,737,418,240 bytes) for everyone, and 20 GiB only for Photos users who carry the server-side `internalUser` flag (added 2026-08-07). No maintainer has published a technical rationale; the nearest statement links the limit to video-streaming work. Three PRs giving all users 20 GiB were opened and closed unmerged on 2026-12-04, and main as of 2026-12-12 still gives everyone 10 GiB.

### Cited Findings

**A. Where the limit is enforced (pinned commit, all [V])**

| Layer | Finding | Source |
|---|---|---|
| Server | `MaxFileSize` is 10 GiB (L76) and `InternalUserMaxFileSize` is 20 GiB (L78). `isFileSizeAllowed` (L87-105) passes anything up to 10 GiB, never passes more than 20 GiB, and passes the range between only for the Photos app plus a stored `internalUser == "true"`. It runs when single-PUT and multipart upload URLs are issued (L422, L1191; error text "contentLength exceeds max file size", L427, L1196) and again against the stored object size on file create and update (L206, L320; `ErrFileTooLarge`). It uses encrypted length and has no plan or tier input. | [file.go L76-105](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/server/pkg/controller/file.go#L76) |
| Server flag | `internalUser` is a remote-store key that users cannot edit and admins can (`server/ente/remotestore.go` L71, L95-102, L112-121), set through `POST /admin/user/update-flag` (`server/cmd/museum/main.go` L1074, handler `server/pkg/api/admin.go` L410). Admins are whitelisted in `museum.yaml`; the first registered user counts as admin until one is whitelisted. Nothing in `docs/` mentions "internal user". | [remotestore.go](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/server/ente/remotestore.go#L71), [main.go L1074](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/server/cmd/museum/main.go#L1074), [users.md](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/self-hosting/administration/users.md#L10) |
| Mobile | `kMaxFileSize10Gib = 10737418240` and `kMaxFileSize20Gib = 21474836480` (L55-56). Before upload the app estimates the encrypted size (4 MiB plaintext chunks, 17 extra bytes each) and throws `InvalidFileError(..., tooLargeFile)` above 20 GiB for internal users or 10 GiB otherwise (L955-968). HTTP 413 maps to `FileTooLargeForPlanError` (`upload_transport.dart` L255-256). | [file_uploader.dart](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/mobile/apps/photos/lib/module/upload/service/file_uploader.dart#L55), [crypto.dart L15, L816](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/mobile/apps/photos/plugins/ente_crypto/lib/src/crypto.dart#L816) |
| Web and desktop | `maxFileSize = (isInternalUser ? 20 : 10) * 1024^3` and `if (fileSize >= maxFileSize) return tooLarge` (L527-529). It tests the source size with `>=`. UI string "File over 10 GB" (`web/packages/base/locales/en-US/translation.json` L142). | [upload-service.ts L527](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/web/packages/gallery/services/upload/upload-service.ts#L527) |
| Public-album web | Hard-coded 10 GiB with `>=` and no internal-user branch (L388-389), so uploads through shared links never get 20 GiB. | [public-album upload-service.ts](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/web/apps/albums/src/public-album/upload/pipeline/upload-service.ts#L388) |
| Locker | 10 GiB in the mobile and web Locker clients, and the server refuses more than 10 GiB for any non-Photos app (file.go L93). | [file_upload_service.dart L34](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/mobile/apps/locker/lib/services/files/upload/file_upload_service.dart#L34), [locker-limits.ts L4](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/web/apps/locker/src/services/locker-limits.ts#L4) |
| Docs | "Yes, we currently do not support files larger than 10 GB." (L1046; also L314 and L942). The troubleshooting page lists "Solution 4: Split large videos" and asks to check the video is under the 10 GB limit (L65-72). | [backup-and-sync.md L1046](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/faq/backup-and-sync.md#L1046), [troubleshooting.md L65](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/faq/troubleshooting.md#L65) |
| Config | No size key in `server/configurations`, `server/pkg/utils/config` or `docs/docs/self-hosting` (git grep for max-file-size terms, "10 GB" and `10737418240` found nothing there). | [config.md](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/self-hosting/installation/config.md) |

- [I] The cap applies to encrypted bytes: encrypted = source + 17 x ceil(source / 4 MiB). The largest source that passes mobile and server is 10,737,374,720 B (43,520 B under 10 GiB). The web check admits sources up to 10,737,418,239 B, so the top 43,519-byte band passes the client but would be refused by the server. A 9,900,000,000 B clip encrypts to 9,900,040,137 B (837,378,103 B of headroom); 9,800,000,000 B leaves 937,378,511 B; 9.9 GiB (10,630,044,057 B) leaves only 107,331,088 B. Arithmetic from [file.go L76](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/server/pkg/controller/file.go#L76) and [crypto.dart](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/mobile/apps/photos/plugins/ente_crypto/lib/src/crypto.dart#L15); computed in a scratch script.

**B. History of the limit (newest first; items before 2024 are history only)**

| Date | Event | Source |
|---|---|---|
| 2026-12-11 | Pinned commit and upstream head d8ba126 still hold 10 GiB for all and 20 GiB for internal users. | [blob at d8ba126](https://github.com/ente/ente/blob/d8ba1261f7190e4c93b69abfe99a8ac3dc981a52/server/pkg/controller/file.go) |
| 2026-12-04 | A team member opened PRs "Allow 20 GiB uploads for all users" for server, web and mobile and closed all three unmerged the same day. Their bodies say the web and mobile PRs depend on the server PR landing first. Only automated review comments exist; no human comment or reason for closing. | [#15190](https://github.com/ente/ente/pull/15190), [#15191](https://github.com/ente/ente/pull/15191), [#15193](https://github.com/ente/ente/pull/15193) |
| 2026-08-07 | Merged: `[server][web][mobile] Increase limit for internal users`; internal Photos users up to 20 GiB, everyone else and non-Photos apps stay at 10 GiB. The body adds that the limit is enforced when issuing upload URLs and again on file create and update. | [#12027](https://github.com/ente/ente/pull/12027) |
| 2026-05-05 | Merged: mobile uploads default to uploadV2 (Content-MD5 required) and the client rejects files locally when the estimated encrypted size exceeds the 10 GiB server limit. | [#10266](https://github.com/ente/ente/pull/10266) |
| 2025-11-24 | Merged: Locker client limit 5 to 10 GiB. | [#8060](https://github.com/ente/ente/pull/8060) |
| 2025-09-18 | Merged: docs change the stated limit from 4 GB to 10 GB (three months after the web change). | [#7195](https://github.com/ente/ente/pull/7195) |
| about 2025-07-03 | Release notes: larger video uploads, file size limit raised to 10 GB, resumable uploads (year inferred from the June 2025 PRs). | [photos-v1.1.53](https://github.com/ente/ente/releases/tag/photos-v1.1.53) |
| 2025-06-16 | Merged: web and desktop limit raised to 10 GB; body only says "For all users." | [#6273](https://github.com/ente/ente/pull/6273) |
| 2025-06-10 | Commit "Increase file size for internal users" (value not captured [U]). | [44a1e6c28b](https://github.com/ente/ente/commit/44a1e6c28b) |
| 2025-05-21 | Merged: server limit 5 to 10 GiB (empty description). | [#5995](https://github.com/ente/ente/pull/5995) |
| 2025-05-08 | Merged: mobile drops NativeAdapter because "Big file uploads fail when using NativeAdapter". | [#5843](https://github.com/ente/ente/pull/5843) |
| 2025-04-03 | Docs PR "5GB > 10GB"; likely the free-plan storage allowance rather than the per-file cap [I]. | [#5523](https://github.com/ente/ente/pull/5523) |
| 2024-06-18 | Discussion on raising the limit when self-hosting (see D). | [#2215](https://github.com/ente/ente/discussions/2215) |
| 2024-02-14 | Request "Upload videos larger than 4gb" (issue #579), converted to discussion #583 on 2024-03-03. | [#579](https://github.com/ente/ente/issues/579), [#583](https://github.com/ente/ente/discussions/583) |
| 2022-05-18 | History: commit sets the web constant to 4 GB; the day before, a node-side size check was added. | [d7d922228d](https://github.com/ente/ente/commit/d7d922228d), [763837c4c8](https://github.com/ente/ente/commit/763837c4c8) |
| 2022-02-05 | History: a "5GB" constant is renamed to a generic max-file-size name. | [42670853e7](https://github.com/ente/ente/commit/42670853e7) |

**C. Changes on main since 2026-01-01 that touch size or large uploads**

- [V] Limit-relevant: #10266 (2026-05-05) and #12027 (2026-08-07) above; the public 10 GiB cap is unchanged — [#12027](https://github.com/ente/ente/pull/12027), [#10266](https://github.com/ente/ente/pull/10266).
- [V] Upload-path changes: web deferred multipart checksums for bounded memory (#11997, 2026-08-07, internal users and dev builds only); removal of the 50-minute whole-file mobile timeout (#12024, 2026-08-07); multipart HTTP 520 retries, max 3 attempts (#12172, 2026-08-13); server cleanup of completed multipart uploads (#12320, 2026-08-20); upload-URL issuance limits and expired-multipart recovery (#14579, 2026-11-13); capped backup-encryption memory (#15068, 2026-11-30; its text says a 1 GiB video could hold hundreds of MiB while encrypting); restart rejected multipart uploads without re-encrypting (#15249, 2026-12-07) — [#11997](https://github.com/ente/ente/pull/11997), [#12024](https://github.com/ente/ente/pull/12024), [#12172](https://github.com/ente/ente/pull/12172), [#12320](https://github.com/ente/ente/pull/12320), [#14579](https://github.com/ente/ente/pull/14579), [#15068](https://github.com/ente/ente/pull/15068), [#15249](https://github.com/ente/ente/pull/15249).
- [V] Changelog: v1.3.63 mobile (Sep 2026) says "large multipart uploads are more reliable, and large uploads use less memory" and adds iOS Backup mode; v1.3.56 (Jun 2026) "Stopped repeatedly retrying Apple Photos items that cannot be downloaded from iCloud during backup" — [changelog L276-277](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/changelog.md#L276), [L419](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/changelog.md#L419).

**D. What maintainers actually said (no statement of why 10 GiB was chosen)**

- [V] vishnukvmd (team) on discussion #583, 2025-03-10 (vc): "Just an update - we're actively working on video streaming to remove this limitation." On 2025-05-26 (vc): "We've already started working on removing the size limitation. These changes should be live in the coming months." — [#583](https://github.com/ente/ente/discussions/583).
- [V] A community comment on 2025-07-06 confirms "new limit is 10gb"; on 2026-01-15 another asks (vc): "Still a bit small, I have some 4k Videos that reach 15GB. Is support for larger files planned?" No team reply is visible — [#583](https://github.com/ente/ente/discussions/583).
- [V] mnvr on #2215, 2024-06-19 (vc), answering how to raise it on a self-hosted instance: "You can search in the code for "maxFileSize" - you'll find three places (two on the clients, and one on server)". He also warned "you're moving into uncharted territory". A 2024-09-08 comment asked "why is there a limit?" and got no reply — [#2215](https://github.com/ente/ente/discussions/2215).
- [V] The closed 2026-12-04 PRs describe only the mechanics: #15190 removes the server's internal-user check so Photos uploads up to 20 GiB pass for everyone (other apps such as Locker stay at 10 GiB), #15191 needs #15190 first or 10 to 20 GiB uploads are rejected by the server, and #15193 depends on #15190 — [#15190](https://github.com/ente/ente/pull/15190), [#15191](https://github.com/ente/ente/pull/15191), [#15193](https://github.com/ente/ente/pull/15193).
- [A] The only technical commentary on those PRs is from automated reviews (as summarised from the pages): the web upload path buffers the whole encrypted file, mobile single-PUT is limited to 5 GiB when multipart is off, and client checks still block — [#15191](https://github.com/ente/ente/pull/15191), [#15193](https://github.com/ente/ente/pull/15193).

### Inferences
- [I] 10 GiB and 20 GiB are product choices, not S3 limits: with 20 MiB parts the server's 10,000-part ceiling allows about 195 GiB, and S3 multipart allows far more.
- [I] The pattern 4 → 5 → 10 GiB (2022 to 2025), internal 20 GiB (Aug 2026), then drafts for everyone (Dec 2026) points to staged upward changes tied to upload-path work, but the same-day closure of the drafts means a public raise is not imminent on the evidence available; no date is public.
- [I] Lifting the cap on a self-hosted instance needs the server constant and the client checks to agree; official mobile and desktop builds carry their own checks, so server-only edits are not enough unless the `internalUser` flag is used.

### Gaps
- [U] No maintainer rationale for 10 GiB or 20 GiB (searched issue and PR bodies, discussion threads, commit messages; PR bodies are empty or one line).
- [U] Why #15190, #15191 and #15193 were closed; no human comment.
- [U] Value set by commit 44a1e6c28b; Discord, forum, social and AMA statements were not searched.

## 2. Which issues and discussions report large uploads failing, stalling or being rejected (sizes, backends, workarounds, multipart behaviour)?

### Takeaway
I found no report of a file under the current 10 GiB cap being refused by it (the 2025 rejections at 5 GiB predate the raise); reports cluster around (a) older 4 and 5 GB rejections and requests for more than 10 GB, (b) S3-compatible backends behind HTTP/2 or reverse proxies, plus one unanswered missing-ETag report, (c) mobile backgrounding, socket aborts and stale multipart IDs, (d) desktop out-of-memory crashes on very large libraries, and (e) playback of multi-GB originals. Real-world evidence exists for multi-GB uploads (4 to 7 GB, 5.12 GB) but none in the 8 to 10 GiB band.

### Cited Findings

**A. Reports (newest first)**

| Item and state | Size and backend | What was reported; who; outcome | Source |
|---|---|---|---|
| Issue #14457, open, 2026-11-06 | Android, MEGA S4; 1.18 GB plays, 2.57, 3.24 and 5.12 GB do not | "Play original" of large videos: download and decryption finish but playback never starts. Shows 5 GB-plus originals were stored. | [#14457](https://github.com/ente/ente/issues/14457) |
| Issue #14455, closed 2026-12-07 (opened 2026-11-06) | Android, MEGA S4; 2,709,188,230 B video, 130 parts of 20 MiB | Socket aborted at part 66 when the app was backgrounded; retry hit NoSuchUpload; each attempt left a roughly 2.7 GB `.encrypted` temp file that filled the phone. Team closed it as fixed in the next release; the fix is PR #15249 (body: "Fixes: #14455"); a community PR #14927 for the same issue was closed unmerged. | [#14455](https://github.com/ente/ente/issues/14455), [#15249](https://github.com/ente/ente/pull/15249), [#14927](https://github.com/ente/ente/pull/14927) |
| Issue #12619, open, 2026-09-04 | Desktop | Cannot play or download long videos; the iOS app can. | [#12619](https://github.com/ente/ente/issues/12619) |
| Issue #12250, open, 2026-08-17 | Takeout import | FFmpeg metadata extraction fails after many files ("index out of bounds"); log also says "Could not detect HDR status". The only HDR/HEVC-related hit; no size link. | [#12250](https://github.com/ente/ente/issues/12250) |
| Issue #11844, open, 2026-08-02 (19 comments) | Desktop v1.7.27; about 10k items and 200 GB; later about 100k items and 400 GB on Flatpak | Crashes, freezes and out-of-memory. Thread guidance: batches of about 30K files, disable ML and video streaming; watch folders re-check every file each sync. | [#11844](https://github.com/ente/ente/issues/11844) |
| Issue #10851, open, 2026-06-06 | iOS 1.3.54, self-hosted; about 114k items, 1.2 TB | Second device with Optimize iPhone Storage re-fetches originals from iCloud and re-hashes on each sync. | [#10851](https://github.com/ente/ente/issues/10851) |
| Issue #10521, open, 2026-05-19 | Locker mobile, self-hosted OVH object storage | Files of 200 MB or more fail on Android while web uploads of 4 to 7 GB work; on 2026-10-15 a team member said Locker mobile has no multipart yet (see #13729/#14114 below). | [#10521](https://github.com/ente/ente/issues/10521) |
| Issue #10501, closed 2026-05-27 (opened 2026-05-18) | Mobile v1.3.40 to 1.3.44; MinIO and Garage behind HTTP/2 | SignatureDoesNotMatch on presigned PUTs. Workarounds: disable HTTP/2 on the storage endpoint only, or downgrade to 1.3.36. Team linked an upstream dio bug and said a fix would follow; fix PR not identified [U]. | [#10501](https://github.com/ente/ente/issues/10501) |
| Issue #10055, closed 2026-08-20 (opened 2026-04-13) | iOS; iCloud library of about 400 GB | Temporary copies filled device storage during backup; fixed by PR #11276 (merged 2026-07-06). | [#10055](https://github.com/ente/ente/issues/10055), [#11276](https://github.com/ente/ente/pull/11276) |
| Issue #9954, open, 2026-04-06 | Linux desktop | V8 out-of-memory processing a large local video; workaround: disable ML; a team member on 2026-09-30 expects it fixed. | [#9954](https://github.com/ente/ente/issues/9954) |
| Issue #9607, open, 2026-03-11 | iOS | Crash uploading a very large Apple Photos album. | [#9607](https://github.com/ente/ente/issues/9607) |
| Issues #9724 (closed 2026-03-24), #9433 (open, 2026-03-02), #9191 (closed 2026-02-27) | Desktop Takeout imports: 500 GB, 260 GB | 5,000 photos in 10 hours on an M1 Air; a 20-minute silent wait; a third 50 GB zip stuck with 4 concurrent uploads and no error. | [#9724](https://github.com/ente/ente/issues/9724), [#9433](https://github.com/ente/ente/issues/9433), [#9191](https://github.com/ente/ente/issues/9191) |
| Discussion #9112, 2026-02-10 | Camera videos over 20 GB | "Allow files bigger than 10Gb"; the author splits files before upload; 0 replies. | [#9112](https://github.com/ente/ente/discussions/9112) |
| Issue #8358, closed 2026-05-27 (opened 2025-12-14) | Android | Crash uploading files over 1 GB; team said fixed in the latest version. | [#8358](https://github.com/ente/ente/issues/8358) |
| Discussion #8297, 2025-12-09 | Large files | Request on large-file handling and progressive playback. | [#8297](https://github.com/ente/ente/discussions/8297) |
| Issue #8134, open, 2025-11-26 | Desktop watch folder | Re-uploads a large subset; progress is saved only at session end; fix in progress per a 2026-01-01 comment. | [#8134](https://github.com/ente/ente/issues/8134) |
| Issue #7167, open, 2025-09-14 | Desktop; Takeout library over 400 GB | Hung twice during a day-long upload; restarting resumed. | [#7167](https://github.com/ente/ente/issues/7167) |
| Issue #6944, closed 2026-11-19 (opened 2025-08-23) | MinIO behind nginx, v1.2.0 | SignatureDoesNotMatch; redirected to Discussions and Discord. | [#6944](https://github.com/ente/ente/issues/6944) |
| Issue #6613, closed 2025-07-23 | Self-hosted | "Limit problem" turned out to be storage quota, not file size. | [#6613](https://github.com/ente/ente/issues/6613) |
| Discussion #5748, 2025-04-28 | Android video | HTTP 504; team answer on 2025-04-30: enable `Settings > Backup > Backup settings > Resumable uploads`. | [#5748](https://github.com/ente/ente/discussions/5748) |
| Discussion #5694, 2025-04-22 | Android, then 5 GiB cap | Error "file size above 5GiB (reason: InvalidReason.tooLargeFile)"; closed as duplicate of #583. | [#5694](https://github.com/ente/ente/discussions/5694) |
| Issue #4996, open, 2025-02-08 | Android Pixel 7a | Uploads stop when the app is backgrounded or the phone locks. | [#4996](https://github.com/ente/ente/issues/4996) |
| Discussion #4550, 2024-12-31 | Self-hosted MinIO, nginx, Cloudflare tunnel | "Mismatch in file size"; unanswered (an nginx 5G body limit is noted). | [#4550](https://github.com/ente/ente/discussions/4550) |
| Discussion #3943, 2024-11-05 | S3-compatible storage | Multipart video upload fails with "no header/etag present in response body"; unanswered. | [#3943](https://github.com/ente/ente/discussions/3943) |
| Issue #3277, closed 2024-09-23 (opened 2024-09-15) | Desktop Takeout | A HEIC-convert worker error stalls all four upload workers until restart. | [#3277](https://github.com/ente/ente/issues/3277) |

**B. Multipart and S3 behaviour for large objects (pinned commit, [V] unless marked)**

| Aspect | Finding | Source |
|---|---|---|
| Server rules | Min part 5 MiB, max part 5 GiB, multipart only from 16 MiB, presigned part URLs valid 7 days, at most 10,000 parts. | [upload.go L13-25](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/server/ente/upload.go#L13), [file.go L1205](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/server/pkg/controller/file.go#L1205) |
| Part size | Mobile 20 MiB; web five 4 MiB chunks (+17 B each). [I] A 9.9e9 B clip is about 473 parts on either; 10 GiB is 512 or 513 parts. | [constants.dart L38](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/mobile/apps/photos/lib/core/constants.dart#L38), [upload-service.ts L95](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/web/packages/gallery/services/upload/upload-service.ts#L95) |
| Mobile gate | Multipart needs the server flag (museum returns `EnableMobMultiPart: true`) and the local toggle (default on, labelled "Resumable uploads"); otherwise one single PUT. | [multipart.dart L96-97](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/mobile/apps/photos/lib/module/upload/service/multipart.dart#L96), [remotestore controller L106-107](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/server/pkg/controller/remotestore/controller.go#L106), [local_settings.dart L435](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/mobile/apps/photos/lib/settings/local_settings.dart#L435), [backup_settings_screen.dart L64](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/mobile/apps/photos/lib/ui/settings/backup/backup_settings_screen.dart#L64) |
| Mobile disk | Docs: "Ente also creates an encrypted copy for upload", so a phone can run out of space even with Ente quota free; #14455 shows 2.7 GB leftovers. | [backup-and-sync.md L208](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/faq/backup-and-sync.md#L208) |
| Web memory | Checksums are switched on for every signed-in session (`settings.ts` L112). For files of five chunks or more, the non-deferred path reads every encrypted part into an array and computes per-part MD5 before requesting URLs (L1453-1500). The streaming "deferred" path is used only when the server flag is set and the user is internal or on a dev build. [I] A multi-GB clip is held in RAM before the first byte is sent. | [upload-service.ts L1453](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/web/packages/gallery/services/upload/upload-service.ts#L1453), [upload-manager.ts L534](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/web/apps/photos/src/services/upload-manager.ts#L534), [settings.ts L112](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/web/packages/new/photos/services/settings.ts#L112) |
| Concurrency | Four concurrent upload workers on desktop (reported in #3277 and #9191). | [#9191](https://github.com/ente/ente/issues/9191) |
| Checksums | Content-length and MD5 are specified when requesting URLs (#7609 mobile and server 2025-10-28, #7617 web 2025-11-06). Self-host docs: the CORS rules must allow `Content-MD5` and expose `ETag`; "The new checksum header is required by recent builds to verify uploads." | [#7609](https://github.com/ente/ente/pull/7609), [#7617](https://github.com/ente/ente/pull/7617), [uploads.md L22](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/self-hosting/troubleshooting/uploads.md#L22), [object-storage.md L117-135](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/self-hosting/administration/object-storage.md#L117) |
| Self-host proxying | Cloudflare upload proxy is disabled when a custom API origin is configured, so self-hosted web uploads go straight to presigned S3 URLs. | [index.ts L260-263](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/web/packages/gallery/services/upload/index.ts#L260) |
| Re-upload size mismatch | Docs: "Mismatch in file size" occurs when a client re-uploads a file already in the bucket with a different size, for example after a killed app. | [uploads.md L26-28](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/self-hosting/troubleshooting/uploads.md#L26) |
| Server copy | File copy uses one `CopyObject` call (5 GB S3 limit); multipart-copy PRs #7992 (closed unmerged 2026-01-20, "Copying large files was resulting in EntityTooLarge error") and #12337 (closed unmerged 2026-09-17) were not merged. | [file_copy.go L209-222](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/server/pkg/controller/file_copy/file_copy.go#L209), [#7992](https://github.com/ente/ente/pull/7992), [#12337](https://github.com/ente/ente/pull/12337) |
| Older multipart history | Multipart and resumable uploads (#1347, #1406, April 2024), restricted to debug builds (#1500, 2024-04-20), then error cleanup (#4021, #4890), preview and HLS multipart (#5992, #6015), web rework (#5997, #6002) and concurrency safeguards (#7259, #7431). Server HTTP body limit raised to 4 MB in #2369 (2024-07-05) for face-embedding payloads; that is not a file-size change. | [#1347](https://github.com/ente/ente/pull/1347), [#1500](https://github.com/ente/ente/pull/1500), [#2369](https://github.com/ente/ente/pull/2369) |
| Locker multipart | Multipart for Locker mobile (files over 20 MiB, behind the internal-user flag, no resume after app close, whole-file memory buffering left as is) was added 2026-10-15 (#13729) and reverted 2026-10-27 (#14114), which restored the single-upload path. An automated review on the revert notes a single S3 PutObject cannot exceed 5 GiB [A]; no reason for the revert is stated in the PR body. | [#13729](https://github.com/ente/ente/pull/13729), [#14114](https://github.com/ente/ente/pull/14114) |

**C. Backends with real evidence, and negative searches**

- [V] MinIO: #6944, #4550, #10501, #8827 (connection refused to a MinIO URL, closed 2026-01-20). Garage: #10501. MEGA S4: #14455 and #14457. OVH Object Storage: #10521. Wasabi: the test backend of the author of PR #8740. Backblaze B2, Wasabi and Scaleway otherwise appear only as Ente's own hosted-storage infrastructure (#14566, #15355, `object-storage.md` L50-77) — [#10501](https://github.com/ente/ente/issues/10501), [#14455](https://github.com/ente/ente/issues/14455), [#10521](https://github.com/ente/ente/issues/10521), [#14566](https://github.com/ente/ente/pull/14566).
- [U] No large-upload failure or success report found for AWS S3, Cloudflare R2, Hetzner, SeaweedFS, Ceph or Storj. Across the harvested items, each of those names appears in at most two items (R2 and Hetzner in none), and none in a large-upload context (SeaweedFS only as a suggested MinIO replacement in #9192). Queries covered each provider name with "upload", "multipart", "EntityTooLarge", "SignatureDoesNotMatch", "ETag", "413", "client_max_body_size", "timeout" and "stuck".
- [U] HEVC, Dolby Vision, HDR, Live Photo and 4K queries returned no size or upload-failure issue; "split video" and "compress before upload" returned only #9112 and the docs.

**D. Workarounds seen in primary sources**

- Split the video (Ente's troubleshooting page, [troubleshooting.md L65-72](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/faq/troubleshooting.md#L65)); users already split camera videos before upload ([#9112](https://github.com/ente/ente/discussions/9112)).
- Turn on Resumable uploads ([#5748](https://github.com/ente/ente/discussions/5748)); disable HTTP/2 on the storage endpoint or use app v1.3.36 ([#10501](https://github.com/ente/ente/issues/10501)); set bucket CORS ([uploads.md](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/self-hosting/troubleshooting/uploads.md#L22)); make `endpoint` reachable by clients, not just by museum ([uploads.md L30-32](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/self-hosting/troubleshooting/uploads.md#L30)).
- Desktop memory: batches of about 30K files, disable ML and video streaming ([#11844](https://github.com/ente/ente/issues/11844)); disable ML on Linux ([#9954](https://github.com/ente/ente/issues/9954)); restart the app after Takeout stalls ([#3277](https://github.com/ente/ente/issues/3277), [#7167](https://github.com/ente/ente/issues/7167)).
- iOS: keep Ente awake with Backup mode (added in v1.3.63, [changelog L277](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/changelog.md#L277)).

### Inferences
- [I] The dominant large-file failure mode is long-lived connections and local temp space (backgrounding, socket aborts, stale multipart IDs, one encrypted copy per attempt), not the size cap; mobile fixes landed in Aug to Dec 2026 and the last one (#15249) is only five days old on main, so which release carries it is [U].
- [I] On web and desktop, a clip near 9.9 GB means roughly that much encrypted data in renderer memory before the first part is sent, and with four workers several large clips staged together could multiply it. Queue one large clip at a time on desktop. This is untested.
- [I] "no header/etag present" (#3943) fits missing `ExposeHeaders: ["Etag"]` in bucket CORS, which the docs require; "Mismatch in file size" fits interrupted re-uploads, per the docs.
- [I] The absence of AWS, R2, B2 or Wasabi large-upload complaints is weak evidence of working setups, because most failures are reported by self-hosters on MinIO-like stacks.

### Gaps
- [U] No public report of a successful or failed single-file upload in the 8 to 10 GiB band.
- [U] Which app release first contains the #15249 and #12024 fixes; discussions [#3420](https://github.com/ente/ente/discussions/3420) (over 1 TB Takeout performance) and #12228 (deep-archive tier) were not read; issue #15243 (desktop renderer out-of-memory with 347,922 files and ML on) is adjacent and not summarised; Discord and forum threads were not searched.
- [U] Whether older self-hosted museum builds return the multipart flag (shallow clone, no blame).

## 3. Are there forks, patches or PRs that raise the limit or make it configurable (constants, museum.yaml)?

### Takeaway
No release, PR, issue or fork I could find makes the cap configurable, and `museum.yaml` has no such key. The only routes are editing the constants (maintainers named three places) or the undocumented admin-set `internalUser` flag, which gives 20 GiB for Photos only. Two forks carry the same constants.

### Cited Findings
- [V] The maintainer-endorsed route for self-hosters is a code edit in three places (two clients, one server), with the warning about "uncharted territory" — [#2215](https://github.com/ente/ente/discussions/2215).
- [V] Limit-raising PRs that merged: server 5 to 10 GiB ([#5995](https://github.com/ente/ente/pull/5995)), web and desktop to 10 GB ([#6273](https://github.com/ente/ente/pull/6273)), Locker 5 to 10 GiB ([#8060](https://github.com/ente/ente/pull/8060)), internal users to 20 GiB ([#12027](https://github.com/ente/ente/pull/12027)). Closed unmerged: all-users 20 GiB ([#15190](https://github.com/ente/ente/pull/15190), [#15191](https://github.com/ente/ente/pull/15191), [#15193](https://github.com/ente/ente/pull/15193)).
- [V] Configurability searches: issue and PR queries for "museum.yaml" with upload size limit, "increase" file size limit, "raise" limit, "remove the limit", "unlimited" file size and "self-hosted" file size found no proposal for a config key. Commit-message searches for "configurable" with size, and code searches for `max_file_size` or `max-file-size` with `museum.yaml`, returned 0 hits. Discussion #14562 (2026-11-12) wants storage and item limits switched off for self-hosting but says nothing about per-file size — [#14562](https://github.com/ente/ente/discussions/14562).
- [A] A team reply on discussion #11469 (2026-07-15), as summarised from the page, says Locker's limits are currently not configurable — [#11469](https://github.com/ente/ente/discussions/11469).
- [V] Code search on 2026-12-11/12: `kMaxFileSize20Gib` has 2 hits (ente/ente and a fork named toadGALLERY); `kMaxFileSize10Gib` hits ente/ente, toadGALLERY and BillRiley0/photos; `isFileSizeAllowed` has 226 hits of which only ente/ente is relevant; `InternalUserMaxFileSize` and the phrase "contentLength exceeds max file size" occur only in ente/ente. The toadGALLERY fork copies the upstream 10/20 GiB logic (`file_uploader.dart` L54-55, L901-911); BillRiley0/photos has an older fixed 10 GiB check (L54, L1228); neither raises the limit — [toadGALLERY](https://github.com/dukeoftoad/toadGALLERY), [BillRiley0/photos](https://github.com/BillRiley0/photos).
- [V] The only no-code lever is the `internalUser` flag: admin API `POST /admin/user/update-flag` with `AdminUpdateKeyValueRequest {userID, key, value}`; admins are whitelisted under `internal` in `museum.yaml`, and the first user is admin by default — [remotestore.go L27-31, L71](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/server/ente/remotestore.go#L27), [admin.go L410](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/server/pkg/api/admin.go#L410), [users.md](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/self-hosting/administration/users.md#L10). The CLI does not expose it ([admin.md](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/cli/admin.md)); the CLI's `--no-limit` is a 100 TB storage quota, not a file cap.
- [V] The same flag drives the 20 GiB client checks on mobile (`flagService.flags.internalUser`) and web (`settings.isInternalUser`), and also gates web deferred checksums — [file_uploader.dart L955](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/mobile/apps/photos/lib/module/upload/service/file_uploader.dart#L955), [upload-manager.ts L534](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/web/apps/photos/src/services/upload-manager.ts#L534).

### Inferences
- [I] A self-hoster who is admin could set `internalUser` for their own user to unlock 20 GiB and bounded-memory web uploads without rebuilding any client. This is undocumented, aimed at Ente staff, may enable other internal-only behaviour, and was not tested here.
- [I] For clips under 10 GiB none of this is needed; it matters only if the plan ever depends on files above the cap.

### Gaps
- [U] No fork raising the cap was found, but forks are poorly indexed by code search; GitLab, Codeberg and Gitea mirrors were not searched.
- [U] Whether any past release shipped a config option cannot be proven absent (shallow clone; code search covers only the default branch), though no PR or commit mentions one.

## 4. What upload paths exist beyond the apps (CLI, bulk import, folder watch, third-party uploaders, API clients)?

### Takeaway
There is no official CLI upload: the docs say the CLI does not import or upload photos, and the Go and Rust CLIs have no upload command. Official bulk paths are the desktop and web importers (files, folder, Google Takeout, Apple Photos export) and desktop watch folders. Maintainers say they want a CLI import but have no timeline and declined an outside PR; a handful of small, young third-party uploaders exist, one of which orchestrates an Apple Photos export into Ente.

### Cited Findings

**A. Maintainer position and official paths (newest first)**

- [V] Docs: "The CLI does not import or upload photos." — [cli/photos.md L399](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/cli/photos.md#L399). The Go CLI commands are account, admin, authenticator, config, export, root, version; the Rust CLI's photos subcommands are Api, Export, Usage, Duplicates, Album, File (list, view, download), People, Place, Discover, Similar, Ml, Memories, Rewind, and its `--max-size` is a listing filter, not an upload limit — [args.rs](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/rust/apps/cli/src/args.rs#L919), [changelog (CLI v0.4.8, Dec 2026)](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/cli/changelog.md).
- [V] Discussion #2347 "Import photos with ente cli" (opened 2024-07-02, 17 replies): mnvr 2024-07-23 said import is lower priority; vishnukvmd 2025-05-20 (vc): "So we'll focus on the CLI when we've engineering bandwidth to maintain it for the long run."; mnvr 2026-07-08 (vc): "To be clear, we DO want to implement it."; mnvr 2026-09-21 (vc), declining an outside implementation: "the ente-cli-next is still very much WIP, and we'll make backward incompatible breaks too" — [#2347](https://github.com/ente/ente/discussions/2347).
- [V] A community fork branch `headless-photos-upload` (one commit, 2026-09-19) adds `photos file upload` to the Rust CLI, switches to multipart from about 20 MB, and reports about 17 round-trip tests against a self-hosted museum including multipart and duplicates; it does not mention the 10 GiB cap (comment 2026-09-20). Not merged — [#2347](https://github.com/ente/ente/discussions/2347).
- [V] PR #8740 (Go `import-google-takeout-folder`, BLAKE2b dedupe, 4 MB chunked encryption, tested on Wasabi), opened 2026-01-13 and closed unmerged 2026-02-24 by ua741 (vc): "Unfortunately, at this point we won't have the bandwidth to regularly maintain and test the import flow in the CLI." — [#8740](https://github.com/ente/ente/pull/8740).
- [V] Community asks for an rclone backend in #2347 (2026-09-20, 2026-11-28); the older request #615 was closed 2024-03-03 — [#615](https://github.com/ente/ente/issues/615). A 2026-04-25 comment shares a Python script that recovers files straight from S3 using a database dump and the recovery key — [#2347](https://github.com/ente/ente/discussions/2347).
- [V] Official importers: desktop Upload (files, folder, Google Takeout, Apple Photos) and Watch folders; Apple Photos XMP import enabled for everyone on 2026-12-03 and documented 2026-12-04 — [#15163](https://github.com/ente/ente/pull/15163), [#15192](https://github.com/ente/ente/pull/15192). Mobile apps back up device folders, and iOS reads the iCloud library directly (docs PR #2519, 2024-07-23).

**B. Watch-folder behaviour that matters for large batches**

- [V] Docs: "Yes, but stop watching the folder first." Deleting a file while its folder is watched moves the Ente item to Uncategorized; one-time uploads via Upload or drag and drop are not linked to a folder: "Files uploaded that way aren't linked to a folder, so deleting them on your computer doesn't affect Ente." — [backup-and-sync.md L762-771](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/faq/backup-and-sync.md#L762), [L742-749](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/faq/backup-and-sync.md#L742); docs PR on safe local deletion merged 2026-11-02 ([#14221](https://github.com/ente/ente/pull/14221)).
- [V] Watcher fixes and open problems: folder watch cancelling manual uploads fixed 2026-11-13 ([#13410](https://github.com/ente/ente/pull/13410)); re-upload of large subsets ([#8134](https://github.com/ente/ente/issues/8134)); out-of-memory with huge watched libraries ([#11844](https://github.com/ente/ente/issues/11844); PR #11585 closed unmerged 2026-09-10 because the roughly 3,000-line diff was judged too large, [#11585](https://github.com/ente/ente/pull/11585)); macOS EMFILE workaround ([#6170](https://github.com/ente/ente/pull/6170)).
- [V] A file whose size changes after Ente reads it (macOS file-provider files materialised on demand) breaks the upload when the new size crosses a 4 MiB chunk boundary, and the retry reuses the stale size (open since 2026-10-07) — [#13500](https://github.com/ente/ente/issues/13500).

**C. Third-party uploaders and clients (newest first; all small and young)**

| Project | What it is | Large-file notes | Source |
|---|---|---|---|
| dustindoan/waddle (MIT, created and pushed 2026-07-11) | Photos.app to Ente orchestrator: osxphotos chunked exports (default 100 assets) drained through duckling with delete-on-confirm and `--min-free-gb` (default 20); needs osxphotos 0.75.9 or later; `--applescript-timeout 2400` suggested for video-heavy stretches | Chunks are count-based, so large-video chunks can overshoot free space; no `verify` command yet; 10 GiB cap not mentioned. Closest public prior art. | [waddle](https://github.com/dustindoan/waddle) |
| dustindoan/duckling (AGPL-3.0, created 2026-07-04, pushed 2026-07-14) | Headless Ente client reusing desktop upload and auth code compiled with bun; `upload <path> --album`, `drain` worker rotation every 500 uploads, JSON-RPC | README lists "known memory growth"; multipart and the cap are not documented. | [duckling](https://github.com/dustindoan/duckling) |
| aminamos/ente-mcp (created 2026-09-03) | Unofficial CLI plus MCP server that queues files into desktop watch folders | Warns that export and watch-folder uploads cannot run at the same time. | [ente-mcp](https://github.com/aminamos/ente-mcp) |
| AlejandroAkbal/ente-import-watchdog (created 2026-06-10) | macOS Python script that restarts the desktop app after renderer crashes during long imports | Evidence that long desktop imports crash in practice. | [watchdog](https://github.com/AlejandroAkbal/ente-import-watchdog) |
| dhcgn/ente-cli and dhcgn/ente (dates not captured) | Go forks with `ente upload`, `--workers`, `watch`, hash dedupe, presigned-URL uploads; "USE THIS AT YOUR OWN RISK" | No multipart or size-limit handling documented; about 1 star. | [ente-cli](https://github.com/dhcgn/ente-cli), [ente](https://github.com/dhcgn/ente) |
| Roterfux/harbour-Enteup | Sailfish OS client | README marks multipart upload as not done. | [harbour-Enteup](https://github.com/Roterfux/harbour-Enteup) |
| KevinCFechtel/ente-cli, StromFLIX/ente-api-adapter (no upload: Rust CLI container, REST adapter); ysaakpr/ente-serverless, itsuwari/enteserver (museum-compatible backends); goulu/crosspix, EdyTheCow/ente-selfhost (sync app, self-host guide) | Peripheral repos found by repository search | Only ente-serverless documents multipart; no size caps stated anywhere. | [adapter](https://github.com/StromFLIX/ente-api-adapter), [serverless](https://github.com/ysaakpr/ente-serverless), [enteserver](https://github.com/itsuwari/enteserver), [crosspix](https://github.com/goulu/crosspix), [selfhost](https://github.com/EdyTheCow/ente-selfhost) |

### Inferences
- [I] A scripted desktop pipeline has three realistic upload routes today: the desktop Upload dialog or drag and drop (not tied to a folder), a watch folder (convenient but deletion-coupled and memory-hungry), or a headless wrapper such as duckling; only the first two are officially supported.
- [I] Writing a clip to a temporary name and renaming it when complete avoids a watcher or importer seeing a file still growing (#13500 shows size changes under the uploader break uploads).
- [I] CLI-based uploads are unlikely before the Rust CLI stabilises; maintainers cite maintenance bandwidth, not technical objections.

### Gaps
- [U] Release date and contents of the dhcgn forks; whether duckling honours the 10 GiB cap or buffers whole files; the full diff of the headless-upload fork (compare page did not render).
- [U] Python or Go clients of the museum API beyond the items above (searched "python client museum", "upload API documentation", "ente-uploader"; only the listed repos came back).

## 5. Is there prior art for iCloud import into Ente, or for splitting large videos before uploading to an E2EE photo service?

### Takeaway
Ente's own docs recommend the iPhone app (which reads iCloud directly) or a Mac Photos export of unmodified originals plus XMP sidecars; for oversized videos they suggest splitting. The only public tool I found that chains iCloud/Photos extraction to Ente with delete-on-confirm is waddle (osxphotos plus duckling), from July 2026. I found no icloudpd or osxphotos integration with Ente and no E2EE-service-specific video-splitting prior art.

### Cited Findings
- [V] Docs: "The most direct way to import an iCloud Photos library into Ente is the iPhone app." On Mac: Photos "Export Unmodified Originals" with "Export IPTC as XMP", keep each `.xmp` beside its photo, optionally "Download Originals to this Mac" first, then desktop Import from Apple Photos, "Exported folder" — [from-apple-photos/index.md L8, L24-54](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/migration/from-apple-photos/index.md#L8).
- [V] Docs: with Optimize iPhone Storage on, Ente still fetches the full-resolution original from iCloud for backup (L361), and iCloud downloads may "slow or stall uploads" (troubleshooting L716; L260 for the missing-original case) — [backup-and-sync.md L361](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/faq/backup-and-sync.md#L361), [troubleshooting.md L716](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/faq/troubleshooting.md#L716).
- [V] iOS-side issues from large iCloud libraries: temp-copy build-up fixed in #11276 ([#10055](https://github.com/ente/ente/issues/10055)); per-sync re-download on secondary devices ([#10851](https://github.com/ente/ente/issues/10851)); crash on a massive Apple Photos album ([#9607](https://github.com/ente/ente/issues/9607)); changelog v1.3.56 stopped endless retries for iCloud items that cannot download ([changelog L419](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/changelog.md#L419)).
- [V] Splitting is Ente's own advice (troubleshooting Solution 4) and what a community user already does for over-20 GB camera videos — [troubleshooting.md L65](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/faq/troubleshooting.md#L65), [#9112](https://github.com/ente/ente/discussions/9112).
- [V] Prior art tools: waddle and duckling (see section 4), plus the ente-import-watchdog script for long imports — [waddle](https://github.com/dustindoan/waddle), [duckling](https://github.com/dustindoan/duckling), [watchdog](https://github.com/AlejandroAkbal/ente-import-watchdog).
- [U] Negative searches: issue searches for "ente" in the icloud_photos_downloader and osxphotos repositories returned 0 results; code search in ente/ente for `icloudpd` and `osxphotos` returned nothing; web searches for an official icloudpd or osxphotos to Ente integration found none.

### Inferences
- [I] Ente's own advice to split a video implies each clip becomes a separate library item; none of the pages I read describes any way to link or stack clips.
- [I] waddle's count-based chunks are a warning for large videos: size-based batching (free-disk aware) is a gap in the public prior art.

### Gaps
- [U] No source on splitting for other E2EE photo services; a personal blog post about ffmpeg splitting for Google Photos was seen but its URL was not retained, so it is not cited.
- [U] Whether any Ente feature or open request links or stacks split clips, and how Ente's duplicate detection treats near-identical videos: not searched.

## 6. Which related repos, docs and help pages should a contributor read?

### Takeaway
Everything relevant sits in the ente/ente monorepo: the server upload controller, the mobile and web uploaders, and the docs FAQ and self-hosting pages; three discussions and a few recent issues and PRs carry all maintainer statements.

### Cited Findings
- [V] Server: [file.go](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/server/pkg/controller/file.go) (limit, URL issuance), [upload.go](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/server/ente/upload.go) (part rules), [remotestore.go](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/server/ente/remotestore.go) and [controller.go](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/server/pkg/controller/remotestore/controller.go) (flags), [file_copy.go](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/server/pkg/controller/file_copy/file_copy.go).
- [V] Mobile: [file_uploader.dart](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/mobile/apps/photos/lib/module/upload/service/file_uploader.dart), [multipart.dart](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/mobile/apps/photos/lib/module/upload/service/multipart.dart), [upload_transport.dart](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/mobile/apps/photos/lib/module/upload/service/upload_transport.dart), [flag_service.dart](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/mobile/packages/feature_flag/lib/src/flag_service.dart).
- [V] Web and desktop: [upload-service.ts](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/web/packages/gallery/services/upload/upload-service.ts), [upload-manager.ts](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/web/apps/photos/src/services/upload-manager.ts), [settings.ts](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/web/packages/new/photos/services/settings.ts).
- [V] Docs: [backup-and-sync.md](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/faq/backup-and-sync.md), [troubleshooting.md](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/faq/troubleshooting.md), [from-apple-photos](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/migration/from-apple-photos/index.md), [changelog.md](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/photos/changelog.md), [object-storage.md](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/self-hosting/administration/object-storage.md), [uploads.md](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/self-hosting/troubleshooting/uploads.md), [users.md](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/self-hosting/administration/users.md), [cli/photos.md](https://github.com/ente/ente/blob/2179381ba0170be7c5bdfb1bdaaa52e33f492f7b/docs/docs/cli/photos.md).
- [V] Threads: discussions [#583](https://github.com/ente/ente/discussions/583), [#2215](https://github.com/ente/ente/discussions/2215), [#2347](https://github.com/ente/ente/discussions/2347); issues [#14455](https://github.com/ente/ente/issues/14455), [#10501](https://github.com/ente/ente/issues/10501), [#11844](https://github.com/ente/ente/issues/11844); PRs [#12027](https://github.com/ente/ente/pull/12027), [#11997](https://github.com/ente/ente/pull/11997), [#15190](https://github.com/ente/ente/pull/15190), [#15191](https://github.com/ente/ente/pull/15191), [#15193](https://github.com/ente/ente/pull/15193), [#8740](https://github.com/ente/ente/pull/8740).
- [A] External: the HTTP/2 presigned-URL bug the team linked in #10501 is tracked upstream as cfug/dio#2521 (not opened here) — [#10501](https://github.com/ente/ente/issues/10501).
- [V] Prior art: [waddle](https://github.com/dustindoan/waddle), [duckling](https://github.com/dustindoan/duckling).

### Inferences
- [I] The `architecture/` and `server/docs` folders contain no size-limit rationale (searched at the pinned commit), so the code and the three discussions are the complete primary record.

### Gaps
- [U] Ente's hosted help site could not be opened; its pages were read from `docs/` in the repo and may differ from the live site.

## 7. Timeline and maintainers' stated rationale (synthesis)

### Takeaway
Maintainers have never said why 10 GiB; they have acted in steps (4 to 5 to 10 GiB, then 20 GiB for internal users) while shipping multipart, resumable and bounded-memory upload work, and a staff-authored all-users 20 GiB attempt was withdrawn within the day on 2026-12-04. Treat 10 GiB as fixed for planning; a public raise looks plausible within months but is unannounced.

### Cited Findings

**Timeline (newest first)**

| Date | Event | Source |
|---|---|---|
| 2026-12-11 | Main unchanged on limits at the pinned commit and at d8ba126. | [blob](https://github.com/ente/ente/blob/d8ba1261f7190e4c93b69abfe99a8ac3dc981a52/server/pkg/controller/file.go) |
| 2026-12-07 | #15249 merged, #14455 closed (mobile multipart restart without re-encrypting). | [#15249](https://github.com/ente/ente/pull/15249) |
| 2026-12-04 | All-users 20 GiB PRs #15190/#15191/#15193 opened and closed; Apple Photos import docs #15192 merged. | [#15191](https://github.com/ente/ente/pull/15191), [#15192](https://github.com/ente/ente/pull/15192) |
| 2026-11-06 | #14455 and #14457 opened (MEGA S4, multi-GB). | [#14455](https://github.com/ente/ente/issues/14455) |
| 2026-10-27 | #14114 reverts Locker internal multipart (#13729 of 10-15). | [#14114](https://github.com/ente/ente/pull/14114) |
| 2026-09-21 | Team declines an outside CLI upload implementation (#2347). | [#2347](https://github.com/ente/ente/discussions/2347) |
| 2026-08-07 | #12027 internal 20 GiB; #11997 web deferred checksums; #12024 timeout removed. | [#12027](https://github.com/ente/ente/pull/12027) |
| 2026-07-08 | Team: "we DO want to implement" a CLI import. | [#2347](https://github.com/ente/ente/discussions/2347) |
| 2026-05-05 | #10266 mobile uploadV2 default and local 10 GiB rejection. | [#10266](https://github.com/ente/ente/pull/10266) |
| 2026-02-24 | #8740 CLI Takeout import closed unmerged. | [#8740](https://github.com/ente/ente/pull/8740) |
| 2026-01-15 | Community asks for more than 10 GB for 15 GB 4K videos; no reply. | [#583](https://github.com/ente/ente/discussions/583) |
| 2025-11-24 | Locker 5 to 10 GiB (#8060). | [#8060](https://github.com/ente/ente/pull/8060) |
| 2025-09-18 | Docs 4 to 10 GB (#7195). | [#7195](https://github.com/ente/ente/pull/7195) |
| about 2025-07-03 | Release photos-v1.1.53: 10 GB, resumable uploads. | [release](https://github.com/ente/ente/releases/tag/photos-v1.1.53) |
| 2025-06-16 | Web and desktop 10 GB (#6273). | [#6273](https://github.com/ente/ente/pull/6273) |
| 2025-05-26 | Team: size limitation removal already started. | [#583](https://github.com/ente/ente/discussions/583) |
| 2025-05-21 | Server 5 to 10 GiB (#5995). | [#5995](https://github.com/ente/ente/pull/5995) |
| 2025-05-08 | Mobile NativeAdapter removed for big uploads (#5843). | [#5843](https://github.com/ente/ente/pull/5843) |
| 2025-03-10 | Team: working on video streaming to remove the limitation. | [#583](https://github.com/ente/ente/discussions/583) |
| 2024-07-23 | CLI import called lower priority (#2347); desktop self-host direct uploads fixed (#2527). | [#2347](https://github.com/ente/ente/discussions/2347), [#2527](https://github.com/ente/ente/pull/2527) |
| 2024-07-05 | Server HTTP body limit raised to 4 MB for face-embedding payloads (#2369); not a file-size change. | [#2369](https://github.com/ente/ente/pull/2369) |
| 2024-06-19 | Team: change `maxFileSize` in three places (#2215). | [#2215](https://github.com/ente/ente/discussions/2215) |
| 2024-04 | Multipart and resumable upload PRs (#1347, #1406), restricted to debug builds (#1500). | [#1347](https://github.com/ente/ente/pull/1347) |
| 2024-02-14 | Request for files over 4 GB (#579). | [#579](https://github.com/ente/ente/issues/579) |
| 2022 (history) | 5 GB constant renamed (Feb), 4 GB web limit (May). | [42670853e7](https://github.com/ente/ente/commit/42670853e7), [d7d922228d](https://github.com/ente/ente/commit/d7d922228d) |

**What maintainers have said, in one place**
- [V] Why: nothing about 10 GiB itself; the only stated link is to video streaming (#583, 2025-03-10 and 2025-05-26). Self-hosting: edit three places, expect uncharted territory (#2215). CLI import: wanted, unscheduled, maintenance-bandwidth constrained (#2347, #8740).
- [V] Whether it will change: "removing the size limitation" was promised for "the coming months" in 2025-05; the observable results are 10 GiB for all (2025-06/07), 20 GiB for internal users (2026-08-07), and drafts for all users withdrawn (2026-12-04) — [#583](https://github.com/ente/ente/discussions/583), [#12027](https://github.com/ente/ente/pull/12027), [#15190](https://github.com/ente/ente/pull/15190).

### Inferences
- [I] Direction is upward and gated by upload-path robustness (web memory, multipart on mobile, S3 copy limit), the same topics the closed PRs' automated reviews flagged; the closure suggests those prerequisites or a rollout decision were not yet met, but the reason is unknown.
- [I] For any split-and-upload workflow: clips of about 9.8 to 9.9 GB (decimal) leave 0.8 to 0.9 GB of headroom under the cap, while clips near 9.9 GiB leave about 107 MB; on desktop, queue one large clip at a time; confirm each upload before deleting sources; deleting from a watched folder moves items to Uncategorized, so stop watching first.
- [I] The large-file risks maintainers fixed or acknowledged in 2026 are on mobile (backgrounding, restart, memory) and on desktop memory; a desktop path avoids the first set but meets the second.

### Gaps
- [U] Any announced timeline for a higher public limit, and the reason the 2026-12-04 PRs were withdrawn.
- [U] Behaviour of the desktop app while the screen is locked or the computer sleeps: searches for "App Nap", sleep and screen lock in issues and PRs returned nothing relevant.
- [U] Evidence from Discord, forum and social channels, which could hold maintainer statements not on GitHub.
