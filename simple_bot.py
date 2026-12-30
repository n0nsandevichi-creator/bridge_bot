#!/usr/bin/env python3
import os, re, subprocess, time

NOTES = os.path.expanduser("~/bridge_bot/notes.txt")
LAST = os.path.expanduser("~/.simple_bot_last.txt")
BLOCK_RE = re.compile(r"<<<RUN>>>\s*(.*?)\s*<<<END>>>", re.S)

def read(p):
    try:
        with open(p) as f: return f.read()
    except: return ""

def write(p, s):
    with open(p, "w") as f: f.write(s)

def clip_get():
    try: return subprocess.check_output(["termux-clipboard-get"], stderr=subprocess.DEVNULL).decode("utf-8", "replace")
    except: return ""

def clip_set(s):
    try: subprocess.run(["termux-clipboard-set"], input=s.encode("utf-8"), stderr=subprocess.DEVNULL)
    except: pass

def run_code(code):
    try:
        p = subprocess.run(["bash", "-c", code], capture_output=True, timeout=30, text=True)
        out = p.stdout + p.stderr
        return out[:4000] if out else "(no output)"
    except subprocess.TimeoutExpired:
        return "[TIMEOUT]"
    except Exception as e:
        return f"[ERROR] {e}"

def main():
    print("[simple_bot] running… Ctrl+C to stop")
    last_seen = read(LAST)
    while True:
        notes = read(NOTES)
        if notes and notes != last_seen:
            m = BLOCK_RE.search(notes)
            if m:
                code = m.group(1)
                print(f"[simple_bot] executing: {code[:60]!r}")
                out = run_code(code)
                clip_set(out)
                write(LAST, notes)
                print(f"[simple_bot] output -> clipboard ({len(out)} chars)")
        time.sleep(0.5)

if __name__ == "__main__":
    main()
