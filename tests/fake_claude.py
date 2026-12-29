"""Stands in for the claude program: asks and answers in its format, as told by the message."""
import json
import os
import sys
import time


def say(**m):
    print(json.dumps(m), flush=True)


def ask(n, tool, given, **more):
    say(type="control_request", request_id=f"q{n}", request=dict(subtype="can_use_tool", tool_name=tool, input=given, **more))
    while True:
        m = json.loads(sys.stdin.readline())
        if m["type"] == "control_response":
            assert m["response"]["request_id"] == f"q{n}"
            return m["response"]["response"]["behavior"]


session = sys.argv[sys.argv.index("--resume") + 1] if "--resume" in sys.argv else "s1"
text, shown = json.loads(sys.stdin.readline())["message"]["content"], []
if isinstance(text, list):  # with pictures: tell what came
    shown = [[b["type"], b.get("source", {}).get("media_type"), len(b.get("source", {}).get("data", "")), b.get("text")] for b in text]
    text = next((b["text"].split("\n\n(Kept")[0] for b in text if b["type"] == "text"), "")
say(type="system", subtype="init", session_id=session)
if text == "steps":
    for tool, given in (("Read", dict(file_path="/x/PROJECT.md")), ("Glob", dict(pattern="*.py")), ("Read", dict(file_path="/x/make.py"))):
        say(type="assistant", message=dict(content=[dict(type="tool_use", name=tool, input=given)]))
    say(type="assistant", message=dict(content=[dict(type="text", text="The wall is **1.2 mm** thick.")]))
    for tool, given in (("Read", dict(file_path="/x/make.py")), ("Edit", dict(file_path="/x/make.py", old_string="1.2", new_string="2.4"))):
        say(type="assistant", message=dict(content=[dict(type="tool_use", name=tool, input=given)]))
    say(type="assistant", message=dict(content=[dict(type="text", text="It is 2.4 mm now. Should the hole move too?")]))
    say(type="result", is_error=False, session_id=session)
    sys.exit()
if text == "die":
    sys.exit("no sign-in")
if text == "limit":
    say(type="result", is_error=True, result="You've hit your limit", session_id=session)
    sys.exit(1)
if text == "sleep":
    say(type="stream_event", event=dict(delta=dict(type="text_delta", text="Half a sen")))
    m = json.loads(sys.stdin.readline())  # the request to stop
    say(type="result", is_error=False, session_id=session)
    sys.exit()
if text == "withdraw":  # asks twice, takes the first one back
    for n in (1, 2):
        say(type="control_request", request_id=f"w{n}", request=dict(subtype="can_use_tool", tool_name="Bash", input=dict(command=f"c{n}")))
    say(type="control_cancel_request", request_id="w1")
    m = json.loads(sys.stdin.readline())["response"]
    say(type="result", is_error=True, result=f"{m['request_id']} {m['response']['behavior']}", session_id=session)
    sys.exit()
if text == "deaf":
    time.sleep(60)
answers = [ask(n, *q[:2], **(q[2] if len(q) > 2 else {})) for n, q in enumerate(json.loads(text) if text.startswith("[") else [])]
if text.startswith("make "):
    folder = os.path.join("Projects", text[5:])
    os.makedirs(folder + "/inputs")
    with open("Projects/one/project.json") as f, open(folder + "/project.json", "w") as g:
        g.write(f.read())
say(type="assistant", message=dict(content=[dict(type="text", text=json.dumps(dict(
    answers=answers, session=session, resumed="--resume" in sys.argv, cwd=os.getcwd(),
    keys=[k for k in os.environ if k.startswith("ANTHROPIC_")], offline=os.environ.get("UV_OFFLINE"),
    mode=sys.argv[sys.argv.index("--permission-mode") + 1]) | (dict(shown=shown) if shown else {})))]))
say(type="result", is_error=False, session_id=session)
