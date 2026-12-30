#!/usr/bin/env python3
import os, re, subprocess, time

LAST_CMD_FILE = os.path.expanduser("~/.ctc_last_cmd")
LAST_OUT_FILE = os.path.expanduser("~/.ctc_last_out")

IGNORE_MARKER = "/chat/flon/"
BLOCK_RE = re.compile(r"___RUN___\s*(.*?)\s*___END___", re.S)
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

WELCOME = """/chat/flon/ copy_to_clipboard - راهنمای سریع

سلام! من یک ربات تلگرام‌طور نیستم؛ فقط کلیپ‌بورد رو می‌خونم و دستور رو اجرا می‌کنم.

⚠️ این پیام با /chat/flon/ شروع شده، پس ربات اجراش نمی‌کنه.

✅ علامت شروع دستور:  ___RUN___
✅ علامت پایان دستور: ___END___

📝 مثال درست:
___RUN___
echo "سلام"
date
___END___

❌ مثال‌های غلط:

۱) چند بلوک همزمان:
___RUN___
echo "اول"
___END___
___RUN___
echo "دوم"
___END___

۲) نبودن علامت پایان:
___RUN___
echo "سلام"

⚠️ نکته‌ها:
1. هر بار فقط یک بلوک بفرست.
2. بعد از اجرا، نتیجه رو توی کلیپ‌بورد ببین.
3. دستور تکراری دوباره اجرا نمی‌شه.
4. خروجی تکراری دوباره کپی نمی‌شه.
5. دستورات خطرناک مسدود می‌شن.
6. timeout دستور ۱۲۰ ثانیه است.

📁 قانون ذخیره‌سازی پروژه:
توی ~/projects/ یه پوشه هم‌نام ربات بساز.
توی اون پوشه فقط دو فایل نگه دار:
- فایل کد خالص، هم‌نام ربات (پسوند .py)
- فایل توضیحات، هم‌نام ربات (پسوند .md)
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

# ==================== تابع ۱: خواندن و اجرا ====================
def read_and_execute():
    clip = clip_get()
    if not clip:
        return None

    if clip.lstrip().startswith(IGNORE_MARKER):
        return None

    m = BLOCK_RE.search(clip)
    if not m:
        return None

    code = m.group(1).strip()
    last_cmd = read_file(LAST_CMD_FILE)

    if code == last_cmd:
        print("[ctc] same command -> skipped")
        return None

    forb = is_forbidden(code)
    if forb:
        out = f"[BLOCKED] {forb}"
        print(f"[ctc] blocked: {forb}")
    else:
        print(f"[ctc] running: {code[:60]!r}")
        out = run_code(code)

    write_file(LAST_CMD_FILE, code)
    return out

# ==================== تابع ۲: کپی خروجی به کلیپ‌بورد ====================
def copy_output_to_clipboard(out):
    if out is None:
        return

    clip = clip_get()
    if clip.lstrip().startswith(IGNORE_MARKER):
        print("[ctc] clipboard has IGNORE marker -> skip")
        return
    if not BLOCK_RE.search(clip):
        print("[ctc] clipboard has no RUN block -> skip")
        return

    last_out = read_file(LAST_OUT_FILE)
    if out != last_out:
        clip_set(out)
        print("[ctc] output -> clipboard")
        write_file(LAST_OUT_FILE, out)
    else:
        print("[ctc] same output -> clipboard unchanged")

# ==================== main ====================
def main():
    print("[ctc] started. Ctrl+C to stop.")

    clip_set("")
    print("[ctc] clipboard cleared")

    clip_set(WELCOME)
    print("[ctc] welcome -> clipboard")

    while True:
        out = read_and_execute()
        if out is not None:
            copy_output_to_clipboard(out)
        time.sleep(POLL)

if __name__ == "__main__":
    main()
