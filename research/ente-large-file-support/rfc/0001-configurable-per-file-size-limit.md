# RFC 0001: Make the maximum file size a server setting

Status: draft for owner review. Nobody has posted it upstream. The owner decides whether and when to post (plan question Q-10).
Subject: Ente Photos at commit `2179381ba0170be7c5bdfb1bdaaa52e33f492f7b`, as of 2026-12-11.
Evidence labels: [V] verified in source at the pinned commit, [A] reported by a research agent and not re-read, [I] inferred, [U] unverified.

## Owner checklist (delete this section before posting)

1. Re-check every issue and pull request number below (#15190, #15191, #15193, #15249, #15353, #14455, #14457, #12619, photos-app#1716). Each is [A]. Confirm the number, the state and the sentence that cites it.
2. Re-read the three constants at the current default-branch head. This draft cites a fixed commit.
3. Confirm the category (an upstream discussion, not an issue and not a pull request) and read the project's contribution guide.
4. Post under your own name. Keep personal details, household details and hostnames out of the text.
5. Do not open a pull request until a maintainer agrees to the design.

## 1. Summary

Ente rejects files of 10 GiB or more. The server, the mobile client and the web client each enforce the limit from a compiled-in constant. Self-hosters who record long HDR video cannot store their originals.

This proposal adds an optional server setting for the maximum file size. The server publishes it to clients through the remote-store flags. The default stays 10 GiB, so the hosted service and every existing installation behave as today.

The proposer asks whether the maintainers would accept this design and which conditions they would attach.

## 2. Motivation

Long recordings of 4K HDR video from phones and cameras run to tens of gigabytes. A self-hoster controls the storage and the network and has no hosting cost to protect. Today that user must leave Ente, or run a patched build, to keep a long video in the timeline.

Earlier pull requests (#15190, #15191, #15193 [A]) raised the cap to 20 GiB for every user. The maintainers closed them on 2026-12-04 [A] and tied any removal of the cap to resumable transfers on every client (photos-app#1716 [A]). This proposal differs on three points: it asks before it codes, it changes no default, and it reaches clients only through an explicit server setting.

## 3. Evidence

Three constants enforce the cap [V]:

| Gate | Location | Behavior |
|---|---|---|
| Server | `server/pkg/controller/file.go:76` | `MaxFileSize` is 10 GiB; `:78` `InternalUserMaxFileSize` is 20 GiB; `isFileSizeAllowed` accepts `fileSize <= MaxFileSize` |
| Mobile | `mobile/apps/photos/lib/module/upload/service/file_uploader.dart:55-56,939,955-959` | Rejects an estimated encrypted size above 10 GiB, or 20 GiB when the `internalUser` flag is set |
| Web | `web/packages/gallery/services/upload/upload-service.ts:527-529` | Rejects a plaintext size of 10 GiB or more (`>=`) |

The three gates measure different quantities and use different comparison operators, so one client can accept a file that another rejects at the boundary [V].

The multipart machinery sets a technical ceiling. The mobile client uploads 20 MiB parts (`mobile/apps/photos/lib/core/constants.dart:38`), and the server refuses more than 10,000 parts per object (`server/pkg/controller/file.go:82,1126,1205`). The product is 195.3125 GiB of ciphertext [I]. Any value the setting accepts must stay below it.

Section 6 lists the behaviors that a higher limit exposes. `EVIDENCE.md` in this directory records each with its file and line.

## 4. Design

1. The server reads a maximum file size from its configuration. The key name is illustrative; the maintainers choose it. The default is 10 GiB.
2. The server adds the value to the feature-flag response that `GetFeatureFlags` builds (`server/pkg/controller/remotestore/controller.go`). Clients that predate the field ignore it.
3. Clients read the value at sign-in and cache it. They fall back to 10 GiB when the server sends none. A patched client on a stock server therefore keeps today's behavior.
4. The server checks the setting at startup and refuses any value above the multipart ceiling. A single constant derives the ceiling from the part size and the part limit, and a unit test pins it.
5. `isFileSizeAllowed` and the two client checks read the same value instead of their own constants, and each documents its basis (plaintext or ciphertext).

Out of scope: a larger part size, streaming playback, resumable downloads and any change to the encryption format.

## 5. Compatibility

| Case | Result |
|---|---|
| Hosted service | The setting stays at 10 GiB. No change. |
| Existing self-hosted server | The default stays at 10 GiB. No change until the administrator sets a value. |
| Released clients (stock) | They keep their compiled-in 10 GiB check and ignore the field [I]. Raising the server setting alone does not help them. |
| Patched clients on an old server | The server sends no value, so the client falls back to 10 GiB. |
| Storage quota | Unchanged. The quota gate still adds the new file to current usage (`server/pkg/controller/usage.go:198-232`). |

## 6. Risks and open problems

A higher limit does not break the upload path, but it exposes behavior that nobody exercises at 10 GiB or more.

1. **Playback of large originals.** A remote-only video downloads in full before it plays [V]. Upstream reports that Android "Play original" fails at 3.24 GB and 5.12 GB (#14457 [A]). Progressive playback was attempted and reverted (#15353 [A]).
2. **Background upload on iOS.** The wake-up for background backup arrives by silent push through the vendor's Firebase project [I], so a self-hosted deployment probably receives none. A 50 GB upload at 20 Mbps takes 5.56 hours of foreground time [I].
3. **Temporary space.** Upload and download each hold about two copies of the file [I]. The client does not check free device storage before it copies [I].
4. **Commit failures.** A network error during the commit call discards a finished upload and its saved state (`mobile/apps/photos/lib/module/upload/service/multipart.dart:18-27`; `file_uploader.dart:858-866`) [V]. A part PUT retries only on HTTP 520 (`multipart.dart:30,366-374`) [V].
5. **Server flows that scale with size.** Saving a shared file into another library issues one `CopyObject` call, and AWS S3 caps a copy source at 5 GiB (`server/pkg/controller/file_copy/file_copy.go:216-222`) [V]. Built-in replication needs the object size plus 2 GiB of free disk on the museum host (`server/pkg/controller/replication3.go:268`) [V].
6. **Lock sweep.** At every process start the client frees upload locks older than 4 hours (`file_uploader.dart:118-141`) [V]. A transfer that outlives the sweep can lose its lock.

## 7. Test report

No test has run as of this draft. The delivery plan produces the results at its gates:

- A 50 GB desktop round trip: upload, interrupt, resume, export, compare the hash (gate G1).
- An iOS upload of an iCloud-optimized 50 GB original (gate G2).
- HDR playback and download of originals at 3, 10 and 50 GB (gate G3).

This section will carry the results when they exist.

## 8. Alternatives considered

| Alternative | Verdict |
|---|---|
| Patch the three constants in a fork | Works and needs no agreement. The fork carries the rebase cost. |
| Set the `internalUser` flag through the admin API | Lifts the cap to 20 GiB on stock clients and server [V, read in source, not run]. It also switches on other internal features, and 20 GiB is not enough for the target videos. |
| Store large videos in a separate lane outside the timeline | Avoids the limit. The videos then leave the normal timeline and the shared albums. |
| Move to another product | A survey of self-hostable alternatives found none that combines end-to-end encryption, native iOS upload and large-file support [A]. |

## 9. Questions for the maintainers

1. Would you accept a server-configured maximum file size that clients read from the feature-flag response?
2. Is the 10 GiB cap a product decision, or a safety measure pending resumable uploads and downloads (photos-app#1716 [A])?
3. Is the current behavior of `/files/copy` and of replication above 5 GiB intentional?
4. Will progressive playback of encrypted originals return after #15353?
5. Is an optional per-account daily byte quota in museum acceptable, as an abuse cap beside a raised limit?
6. Which upload and download issues (#14455, #14457, #12619) are scheduled?

If the maintainers agree, the proposer offers small pull requests in this order: the server setting with its startup check and tests, the mobile client, the web client, then the documentation.
