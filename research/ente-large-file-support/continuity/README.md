# Continuity record: Ente's per-file limit and large-video workarounds

Snapshot of 2026-12-12. Pinned subject: Ente at commit `2179381ba0170be7c5bdfb1bdaaa52e33f492f7b` (the repository now
lives at `github.com/ente/ente`; the old `ente-io/ente` address redirects).

This folder answers one request: show everything that GitHub and the published articles say about Ente's refusal of
files of 10 GiB and larger, and about ways around it, then say what to do about it on a MacBook. It is written to be
filed as one sub-folder of a personal continuity archive.

## Read in this order

| Order | File | What it holds |
|-------|------|---------------|
| 1 | [reports/Ente large video upload workarounds.md](reports/Ente%20large%20video%20upload%20workarounds.md) | The synthesis: the answer, the dated GitHub timeline, the article list, the options and the recommendation. Start here. |
| 2 | [github_continuity.md](research_notes/Ente%20large%20video%20upload%20workarounds/github_continuity.md) | **All GitHub continuity.** Where the limit lives in the code, every dated change, issues and discussions about large uploads, forks and patches, upload paths beyond the apps, prior art. |
| 3 | [articles_and_community.md](research_notes/Ente%20large%20video%20upload%20workarounds/articles_and_community.md) | **All articles and community posts.** Ente's own blog and help pages, forum threads, comparisons with other services, lossless-splitting guides. |
| 4 | [ente_ingestion_and_confirmation.md](research_notes/Ente%20large%20video%20upload%20workarounds/ente_ingestion_and_confirmation.md) | How files reach Ente (app, watch folder, command line), the 20 GiB `internalUser` path, and how an upload can be confirmed by name, hash and stored size. |
| 5 | [icloud_acquisition_and_eviction.md](research_notes/Ente%20large%20video%20upload%20workarounds/icloud_acquisition_and_eviction.md) | Getting originals out of iCloud with `icloudpd` or `osxphotos`, and why no script can reliably clear the iCloud cache. |
| 6 | [macos_unattended_operation.md](research_notes/Ente%20large%20video%20upload%20workarounds/macos_unattended_operation.md) | Running a job on a locked, sleeping Mac: LaunchAgent, power, FileVault, Local Network privacy. |
| 7 | [video_splitting_engineering.md](research_notes/Ente%20large%20video%20upload%20workarounds/video_splitting_engineering.md) | Lossless cutting with ffmpeg stream copy, overlap, exact reconstruction, HDR and Dolby Vision limits. |
| 8 | [lofbridge_experiments.md](research_notes/Ente%20large%20video%20upload%20workarounds/lofbridge_experiments.md) | What was proved by running code while building the splitter. |

The working solution that these findings led to is in [../lofbridge/](../lofbridge/): start with its `docs/OPTIONS.md`
(options and effort estimate) and `docs/RUNBOOK.md` (what to do on the Mac).

## How to trust it

Every claim carries a label. **[V]** means verified by the researcher in a primary source or by a run you can repeat.
**[A]** means reported by a source that was not opened or could not be checked. **[I]** is an inference. **[U]** is
unknown after searching. The notes cite a link next to each finding. A finding in the report without a link comes from the experiments note, which shows how to repeat it.

## What the research could not open

These sites refused the research tool, so their content is [U] here: `ente.com` (blog and news pages), `reddit.com`,
`web.archive.org`, `forum.rclone.org`, `releasebot.io`, `alternativeto.net`, `ffmpeg.org` and its bug tracker, `gpac.io`,
`mkvtoolnix.download`, `manpages.debian.org`, `losslesscut.app`, `exiftool.org`. Where a note cites a copy of such a page
(a community mirror, a search snippet), the label says so. Two things that matter most are still unknown and only your
own hardware can settle them: how a real iPhone original is structured (boxes, audio codec), and how the Ente desktop app
behaves with a 9.8 GB clip.

## Filing this record in your own continuity folder

Create one new sub-folder there and copy this folder's two parts into it:

```sh
mkdir -p "<your continuity folder>/Ente large video upload workarounds"
cp -R research_notes/"Ente large video upload workarounds"/. "<your continuity folder>/Ente large video upload workarounds/"
cp reports/"Ente large video upload workarounds.md" "<your continuity folder>/Ente large video upload workarounds/00-REPORT.md"
```

The notes and the report link to web pages only, so they read the same wherever they are filed.
