"""Runs run-agent/pi.mjs against a fake pi that ends with a given final message, and checks the result line it writes.

Usage: uv run tests/pi.py
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCHEMA = {"type": "object", "required": ["verdict"],
          "properties": {"verdict": {"type": "string"}, "kind": {"enum": ["bug", "feature"]}, "notes": {"type": "array", "items": {"type": "string"}}}}

FAKE_PI = """#!/usr/bin/env python3
import json, os, sys
with open(os.environ["FAKE_PI_ARGS_FILE"], "w") as f:
    json.dump(sys.argv[1:], f)
sys.stdin.read()
message = {"role": "assistant", "content": [{"type": "text", "text": os.environ["FAKE_PI_TEXT"]}],
           "stopReason": "stop", "usage": {"cost": {"total": 0.01}}}
print(json.dumps({"type": "message_end", "message": message}))
print(json.dumps({"type": "turn_end"}))
"""

FENCE = "```"

# (name, final message, expected subtype, expected structured_output)
SCENARIOS = [
    ("plain answer", f'{FENCE}json\n{{"verdict":"ok"}}\n{FENCE}', "success", {"verdict": "ok"}),
    ("backticks in a string", f'{FENCE}json\n{{"verdict":"use {FENCE} here"}}\n{FENCE}',
     "success", {"verdict": f"use {FENCE} here"}),
    ("code fence in a summary", "Done.\n\n" + FENCE + "json\n"
     + json.dumps({"verdict": f"Root cause: x.\n\n{FENCE}\nFAIL test_x\n{FENCE}"}) + f"\n{FENCE}",
     "success", {"verdict": f"Root cause: x.\n\n{FENCE}\nFAIL test_x\n{FENCE}"}),
    ("prose after the block", f'{FENCE}json\n{{"verdict":"a {FENCE} b"}}\n{FENCE}\n\nThat is all.',
     "success", {"verdict": f"a {FENCE} b"}),
    ("last block wins", f'{FENCE}json\n{{"verdict":"first"}}\n{FENCE}\n\n{FENCE}json\n{{"verdict":"second"}}\n{FENCE}',
     "success", {"verdict": "second"}),
    ("other fences before the answer", f'{FENCE}\nsome code\n{FENCE}\n\n{FENCE}json\n{{"verdict":"ok"}}\n{FENCE}',
     "success", {"verdict": "ok"}),
    ("closing fence on the JSON line", f'{FENCE}json\n{{"verdict":"ok"}}{FENCE}', "success", {"verdict": "ok"}),
    ("indented closing fence", f'{FENCE}json\n{{"verdict":"ok"}}\n  {FENCE}', "success", {"verdict": "ok"}),
    ("CRLF line endings", f'{FENCE}json\r\n{{"verdict":"a {FENCE} b"}}\r\n{FENCE}\r\n', "success", {"verdict": f"a {FENCE} b"}),
    ("empty block before the answer", f'{FENCE}json\n{FENCE}\n\n{FENCE}json\n{{"verdict":"ok"}}\n{FENCE}',
     "success", {"verdict": "ok"}),
    ("invalid block before the answer", f'{FENCE}json\n{{"verdict":}}\n{FENCE}\n\n{FENCE}json\n{{"verdict":"ok"}}\n{FENCE}',
     "success", {"verdict": "ok"}),
    ("unclosed block before the answer", f'{FENCE}json\n{{"verdict":\n{FENCE}json\n{{"verdict":"ok"}}\n{FENCE}',
     "success", {"verdict": "ok"}),
    ("enum value", f'{FENCE}json\n{{"verdict":"ok","kind":"bug"}}\n{FENCE}', "success", {"verdict": "ok", "kind": "bug"}),
    ("invalid answer after a valid one", f'{FENCE}json\n{{"verdict":"ok"}}\n{FENCE}\n\n{FENCE}json\n{{"verdict":}}\n{FENCE}',
     "error_structured_output", None),
    ("unclosed answer after a valid one", f'{FENCE}json\n{{"verdict":"ok"}}\n{FENCE}\n\n{FENCE}json\n{{"verdict":"changed',
     "error_structured_output", None),
    ("no block", '{"verdict":"ok"}', "error_structured_output", None),
    ("invalid JSON", f'{FENCE}json\n{{"verdict":}}\n{FENCE}', "error_structured_output", None),
    ("unclosed block", f'{FENCE}json\n{{"verdict":"ok"}}', "error_structured_output", None),
    ("missing required key", f'{FENCE}json\n{{"notes":[]}}\n{FENCE}', "error_structured_output", None),
    ("wrong type", f'{FENCE}json\n{{"verdict":1}}\n{FENCE}', "error_structured_output", None),
    ("value outside the enum", f'{FENCE}json\n{{"verdict":"ok","kind":"chore"}}\n{FENCE}', "error_structured_output", None),
    ("wrong item type", f'{FENCE}json\n{{"verdict":"ok","notes":[1]}}\n{FENCE}', "error_structured_output", None),
]


def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        fake = os.path.join(tmp, "pi")
        with open(fake, "w") as f:
            f.write(FAKE_PI)
        os.chmod(fake, 0o755)
        prompt = os.path.join(tmp, "prompt.md")
        with open(prompt, "w") as f:
            f.write("Answer.\n")
        transcript = os.path.join(tmp, "transcript.jsonl")
        args_file = os.path.join(tmp, "args.json")
        env = {**os.environ, "PATH": tmp + os.pathsep + os.environ["PATH"], "FAKE_PI_TEXT": text,
               "FAKE_PI_ARGS_FILE": args_file,
               "PROMPT_FILE": prompt, "MODEL": "fake", "BUDGET": "1", "ALLOWED_TOOLS": "",
               "JSON_SCHEMA": json.dumps(SCHEMA), "TRANSCRIPT": transcript, "RUNNER_TEMP": tmp}
        p = subprocess.run(["node", os.path.join(ROOT, "run-agent", "pi.mjs")], env=env, capture_output=True, text=True)
        if p.returncode:
            sys.exit(f"pi.mjs exited {p.returncode}:\n{p.stdout}{p.stderr}")
        with open(args_file) as f:
            args = json.load(f)
        for flag in ("--no-context-files", "--no-extensions", "--no-skills", "--no-mcp", "--extension"):
            if flag not in args:
                sys.exit(f"pi.mjs omitted {flag}: {args}")
        extension = args[args.index("--extension") + 1]
        if os.path.realpath(extension) != os.path.join(ROOT, "run-agent", "workspace-only.mjs"):
            sys.exit(f"pi.mjs loaded an unexpected extension: {extension}")
        with open(transcript) as f:
            return json.loads(f.read().splitlines()[-1])


failed = 0
for name, text, subtype, structured in SCENARIOS:
    result = run(text)
    got = (result["subtype"], result.get("structured_output"))
    if got == (subtype, structured):
        print(f"✅ {name}")
    else:
        failed += 1
        print(f"❌ {name}: expected {(subtype, structured)}, got {got}")

with tempfile.TemporaryDirectory() as tmp:
    workspace = os.path.join(tmp, "workspace")
    outside = os.path.join(tmp, "outside")
    os.mkdir(workspace)
    os.mkdir(outside)
    with open(os.path.join(workspace, "inside.txt"), "w") as f:
        f.write("inside")
    with open(os.path.join(outside, "secret.txt"), "w") as f:
        f.write("secret")
    os.symlink(outside, os.path.join(workspace, "escape"))
    file_url_decoy = os.path.join(workspace, "file:", "proc", "self")
    os.makedirs(file_url_decoy)
    with open(os.path.join(file_url_decoy, "environ"), "w") as f:
        f.write("decoy")
    tilde_decoy = os.path.join(workspace, "~")
    os.mkdir(tilde_decoy)
    with open(os.path.join(tilde_decoy, "secret.txt"), "w") as f:
        f.write("decoy")
    module = Path(os.path.join(ROOT, "run-agent", "workspace-only.mjs")).as_uri()
    script = f"""
import {{ isProtectedWritePath, isWorkspacePath }} from {json.dumps(module)};
const cases = [
  [{json.dumps(workspace)}, "inside.txt", true],
  [{json.dumps(workspace)}, "/proc/self/environ", false],
  [{json.dumps(workspace)}, "../outside/secret.txt", false],
  [{json.dumps(workspace)}, "escape/secret.txt", false],
  [{json.dumps(workspace)}, "file:///proc/self/environ", false],
  [{json.dumps(workspace)}, "~/secret.txt", false],
];
for (const [root, path, expected] of cases) {{
  const actual = await isWorkspacePath(root, path);
  if (actual !== expected) {{
    console.error(`workspace boundary: ${{path}} = ${{actual}}, expected ${{expected}}`);
    process.exit(1);
  }}
}}
if (!(await isWorkspacePath({json.dumps(workspace)}, "new-file.txt", true)) ||
    !(await isWorkspacePath({json.dumps(workspace)}, "new-directory/new-file.txt", true)) ||
    await isWorkspacePath({json.dumps(workspace)}, "escape/new-file.txt", true)) {{
  console.error("workspace boundary: write path handling is unsafe");
  process.exit(1);
}}
for (const path of [".git/config", ".github/workflows/private.yml"]) {{
  if (!(await isProtectedWritePath({json.dumps(workspace)}, path))) {{
    console.error(`workspace boundary: protected path ${{path}} was allowed`);
    process.exit(1);
  }}
}}
"""
    boundary = subprocess.run(["node", "--input-type=module", "--eval", script],
                              capture_output=True, text=True)
    if boundary.returncode:
        failed += 1
        print(f"❌ workspace read boundary: {boundary.stderr.strip()}")
    else:
        print("✅ workspace read boundary")
sys.exit(1 if failed else 0)
