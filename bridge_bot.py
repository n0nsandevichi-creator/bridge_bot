#!/usr/bin/env python3
"""Chat Bridge Bot — Phase 6: notifications."""
import argparse, hashlib, os, re, shutil, subprocess, sys, tempfile, time

BLOCK_RE = re.compile(r"<<<RUN(?::(?P<name>[\w\-]+))?>>>\s*(?P<code>.*?)\s*<<<END>>>", re.S)
STATE_FILE = os.path.expanduser("~/.bridge_bot_state")
ERROR_LOG = os.path.expanduser("~/.bridge_bot_error.log")
MAX_OUTPUT = 4000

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

def notify(title, content):
    if shutil.which("termux-notification"):
        try:
            subprocess.run(
                ["termux-notification", "--title", title, "--content", content],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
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

def load_state():
    try:
        with open(STATE_FILE) as f: return f.read().strip()
    except FileNotFoundError:
        return ""

def save_state(h):
    with open(STATE_FILE, "w") as f: f.write(h)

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
        if rc != 0 and not timed_out:
            body = f"(no output, exit {rc})"
        else:
            body = "(no output)"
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
    block = extract_last_block(text)
    if not block:
        print("[bot] no block in clipboard"); return False
    h = block_hash(block)
    if not force and h == load_state():
        print(f"[bot] block '{block['name']}' already executed (use --force)"); return False
    print(f"[bot] executing '{block['name']}'…")
    rc, out, err, timed_out = run_block(block, timeout)
    save_state(h)
    result = format_output(rc, out, err, timed_out, timeout)
    set_clipboard(result)
    print(f"[bot] done. EXIT={rc}. Output in clipboard ({len(result)} chars)")
    # Notification
    if rc == 0:
        notify("کد اجرا شد ✅", f"EXIT: 0 — خروجی در کلیپ‌بورد است")
    elif rc == 124:
        notify("کد timeout خورد ⏱", f"EXIT: 124 — بعد از {timeout}s")
    else:
        notify(f"کد خطا داد ❌", f"EXIT: {rc} — خروجی در کلیپ‌بورد است")
    return True

def watch(interval, force, timeout):
    print(f"[bot] watching ({CLIP_ENV or 'no clipboard'}) every {interval}s… Ctrl+C to stop")
    last_text = ""
    try:
        while True:
            text = get_clipboard()
            if text and text != last_text:
                last_text = text
                process_once(force, timeout)
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n[bot] stopped.")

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
        process_once(args.force, args.timeout)

if __name__ == "__main__":
    main()
