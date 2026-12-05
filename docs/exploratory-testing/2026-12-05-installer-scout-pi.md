# Exploratory pass: installer, scout and pi harness (2026-12-05)

Local exploratory pass over three user journeys through the supported
interfaces. No new bug was confirmed and no issue was filed. One
suspected candidate was rejected on documented scope.

## Starting state

The worktree was on [`e5cf88f`](https://github.com/jonbaldie/software-factory/commit/e5cf88f),
the fetched `origin/main`. Toolchain, commit and scratch layout are in
[environment.txt](2026-12-05-evidence/environment.txt). Drivers and logs
live in [2026-12-05-evidence](2026-12-05-evidence/).

The sandbox had no open PRs and its recent runs were all completed
successfully ([preflight.txt](2026-12-05-evidence/preflight.txt)). This
pass did not reserve the sandbox, change its settings, or spend model
credit; no live workflow run was started.

Pre-existing local state (untracked `.bugrun/` and
`tests/__pycache__/`) was left untouched. All scratch files were
created with `mktemp -d "$TMPDIR/et.XXXXXX"` and kept there; the
evidence copies above are the published report artifacts.

## Deviation: scratch pointer outside the scratch directory

The first run invocation wrote a one-line pointer file
(`echo "$ET_SCRATCH" > "$TMPDIR/et-scratch-path.txt"`) directly under
`$TMPDIR`, outside the `et.XXXXXX` scratch directory. The pointer was
removed before landing (verified: no `et-scratch-path.txt` under
`$TMPDIR`, no `et.*` directories left after cleanup). This section is
the required documentation of that deviation.

Affected checks were rerun entirely inside a fresh
`mktemp -d "$TMPDIR/et.XXXXXX"` scratch directory (pointer file kept
inside it, all fixtures and logs under it): install suite (all
passed), pi suite (22/22), J1 26/26, J2 25/25, J3 16/16. The
rerun logs are the published evidence copies.

## Journey 1: install and update the factory

Goal: a user installs the factory into their repo, reinstalls it, and
is stopped safely on a bad destination. The driver ran the real
`install.sh` in throwaway npm fixtures against a fake `gh`
([j1-installer.py](2026-12-05-evidence/j1-installer.py),
[j1-installer.log](2026-12-05-evidence/j1-installer.log)) — 26/26 checks
passed. The existing suite also passed ([install-suite.log](2026-12-05-evidence/install-suite.log),
all checks green, including detection, disabled-setup persistence and
symlink refusal).

- Fresh install detected `npm test` / `npm ci` and copied the scout
  workflow byte for byte.
- `--setup-command ''` deleted the setup command and saved
  `FACTORY_SETUP_DISABLED=true`; a later ordinary reinstall kept the
  disabled choice instead of resurrecting `npm ci`. Re-enabling
  removed the marker. Same findings as the
  [2026-11-07 pass](2026-11-07-installer-replay.md), replayed clean.
- A symlinked install destination was refused before writing anything,
  named the symlink and the retry, and the shared file was unchanged;
  after removing the link, a retry restored a regular file.
- A failed variable read stopped the install with "Nothing was
  changed" and left files untouched.
- Variations: non-string `scripts.test` (number, whitespace, array),
  missing `package.json`, unknown flag (exit 2 + usage), missing
  option value and `--help` all behaved as documented.

Observation (not a bug): after setup is disabled the installer prints
`FACTORY_SETUP_COMMAND (none)` without mentioning the saved disabled
marker. The 2026-11-07 pass noted the same opacity. Grouped here as
an observation, not a new filing.

## Journey 2: the scout files work requests

Goal: the daily scout files a `needs-triage` issue (plus its triage
dispatch) for each real comment TODO and nothing else. The driver ran
the production `scout.sh` pipeline in a fixture repo against a fake
`gh` ([j2-scout.py](2026-12-05-evidence/j2-scout.py),
[j2-scout.log](2026-12-05-evidence/j2-scout.log)) — 25/25 checks passed.

Filed once each: plain `.js`/`.py`/`.txt` TODOs, `// TODO(factory):`
with no space, CRLF comment, block comment, `.html` comment, JS
template interpolation with a real comment inside `${}`, JSX block
comment, TODOs in files with spaces and colons, and the line-by-line
fallback for an unparsable `.js` file (comment filed, string marker
skipped).

Skipped: markers in JS double/single-quoted strings, template
literals, and regex literals; JSX text; Markdown and `.github/`
files; blank TODOs; and a title already among the existing issues.
Every filed issue was dispatched to `factory-triage.yml` exactly once.

Candidate (rejected): a marker inside a Python string
(`s = "TODO(factory): inside python string"`) was filed with title
`inside python string"` (trailing quote kept). This was suspected,
then rejected: the README promises string skipping only for
JavaScript/TypeScript, and the
[2026-10-25 report](2026-10-25-scout-string-literals.md#limitations)
records that markers in strings in other languages are filed "as
before". Filing is documented behaviour; the trailing quote is part
of that documented scope. Searched open and closed issues — no other
report covers it and it is not filed.

Observations: the `in_js_string` fallback only applies to unparsed
files, so the finding above is consistent, not a partial string
check. Known open scout issues #95/#96 (rescans) were not re-litigated.

## Journey 3: the pi harness reads the agent's final answer

Goal: an agent's final message becomes one structured output or a
clean stage failure. The driver ran the real `run-agent/pi.mjs`
against a fake `pi` ([j3-pi.py](2026-12-05-evidence/j3-pi.py),
[j3-pi.log](2026-12-05-evidence/j3-pi.log)) with shapes beyond the
existing suite — 16/16 checks passed. The existing suite also passed
([pi-suite.log](2026-12-05-evidence/pi-suite.log), 22/22).

A valid answer with the real review schema succeeded; bare fences
(without the `json` tag), wrong-case enum values, null
string/array fields, and answers in earlier (non-final) messages
were rejected with `error_structured_output`, while `error` /
`aborted` stop reasons and a nonzero `pi` exit produced
`error_during_execution` and over-budget produced
`error_max_budget_usd`. A ```` ```json ```` opener inside a string
value and unicode-escaped answers parsed correctly; CRLF fences
worked; in the valid-answer case the result line was the last
transcript line and parsed as JSON.

Observations (not bugs): extra keys the schema does not declare are
accepted and forwarded (`additionalProperties` is not enforced), and
an empty free-string field is accepted. All shipped schemas bind
decision fields to enums, so neither observation can change a stage
decision.

## Cross-cutting: workflow label suites

The `labels.py` workflow-label suite (triage, scout, implement,
review and fix jobs against a fake `gh`) was run in full: 239
passed, 0 failed ([labels-suite.log](2026-12-05-evidence/labels-suite.log)).
It exceeded a 300-second wait on the first attempt; a rerun
completed. No workflow changed in this pass, so this is supporting
evidence. Rerun it when changing workflows or `ticket.jq`.

## Issues

No confirmed bugs. Searched open issues (#30, #58, #59, #75, #95,
#96) and closed issues (#31, #78, #97, #103 and the rest) before
concluding; the one candidate was rejected on documented scope
rather than filed.

## Blocked and unexplored

- Live sandbox journeys (install into the sandbox, real scout /
  triage / implement / review / fix runs) were not attempted: they
  need exclusive reservation and spend model credit. The sandbox was
  idle at preflight, but an idle sandbox is not a reservation, and
  the fake-`gh` drivers cannot show real GitHub permissions, label
  triggering or Actions queueing.
- `install.sh --ref` (tarball download through `gh api`) and real
  `gh` reads were not exercised; the fake `gh` cannot establish
  them.
- Live GitHub behaviour (permissions, label triggers, Actions
  queueing) was not observed; all drivers used fake `gh`/`pi`.

## Limits and cleanup

No background process, server, container or sandbox fixture was
created by the pass; the one long-running check (`labels.py`) is a
foreground test process, recorded above. Scratch directories under
`$TMPDIR/et.XXXXXX` hold the drivers' fixtures and are removed with
the run; published copies are in the evidence directory. Replay from
the repo root with Python, Node, Git and jq:

```sh
scratch=$(mktemp -d "$TMPDIR/et.XXXXXX")
mkdir -p "$scratch/evidence"
cp docs/exploratory-testing/2026-12-05-evidence/fake-gh-*.py "$scratch/"
export ET="$scratch" FACTORY_ROOT="$PWD" PYTHONDONTWRITEBYTECODE=1
python3 docs/exploratory-testing/2026-12-05-evidence/j1-installer.py
python3 docs/exploratory-testing/2026-12-05-evidence/j2-scout.py
python3 docs/exploratory-testing/2026-12-05-evidence/j3-pi.py
```

(Run it as written; the drivers derive the repo root from
`$FACTORY_ROOT` and read/write only under `$ET`.)
