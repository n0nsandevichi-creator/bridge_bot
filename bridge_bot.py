#!/usr/bin/env python3
"""Chat Bridge Bot — Phase 9.1: Clipboard Logger + Note Runner + Note Rotation (keep last 2)."""
import argparse, hashlib, os, re, shutil, subprocess, sys, tempfile, time, json

SKIP_MARKER = "⛔"
BLOCK_RE = re.compile(r"<<<RUN(?::(?P<name>[\w\-]+))?>>>\s*(?P<code>.*?)\s*<<<END>>>", re.S)
NOTES_FILE = os.path.expanduser("~/bridge_bot/notes.txt")
SDCARD_NOTES = "/sdcard/notes.txt"
ERROR_LOG = os.path.expanduser("~/.bridge_bot_error.log")
MEMORY_FILE = os.path.expanduser("~/.bridge_bot_memory.json")
LAST_CLIP_FILE = os.path.expanduser("~/.bridge_bot_last_clip.txt")
MAX_OUTPUT = 4000
MAX_HISTORY = 3
KEEP_SECTIONS = 2       # how many recent sections to keep
ROTATE_EVERY = 10       # every N messages, rotate

FORBIDDEN_PATTERNS = [
    r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*\s+/\s*$",
    r"\brm\s+-[a-zA-Z]*f[a-zA-Z]*\s+/\s*$",
    r"\bmkfs\b",
    r"\bdd\s+.*of=/dev/",
    r"\bshred\b",
    r">\s*/dev/sd[a-z]",
    r"\bwipefs\b",
    r":\(\)\s*\{\s*:\|:&\s*\};:",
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
        print("[bot] wake-lock acquired")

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

def read_note():
    try:
        with open(NOTES_FILE, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""

def write_note(text):
    try:
        with open(NOTES_FILE, "w", encoding="utf-8") as f:
            f.write(text)
        try:
            with open(SDCARD_NOTES, "w", encoding="utf-8") as f:
                f.write(text)
        except Exception:
            pass
    except Exception as e:
        log_error(f"write_note failed: {e}")

def append_note(section):
    write_note(read_note() + section)

def split_sections(text):
    # split on section headers (CLIP or RESULT)
    parts = re.split(r"(?=^={5,} CLIP|^={3,} RESULT)", text, flags=re.M)
    return [p for p in parts if p.strip()]

def rotate_note(keep=KEEP_SECTIONS):
    secs = split_sections(read_note())
    if len(secs) > keep:
        write_note("".join(secs[-keep:]))
        print(f"[bot] note rotated: kept {keep} of {len(secs)} sections")

def load_last_clip():
    try:
        with open(LAST_CLIP_FILE, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""

def save_last_clip(text):
    try:
        with open(LAST_CLIP_FILE, "w", encoding="utf-8") as f:
            f.write(text)
    except Exception:
        pass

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
            try: os.killpg(os.getpgid(p.pid), 9)
            except Exception: p.kill()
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

def process_clipboard_and_notes(force, timeout, msg_count):
    clip = get_clipboard()
    if clip:
        last = load_last_clip()
        if clip != last:
            save_last_clip(clip)
            if not clip.lstrip().startswith(SKIP_MARKER):
                append_note(f"\n\n===== CLIP @ {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n{clip}\n")
                msg_count += 1
                print(f"[bot] clipboard saved to note ({len(clip)} chars), msg #{msg_count}")
            else:
                print("[bot] clipboard started with skip marker, not saved")

    note_text = read_note()
    matches = list(BLOCK_RE.finditer(note_text))
    mem = load_memory()
    for m in matches:
        code = m.group("code")
        name = m.group("name") or "anon"
        h = hashlib.sha256(code.encode()).hexdigest()
        if not force and h in mem:
            continue
        forbidden = is_forbidden(code)
        if forbidden:
            res = f"=== RESULT ({name}) ===\nEXIT: 403\n[BLOCKED] {forbidden}\n"
            append_note("\n" + res)
            set_clipboard(res)
            notify("کد بلاک شد 🚫", f"الگوی غیرمجاز: {forbidden}")
            save_memory(mem + [h])
            continue
        print(f"[bot] executing '{name}' from notes…")
        rc, out, err, timed_out = run_block({"name": name, "code": code}, timeout)
        save_memory(mem + [h])
        res = format_output(rc, out, err, timed_out, timeout)
        marker = f"=== RESULT ({name}) @ {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n{res}\n"
        append_note("\n" + marker)
        set_clipboard(res)
        print(f"[bot] done '{name}' EXIT={rc}")

    if msg_count >= ROTATE_EVERY:
        rotate_note(KEEP_SECTIONS)
        msg_count = 0
    return msg_count

def watch(interval, force, timeout):
    acquire_wakelock()
    print(f"[bot] watching clipboard + notes every {interval}s… Ctrl+C to stop")
    msg_count = 0
    try:
        while True:
            try:
                msg_count = process_clipboard_and_notes(force, timeout, msg_count)
            except Exception as e:
                log_error(f"loop error: {e}")
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n[bot] stopped.")
    finally:
        release_wakelock()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--interval", type=float, default=0.3)
    ap.add_argument("--timeout", type=int, default=60)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    if args.watch:
        watch(args.interval, args.force, args.timeout)
    else:
        process_clipboard_and_notes(args.force, args.timeout, 0)

if __name__ == "__main__":
    main()
