#!/usr/bin/env bash
# 設定或更換 Discord Bot Token，並重啟機器人
# 用法：sudo bash deploy/set-token.sh
set -euo pipefail

ENV_FILE=/opt/hoyo-bot/.env
SVC=hoyo-bot

if [[ $EUID -ne 0 ]]; then
  echo "請用 sudo 執行：sudo bash $0" >&2
  exit 1
fi
if [[ ! -f "$ENV_FILE" ]]; then
  echo "找不到 $ENV_FILE，請先執行 sudo bash deploy/setup.sh" >&2
  exit 1
fi

read -rsp "貼上 Discord Bot Token 後按 Enter（畫面不會顯示）: " T
echo
T="$(printf %s "$T" | tr -d '[:space:]"'\''')"

dots="$(printf %s "$T" | tr -cd . | wc -c)"
if [[ ${#T} -lt 50 || "$dots" -ne 2 ]]; then
  echo "!! 這看起來不是 Bot Token（長度 ${#T}、${dots} 個點）。"
  echo "   Bot Token 在 Developer Portal → Bot 分頁 → Reset Token，長度約 70、中間有兩個點。"
  exit 1
fi

code="$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bot $T" https://discord.com/api/v10/users/@me || true)"
if [[ "$code" != "200" ]]; then
  echo "!! Discord 拒絕這組 Token（HTTP $code）。可能已經被重設，請到 Developer Portal 重新複製最新的。"
  exit 1
fi

if grep -q '^DISCORD_TOKEN=' "$ENV_FILE"; then
  sed -i "s|^DISCORD_TOKEN=.*|DISCORD_TOKEN=$T|" "$ENV_FILE"
else
  echo "DISCORD_TOKEN=$T" >> "$ENV_FILE"
fi
unset T

systemctl restart "$SVC"
echo "✅ Token 已更新，機器人重啟中。10 秒後可用這行確認："
echo "   sudo journalctl -u $SVC -n 5 --no-pager"
