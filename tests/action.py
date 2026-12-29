# /// script
# dependencies = ["pyyaml"]
# ///
"""Checks the run-agent composite action's reproducible, non-leaking install contract."""
import json, os, subprocess, sys
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPECTED = {
    "@anthropic-ai/claude-code": "2.1.358",
    "@earendil-works/pi-coding-agent": "1.12.0",
}

with open(os.path.join(ROOT, "run-agent", "action.yml"), encoding="utf-8") as f:
    action = yaml.safe_load(f)
with open(os.path.join(ROOT, "run-agent", "package.json"), encoding="utf-8") as f:
    package = json.load(f)
with open(os.path.join(ROOT, "run-agent", "package-lock.json"), encoding="utf-8") as f:
    lock = json.load(f)
with open(os.path.join(ROOT, "run-agent", "pi.mjs"), encoding="utf-8") as f:
    pi = f.read()
with open(os.path.join(ROOT, "run-agent", "install-search-tools.sh"), encoding="utf-8") as f:
    search_tools = f.read()
with open(os.path.join(ROOT, "template/.github/workflows/factory-review.yml"), encoding="utf-8") as f:
    review_workflow = yaml.safe_load(f)
with open(os.path.join(ROOT, "template/.github/workflows/factory-fix.yml"), encoding="utf-8") as f:
    fix_workflow = yaml.safe_load(f)

steps = action["runs"]["steps"]
install = next(step for step in steps if step.get("name", "").startswith("Install "))
run = next(step for step in steps if step.get("id") == "run")
problems = []

if package.get("dependencies") != EXPECTED:
    problems.append(f"package dependencies are {package.get('dependencies')!r}, want {EXPECTED!r}")
if lock.get("lockfileVersion") != 3:
    problems.append(f"package lock version is {lock.get('lockfileVersion')!r}, want 3")
locked = lock.get("packages", {}).get("", {}).get("dependencies")
if locked != EXPECTED:
    problems.append(f"root lock dependencies are {locked!r}, want {EXPECTED!r}")
for name, version in EXPECTED.items():
    entry = lock.get("packages", {}).get(f"node_modules/{name}", {})
    if entry.get("version") != version or not entry.get("integrity"):
        problems.append(f"{name} lock entry is not integrity-pinned to {version}")
if "npm ci" not in install["run"] or "--ignore-scripts" not in install["run"]:
    problems.append("action does not perform a script-free npm ci install")
if "npm install" in install["run"]:
    problems.append("action retains mutable npm install")
if "node_modules/@anthropic-ai/claude-code/install.cjs" not in install["run"]:
    problems.append("action does not explicitly prepare the locked Claude platform binary")
if "$GITHUB_ACTION_PATH/node_modules/.bin" not in run["run"] or "$RUNNER_TEMP/factory-search-tools" not in run["run"]:
    problems.append("agent execution is not restricted to the locked local binaries")
if "install-search-tools.sh" not in install["run"]:
    problems.append("Pi does not install its checksum-pinned search tools")
if any("upload-artifact@" in step.get("uses", "") for step in steps):
    problems.append("action uploads the raw agent transcript")
for flag in ("--no-context-files", "--no-extensions", "--no-skills", "--no-mcp", "--extension"):
    if flag not in pi:
        problems.append(f"pi invocation omits {flag}")
if "workspace-only.mjs" not in pi or not os.path.isfile(os.path.join(ROOT, "run-agent", "workspace-only.mjs")):
    problems.append("pi invocation does not load the workspace read boundary")
if 'PI_OFFLINE: "1"' not in pi:
    problems.append("Pi can still download mutable search-tool releases")
for pinned in ("fd_version=10.5.2", "rg_version=16.0.0",
               "7e2d07fa2b8807642aaec67b7e2972a9fbe4db26fcb340a7372392db42b26694",
               "54268ab4643c00a290a29b0086066d64b3f56236dd805ec64629a86f9bd29fd0"):
    if pinned not in search_tools:
        problems.append(f"search-tool installer is missing pin {pinned}")
syntax = subprocess.run(["bash", "-n", os.path.join(ROOT, "run-agent", "install-search-tools.sh")],
                        capture_output=True, text=True)
if syntax.returncode:
    problems.append(f"search-tool installer has invalid Bash: {syntax.stderr.strip()}")
review_jobs = review_workflow["jobs"]
if set(review_jobs) != {"authorize", "tests", "review"}:
    problems.append(f"review workflow jobs are {sorted(review_jobs)}, want authorize/tests/review")
else:
    isolated = json.dumps(review_jobs["tests"], sort_keys=True)
    if review_jobs["tests"].get("permissions") != {"contents": "read"}:
        problems.append("isolated review tests do not use read-only repository permissions")
    for forbidden in ("OPENROUTER_API_KEY", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "GH_TOKEN", "run-agent@"):
        if forbidden in isolated:
            problems.append(f"isolated review tests receive or run {forbidden}")
    review_steps = review_jobs["review"]["steps"]
    if any(step.get("name") in ("Set up the project", "Run the tests") for step in review_steps):
        problems.append("secret-bearing review job still executes PR setup or tests")
    if not any("download-artifact@" in step.get("uses", "") for step in review_steps):
        problems.append("secret-bearing review job does not consume an isolated test artifact")
fix_job, = fix_workflow["jobs"].values()
if any(step.get("name") == "Set up the project" for step in fix_job["steps"]):
    problems.append("secret-bearing fix job still executes PR-controlled setup")
agent_steps = [step for step in fix_job["steps"] if "run-agent@" in step.get("uses", "")]
if len(agent_steps) != 1 or agent_steps[0].get("with", {}).get("allowed-tools") != "Read,Glob,Grep,Edit,Write":
    problems.append("fix agent is not restricted to workspace file tools")
if agent_steps and agent_steps[0].get("with", {}).get("permission-mode") != "acceptEdits":
    problems.append("fix agent is not running in restricted permission mode")
for flag in ("--safe-mode", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
             "--restricted", "--permission-mode dontAsk"):
    if flag not in run["run"]:
        problems.append(f"Claude invocation omits {flag}")

for problem in problems:
    print(f"FAIL {problem}")
sys.exit(1 if problems else 0)
