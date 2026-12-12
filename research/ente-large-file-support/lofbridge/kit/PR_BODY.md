## Summary

Ente refuses a file whose encrypted size reaches 10 GiB. This change set gives a self-hosted server two ways past
that limit and keeps both inside this fork:

1. `tools/lofbridge`: a command-line tool that cuts an oversize video at keyframes into clips under the limit, with
   a two-second overlap, uploads the clips, confirms that Ente holds each one, and only then frees local space.
2. Two changes to the code base, kept as patches in the research pack: one raises the per-file limit to 194 GiB in the server, web,
   desktop and mobile code; the other turns crash reporting off by default.

## What changed

- `tools/lofbridge/`: the tool, its tests, the specification (`docs/SPEC.md`), the options and effort estimate
  (`docs/OPTIONS.md`) and a runbook for a Mac (`docs/RUNBOOK.md`).
- The limit patch touches `server/pkg/controller/file.go` (plus a new test), the mobile uploader and the web uploader.

## How it was tested

- [ ] `python3 -m pytest -q` in `tools/lofbridge` passes.
- [ ] `python3 tools/lofbridge/kit/mutation_check.py` kills every mutant.
- [ ] `bash tools/lofbridge/kit/check_fork_patches.sh "$PWD"` passes: the patches apply and the server file-size tests pass.
- [ ] One real oversize iPhone video went through `lofbridge split`, played in Ente, and kept its HDR and capture time.

## Risks and limits

- The raised limit changes behaviour that upstream chose on purpose; it is for a private server only. Every client
  you use must carry the patch, including iOS, which needs your own build and signing.
- The clip hashes and sizes that Ente lists are matched by formula; confirm that formula on your own server before a
  large batch (`docs/RUNBOOK.md`, step 5).
- Behaviour on a real Mac (power, privacy prompts, the Photos library) is untested until you run it.

## Not included

- No change to upstream Ente, and no pull request or comment there.
- No code that deletes anything from iCloud or from the Photos library.
