#!/usr/bin/env python3
"""Chat Bridge Bot — Phase 10: 3-bot architecture (clip->note1, note1->exec->note2, note2->clipboard)."""
import argparse, hashlib, os, re, shutil, signal, subprocess, sys, tempfile, time, json, threading

SKIP_MARKER = "⛔"            # marker for messages allowed into note1
BLOCK_RE = re.compile(r"<<<RUN(?::(?P<name>[\w\-]+))?>>>\s*(?P<code>.*?)\s*<<<END>>>", re.S)

NOTE1 = os.path.expanduser("~/bridge_bot/notes1.txt")
NOTE2 = os.path.expanduser("~/bridge_bot/notes2.txt")
ERROR_LOG = os.path.expanduser("~/.bridge_bot_error.log")
MEMORY_FILE = os.path.expanduser("~/.bridge_bot_memory.json")
LAST_CLIP_IN = os.path.expanduser("~/.bridge_bot_last_clip_in.txt")
LAST_CLIP_OUT = os.path.expanduser("~/.bridge_bot_last_clip_out.txt")
MAX_OUTPUT = 4000
MAX_HISTORY = 3
POLL = 0.3

FORBIDDEN_PATTERNS = [
    r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*\s+/\*?\s*$",
    r"\brm\s+-[a-zA-Z]*f[a-zA-Z]*\s+/\*?\s*$",
    r"\brm\s+-[a-zA-Z]*rf[a-zA-Z]*\s+/\*?\s*$",
    r"\brm\s+-[a-zA-Z]*fr[a-zA-Z]*\s+/\*?\s*$",
    r"\bmkfs\b",
    r"\bdd\s+.*of=/dev/",
    r"\bshred\b",
    r">\s*/dev/sd[a-z]",
    r"\bwipefs\b",
    r":\(\)\s*\{.*:\|:.*&.*\};:",
    r"\b\w+\(\)\s*\{\s*\w+\|\w+&\s*\};\s*\w+",
    r"\bkill\s+-9\s+-1\b",
    r"\bshutdown\b",
    r"\breboot\b",
    r"\bpoweroff\b",
    r"\bhalt\b",
    r"/etc/shadow",
    r"/etc/sudoers",
    r"\bcurl\b.*\|\s*bash",
    r"\bwget\b.*\|\s*bash",
    r"\bnc\b.*-e\b",
    r"\bbash\s+-i\s+>&\s*/dev/tcp",
]

def detect_clipboard():
    if shutil.which("termux-clipboard-get"):
        return ("termux", ["termux-clipboard-get"], ["termux-clipboard-set"])
    return (None, None, None)

CLIP_ENV, CLIP_GET, CLIP_SET = detect_clipboard()

def acquire_wakelock():
    if shutil.which("termux-wake-lock"):
        subprocess.run(["termux-wake-lock"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def release_wakelock():
    if shutil.which("termux-wake-unlock"):
        subprocess.run(["termux-wake-unlock"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def notify(title, content):
    if shutil.which("termux-notification"):
        subprocess.run(["termux-notification", "--title", title, "--content", content],
                       check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def log_error(msg):
    try:
        with open(ERROR_LOG, "a") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass

def get_clipboard():
    if not CLIP_GET: return ""
    try:
        return subprocess.check_output(CLIP_GET, stderr=subprocess.DEVNULL).decode("utf-8", "replace")
    except Exception as e:
        log_error(f"clipboard read failed: {e}")
        return ""

def set_clipboard(text):
    if not CLIP_SET: return
    try:
        subprocess.run(CLIP_SET, input=text.encode("utf-8"), check=False)
    except Exception as e:
        log_error(f"clipboard write failed: {e}")

def read_file(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""

def write_file(path, text):
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    except Exception as e:
        log_error(f"write_file {path} failed: {e}")

def append_file(path, text):
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)
    except Exception as e:
        log_error(f"append_file {path} failed: {e}")

def read_small(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""

def write_small(path, text):
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    except Exception:
        pass

# ---------------- Bot 1: clipboard -> note1 (only with marker) ----------------
def bot1_loop(stop_event):
    print("[bot1] watching clipboard for marked messages…")
    last_clip = read_small(LAST_CLIP_IN)
    while not stop_event.is_set():
        try:
            clip = get_clipboard()
            if clip and clip != last_clip:
                last_clip = clip
                write_small(LAST_CLIP_IN, clip)
                if clip.lstrip().startswith(SKIP_MARKER):
                    section = f"\n\n===== NOTE1 @ {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n{clip}\n"
                    append_file(NOTE1, section)
                    print(f"[bot1] saved marked clipboard to note1 ({len(clip)} chars)")
                else:
                    print("[bot1] clipboard has no marker -> ignored")
            time.sleep(POLL)
        except Exception as e:
            log_error(f"bot1 error: {e}")
            time.sleep(1)

# ---------------- helper: blacklist / memory / exec ----------------
def load_memory():
    try:
        with open(MEMORY_FILE) as f:
            return json.load(f).get("hashes", [])
    except Exception:
        return []

def save_memory(hashes):
    try:
        with open(MEMORY_FILE, "w") as f:
            json.dump({"hashes": hashes[-MAX_HISTORY:]}, f)
    except Exception:
        pass

def is_forbidden(code):
    for pattern in FORBIDDEN_PATTERNS:
        if re.search(pattern, code, re.IGNORECASE):
            return pattern
    return None

def run_block(block, timeout):
    with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False) as f:
        f.write("set -e\n" + block["code"]); path = f.name
    timed_out = False
    try:
        p = subprocess.Popen(["bash", path], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, start_new_session=True)
        try:
            out, err = p.communicate(timeout=timeout)
            rc = p.returncode
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(p.pid), 9)
            except Exception:
                try: p.kill()
                except Exception: pass
            out, err = p.communicate()
            rc = 124
            timed_out = True
    finally:
        try: os.unlink(path)
        except Exception: pass
    return rc, out.decode("utf-8","replace"), err.decode("utf-8","replace"), timed_out

def format_output(rc, out, err, timed_out=False, timeout_secs=None):
    if timed_out:
        header = f"EXIT: 124\n[TIMEOUT after {timeout_secs}s]"
    else:
        header = f"EXIT: {rc}"
    parts = []
    if out: parts.append(f"--- STDOUT ---\n{out.rstrip()}")
    if err: parts.append(f"--- STDERR ---\n{err.rstrip()}")
    body = "\n".join(parts) if parts else "(no output)"
    if len(body) > MAX_OUTPUT:
        body = "…[truncated]…\n" + body[-MAX_OUTPUT:]
    return f"{header}\n{body}"

# ---------------- Bot 2: note1 -> exec -> note2 ----------------
def bot2_loop(stop_event, timeout):
    print("[bot2] watching note1 for RUN blocks…")
    while not stop_event.is_set():
        try:
            text = read_file(NOTE1)
            matches = list(BLOCK_RE.finditer(text))
            if matches:
                mem = load_memory()
                for m in matches:
                    code = m.group("code")
                    name = m.group("name") or "anon"
                    h = hashlib.sha256(code.encode()).hexdigest()
                    if h in mem:
                        continue
                    forb = is_forbidden(code)
                    if forb:
                        res = f"=== RESULT ({name}) ===\nEXIT: 403\n[BLOCKED] {forb}\n"
                    else:
                        print(f"[bot2] executing '{name}'…")
                        rc, out, err, to = run_block({"name": name, "code": code}, timeout)
                        res = format_output(rc, out, err, to, timeout)
                        if rc == 0:
                            notify("اجرا موفق ✅", f"'{name}' اجرا شد")
                        else:
                            notify("اجرا خطا ❌", f"'{name}' EXIT={rc}")
                    save_memory(mem + [h])
                    mem = load_memory()
                    section = f"\n=== NOTE2 RESULT ({name}) @ {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n{res}\n"
                    append_file(NOTE2, section)
                    print(f"[bot2] result for '{name}' written to note2")

                    # trim notes2.txt
                    try:
                        full2 = read_file(NOTE2)
                        if len(full2) > 10000:
                            write_file(NOTE2, full2[-10000:])
                    except Exception:
                        pass

                # trim notes1.txt to avoid unbounded growth
                try:
                    full = read_file(NOTE1)
                    if len(full) > 5000:
                        write_file(NOTE1, full[-5000:])
                except Exception:
                    pass
            time.sleep(POLL)
        except Exception as e:
            log_error(f"bot2 error: {e}")
            time.sleep(1)

# ---------------- Bot 3: note2 -> clipboard (if different from last) ----------------
def bot3_loop(stop_event):
    print("[bot3] watching note2 and mirroring to clipboard…")
    last_hash = ""
    try:
        last_hash = open(LAST_CLIP_OUT).read().strip()
    except Exception:
        pass
    while not stop_event.is_set():
        try:
            text = read_file(NOTE2).strip()
            if text:
                parts = re.split(r"(?=^=== NOTE2 RESULT)", text, flags=re.M)
                last_block = parts[-1].strip() if parts else text
                h = hashlib.sha256(last_block.encode()).hexdigest()
                if last_block and h != last_hash:
                    last_hash = h
                    write_small(LAST_CLIP_OUT, h)
                    set_clipboard(last_block)
                    print(f"[bot3] clipboard updated ({len(last_block)} chars)")
            time.sleep(POLL)
        except Exception as e:
            log_error(f"bot3 error: {e}")
            time.sleep(1)


# ---------------- main ----------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--interval", type=float, default=POLL)
    ap.add_argument("--timeout", type=int, default=60)
    args = ap.parse_args()

    acquire_wakelock()
    stop_event = threading.Event()

    def _sigterm(signum, frame):
        print("\n[bot] SIGTERM received, stopping…")
        stop_event.set()
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, _sigterm)

    t1 = threading.Thread(target=bot1_loop, args=(stop_event,), daemon=True)
    t2 = threading.Thread(target=bot2_loop, args=(stop_event, args.timeout), daemon=True)
    t3 = threading.Thread(target=bot3_loop, args=(stop_event,), daemon=True)
    t1.start(); t2.start(); t3.start()
    print("[bot] all three bots running (clip->note1, note1->exec->note2, note2->clipboard)")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[bot] stopping…")
    finally:
        stop_event.set()
        release_wakelock()

if __name__ == "__main__":
    main()
