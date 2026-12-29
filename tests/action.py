# /// script
# dependencies = ["pyyaml"]
# ///
"""Checks the run-agent composite action's reproducible, non-leaking install contract."""
import json, os, sys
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
if "node_modules/.bin:$PATH" not in run["run"]:
    problems.append("agent execution is not restricted to the locked local binaries")
if any("upload-artifact@" in step.get("uses", "") for step in steps):
    problems.append("action uploads the raw agent transcript")
for flag in ("--no-context-files", "--no-extensions", "--no-skills", "--no-mcp", "--extension"):
    if flag not in pi:
        problems.append(f"pi invocation omits {flag}")
if "workspace-only.mjs" not in pi or not os.path.isfile(os.path.join(ROOT, "run-agent", "workspace-only.mjs")):
    problems.append("pi invocation does not load the workspace read boundary")
for flag in ("--safe-mode", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
             "--restricted", "--permission-mode dontAsk"):
    if flag not in run["run"]:
        problems.append(f"Claude invocation omits {flag}")

for problem in problems:
    print(f"FAIL {problem}")
sys.exit(1 if problems else 0)
