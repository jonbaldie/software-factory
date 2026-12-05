#!/usr/bin/env python3
"""J3: drive run-agent/pi.mjs against a fake pi with fresh (non-suite) answer shapes."""
import json, os, subprocess, sys, tempfile
ROOT = os.environ.get("FACTORY_ROOT") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
ET = os.environ["ET"]
LOG = open(os.path.join(ET,"evidence","j3-pi.log"),"w")
def P(*a): print(*a, file=LOG); print(*a)
results=[]
def check(name, ok, detail=""):
    results.append((name,ok,detail)); P(("PASS " if ok else "FAIL ")+name+((" :: "+detail) if detail else ""))
FENCE="```"
SCHEMA = {"type":"object","required":["verdict","summary","required_changes"],
 "properties":{"verdict":{"type":"string","enum":["approve","request_changes"]},
               "summary":{"type":"string"},
               "required_changes":{"type":"array","items":{"type":"string"}}}}
FAKE_PI = """#!/usr/bin/env python3
import json, os, sys
sys.stdin.read()
text = os.environ["FAKE_PI_TEXT"]
stop = os.environ.get("FAKE_PI_STOP","stop")
cost = float(os.environ.get("FAKE_PI_COST","0.01"))
msg = {"role":"assistant","content":[{"type":"text","text":text}],"stopReason":stop,"usage":{"cost":{"total":cost}}}
if os.environ.get("FAKE_PI_FIRST"):
    m1 = dict(msg); m1["content"]=[{"type":"text","text":os.environ["FAKE_PI_FIRST"]}]
    print(json.dumps({"type":"message_end","message":m1}))
    print(json.dumps({"type":"turn_end"}))
print(json.dumps({"type":"message_end","message":msg}))
print(json.dumps({"type":"turn_end"}))
sys.exit(int(os.environ.get("FAKE_PI_EXIT","0")))
"""
def run(text, extra_env=None):
    with tempfile.TemporaryDirectory(dir=ET) as tmp:
        fake=os.path.join(tmp,"pi"); open(fake,"w").write(FAKE_PI); os.chmod(fake,0o755)
        prompt=os.path.join(tmp,"prompt.md"); open(prompt,"w").write("Answer.\n")
        transcript=os.path.join(tmp,"t.jsonl")
        env={**os.environ,"PATH":tmp+os.pathsep+os.environ["PATH"],"FAKE_PI_TEXT":text,
             "PROMPT_FILE":prompt,"MODEL":"fake","BUDGET":"1","ALLOWED_TOOLS":"",
             "JSON_SCHEMA":json.dumps(SCHEMA),"TRANSCRIPT":transcript}
        if extra_env: env.update(extra_env)
        p=subprocess.run(["node",os.path.join(ROOT,"run-agent","pi.mjs")],env=env,capture_output=True,text=True,timeout=60)
        if p.returncode!=0: return ("exit"+str(p.returncode), p.stdout+p.stderr, None)
        lines=open(transcript).read().splitlines()
        return (json.loads(lines[-1]), p.stdout+p.stderr, lines)

def subtype(res): return res["subtype"] if isinstance(res,dict) else str(res)
def sout(res): return res.get("structured_output") if isinstance(res,dict) else None
def expect(name, text, want_subtype, want_out, extra_env=None):
    res,log,lines = run(text, extra_env)
    ok = subtype(res)==want_subtype and sout(res)==want_out
    check(name, ok, f"want=({want_subtype},{want_out}) got=({subtype(res)},{sout(res)})")

VALID = {"verdict":"approve","summary":"ok","required_changes":[]}
# ordinary path
expect("plain valid", FENCE+"json\n"+json.dumps(VALID)+"\n"+FENCE, "success", VALID)
# sure variation: bare fence without json tag (prompt asks json; bare fence should fail cleanly)
expect("bare fence rejected", FENCE+"\n"+json.dumps(VALID)+"\n"+FENCE, "error_structured_output", None)
# extra keys pass through (schema has no additionalProperties:false) - accepted & forwarded
expect("extra keys accepted", FENCE+"json\n"+json.dumps({**VALID,"extra":"x"})+"\n"+FENCE, "success", {**VALID,"extra":"x"})
# wrong-case enum
expect("enum case-sensitive", FENCE+"json\n"+json.dumps({**VALID,"verdict":"Approve"})+"\n"+FENCE, "error_structured_output", None)
# null for string
expect("null string rejected", FENCE+"json\n"+json.dumps({**VALID,"summary":None})+"\n"+FENCE, "error_structured_output", None)
# null for array
expect("null array rejected", FENCE+"json\n"+json.dumps({**VALID,"required_changes":None})+"\n"+FENCE, "error_structured_output", None)
# empty-string summary accepted (unbound free string; downstream only posts it)
expect("empty summary accepted", FENCE+"json\n"+json.dumps({**VALID,"summary":""})+"\n"+FENCE, "success", {**VALID,"summary":""})
# JSON with unicode escapes only
expect("unicode-escaped answer", FENCE+"json\n{\"verdict\":\"approve\",\"summary\":\"\\u006fk\",\"required_changes\":[]}\n"+FENCE, "success", {**VALID,"summary":"ok"})
# nested opener inside string value
expect("json-opener inside string", FENCE+"json\n"+json.dumps({**VALID,"summary":"see "+FENCE+"json\nhi"})+"\n"+FENCE, "success", {**VALID,"summary":"see "+FENCE+"json\nhi"})
# final message without JSON but earlier message had it -> last message rules
expect("earlier message JSON ignored", "no answer here", "error_structured_output", None,
       {"FAKE_PI_FIRST": FENCE+"json\n"+json.dumps(VALID)+"\n"+FENCE})
# error stopReason with valid text
expect("error stopReason fails run", FENCE+"json\n"+json.dumps(VALID)+"\n"+FENCE, "error_during_execution", None, {"FAKE_PI_STOP":"error"})
# aborted
expect("aborted stopReason fails run", FENCE+"json\n"+json.dumps(VALID)+"\n"+FENCE, "error_during_execution", None, {"FAKE_PI_STOP":"aborted"})
# nonzero pi exit
expect("nonzero exit fails run", FENCE+"json\n"+json.dumps(VALID)+"\n"+FENCE, "error_during_execution", None, {"FAKE_PI_EXIT":"1"})
# over budget
res,log,lines = run(FENCE+"json\n"+json.dumps(VALID)+"\n"+FENCE, {"FAKE_PI_COST":"5"})
check("over budget -> error_max_budget_usd", subtype(res)=="error_max_budget_usd", str(subtype(res)))
# partial line at EOF (no trailing newline in pi output) still yields parseable result line
res,log,lines = run(FENCE+"json\n"+json.dumps(VALID)+"\n"+FENCE)
check("result is last transcript line and parses", isinstance(res,dict) and res["type"]=="result", str(res)[:200])
# CRLF in message text
expect("CRLF fences", FENCE+"json\r\n"+json.dumps(VALID)+"\r\n"+FENCE+"\r\n", "success", VALID)
LOG.close()
fails=[n for n,ok,_ in results if not ok]
print(f"\nJ3: {len(results)-len(fails)}/{len(results)} passed; failures: {fails}")
sys.exit(1 if fails else 0)
