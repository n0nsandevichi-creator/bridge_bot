#!/usr/bin/env python3
"""
copy_to_clipboard.py — Clipboard command bridge bot for Termux.
Reads clipboard, detects <<<RUN>>> ... <<<END>>> blocks, executes them,
and copies output back. Prevents duplicate runs/outputs.
Shows welcome message once, then every 10th successful copy.
"""
import os, re, subprocess, time, hashlib

LAST_CMD_FILE = os.path.expanduser("~/.ctc_last_cmd")
LAST_OUT_FILE = os.path.expanduser("~/.ctc_last_out")
FIRST_RUN_FILE = os.path.expanduser("~/.ctc_first_run")

BLOCK_RE = re.compile(r"<<<RUN>>>\s*(.*?)\s*<<<END>>>", re.S)
POLL = 0.3
TIMEOUT = 120

FORBIDDEN = [
    r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*\s+/\*?\s*$",
    r"\brm\s+-[a-zA-Z]*f[a-zA-Z]*\s+/\*?\s*$",
    r"\brm\s+-[a-zA-Z]*rf[a-zA-Z]*\s+/\*?\s*$",
    r"\brm\s+-[a-zA-Z]*fr[a-zA-Z]*\s+/\*?\s*$",
    r"\bmkfs\b",
    r"\bdd\s+.*of=/dev/",
    r"\bshred\b",
    r"\bwipefs\b",
    r">\s*/dev/sd[a-z]",
    r"\bshutdown\b",
    r"\breboot\b",
    r"\bpoweroff\b",
    r"\bhalt\b",
    r"\bkill\s+-9\s+-1\b",
    r":\(\)\s*\{.*:\|:.*&.*\};:",
    r"/etc/shadow",
    r"/etc/sudoers",
    r"\bcurl\b.*\|\s*bash",
    r"\bwget\b.*\|\s*bash",
    r"\bnc\b.*-e\b",
    r"\bbash\s+-i\s+>&\s*/dev/tcp",
]

WELCOME = """🤖 copy_to_clipboard — راهنمای سریع

سلام! من یک ربات تلگرام‌طور نیستم؛ فقط کلیپ‌بورد رو می‌خونم و دستور رو اجرا می‌کنم.

✅ علامت شروع:  <<<RUN>>>
✅ علامت پایان:   <<<END>>>

📝 مثال درست:
<<<RUN>>>
echo "سلام"
date
<<<END>>>

خروجی این دستور می‌شه:
سلام
Wed Dec 30 18:25:31 +0330 2026

❌ مثال‌های غلط:

۱) فرستادن چند تا بلوک همزمان:
<<<RUN>>>
echo "اول"
<<<END>>>
<<<RUN>>>
echo "دوم"
<<<END>>>
(فقط یکی‌یکی بفرست)

۲) نبودن علامت پایان:
<<<RUN>>>
echo "سلام"
(<<<END>>> یادت نره!)

⚠️ نکته‌ها:
1. هر بار فقط یک بلوک بفرست (یکی‌یکی).
2. بعد از اجرا، نتیجه رو توی کلیپ‌بورد ببین و چک کن.
3. دستور تکراری دوباره اجرا نمی‌شه.
4. خروجی تکراری دوباره کپی نمی‌شه.
5. دستورات خطرناک مثل rm -rf / مسدود می‌شن.
6. timeout دستور ۱۲۰ ثانیه است.

📁 قانون ذخیره‌سازی پروژه:
توی ~/projects/ یه پوشه هم‌نام ربات بساز.
توی اون پوشه فقط دو فایل نگه دار:
- فایل کد خالص، هم‌نام ربات (پسوند .py)
- فایل توضیحات (README.md) شامل پیش‌نیازها و نحوه کار
هیچ فایل اضافه‌ای توی پوشه پروژه نباشه.
"""

def clip_get():
    try:
        return subprocess.check_output(["termux-clipboard-get"],
                                       stderr=subprocess.DEVNULL).decode("utf-8", "replace")
    except Exception:
        return ""

def clip_set(text):
    try:
        subprocess.run(["termux-clipboard-set"],
                       input=text.encode("utf-8"),
                       stderr=subprocess.DEVNULL)
    except Exception:
        pass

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
    except Exception:
        pass

def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def is_forbidden(code):
    for pat in FORBIDDEN:
        if re.search(pat, code, re.IGNORECASE):
            return pat
    return None

def run_code(code):
    try:
        p = subprocess.run(["bash", "-c", code],
                           capture_output=True, timeout=TIMEOUT, text=True)
        out = (p.stdout + p.stderr).strip()
        return out if out else "(no output)"
    except subprocess.TimeoutExpired:
        return f"[TIMEOUT after {TIMEOUT}s]"
    except Exception as e:
        return f"[ERROR] {e}"

def main():
    print("[ctc] started. Ctrl+C to stop.")
    if not os.path.exists(FIRST_RUN_FILE):
        clip_set(WELCOME)
        write_file(FIRST_RUN_FILE, "1")
        print("[ctc] welcome -> clipboard (first run)")

    copy_count = 0
    while True:
        clip = clip_get()
        if clip:
            m = BLOCK_RE.search(clip)
            if m:
                code = m.group(1).strip()
                last_cmd = read_file(LAST_CMD_FILE)

                if code == last_cmd:
                    print("[ctc] same command -> skipped")
                else:
                    forb = is_forbidden(code)
                    if forb:
                        out = f"[BLOCKED] {forb}"
                        print(f"[ctc] blocked: {forb}")
                    else:
                        print(f"[ctc] running: {code[:60]!r}")
                        out = run_code(code)

                    last_out = read_file(LAST_OUT_FILE)
                    if out != last_out:
                        copy_count += 1
                        if copy_count % 10 == 0:
                            clip_set(out + "\n\n" + WELCOME)
                            print(f"[ctc] output + welcome -> clipboard (copy #{copy_count})")
                        else:
                            clip_set(out)
                            print(f"[ctc] output -> clipboard (copy #{copy_count})")
                        write_file(LAST_OUT_FILE, out)
                    else:
                        print("[ctc] same output -> clipboard unchanged")

                    write_file(LAST_CMD_FILE, code)
        time.sleep(POLL)

if __name__ == "__main__":
    main()
