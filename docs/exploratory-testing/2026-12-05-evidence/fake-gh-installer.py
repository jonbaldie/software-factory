#!/usr/bin/env python3
# Fake gh for driving install.sh. State in $FAKE_GH_STATE (JSON). Records calls.
import json, os, subprocess, sys
path = os.environ["FAKE_GH_STATE"]
st = json.load(open(path))
args = sys.argv[1:]
st["calls"].append(args)
def save(): json.dump(st, open(path, "w"), indent=1)
def flag(name): return args[args.index(name)+1] if name in args else None
def out(obj):
    q = flag("-q") or flag("--jq")
    if q:
        r = subprocess.run(["jq","-r",q], input=json.dumps(obj), capture_output=True, text=True)
        sys.stdout.write(r.stdout); sys.stderr.write(r.stderr); sys.exit(r.returncode)
    print(json.dumps(obj))
k = args[:2]
if k == ["auth","status"]: pass
elif args[:1] == ["repo"]: out({"nameWithOwner":"fixture/demo"})
elif args[:1] == ["variable"]:
    verb = args[1]
    if verb == "list":
        if st.get("fail_reads") is True: save(); print("boom: outage", file=sys.stderr); sys.exit(1)
        if isinstance(st.get("fail_reads"), str) and st["fail_reads"] in " ".join(args):
            save(); print("boom: outage", file=sys.stderr); sys.exit(1)
        want = None
        # install.sh: gh variable list --repo R --json name,value -q 'map(select(.name==X))[0]...'
        q = flag("-q") or ""
        import re; m = re.search(r'\.name == "([^"]+)"', q); want = m.group(1) if m else None
        rows = [{"name":k2,"value":v} for k2,v in st["vars"].items() if k2==want]
        out(rows)
    elif verb == "set":
        name = args[2]; body = flag("--body") or ""
        st["vars"][name] = body; save()
    elif verb == "delete":
        st["vars"].pop(args[2], None); save()
    elif verb == "list-raw": out(st["vars"])
elif args[:1] == ["label"]:
    if args[1] == "create": save()
    elif args[1] == "list":
        names = st.get("labels", [])
        out([{"name":n} for n in names])
elif args[:1] == ["secret"]:
    if args[1] == "list": out([{"name":"OPENROUTER_API_KEY"}])
elif args[:1] == ["api"]:
    # permissions check
    if "permissions/workflow" in " ".join(args):
        out({"can_approve_pull_request_reviews": True, "default_workflow_permissions": "write"})
    else:
        out({})
else: pass
save()
