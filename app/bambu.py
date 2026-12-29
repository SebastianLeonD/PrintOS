"""Show a file in Bambu Studio's own window."""
import os
import subprocess
import threading
import time

one = threading.Lock()
TO_FRONT = "ObjC.import('AppKit'); function run(a) { const p = $.NSRunningApplication.runningApplicationWithProcessIdentifier(+a[0]); return !!p.activateWithOptions(3); }"


def show(file):
    """In a copy of its own that starts with the file. Handed over later, by `open -a`, it goes to a second copy behind the first empty one, and each press starts one more."""
    with one:
        listed = subprocess.run(["ps", "-axo", "pid=,lstart=,command="], capture_output=True, text=True, errors="replace", timeout=10, env=os.environ | {"LC_ALL": "C"}).stdout
        for line in listed.splitlines():
            pid, *began = line.split()[:6]
            if line.endswith(f"MacOS/BambuStudio {file}") and time.mktime(time.strptime(" ".join(began))) > file.stat().st_mtime:  # an older one shows what the file held before
                if subprocess.run(["osascript", "-l", "JavaScript", "-e", TO_FRONT, pid], capture_output=True, text=True, timeout=10).stdout.strip() == "true":
                    return
        subprocess.run(["open", "-n", "-a", "BambuStudio", "--args", str(file)], check=True, capture_output=True, timeout=30)
