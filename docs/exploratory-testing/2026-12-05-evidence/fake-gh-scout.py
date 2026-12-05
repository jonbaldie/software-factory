#!/usr/bin/env python3
# Fake gh for driving scout.sh: existing titles, issue create, workflow run.
import json, os, sys
st = json.load(open(os.environ["FAKE_GH_STATE"]))
st["calls"].append(sys.argv[1:])
json.dump(st, open(os.environ["FAKE_GH_STATE"],"w"), indent=1)
args = sys.argv[1:]
if args[:1] == ["api"]:
    for t in st["existing"]: print(t)
elif args[:2] == ["issue","create"]:
    title = args[args.index("--title")+1]
    st["created"].append(title)
    json.dump(st, open(os.environ["FAKE_GH_STATE"],"w"), indent=1)
    print(f"https://github.com/fixture/demo/issues/{100+len(st['created'])}")
elif args[:2] == ["workflow","run"]:
    st["dispatched"].append(args)
    json.dump(st, open(os.environ["FAKE_GH_STATE"],"w"), indent=1)
