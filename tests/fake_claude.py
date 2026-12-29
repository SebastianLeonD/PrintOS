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
text = json.loads(sys.stdin.readline())["message"]["content"]
say(type="system", subtype="init", session_id=session)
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
    mode=sys.argv[sys.argv.index("--permission-mode") + 1])))]))
say(type="result", is_error=False, session_id=session)
