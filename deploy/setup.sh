#!/usr/bin/env bash
# 在 Linux 主機（Debian / Ubuntu）上安裝或更新機器人
# 用法：sudo bash deploy/setup.sh
set -euo pipefail

APP=/opt/hoyo-bot
SVC=hoyo-bot
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ $EUID -ne 0 ]]; then
  echo "請用 sudo 執行：sudo bash $0" >&2
  exit 1
fi

echo "==> 安裝 Python"
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3 python3-venv >/dev/null

# e2-micro 只有 1GB 記憶體，加 1GB swap 比較保險
if ! swapon --show | grep -q .; then
  echo "==> 建立 1GB swap"
  fallocate -l 1G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile >/dev/null
  swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "==> 建立系統使用者與資料夾"
id hoyobot &>/dev/null || useradd --system --home-dir "$APP" --shell /usr/sbin/nologin hoyobot
mkdir -p "$APP/data"
install -m 644 "$SRC/bot.py" "$SRC/requirements.txt" "$APP/"

# .env：第一次安裝才複製，之後更新不會覆蓋（避免換掉 ENCRYPTION_KEY）
if [[ ! -f "$APP/.env" ]]; then
  if [[ -f "$SRC/.env" ]]; then
    install -m 600 "$SRC/.env" "$APP/.env"
    echo "==> 已複製 .env"
  else
    install -m 600 "$SRC/.env.example" "$APP/.env"
    echo "==> 已建立設定檔：$APP/.env"
  fi
elif [[ -f "$SRC/.env" ]] && ! cmp -s "$SRC/.env" "$APP/.env"; then
  echo "!! 已經有 $APP/.env，這次的 .env 沒有覆蓋它。要改設定請直接編輯：sudo nano $APP/.env"
fi

echo "==> 安裝 Python 套件（第一次約需 1～3 分鐘）"
[[ -x "$APP/venv/bin/python" ]] || python3 -m venv "$APP/venv"
"$APP/venv/bin/pip" install -q --upgrade pip
"$APP/venv/bin/pip" install -q -r "$APP/requirements.txt"

# 加密金鑰是空的就自動產生（只會發生在第一次安裝）
if ! grep -Eq '^ENCRYPTION_KEY=.+' "$APP/.env"; then
  key="$("$APP/venv/bin/python" -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
  if grep -q '^ENCRYPTION_KEY=' "$APP/.env"; then
    sed -i "s|^ENCRYPTION_KEY=.*|ENCRYPTION_KEY=$key|" "$APP/.env"
  else
    echo "ENCRYPTION_KEY=$key" >> "$APP/.env"
  fi
  echo "==> 已自動產生 ENCRYPTION_KEY"
fi

chown -R hoyobot:hoyobot "$APP"
chmod 600 "$APP/.env"
chmod 700 "$APP/data"

install -m 644 "$SRC/deploy/hoyo-bot.service" "/etc/systemd/system/$SVC.service"
systemctl daemon-reload
systemctl enable "$SVC" >/dev/null 2>&1

if ! grep -Eq '^DISCORD_TOKEN=.+' "$APP/.env"; then
  echo
  echo "!! 還沒設定 Discord Token。執行下面這行，貼上 Token 後按 Enter："
  echo "   sudo bash $SRC/deploy/set-token.sh"
  exit 0
fi

systemctl restart "$SVC"
sleep 8
echo
systemctl --no-pager --lines=15 status "$SVC" || true
echo
echo "完成。看即時紀錄：sudo journalctl -u $SVC -f"
