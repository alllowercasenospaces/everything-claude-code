# Build kit: code work packages with a local model, then evaluate and merge

This kit finishes `lofbridge` on a machine with GPUs. A local coding model builds small packages, one at a time,
inside guardrails. A second reviewer then evaluates the result, fixes small things, hands the hard ones to a deeper
model, and edits the whole into its final form. Nothing here touches iCloud, the Photos library or Ente.

## What is in the kit

| File | Role |
|------|------|
| `workpackages.json` | The packages: files each may edit, the oracle that judges it, and its task text. WP-Q1 (icloudpd puller) and WP-Q2 (doctor) carry `"status": "built"`: the local-model run could not happen, so both were built by hand in the review stage. They are tested against fakes only, never against a real iCloud account or on a real Mac. The loop skips them and runs their oracles as regression checks. |
| `BRIEF.md` | The standing brief that opens every attempt: rules, layout, definition of done. |
| `qwen_loop.py` | The driver. One fresh agent attempt per iteration; reverts edits outside the allowed files; accepts a package only when its oracle and the whole default suite pass; commits each pass; stops on a `STOP` file or a time cap. |
| `agent_openai_compat.py` | A small agent for the loop: one request to any chat server that speaks the OpenAI chat API, then it writes the files the model returns, allowed paths only. Use it, or any agent that edits files from a prompt file. |
| `gpu_free.py` | Prints the indices of GPUs that look idle, for `CUDA_VISIBLE_DEVICES`. It reads `nvidia-smi` only. |
| `mutation_check.py` | Breaks each safety rule on purpose (`--list` shows them) and checks that a test notices. Run it after the build and before the merge. |
| `check_fork_patches.sh` | Applies the two Ente patches to a checkout of your fork and runs the server tests (WP-Q3). |
| `FABLE_EVALUATOR.md` | The brief for the evaluating reviewer. |
| `OPUS_TODO.template.md` | The form for work that the evaluator hands to a deeper model. |
| `PR_BODY.md` | The description for the pull request in your fork. |

## Before you start

- A clean clone of this repository, or a copy of the `lofbridge` folder in its own Git repository. The loop reverts
  every file it does not allow, so it refuses to start when the checkout has uncommitted changes.
- Python 3.11 or newer, with `PyYAML` and `pytest` (`pip install -e '.[dev]'`), and `ffmpeg` with `libx265` and `aac`
  for the integration tests (they skip themselves without it).
- A chat server that serves your coding model, for example vLLM, llama.cpp's server or Ollama. Note its base URL
  (ending in `/v1`) and the model name that `GET /v1/models` lists. I cannot know which Qwen build you have; use the name
  your server shows.
- If another system owns your GPUs (a job manager or a gate that reserves them), ask that system which GPUs are free
  first. `gpu_free.py` only looks at memory and utilisation; it cannot see a reservation.

## Run it

```bash
cd <your checkout>/research/ente-large-file-support/lofbridge      # or the folder you copied
python3 kit/qwen_loop.py --dry-run                                 # lists the packages, their oracles, and which are built
python3 -m pytest -q                                               # the default suite must be green first

export CUDA_VISIBLE_DEVICES="$(python3 kit/gpu_free.py)"           # only for starting your own model server
export AGENT_BASE_URL=http://127.0.0.1:8000/v1 AGENT_MODEL=<model name your server lists>

python3 kit/qwen_loop.py \
  --branch build/lofbridge-wp \
  --agent-cmd 'python3 kit/agent_openai_compat.py {prompt_file} --work {work}' \
  --total-timeout 7200
```

`--repo` defaults to the current folder. If `lofbridge` sits in a sub-folder of a larger checkout, run from the
checkout root with `--repo . --workdir <path to lofbridge>`; the loop then treats an edit anywhere else in the checkout
as a violation and reverts it.

Stop the loop at any time with `touch STATUS/STOP`. Restart it and it skips the packages that are done.

### What the loop guarantees

1. Each attempt of a package continues from the files the previous attempt left, plus the failure text. A package
   that ends `blocked` has its edits reverted (the last attempt is kept as `STATUS/<id>.blocked.diff`), so the next
   package starts from the committed state.
2. Files outside the package's `edit_globs` are reverted after every attempt, and the report lists them.
3. A package is `done` only when its oracle passes and `python3 -m pytest -q` passes as a whole, so a change cannot
   quietly break an earlier package. Each pass becomes a commit on the build branch.
4. A package that uses up its iterations is `blocked`; the loop goes on with the next one and exits 1 at the end.
5. The model cannot edit tests, the specification or `parameters.yaml`, because those are not on any package's list.
   A commit that the agent makes itself is undone before the check, so it cannot hide such an edit.
6. Before each oracle run the loop removes the files that `.gitignore` hides inside the work folder (`git clean
   -fdX`, keeping `STATUS/`), because `git status` does not show them and a planted compiled module would be
   imported unseen. The oracle runs with `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider`.
7. Code under test is imported by its oracle and could patch pytest. After a pass, the loop refuses the package when
   an edited file mentions `pytest`, `_pytest`, `conftest`, `sys.modules`, `settrace` or `unittest.mock`, records why
   in `STATUS/summary.json` (`refused`), and tells the model. It is a word list: honest code can trip it, and a
   determined cheat can avoid it, so the evaluator still reads every diff.
8. The loop cannot stop an agent that has a shell from changing things outside the checkout. Use an agent that only
   writes files (the one in this kit), or a throw-away clone.

Results are in `STATUS/summary.json` (state, iterations, violations, last failure) and one prompt and one log per
attempt. `STATUS/` is not committed.

## After the loop

1. `python3 -m pytest -q` (about a minute) and then `python3 kit/mutation_check.py` (several minutes). Both must
   be clean.
2. Give `FABLE_EVALUATOR.md` to the evaluating session, together with the build branch. It fixes what is quick,
   writes `kit/OPUS_TODO.md` for what is not, edits the documentation, and writes its verdict to `kit/EVALUATION.md`.
3. Hand `kit/OPUS_TODO.md` to a deeper model if it lists anything. Run the evaluator once more afterwards.
4. Fork Ente (below), copy the finished tree into the fork, run `bash kit/check_fork_patches.sh <path to fork checkout>`,
   push the branch to your fork, and open the pull request inside your fork.

## Fork Ente and open the pull request in your own fork

These steps run on a machine where you are signed in to GitHub with the `gh` tool. They stay inside your account; do not
post to the upstream project.

```bash
gh repo fork ente/ente --clone=true --remote=true             # your fork (ente-io/ente redirects to ente/ente)
cd ente
git switch -c feature/large-file-bridge
mkdir -p tools && cp -R <path>/lofbridge tools/lofbridge       # the finished tool
git apply <path to research/ente-large-file-support>/patches/0001-raise-file-size-limit-to-194-gib.patch
git apply <path to research/ente-large-file-support>/patches/0002-disable-crash-reporting-by-default.patch
bash tools/lofbridge/kit/check_fork_patches.sh "$PWD"          # patches apply, Go tests pass
git add -A && git commit -m "feat: raise the per-file cap and add the lofbridge large-video bridge"
git push -u origin feature/large-file-bridge
gh pr create --repo "$(gh api user -q .login)/ente" --draft --base main --head feature/large-file-bridge \
  --title "Large-file bridge and raised cap (test fork)" --body-file tools/lofbridge/kit/PR_BODY.md
```

Pass `--repo` with your own login as shown, so that the pull request opens in your fork and not upstream.
`0002` turns crash reporting off by default; drop it if you do not want that change.

### Add a package

1. Write the oracle as `tests/wp/test_<name>.py` and a stub that raises `NotImplementedError` in `src/lofbridge/`.
   The default suite skips `tests/wp/`, so it stays green while the package is open.
2. Add an entry to `workpackages.json`: `id` (`WP-Q<n>`), `title`, `prompt`, `edit_globs` (the stub only, never a test,
   a document or `parameters.yaml`), and `test_cmd` (`python3 -m pytest -q tests/wp/test_<name>.py && python3 -m
   pytest -q`). Name the package in SPEC section 14.
3. Once it passes, move the oracle into `tests/`, point `test_cmd` at the new path and set `"status": "built"`.

## What this kit cannot promise

- It does not know your model. A weak model may block on a package; the loop reports that plainly.
- The packages are small, and their oracles are strict. Blocked work is cheaper to finish by hand than to retry
  for hours; set `--max-iters` and `--total-timeout` to the spend you accept.
- Passing the oracles proves the contract, not the fit to your Mac. The first real run on your library is the test
  that matters (`docs/RUNBOOK.md`).
