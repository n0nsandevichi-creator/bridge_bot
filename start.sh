#!/data/data/com.termux/files/usr/bin/bash
if ! command -v tmux >/dev/null 2>&1; then
  echo "[start] installing tmux..."
  pkg install -y tmux
fi
if tmux has-session -t bot 2>/dev/null; then
  echo "[start] tmux session 'bot' already exists. Attaching..."
  tmux attach -t bot
else
  tmux new-session -d -s bot "cd ~/bridge_bot && python bridge_bot.py --watch --interval 2 --timeout 60"
  echo "[start] bot started in background (tmux session 'bot')."
  echo "[start] to view: tmux attach -t bot"
  echo "[start] to detach: Ctrl+B then D"
fi
