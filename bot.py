"""
米哈遊每日簽到 Discord 機器人
- 透過 HoYoLAB（國際服）自動領取 原神 / 星穹鐵道 / 絕區零 / 崩壞3rd / 未定事件簿 每日簽到獎勵
- Cookie 以 Fernet 加密後存進 SQLite
"""

from __future__ import annotations

import asyncio
import json
import datetime as dt
import logging
import os
import random
from dataclasses import dataclass
from typing import Optional
from zoneinfo import ZoneInfo

import aiosqlite
import discord
import genshin
from cryptography.fernet import Fernet, InvalidToken
from discord import app_commands
from discord.ext import tasks
from dotenv import load_dotenv

load_dotenv()

# ───────────────────────── 設定 ─────────────────────────
DISCORD_TOKEN = os.environ["DISCORD_TOKEN"]
ENCRYPTION_KEY = os.environ["ENCRYPTION_KEY"]
DB_PATH = os.getenv("DB_PATH", "data/bot.db")
TZ = ZoneInfo(os.getenv("TIMEZONE", "Asia/Taipei"))
# 每天自動簽到的時間（台灣時間），預設 04:01
_h, _m = map(int, os.getenv("CHECKIN_TIME", "04:01").split(":"))
CHECKIN_TIME = dt.time(hour=_h, minute=_m, tzinfo=TZ)
RUN_ON_STARTUP = os.getenv("RUN_ON_STARTUP", "1") == "1"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
log = logging.getLogger("hoyo-bot")

fernet = Fernet(ENCRYPTION_KEY.encode())

GAMES: dict[genshin.Game, tuple[str, str]] = {
    genshin.Game.GENSHIN: ("原神", "🌟"),
    genshin.Game.STARRAIL: ("崩壞：星穹鐵道", "🚂"),
    genshin.Game.ZZZ: ("絕區零", "📺"),
    genshin.Game.HONKAI: ("崩壞3rd", "⚔️"),
    genshin.Game.TOT: ("未定事件簿", "📜"),
}

# 只保留簽到需要的 cookie，其他（例如 stoken、_ga）一律丟掉，降低外洩風險
ALLOWED_COOKIE_KEYS = {
    "ltuid_v2", "ltoken_v2", "ltmid_v2",
    "account_id_v2", "account_mid_v2", "cookie_token_v2",
    "ltuid", "ltoken", "account_id", "cookie_token",
}

NOTIFY_LABELS = {
    "dm": "私訊通知",
    "channel": "在指定頻道通知",
    "errors": "只在失敗時私訊",
    "off": "完全不通知",
}


# ───────────────────────── Cookie 工具 ─────────────────────────
def clean_cookie(raw: str) -> dict[str, str]:
    raw = raw.strip().strip("'\"")
    if raw.lower().startswith("cookie:"):
        raw = raw[7:]
    out: dict[str, str] = {}
    for part in raw.replace("\n", ";").split(";"):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        k, v = k.strip(), v.strip().strip("'\"")
        if k in ALLOWED_COOKIE_KEYS and v:
            out[k] = v
    return out


def cookie_to_str(c: dict[str, str]) -> str:
    return "; ".join(f"{k}={v}" for k, v in c.items())


def encrypt(s: str) -> bytes:
    return fernet.encrypt(s.encode())


def decrypt(b: bytes) -> str:
    return fernet.decrypt(b).decode()


def mask_uid(uid: int | str) -> str:
    s = str(uid)
    return s if len(s) <= 4 else f"{s[:3]}{'*' * (len(s) - 6)}{s[-3:]}"


# ───────────────────────── 資料庫 ─────────────────────────
class DB:
    def __init__(self, path: str):
        self.path = path
        self.conn: Optional[aiosqlite.Connection] = None

    async def open(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        self.conn = await aiosqlite.connect(self.path)
        await self.conn.execute(
            """CREATE TABLE IF NOT EXISTS users (
                discord_id  INTEGER PRIMARY KEY,
                cookie_enc  BLOB    NOT NULL,
                notify      TEXT    NOT NULL DEFAULT 'dm',
                channel_id  INTEGER,
                auto        INTEGER NOT NULL DEFAULT 1,
                created_at  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        # 舊版資料庫升級：記錄最後一次自動簽到結果，私訊送不到時可以用 /狀態 看
        cur = await self.conn.execute("PRAGMA table_info(users)")
        cols = {r[1] for r in await cur.fetchall()}
        if "last_report" not in cols:
            await self.conn.execute("ALTER TABLE users ADD COLUMN last_report TEXT")
        if "last_delivered" not in cols:
            await self.conn.execute("ALTER TABLE users ADD COLUMN last_delivered INTEGER")
        await self.conn.commit()

    async def upsert_cookie(self, uid: int, cookie: str):
        await self.conn.execute(
            """INSERT INTO users (discord_id, cookie_enc) VALUES (?, ?)
               ON CONFLICT(discord_id) DO UPDATE SET cookie_enc = excluded.cookie_enc""",
            (uid, encrypt(cookie)),
        )
        await self.conn.commit()

    async def get(self, uid: int) -> Optional[dict]:
        cur = await self.conn.execute(
            "SELECT discord_id, cookie_enc, notify, channel_id, auto, last_report, last_delivered FROM users WHERE discord_id = ?", (uid,)
        )
        row = await cur.fetchone()
        return self._row(row) if row else None

    async def all_auto(self) -> list[dict]:
        cur = await self.conn.execute(
            "SELECT discord_id, cookie_enc, notify, channel_id, auto, last_report, last_delivered FROM users WHERE auto = 1"
        )
        return [r for r in (self._row(x) for x in await cur.fetchall()) if r]

    async def set_notify(self, uid: int, mode: str, channel_id: Optional[int]):
        await self.conn.execute(
            "UPDATE users SET notify = ?, channel_id = ? WHERE discord_id = ?", (mode, channel_id, uid)
        )
        await self.conn.commit()

    async def set_auto(self, uid: int, on: bool):
        await self.conn.execute("UPDATE users SET auto = ? WHERE discord_id = ?", (int(on), uid))
        await self.conn.commit()

    async def save_report(self, uid: int, embed: discord.Embed, delivered: bool):
        await self.conn.execute(
            "UPDATE users SET last_report = ?, last_delivered = ? WHERE discord_id = ?",
            (json.dumps(embed.to_dict(), ensure_ascii=False), int(delivered), uid),
        )
        await self.conn.commit()

    async def mark_delivered(self, uid: int):
        await self.conn.execute("UPDATE users SET last_delivered = 1 WHERE discord_id = ?", (uid,))
        await self.conn.commit()

    async def delete(self, uid: int):
        await self.conn.execute("DELETE FROM users WHERE discord_id = ?", (uid,))
        await self.conn.commit()

    @staticmethod
    def _row(row) -> Optional[dict]:
        try:
            cookie = decrypt(row[1])
        except InvalidToken:
            log.error("使用者 %s 的 cookie 無法解密（ENCRYPTION_KEY 換過了？）", row[0])
            return None
        return {
            "discord_id": row[0], "cookie": cookie, "notify": row[2], "channel_id": row[3], "auto": bool(row[4]),
            "last_report": row[5], "last_delivered": row[6],
        }


db = DB(DB_PATH)


# ───────────────────────── HoYoLAB 簽到邏輯 ─────────────────────────
@dataclass
class Result:
    game: genshin.Game
    status: str  # claimed / already / geetest / error
    reward: Optional[str] = None
    total_days: Optional[int] = None
    detail: Optional[str] = None


class CookieExpired(Exception):
    pass


def make_client(cookie: str, discord_id: Optional[int] = None) -> genshin.Client:
    async def on_update(new: dict):
        # genshin.py 自動刷新 cookie 時寫回資料庫
        if discord_id is None:
            return
        merged = clean_cookie(cookie)
        merged.update({k: v for k, v in dict(new).items() if k in ALLOWED_COOKIE_KEYS})
        await db.upsert_cookie(discord_id, cookie_to_str(merged))

    return genshin.Client(cookie, lang="zh-tw", region=genshin.Region.OVERSEAS, on_cookie_update=on_update)


async def detect_accounts(client: genshin.Client) -> dict[genshin.Game, list[tuple[str, str]]]:
    """回傳 {遊戲: [(伺服器, 遮罩UID), ...]}"""
    try:
        accounts = await client.get_game_accounts()
    except genshin.InvalidCookies as e:
        raise CookieExpired from e
    found: dict[genshin.Game, list[tuple[str, str]]] = {}
    for a in accounts:
        try:
            g = a.game
        except Exception:
            continue
        if g in GAMES:
            found.setdefault(g, []).append((a.server_name, mask_uid(a.uid)))
    return {g: found[g] for g in GAMES if g in found}  # 固定排序


async def claim_all(cookie: str, discord_id: Optional[int] = None) -> list[Result]:
    client = make_client(cookie, discord_id)
    games = await detect_accounts(client)
    results: list[Result] = []
    for game in games:
        r = Result(game=game, status="error")
        try:
            reward = await client.claim_daily_reward(game=game)
            r.status = "claimed"
            if reward:
                r.reward = f"{reward.name} ×{reward.amount}"
        except genshin.AlreadyClaimed:
            r.status = "already"
        except genshin.DailyGeetestTriggered:
            r.status = "geetest"
        except genshin.InvalidCookies as e:
            raise CookieExpired from e
        except genshin.GenshinException as e:
            r.detail = f"[{e.retcode}] {e.msg}"
        except Exception as e:  # 網路錯誤之類
            r.detail = f"{type(e).__name__}: {e}"

        try:
            info = await client.get_reward_info(game=game)
            r.total_days = info.claimed_rewards
        except Exception:
            pass

        results.append(r)
        await asyncio.sleep(random.uniform(1.0, 2.5))  # 避免連續請求太快
    return results


def build_embed(results: list[Result], title: str = "每日簽到結果") -> discord.Embed:
    has_error = any(r.status in ("error", "geetest") for r in results)
    embed = discord.Embed(
        title=f"🎁 {title}",
        color=discord.Color.orange() if has_error else discord.Color.green(),
        timestamp=dt.datetime.now(TZ),
    )
    if not results:
        embed.description = "這個 HoYoLAB 帳號底下沒有找到任何支援的遊戲角色。"
    for r in results:
        name, emoji = GAMES[r.game]
        days = f"\n本月已簽到 **{r.total_days}** 天" if r.total_days is not None else ""
        if r.status == "claimed":
            value = f"✅ 簽到成功{'：' + r.reward if r.reward else ''}{days}"
        elif r.status == "already":
            value = f"☑️ 今天已經簽過了{days}"
        elif r.status == "geetest":
            value = "⚠️ 觸發了驗證碼，請今天手動到 HoYoLAB 簽到一次，之後通常會恢復正常"
        else:
            value = f"❌ 失敗：{r.detail or '未知錯誤'}"
        embed.add_field(name=f"{emoji} {name}", value=value, inline=False)
    return embed


def cookie_expired_embed() -> discord.Embed:
    return discord.Embed(
        title="🔑 HoYoLAB Cookie 已失效",
        description="自動簽到已暫停。請重新登入 HoYoLAB 取得新的 Cookie，再用 `/綁定` 更新。",
        color=discord.Color.red(),
    )


# ───────────────────────── Discord Bot ─────────────────────────
class HoyoBot(discord.Client):
    def __init__(self):
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(
            self,
            allowed_installs=app_commands.AppInstallationType(guild=True, user=True),
            allowed_contexts=app_commands.AppCommandContext(guild=True, dm_channel=True, private_channel=True),
        )
        self._run_lock = asyncio.Lock()

    async def setup_hook(self):
        await db.open()
        # 使用者安裝的指令只能用全域同步
        await self.tree.sync()
        self.daily_checkin.start()
        if RUN_ON_STARTUP:
            asyncio.create_task(self._startup_catchup())

    async def close(self):
        self.daily_checkin.cancel()
        if db.conn:
            await db.conn.close()
        await super().close()

    async def on_ready(self):
        log.info("已登入為 %s，每日 %s (%s) 自動簽到", self.user, CHECKIN_TIME.strftime("%H:%M"), TZ.key)

    async def _startup_catchup(self):
        # 機器人如果在簽到時間停機，重開時補簽；已簽過的不會重複通知
        await self.wait_until_ready()
        await asyncio.sleep(10)
        await self.run_all("啟動補簽")

    @tasks.loop(time=CHECKIN_TIME)
    async def daily_checkin(self):
        await self.run_all("每日自動簽到")

    async def run_all(self, reason: str):
        async with self._run_lock:
            users = await db.all_auto()
            log.info("%s：共 %d 位使用者", reason, len(users))
            for u in users:
                try:
                    await self._run_one(u)
                except Exception:
                    log.exception("使用者 %s 簽到時發生未預期錯誤", u["discord_id"])
                await asyncio.sleep(random.uniform(2, 5))

    async def _run_one(self, u: dict):
        uid = u["discord_id"]
        try:
            results = await claim_all(u["cookie"], uid)
        except CookieExpired:
            await db.set_auto(uid, False)
            embed = cookie_expired_embed()
            await db.save_report(uid, embed, await self._notify(u, embed, force_dm=True))
            return

        new = any(r.status == "claimed" for r in results)
        failed = any(r.status in ("error", "geetest") for r in results)
        log.info("使用者 %s：%s", uid, ", ".join(f"{GAMES[r.game][0]}={r.status}" for r in results))

        if not new and not failed:
            return  # 全部已簽過 → 不打擾，也不覆蓋上次的紀錄
        embed = build_embed(results, "每日自動簽到")
        mode = u["notify"]
        if mode == "off" or (mode == "errors" and not failed):
            await db.save_report(uid, embed, True)
            return
        await db.save_report(uid, embed, await self._notify(u, embed))

    async def _notify(self, u: dict, embed: discord.Embed, force_dm: bool = False) -> bool:
        """送出通知，成功回傳 True"""
        uid = u["discord_id"]
        try:
            if u["notify"] == "channel" and u["channel_id"] and not force_dm:
                channel = self.get_channel(u["channel_id"]) or await self.fetch_channel(u["channel_id"])
                await channel.send(content=f"<@{uid}>", embed=embed,
                                   allowed_mentions=discord.AllowedMentions(users=True))
            else:
                user = self.get_user(uid) or await self.fetch_user(uid)
                await user.send(embed=embed)
            return True
        except (discord.Forbidden, discord.NotFound, discord.HTTPException) as e:
            log.warning("無法通知使用者 %s：%s", uid, e)
            return False


bot = HoyoBot()


# ───────────────────────── 指令 ─────────────────────────
class CookieModal(discord.ui.Modal, title="綁定 HoYoLAB 帳號"):
    cookie = discord.ui.TextInput(
        label="HoYoLAB Cookie",
        style=discord.TextStyle.paragraph,
        placeholder="ltuid_v2=12345678; ltoken_v2=v2_xxxx; ltmid_v2=xxxx",
        max_length=4000,
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        parsed = clean_cookie(self.cookie.value)
        if not ({"ltuid_v2", "ltoken_v2"} <= parsed.keys() or {"ltuid", "ltoken"} <= parsed.keys()):
            await interaction.followup.send(
                "❌ 沒有找到 `ltuid_v2` 和 `ltoken_v2`，請確認複製的內容。用 `/說明` 看取得方式。", ephemeral=True
            )
            return

        cookie = cookie_to_str(parsed)
        try:
            accounts = await detect_accounts(make_client(cookie))
        except CookieExpired:
            await interaction.followup.send("❌ Cookie 無效或已過期，請重新登入 HoYoLAB 再複製一次。", ephemeral=True)
            return
        except Exception as e:
            await interaction.followup.send(f"❌ 驗證失敗：{e}", ephemeral=True)
            return

        if not accounts:
            await interaction.followup.send("⚠️ Cookie 有效，但這個帳號底下沒有支援的遊戲角色。", ephemeral=True)
            return

        await db.upsert_cookie(interaction.user.id, cookie)
        await db.set_auto(interaction.user.id, True)

        embed = discord.Embed(title="✅ 綁定成功", color=discord.Color.green())
        for g, accs in accounts.items():
            name, emoji = GAMES[g]
            embed.add_field(name=f"{emoji} {name}", value="\n".join(f"{s}｜`{u}`" for s, u in accs), inline=False)
        embed.set_footer(text=f"每天 {CHECKIN_TIME.strftime('%H:%M')}（台灣時間）自動簽到・用 /簽到 可以立刻簽一次")
        await interaction.followup.send(embed=embed, ephemeral=True)


@bot.tree.command(name="綁定", description="綁定（或更新）你的 HoYoLAB Cookie")
async def cmd_bind(interaction: discord.Interaction):
    await interaction.response.send_modal(CookieModal())


@bot.tree.command(name="簽到", description="立刻幫你領取所有遊戲的每日簽到獎勵")
async def cmd_checkin(interaction: discord.Interaction):
    u = await db.get(interaction.user.id)
    if not u:
        await interaction.response.send_message("你還沒綁定帳號，先用 `/綁定`。", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        results = await claim_all(u["cookie"], interaction.user.id)
    except CookieExpired:
        await db.set_auto(interaction.user.id, False)
        await interaction.followup.send(embed=cookie_expired_embed(), ephemeral=True)
        return
    await interaction.followup.send(embed=build_embed(results), ephemeral=True)


@bot.tree.command(name="狀態", description="查看今天各遊戲的簽到狀態")
async def cmd_status(interaction: discord.Interaction):
    u = await db.get(interaction.user.id)
    if not u:
        await interaction.response.send_message("你還沒綁定帳號，先用 `/綁定`。", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    client = make_client(u["cookie"], interaction.user.id)
    try:
        accounts = await detect_accounts(client)
    except CookieExpired:
        await interaction.followup.send(embed=cookie_expired_embed(), ephemeral=True)
        return

    embed = discord.Embed(title="📋 簽到狀態", color=discord.Color.blurple(), timestamp=dt.datetime.now(TZ))
    for g in accounts:
        name, emoji = GAMES[g]
        try:
            info = await client.get_reward_info(game=g)
            mark = "✅ 今天已簽到" if info.signed_in else "⏳ 今天還沒簽"
            value = f"{mark}\n本月已簽到 **{info.claimed_rewards}** 天"
        except Exception as e:
            value = f"❌ 查詢失敗：{e}"
        embed.add_field(name=f"{emoji} {name}", value=value, inline=False)
    embed.add_field(
        name="⚙️ 設定",
        value=f"自動簽到：{'開啟' if u['auto'] else '關閉'}｜通知：{NOTIFY_LABELS.get(u['notify'], u['notify'])}",
        inline=False,
    )
    embeds = [embed]
    if u["last_report"] and not u["last_delivered"]:
        missed = discord.Embed.from_dict(json.loads(u["last_report"]))
        missed.title = f"📭 沒送達的通知：{missed.title or ''}"
        embeds.append(missed)
        await db.mark_delivered(interaction.user.id)
    await interaction.followup.send(embeds=embeds, ephemeral=True)


@bot.tree.command(name="通知設定", description="設定自動簽到後要怎麼通知你")
@app_commands.describe(方式="通知方式")
@app_commands.choices(方式=[app_commands.Choice(name=v, value=k) for k, v in NOTIFY_LABELS.items()])
async def cmd_notify(interaction: discord.Interaction, 方式: app_commands.Choice[str]):
    if not await db.get(interaction.user.id):
        await interaction.response.send_message("你還沒綁定帳號，先用 `/綁定`。", ephemeral=True)
        return
    mode, channel_id = 方式.value, None
    if mode == "channel":
        if not interaction.is_guild_integration():
            await interaction.response.send_message(
                "機器人沒有加入這個伺服器（你是用「使用者安裝」），沒辦法在這裡發訊息。請改用私訊通知。",
                ephemeral=True,
            )
            return
        channel_id = interaction.channel_id
    await db.set_notify(interaction.user.id, mode, channel_id)
    where = f"（<#{channel_id}>）" if channel_id else ""
    await interaction.response.send_message(f"✅ 通知方式改為：**{方式.name}**{where}", ephemeral=True)


@bot.tree.command(name="自動簽到", description="開啟或暫停每日自動簽到")
@app_commands.describe(開啟="True 開啟 / False 暫停")
async def cmd_auto(interaction: discord.Interaction, 開啟: bool):
    if not await db.get(interaction.user.id):
        await interaction.response.send_message("你還沒綁定帳號，先用 `/綁定`。", ephemeral=True)
        return
    await db.set_auto(interaction.user.id, 開啟)
    await interaction.response.send_message(f"✅ 自動簽到已{'開啟' if 開啟 else '暫停'}", ephemeral=True)


@bot.tree.command(name="測試通知", description="傳一則測試通知，確認自動簽到的結果收得到")
async def cmd_test_notify(interaction: discord.Interaction):
    u = await db.get(interaction.user.id)
    if not u:
        await interaction.response.send_message("你還沒綁定帳號，先用 `/綁定`。", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    embed = discord.Embed(title="🔔 測試通知", description="收到這則訊息，代表自動簽到的通知可以正常送達。",
                          color=discord.Color.blurple())
    if u["notify"] == "off":
        await interaction.followup.send("你的通知設定是「完全不通知」，先用 `/通知設定` 改一下。", ephemeral=True)
    elif await bot._notify(u, embed):
        await interaction.followup.send("✅ 已送出，去看看有沒有收到。", ephemeral=True)
    else:
        await interaction.followup.send(
            "❌ 送不出去。可能是你關閉了私訊，或機器人跟你沒有共同伺服器。\n"
            "自動簽到還是會照常執行，沒送到的結果可以用 `/狀態` 查看。",
            ephemeral=True,
        )


@bot.tree.command(name="解除綁定", description="刪除你存在機器人裡的 Cookie 和所有設定")
async def cmd_unbind(interaction: discord.Interaction):
    await db.delete(interaction.user.id)
    await interaction.response.send_message("🗑️ 已刪除你的所有資料。", ephemeral=True)


@bot.tree.command(name="說明", description="如何取得 HoYoLAB Cookie")
async def cmd_help(interaction: discord.Interaction):
    embed = discord.Embed(title="📖 取得 HoYoLAB Cookie", color=discord.Color.blurple())
    embed.description = (
        "1. 用**電腦瀏覽器**登入 <https://www.hoyolab.com>\n"
        "2. 按 `F12` 打開開發者工具 → **Application**（應用程式）分頁\n"
        "3. 左側 **Cookies** → `https://www.hoyolab.com`\n"
        "4. 找到 `ltuid_v2`、`ltoken_v2`、`ltmid_v2` 三個值，組成：\n"
        "```ltuid_v2=數字; ltoken_v2=v2_開頭的字串; ltmid_v2=字串```\n"
        "5. 用 `/綁定` 貼上\n\n"
        "⚠️ `ltoken_v2` 是 HttpOnly，用 `document.cookie` 抓不到，一定要從 Application 分頁複製。\n"
        "⚠️ Cookie 等同登入憑證，**不要貼在公開頻道**。這台機器人只接受彈出視窗輸入，而且會加密儲存。"
    )
    embed.add_field(
        name="指令",
        value=(
            "`/綁定` 綁定或更新 Cookie\n`/簽到` 立刻簽到\n`/狀態` 查看今天簽到狀態\n"
            "`/通知設定` 私訊／頻道／只在失敗時／不通知\n`/測試通知` 確認收得到通知\n"
            "`/自動簽到` 開啟或暫停\n`/解除綁定` 刪除資料"
        ),
        inline=False,
    )
    await interaction.response.send_message(embed=embed, ephemeral=True)


if __name__ == "__main__":
    bot.run(DISCORD_TOKEN, log_handler=None)
