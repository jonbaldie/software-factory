#!/usr/bin/env python3
"""J2: drive the production scout.sh pipeline in a fixture repo with a fake gh."""
import json, os, shutil, subprocess, sys, tempfile
ROOT = os.environ.get("FACTORY_ROOT") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
ET = os.environ["ET"]
LOG = open(os.path.join(ET,"evidence","j2-scout.log"),"w")
def P(*a): print(*a, file=LOG); print(*a)
results=[]
def check(name, ok, detail=""):
    results.append((name,ok,detail)); P(("PASS " if ok else "FAIL ")+name+((" :: "+detail) if detail else ""))

CASES = {
 # ordinary path
 "plain.js": "// TODO(factory): plain work\nconsole.log(1);\n",
 "plain.py": "# TODO(factory): python work\n",
 "plain.txt": "TODO(factory): text work\n",
 # string-literal variations (should skip)
 "str.js": "const s = \"TODO(factory): in a double-quoted string\";\n",
 "str2.js": "const s = 'TODO(factory): in a single-quoted string';\n",
 "tmpl.js": "const s = `TODO(factory): in a template literal`;\n",
 # template INTERPOLATION with a real comment inside ${} should file
 "interp.js": "const s = `${ /* TODO(factory): interpolation work */ 1}`;\n",
 # regex literal containing the marker: skip expected
 "regex.js": "const r = /TODO(factory): in a regex/;\n",
 # JSX text and JSX comment
 "jsx.jsx": "export const a = <div>TODO(factory): in jsx text</div>;\n",
 "jsx2.jsx": "export const a = <div>{/* TODO(factory): jsx block work */}</div>;\n",
 # block / line comments
 "block.js": "/* TODO(factory): block work */\n",
 "line.js": "// TODO(factory):line no space\n",
 "crlf.js": "// TODO(factory): crlf work\r\nconsole.log(2);\r\n",
 # unparsable JS file -> line-by-line fallback
 "broken.js": "const = = ;\n// TODO(factory): fallback work\nconst s = \"TODO(factory): string in broken file\";\n",
 # non-JS: python string containing marker (fallback only applies to unparsed JS; .py is normal kind)
 "pystr.py": "s = \"TODO(factory): inside python string\"\n",
 # markdown + .github excluded by scout.sh git grep pathspec
 "doc.md": "TODO(factory): markdown example\n",
 ".github/sample.txt": "TODO(factory): github dir\n",
 # blank TODO
 "blank.js": "// TODO(factory):\n",
 "blank2.js": "// TODO(factory):   \n",
 # existing title duplicate (seeded in fake gh state)
 "dup.js": "// TODO(factory): already filed\n",
 # TODO inside HTML comment in .html (non-JS path)
 "page.html": "<!-- TODO(factory): html work -->\n",
 # filename with space + colon (issue #42/#51 closed)
 "spaced name.js": "// TODO(factory): spaced file work\n",
 "colon:name.js": "// TODO(factory): colon file work\n",
}
EXPECTED_FILED = ["plain work","python work","text work","interpolation work","jsx block work",
 "block work","line no space","crlf work","fallback work",
 "html work","spaced file work","colon file work"]
EXPECTED_SKIP = ["in a double-quoted string","in a single-quoted string","in a template literal",
 "in a regex","in jsx text","in a broken file","markdown example","github dir","already filed"]

with tempfile.TemporaryDirectory(dir=ET) as td:
    repo = os.path.join(td,"demo"); os.makedirs(repo)
    def w(rel, data):
        p = os.path.join(repo, rel); os.makedirs(os.path.dirname(p) or repo, exist_ok=True)
        open(p,"w",newline="").write(data)
    for rel, data in CASES.items(): w(rel, data)
    # factory files the scout script expects in .github/factory
    for f in ["scout.sh","scout-js.py","scout-parse.cjs"]:
        src = os.path.join(ROOT,"template/.github/factory",f)
        dst = os.path.join(repo,".github/factory",f); os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(src,dst)
    shutil.copytree(os.path.join(ROOT,"template/.github/factory/vendor"), os.path.join(repo,".github/factory/vendor"))
    subprocess.run(["git","init","-q"],cwd=repo,check=True)
    subprocess.run(["git","add","-A"],cwd=repo,check=True)
    subprocess.run(["git","config","user.email","t@t"],cwd=repo); subprocess.run(["git","config","user.name","t"],cwd=repo)
    bindir = os.path.join(td,"bin"); os.makedirs(bindir)
    shutil.copy(os.path.join(ET,"fake-gh-scout.py"), os.path.join(bindir,"gh")); os.chmod(os.path.join(bindir,"gh"),0o755)
    sp = os.path.join(td,"state.json")
    json.dump({"existing":["already filed"],"created":[],"dispatched":[],"calls":[]}, open(sp,"w"))
    env = dict(os.environ)
    env.update({"PATH":bindir+":"+env["PATH"], "FAKE_GH_STATE":sp,
                "GH_REPO":"fixture/demo","GITHUB_SHA":"abc123","GITHUB_SERVER_URL":"https://github.com",
                "GITHUB_STEP_SUMMARY":os.path.join(td,"summary.txt"),"RUNNER_TEMP":td})
    open(env["GITHUB_STEP_SUMMARY"],"w").write("")
    r = subprocess.run(["bash",".github/factory/scout.sh"],cwd=repo,env=env,capture_output=True,text=True,timeout=120)
    P("exit",r.returncode); P(r.stdout[-3000:]); P(r.stderr[-2000:])
    P("SUMMARY:\n"+open(env["GITHUB_STEP_SUMMARY"]).read())
    st = json.load(open(sp)); P("CREATED:",st["created"]); P("DISPATCHED:",st["dispatched"])
    check("scout: exit 0", r.returncode==0)
    for t in EXPECTED_FILED: check(f"filed: {t!r}", t in st["created"], str(st["created"]))
    for t in EXPECTED_SKIP: check(f"skip: {t!r}", all(t not in c for c in st["created"]), str(st["created"]))
    check("no blank-titled issues", all(c.strip() for c in st["created"]))
    check("pystr files as documented (non-JS strings filed, title keeps trailing quote)", 'inside python string"' in st["created"], str([c for c in st["created"] if "python" in c]))
check("each filed issue dispatched triage exactly once", len(st["dispatched"])==len(st["created"]), f"created={len(st['created'])} dispatched={len(st['dispatched'])}")
LOG.close()
fails=[n for n,ok,_ in results if not ok]
print(f"\nJ2: {len(results)-len(fails)}/{len(results)} passed; failures: {fails}")
sys.exit(1 if fails else 0)
