#!/usr/bin/env python3
"""J1: drive install.sh through its supported interface (fake gh, throwaway npm repo)."""
import json, os, shutil, subprocess, sys, tempfile
ROOT = os.environ.get("FACTORY_ROOT") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
ET = os.environ["ET"]
LOG = open(os.path.join(ET, "evidence", "j1-installer.log"), "w")
def P(*a): print(*a, file=LOG); print(*a)
results = []
def check(name, ok, detail=""):
    results.append((name, ok, detail)); P(("PASS " if ok else "FAIL ") + name + ((" :: " + detail) if detail else ""))

def setup_repo(tmpdir, pkg=None, lock=True):
    repo = os.path.join(tmpdir, "demo"); os.makedirs(repo)
    subprocess.run(["git","init","-q"], cwd=repo, check=True)
    subprocess.run(["git","config","user.email","t@t"], cwd=repo); subprocess.run(["git","config","user.name","t"], cwd=repo)
    if pkg is not None: open(os.path.join(repo,"package.json"),"w").write(pkg)
    if lock: open(os.path.join(repo,"package-lock.json"),"w").write("{}")
    st = {"vars":{},"calls":[],"labels":[],"fail_reads":False}
    sp = os.path.join(tmpdir,"state.json"); json.dump(st, open(sp,"w"))
    env = dict(os.environ); env["FAKE_GH_STATE"]=sp; env["PATH"]=ET+":"+env["PATH"]
    return repo, sp, env

def fakebin(tmpdir):
    d = os.path.join(tmpdir,"bin"); os.makedirs(d, exist_ok=True)
    shutil.copy(os.path.join(ET,"fake-gh-installer.py"), os.path.join(d,"gh"))
    os.chmod(os.path.join(d,"gh"), 0o755)
    return d

def run(repo, env, extra_env=None):
    e = dict(env)
    b = fakebin(os.path.dirname(repo))
    e["PATH"] = b + ":" + e["PATH"]
    if extra_env: e.update(extra_env)
    r = subprocess.run(["bash", os.path.join(ROOT,"install.sh")], cwd=repo, env=e, capture_output=True, text=True, timeout=60)
    P("exit", r.returncode); P(r.stdout[-2000:]); P(r.stderr[-1000:])
    return r

def vars_of(sp): return json.load(open(sp))["vars"]

with tempfile.TemporaryDirectory(dir=ET) as td:
    # Case 1: fresh install detects npm test / npm ci, copies template
    repo, sp, env = setup_repo(td, pkg=json.dumps({"name":"demo","scripts":{"test":"node test.js"}}))
    r = run(repo, env)
    v = vars_of(sp)
    check("fresh: exit 0", r.returncode==0)
    check("fresh: FACTORY_TEST_COMMAND=npm test", v.get("FACTORY_TEST_COMMAND")=="npm test", str(v))
    check("fresh: FACTORY_SETUP_COMMAND=npm ci", v.get("FACTORY_SETUP_COMMAND")=="npm ci", str(v))
    check("fresh: scout workflow copied byte-for-byte",
          open(os.path.join(repo,".github/workflows/factory-scout.yml"),"rb").read()
          == open(os.path.join(ROOT,"template/.github/workflows/factory-scout.yml"),"rb").read())
    # Case 2 variation: reinstall preserves explicit vars; disabled setup persists
    r = run(repo, env, extra_env={})  # plain reinstall, no args -> use run with args? install.sh takes args; rerun below explicitly
    # disable setup explicitly
    e2 = dict(env); e2["PATH"] = fakebin(td) + ":" + env["PATH"]
    r = subprocess.run(["bash", os.path.join(ROOT,"install.sh"), "--setup-command", ""], cwd=repo, env=e2, capture_output=True, text=True)
    P("disable exit", r.returncode, r.stdout[-800:])
    v = vars_of(sp)
    check("disable: exit 0", r.returncode==0)
    check("disable: SETUP_COMMAND deleted", "FACTORY_SETUP_COMMAND" not in v, str(v))
    check("disable: SETUP_DISABLED=true", v.get("FACTORY_SETUP_DISABLED")=="true", str(v))
    check("disable: output says SETUP_COMMAND (none)", "FACTORY_SETUP_COMMAND (none)" in r.stdout)
    check("disable: output does NOT mention persistence/disabled marker", "SETUP_DISABLED" not in r.stdout, "output omits the marker -> usability note")
    r = subprocess.run(["bash", os.path.join(ROOT,"install.sh")], cwd=repo, env=e2, capture_output=True, text=True)
    v = vars_of(sp)
    check("reinstall: exit 0 and disabled persists (no npm ci resurrected)", r.returncode==0 and v.get("FACTORY_SETUP_DISABLED")=="true" and "FACTORY_SETUP_COMMAND" not in v, str(v))
    # Case 3: re-enable
    r = subprocess.run(["bash", os.path.join(ROOT,"install.sh"), "--setup-command", "npm ci"], cwd=repo, env=e2, capture_output=True, text=True)
    v = vars_of(sp)
    check("re-enable: exit 0, setup back, disabled marker deleted", r.returncode==0 and v.get("FACTORY_SETUP_COMMAND")=="npm ci" and "FACTORY_SETUP_DISABLED" not in v, str(v))
    # Case 4: symlinked destination refused, nothing changed
    target = os.path.join(repo, ".github/factory/review.md")
    shared = os.path.join(td, "shared.md"); open(shared,"w").write("SHARED")
    os.remove(target); os.symlink(shared, target)
    before = {f: open(os.path.join(repo,f),"rb").read() for f in [".github/factory/scout.sh",".github/workflows/factory-scout.yml"]}
    r = subprocess.run(["bash", os.path.join(ROOT,"install.sh")], cwd=repo, env=e2, capture_output=True, text=True)
    check("symlink: exit 1", r.returncode==1, r.stdout[-300:]+r.stderr[-300:])
    check("symlink: refusal names the symlink and retry", "symlink" in (r.stdout+r.stderr) and "rerun" in (r.stdout+r.stderr), (r.stdout+r.stderr)[-400:])
    after = {f: open(os.path.join(repo,f),"rb").read() for f in before}
    check("symlink: shared file + other files unchanged", open(shared).read()=="SHARED" and before==after)
    os.remove(target)
    r = subprocess.run(["bash", os.path.join(ROOT,"install.sh")], cwd=repo, env=e2, capture_output=True, text=True)
    check("symlink: retry after removing link succeeds, regular file restored",
          r.returncode==0 and not os.path.islink(target) and open(target).read()==open(os.path.join(ROOT,"template/.github/factory/review.md")).read())
    # Case 5: failed variable read changes nothing
    st = json.load(open(sp)); st["fail_reads"]=True; json.dump(st, open(sp,"w"))
    snap = {f: open(os.path.join(repo,f),"rb").read() for f in before}
    r = subprocess.run(["bash", os.path.join(ROOT,"install.sh"), "--test-command","npm run changed"], cwd=repo, env=e2, capture_output=True, text=True)
    check("read-fail: exit nonzero", r.returncode!=0, f"exit={r.returncode}")
    check("read-fail: message says nothing was changed", "Nothing was changed" in (r.stdout+r.stderr))
    check("read-fail: files unchanged", {f: open(os.path.join(repo,f),"rb").read() for f in snap}==snap)
    st = json.load(open(sp)); st["fail_reads"]=False; json.dump(st, open(sp,"w"))

with tempfile.TemporaryDirectory(dir=ET) as td:
    # Case 6 variation: no package.json, no --test-command -> clean die, no files written
    repo, sp, env = setup_repo(td, pkg=None, lock=False)
    e2 = dict(env); e2["PATH"] = fakebin(td) + ":" + env["PATH"]
    r = subprocess.run(["bash", os.path.join(ROOT,"install.sh")], cwd=repo, env=e2, capture_output=True, text=True)
    check("no-pkg: exit 1 clean die", r.returncode==1 and "couldn't detect" in (r.stdout+r.stderr), (r.stdout+r.stderr)[-300:])
    check("no-pkg: no .github written", not os.path.exists(os.path.join(repo,".github")))
    # Case 7: non-string scripts.test variants
    for label, pkg in [("num-test", json.dumps({"scripts":{"test":42}})),
                       ("ws-test", json.dumps({"scripts":{"test":"   "}})),
                       ("array-test", json.dumps({"scripts":{"test":["npm test"]}}))]:
        td2 = tempfile.mkdtemp(dir=ET)
        repo2, sp2, env2 = setup_repo(td2, pkg=pkg, lock=False)
        e = dict(env2); e["PATH"] = fakebin(td2) + ":" + env2["PATH"]
        r = subprocess.run(["bash", os.path.join(ROOT,"install.sh")], cwd=repo2, env=e, capture_output=True, text=True)
        check(f"detect-{label}: falls back to clean die (no false npm test)", r.returncode==1 and vars_of(sp2)=={} and not os.path.exists(os.path.join(repo2,".github")), f"exit={r.returncode} vars={vars_of(sp2)}")
    # Case 8: usage errors
    r = subprocess.run(["bash", os.path.join(ROOT,"install.sh"), "--bogus"], cwd=repo, env=e2, capture_output=True, text=True)
    check("usage: unknown flag exit 2 + usage", r.returncode==2 and "Usage" in r.stderr)
    r = subprocess.run(["bash", os.path.join(ROOT,"install.sh"), "--test-command"], cwd=repo, env=e2, capture_output=True, text=True)
    check("usage: missing value dies", r.returncode==1 and "needs a value" in (r.stdout+r.stderr))
    r = subprocess.run(["bash", os.path.join(ROOT,"install.sh"), "--help"], cwd=repo, env=e2, capture_output=True, text=True)
    check("usage: --help exit 0", r.returncode==0 and "Usage" in r.stdout)

LOG.close()
fails = [n for n,ok,_ in results if not ok]
print(f"\nJ1: {len(results)-len(fails)}/{len(results)} passed; failures: {fails}")
sys.exit(1 if fails else 0)
