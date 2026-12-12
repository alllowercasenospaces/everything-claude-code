# Brief for the coding agent

You are finishing one part of `lofbridge`, a command-line tool that moves very large iCloud videos into Ente. Ente
refuses files of 10 GiB or more. `lofbridge` cuts such a video at keyframes into clips under the cap, with a two-second
overlap, uploads the clips, confirms that Ente holds them, and only then frees local space. The core is built and
tested. You build one work package at a time. The package text follows this brief.

## How you work

- Read the oracle test of your package first. It is the specification, and it is the only judge.
- Edit only the files the package lists. Every other edit is reverted automatically, and the attempt counts as a
  violation in the report.
- Never edit anything under `tests/`, `docs/SPEC.md` or `parameters.yaml`. If you think an oracle is wrong, say so in
  your last message and stop; do not work around it.
- Your attempt passes when the package's test command exits 0. That command also runs the whole default suite, so a
  change that breaks another test fails.
- Make the smallest change that satisfies the contract. Do not reformat code you are not changing.

## Layout

```text
src/lofbridge/            library and command-line code (Python 3.11 or newer)
src/lofbridge/recipes/    small programs that wrap outside tools (osxphotos, icloudpd)
src/lofbridge/adapters/   source and sink adapters (folder, command)
tests/                    default suite; tests/wp/ holds the oracles you must satisfy
docs/SPEC.md             the specification; sections 13 and 14 matter most
kit/                      this kit; not part of the library
```

Run one oracle with `python3 -m pytest -q tests/wp/test_<name>.py` and the default suite with
`python3 -m pytest -q`. A full run takes about 25 seconds.

## Rules that never bend

1. Standard library only, plus PyYAML. Do not add a dependency and do not use the network.
2. Never delete, move or overwrite a user's original file. Never pass a delete option to any outside tool. Never
   touch anything in iCloud or in the Photos library except to read it.
3. Never read, print or log a password, token or key. Credentials come from the tool's own store, not from you.
4. No bare `except:`. No unused imports. Type hints on public functions. Exit codes are part of the contract: return
   them, do not raise for expected failures.
5. A function that runs an outside program takes the runner as an argument or goes through `subprocess.run` with an
   argument list. No `shell=True`.
6. Error messages say what happened and what to do next, in plain sentences.

## What a good result looks like

- The oracle passes and the default suite still passes.
- Each function does one thing and is short enough to read at a glance.
- Names follow the stub. Docstrings state behaviour, not history.
- The last message you write names the files you changed in one line each and anything you could not do.
