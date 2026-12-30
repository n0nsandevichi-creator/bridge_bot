#!/usr/bin/env python3
"""Chat Bridge Bot — Phase 8: fully automatic (wake-lock + blacklist + skip + memory + notify)."""
import argparse, hashlib, os, re, shutil, subprocess, sys, tempfile, time, json

SKIP_MARKER = "⛔"
BLOCK_RE = re.compile(r"<<<RUN(?::(?P<name>[\w\-]+))?>>>\s*(?P<code>.*?)\s*<<<END>>>", re.S)
STATE_FILE = os.path.expanduser("~/.bridge_bot_state")
ERROR_LOG = os.path.expanduser("~/.bridge_bot_error.log")
MEMORY_FILE = os.path.expanduser("~/.bridge_bot_memory.json")
MAX_OUTPUT = 4000
MAX_HISTORY = 3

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
    if shutil.which("wl-paste"):
        return ("wayland", ["wl-paste", "-n"], ["wl-copy"])
    if shutil.which("xclip"):
        return ("x11", ["xclip", "-selection", "clipboard", "-o"],
                ["xclip", "-selection", "clipboard"])
    if shutil.which("xsel"):
        return ("x11", ["xsel", "-b", "-o"], ["xsel", "-b", "-i"])
    return (None, None, None)

CLIP_ENV, CLIP_GET, CLIP_SET = detect_clipboard()

def acquire_wakelock():
    if shutil.which("termux-wake-lock"):
        try:
            subprocess.run(["termux-wake-lock"], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print("[bot] wake-lock acquired")
            return True
        except Exception as e:
            log_error(f"wake-lock failed: {e}")
    return False

def release_wakelock():
    if shutil.which("termux-wake-unlock"):
        try:
            subprocess.run(["termux-wake-unlock"], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print("[bot] wake-lock released")
        except Exception:
            pass

def notify(title, content):
    if shutil.which("termux-notification"):
        try:
            subprocess.run(["termux-notification", "--title", title, "--content", content],
                           check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except Exception:
            pass
    if shutil.which("notify-send"):
        try:
            subprocess.run(["notify-send", title, content],
                           check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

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

def extract_last_block(text):
    matches = list(BLOCK_RE.finditer(text))
    if not matches: return None
    m = matches[-1]
    return {"name": m.group("name") or "anon", "code": m.group("code")}

def block_hash(block):
    return hashlib.sha256(block["code"].encode()).hexdigest()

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
            if rc != 0:
                log_error(f"block '{block['name']}' exited with code {rc}")
        except subprocess.TimeoutExpired:
            try: os.killpg(os.getpgid(p.pid), 9)
            except Exception: p.kill()
            out, err = p.communicate()
            rc = 124
            timed_out = True
            log_error(f"block '{block['name']}' TIMEOUT after {timeout}s")
    finally:
        try: os.unlink(path)
        except Exception: pass
    return rc, out.decode("utf-8","replace"), err.decode("utf-8","replace"), timed_out

def format_output(rc, out, err, timed_out=False, timeout_secs=None):
    if timed_out:
        header = f"EXIT: 124\n[TIMEOUT after {timeout_secs}s — process killed]"
    else:
        header = f"EXIT: {rc}"
    if not out and not err:
        body = "(no output)" if rc == 0 or timed_out else f"(no output, exit {rc})"
    else:
        parts = []
        if out: parts.append(f"--- STDOUT ---\n{out.rstrip()}")
        if err: parts.append(f"--- STDERR ---\n{err.rstrip()}")
        body = "\n".join(parts)
    if len(body) > MAX_OUTPUT:
        body = "…[truncated]…\n" + body[-MAX_OUTPUT:]
    return f"{header}\n{body}"

def process_once(force, timeout):
    text = get_clipboard()
    if not text:
        print("[bot] clipboard empty"); return False

    if text.lstrip().startswith(SKIP_MARKER):
        print(f"[bot] SKIP: text starts with skip marker ({SKIP_MARKER})")
        return False

    block = extract_last_block(text)
    if not block:
        print("[bot] no block in clipboard"); return False

    forbidden = is_forbidden(block["code"])
    if forbidden:
        print(f"[bot] BLOCKED by blacklist: {forbidden}")
        log_error(f"block '{block['name']}' BLOCKED: {forbidden}")
        set_clipboard(f"EXIT: 403\n[BLOCKED] دستور غیرمجاز: {forbidden}")
        notify("کد بلاک شد 🚫", f"الگوی غیرمجاز: {forbidden}")
        return False

    h = block_hash(block)
    mem = load_memory()
    if not force and h in mem:
        print(f"[bot] block '{block['name']}' already in last {MAX_HISTORY} memory; skipping")
        notify("کد تکراری ⏭", "این کد در ۳ کد آخر اجرا شده")
        return False

    print(f"[bot] executing '{block['name']}'…")
    rc, out, err, timed_out = run_block(block, timeout)
    save_memory(mem + [h])
    result = format_output(rc, out, err, timed_out, timeout)
    set_clipboard(result)
    print(f"[bot] done. EXIT={rc}. Output in clipboard ({len(result)} chars)")
    if rc == 0:
        notify("کد اجرا شد ✅", "EXIT: 0 — خروجی در کلیپ‌بورد است")
    elif rc == 124:
        notify("کد timeout خورد ⏱", f"EXIT: 124 — بعد از {timeout}s")
    else:
        notify("کد خطا داد ❌", f"EXIT: {rc} — خروجی در کلیپ‌بورد است")
    return True

def watch(interval, force, timeout):
    acquire_wakelock()
    print(f"[bot] watching ({CLIP_ENV or 'no clipboard'}) every {interval}s… Ctrl+C to stop")
    last_text = ""
    msg_count = 0
    try:
        while True:
            text = get_clipboard()
            if text and text != last_text:
                last_text = text
                msg_count += 1
                if msg_count % 10 == 0:
                    set_clipboard(f"{SKIP_MARKER} یادآوری: لطفاً کد را یک‌یکی بده و با دکمه کپی تست کن.")
                    notify("یادآوری 📌", "هر ۱۰ پیام یکبار")
                process_once(force, timeout)
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n[bot] stopped.")
    finally:
        release_wakelock()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--interval", type=float, default=2.0)
    ap.add_argument("--timeout", type=int, default=60)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    if args.watch:
        watch(args.interval, args.force, args.timeout)
    else:
        acquire_wakelock()
        try:
            process_once(args.force, args.timeout)
        finally:
            release_wakelock()

if __name__ == "__main__":
    main()
