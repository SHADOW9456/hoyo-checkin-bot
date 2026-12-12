# 米遊簽到機器人

每天自動幫你在 HoYoLAB（國際服）領取每日簽到獎勵的 Discord 機器人。

支援 **原神・崩壞：星穹鐵道・絕區零・崩壞3rd・未定事件簿**。綁定一次 HoYoLAB Cookie 後，機器人會自動偵測你帳號底下有哪些遊戲，每天台灣時間 **04:01** 全部簽完，再私訊通知你。

- 不用跟機器人在同一個伺服器，裝在自己的 Discord 帳號上就能用
- 所有指令的回覆都只有你自己看得到
- Cookie 加密儲存，只保留簽到需要的欄位

---

## 目錄

- [使用說明（給使用者）](#使用說明給使用者)
  - [1. 安裝機器人](#1-安裝機器人)
  - [2. 取得 HoYoLAB Cookie](#2-取得-hoyolab-cookie)
  - [3. 綁定與測試](#3-綁定與測試)
  - [指令一覽](#指令一覽)
  - [常見問題](#常見問題)
- [架設說明（給架設者）](#架設說明給架設者)
  - [1. 建立 Discord 應用程式](#1-建立-discord-應用程式)
  - [2. 建立 Google Cloud 免費主機](#2-建立-google-cloud-免費主機)
  - [3. 把程式放到主機上](#3-把程式放到主機上)
  - [4. 安裝並啟動](#4-安裝並啟動)
  - [更新程式](#更新程式)
  - [維運指令](#維運指令)
  - [在自己電腦上執行](#在自己電腦上執行)
- [設定值](#設定值)
- [運作細節](#運作細節)
- [專案結構](#專案結構)
- [注意事項](#注意事項)

---

## 使用說明（給使用者）

### 1. 安裝機器人

1. 打開架設者給你的安裝連結（`https://discord.com/oauth2/authorize?client_id=...`）
2. 選 **「新增至我的應用程式」**，按 **授權**

裝好後，機器人**不會**出現在私人訊息列表裡，這是正常的。在任何聊天室（伺服器頻道或私訊都可以）的輸入框打 `/`，選單左邊會多一個機器人圖示，點它就能看到所有指令。

> 在別人的私訊裡打指令也沒關係，機器人的回覆只有你看得到。

### 2. 取得 HoYoLAB Cookie

要用**電腦瀏覽器**操作，手機做不到。

1. 登入 <https://www.hoyolab.com>
2. 按 `F12` 打開開發者工具，切到 **Application**（應用程式）分頁
3. 左側展開 **Cookies** → 點 `https://www.hoyolab.com`
4. 找到下面三個欄位，複製它們的 **Value**：
   - `ltuid_v2`（一串數字）
   - `ltoken_v2`（`v2_` 開頭）
   - `ltmid_v2`
5. 組成這個格式：

```
ltuid_v2=數字; ltoken_v2=v2_開頭的字串; ltmid_v2=字串
```

> `ltoken_v2` 設有 HttpOnly，用 Console 打 `document.cookie` 是抓不到的，一定要從 Application 分頁複製。

> ⚠️ Cookie 等同你的 HoYoLAB 登入憑證，**不要貼在任何公開的地方**。只透過 `/綁定` 跳出的視窗貼上。

### 3. 綁定與測試

1. 打 `/綁定`，在跳出的視窗貼上 Cookie。成功的話會列出你帳號底下的遊戲和角色
2. 打 `/簽到`，確認每款遊戲都顯示「簽到成功」或「今天已經簽過了」
3. 打 `/測試通知`，確認收得到機器人的私訊

完成後就不用再管它了，每天 04:01 會自動簽到並私訊你結果。

### 指令一覽

| 指令 | 說明 |
|---|---|
| `/綁定` | 綁定或更新 HoYoLAB Cookie（跳出視窗輸入，不會留在聊天紀錄） |
| `/簽到` | 立刻幫所有遊戲簽到一次 |
| `/狀態` | 查看今天每款遊戲簽了沒、本月簽了幾天，以及沒送達的通知 |
| `/通知設定` | 私訊通知／在目前頻道通知／只在失敗時私訊／完全不通知 |
| `/測試通知` | 傳一則測試訊息，確認收得到自動簽到的通知 |
| `/自動簽到` | 開啟或暫停每日自動簽到 |
| `/解除綁定` | 刪除你存在機器人裡的 Cookie 與所有設定 |
| `/說明` | 顯示取得 Cookie 的步驟 |

### 常見問題

**打 `/` 找不到機器人的指令**
到「使用者設定 → 已授權的應用程式」確認有沒有裝成功。有的話按 `Ctrl+R` 重新整理 Discord，等幾分鐘再試。

**我有兩個原神角色，怎麼只簽一次？**
這是 HoYoLAB 的規則：同一個帳號每款遊戲每天只能簽到一次，不管有幾個角色，官網手動簽也一樣。

**收到「觸發了驗證碼」**
HoYoLAB 偶爾會要求驗證。當天到 HoYoLAB 官網手動簽一次，之後通常就會恢復正常。

**收到「Cookie 已失效」**
重新登入 HoYoLAB，照上面的步驟取得新的 Cookie，再 `/綁定` 一次。自動簽到會跟著恢復。

**沒收到每日通知**
如果全部遊戲當天都已經簽過，機器人不會打擾你。私訊送不出去時，結果會存起來，下次打 `/狀態` 就看得到。

**不想用了**
打 `/解除綁定` 刪除資料，再到「使用者設定 → 已授權的應用程式」取消授權。

---

## 架設說明（給架設者）

以下步驟會把機器人架在 Google Cloud 的免費主機（e2-micro）上，24 小時運作。

### 1. 建立 Discord 應用程式

1. 到 [Discord Developer Portal](https://discord.com/developers/applications) → **New Application**
2. **Bot** 分頁：
   - **公開機器人**：打開（別人才能用連結安裝）
   - **Privileged Gateway Intents**：三個都**不用**開
   - 按 **Reset Token** → **Copy**，先找地方暫存，等一下要用。Token 長度約 70、中間有兩個 `.`
3. **Installation（安裝）** 分頁：
   - 安裝背景：勾 **使用者安裝** 和 **公會安裝**
   - 安裝連結：選 **Discord 提供的連結**
   - 預設安裝設定：
     - 使用者安裝：範圍 `applications.commands`
     - 公會安裝：範圍 `bot`、`applications.commands`；權限勾 **檢視頻道、傳送訊息、在討論串中傳送訊息、嵌入連結**
   - 按 **儲存變更**
4. 頁面上的安裝連結就是要分享出去的連結

> 如果「公開機器人」是關的，儲存 Installation 時會出現「私人應用程式不得使用預設授權連結」，先去 Bot 分頁把它打開。

### 2. 建立 Google Cloud 免費主機

到 [Google Cloud Console](https://console.cloud.google.com)，點右上角的 **啟用 Cloud Shell**（`>_` 圖示），在下方終端機執行：

```bash
gcloud services enable compute.googleapis.com

gcloud compute instances create hoyo-bot \
  --zone=us-west1-b \
  --machine-type=e2-micro \
  --image-family=debian-12 --image-project=debian-cloud \
  --boot-disk-type=pd-standard --boot-disk-size=30GB
```

這些參數都是 Google 免費方案的條件，改了可能會被收費：

| 參數 | 說明 |
|---|---|
| `us-west1` | 免費地區只有 `us-west1`、`us-central1`、`us-east1`；`us-west1` 離台灣最近 |
| `e2-micro` | 免費的機型 |
| `pd-standard` | 一定要標準磁碟；預設的「平衡」磁碟要收費 |
| `30GB` | 免費額度上限 |

建立時出現的兩個 WARNING（磁碟小於 200GB、磁碟比映像檔大）可以忽略。

> 💰 **費用提醒**
> - 新帳號有 90 天試用期，期間費用都從抵免額扣。**試用期結束前要按右上角「升級」**，否則主機會被停掉。升級後 e2-micro 仍在免費範圍內
> - 主機的外部 IP 位址可能有每月約 US$3.6 的費用。到「帳單 → 預算與快訊」設一個 US$1 的提醒，並在「帳單 → 報表」以 SKU 分組確認

### 3. 把程式放到主機上

在 Cloud Shell 連進主機：

```bash
gcloud compute ssh hoyo-bot --zone=us-west1-b
```

第一次會問要不要產生 SSH 金鑰，按 `Y`，密碼直接按兩次 Enter。提示字元變成 `你的帳號@hoyo-bot:~$` 就代表進到主機了。

> 分辨你在哪裡：`@cloudshell` 是 Cloud Shell，`@hoyo-bot` 是主機。在主機裡打 `exit` 回到 Cloud Shell。

在**主機**上下載程式：

```bash
sudo apt-get install -y -qq git
git clone https://github.com/SHADOW9456/hoyo-checkin-bot.git
```

### 4. 安裝並啟動

```bash
sudo bash hoyo-checkin-bot/deploy/setup.sh
```

腳本會自動完成：

- 安裝 Python 和套件
- 加 1GB swap（e2-micro 只有 1GB 記憶體）
- 建立一個沒有登入權限的系統帳號 `hoyobot` 來執行機器人
- 產生加密金鑰 `ENCRYPTION_KEY`
- 設定成開機自動啟動、當掉 10 秒後自動重啟

第一次安裝最後會提示你設定 Token，執行：

```bash
sudo bash hoyo-checkin-bot/deploy/set-token.sh
```

出現提示時貼上 Bot Token（Cloud Shell 可以用 `Ctrl+V` 或滑鼠右鍵），按 Enter。為了安全，**貼上時畫面不會顯示任何字**。腳本會先檢查格式、再向 Discord 確認這組 Token 有效，才會寫入並重啟。

> 建議**先**執行 `set-token.sh` 讓它停在提示，**再**去 Developer Portal 複製 Token，避免剪貼簿被其他東西蓋掉。

確認機器人上線：

```bash
sudo journalctl -u hoyo-bot -n 5 --no-pager
```

看到 `已登入為 米遊簽到機器人` 和 `每日 04:01 (Asia/Taipei) 自動簽到` 就完成了。回 Discord 按 `Ctrl+R`，照[使用說明](#使用說明給使用者)測試。

### 更新程式

在主機上：

```bash
cd ~/hoyo-checkin-bot && git pull && sudo bash deploy/setup.sh
```

`.env`（Token、加密金鑰）和資料庫不會被覆蓋。

### 維運指令

都在主機上執行：

```bash
sudo journalctl -u hoyo-bot -f                    # 看即時紀錄（Ctrl+C 離開）
sudo journalctl -u hoyo-bot --since today         # 看今天的紀錄
sudo systemctl status hoyo-bot                    # 狀態
sudo systemctl restart hoyo-bot                   # 重啟
sudo bash ~/hoyo-checkin-bot/deploy/set-token.sh  # 更換 Discord Token
sudo nano /opt/hoyo-bot/.env                      # 修改其他設定（改完要重啟）
```

**備份**：所有人的綁定資料在 `/opt/hoyo-bot/data/bot.db`，要搭配 `/opt/hoyo-bot/.env` 裡的 `ENCRYPTION_KEY` 才解得開。在主機上執行：

```bash
sudo tar czf ~/hoyo-backup.tar.gz -C /opt/hoyo-bot data .env && sudo chown $USER ~/hoyo-backup.tar.gz
```

再回 Cloud Shell 下載：

```bash
gcloud compute scp hoyo-bot:~/hoyo-backup.tar.gz . --zone=us-west1-b
```

然後在 Cloud Shell 的 **⋮ → 下載** 存到自己電腦。備份檔裡有加密金鑰，要妥善保管。

### 在自己電腦上執行

適合開發測試。電腦關機或睡眠時就不會自動簽到。

```bash
pip install -r requirements.txt
cp .env.example .env
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

把 Token 和產生出來的金鑰填進 `.env`，然後：

```bash
python bot.py
```

也可以用 Docker：

```bash
docker build -t hoyo-bot .
docker run -d --env-file .env -v hoyo-data:/data --restart unless-stopped hoyo-bot
```

---

## 設定值

都在 `.env`（主機上是 `/opt/hoyo-bot/.env`）：

| 名稱 | 必填 | 預設 | 說明 |
|---|---|---|---|
| `DISCORD_TOKEN` | ✅ | | Discord Bot Token |
| `ENCRYPTION_KEY` | ✅ | | 加密 Cookie 的金鑰。`setup.sh` 會自動產生。**換掉後所有人都要重新綁定** |
| `CHECKIN_TIME` | | `04:01` | 每天自動簽到的時間 |
| `TIMEZONE` | | `Asia/Taipei` | `CHECKIN_TIME` 用的時區 |
| `DB_PATH` | | `data/bot.db` | 資料庫位置 |
| `RUN_ON_STARTUP` | | `1` | 機器人啟動時是否立刻補簽一次 |

---

## 運作細節

- **輪流簽到**：一次處理一位使用者，每款遊戲之間停 1～2.5 秒、每位使用者之間停 2～5 秒，避免請求太密集。幾乎不吃 CPU，記憶體約 80MB
- **只存需要的 Cookie**：只保留 `ltuid_v2`、`ltoken_v2`、`ltmid_v2` 等簽到用的欄位，其他（例如 `stoken`）一律丟掉，並以 Fernet 加密後存進 SQLite
- **不重複打擾**：全部遊戲當天都已簽過，就不發通知
- **停機補簽**：機器人啟動時會自動跑一次簽到，補上停機期間錯過的
- **通知送不到**：結果會存起來，下次 `/狀態` 會顯示
- **Cookie 過期**：自動暫停該使用者的自動簽到，並私訊提醒重新綁定
- **頻道通知**：只能在機器人有以「公會安裝」加入的伺服器使用

## 專案結構

```
hoyo-checkin-bot/
├── bot.py                  # 機器人主程式
├── requirements.txt        # Python 套件
├── .env.example            # 設定檔範本
├── Dockerfile              # Docker 部署用
└── deploy/
    ├── setup.sh            # 在 Linux 主機上安裝／更新
    ├── set-token.sh        # 設定或更換 Discord Token
    └── hoyo-bot.service    # systemd 服務設定
```

使用的套件：[discord.py](https://github.com/Rapptz/discord.py)、[genshin.py](https://github.com/seriaati/genshin.py)、aiosqlite、cryptography。

## 注意事項

- **只分享安裝連結給信任的人**。所有綁定者的 Cookie 都存在架設者的主機上
- **資料庫和 `ENCRYPTION_KEY` 要保管好**，兩者同時外洩就等於所有人的 HoYoLAB 登入憑證外洩。`.env` 和 `data/` 已被 `.gitignore` 排除，不要強制加入 git
- 自動簽到不在 HoYoLAB 官方服務條款允許的範圍內，雖然社群普遍在用，風險請自行評估
- 只支援國際服（HoYoLAB）。陸服米遊社的簽到幾乎每次都要驗證碼，不適合自動化
