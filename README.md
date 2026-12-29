# 🏀 NBA 戰情室（NBA War Room）

精簡版 NBA 盤口與戰績戰情室，專注於三大核心頁面：

- **🎯 解盤**（`#/picks`）：每日 18:00 初盤 / 23:00 定盤讓分與大小分推薦、盤勢變化、傷兵與先發參考、量化因子拆解與快速記單
- **📊 紀錄**（`#/results`）：逐場完賽過盤帳本、單場球員數據 Boxscore 與 30 隊過盤率／大小分排行
- **📝 注單追蹤**（`#/bankroll`）：實戰注單紀錄（支援自動對獎與手動新增／結算）、勝率／ROI 統計與 1/4 凱利期望值試算

- **線上網址（GitHub Pages）**：https://okayell.github.io/nba-war-room/
- **資料庫種子**：`data/seed-nba.db.xz`（CI 冷啟動自動還原）

## 本機建置與預覽

專案僅使用 **Python 3.12 標準函式庫**，無須安裝額外 pip 套件。

```bash
# 快速建置（自動從 data/seed-nba.db.xz 還原並重編 snapshot.json 與精簡單檔 HTML）
python3 ci_update.py --mode rebuild --out _site

# 立即抓最新賽事／盤口並建置
python3 ci_update.py --mode auto --out _site

# 本機靜態預覽
python3 -m http.server 8000 -d _site
```

## GitHub Actions 每日排程（台灣時間 UTC+8）

Workflow 定義於 [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml)，透過 Actions Cache 保存持續更新的 SQLite 資料庫（`nba_betting.db`）。

| 台灣時間 | UTC Cron | 說明 |
| --- | --- | --- |
| 06:40 | `40 22 * * *` | 賽前傷兵／先發名單更新 |
| 11:40 | `40 3 * * *` | 賽果與 Boxscore 結算 |
| 14:15 | `15 6 * * *` | 完整對獎＋模型更新 |
| 18:02 | `2 10 * * *` | 18:00 初盤擷取＋第一輪解盤 |
| 18:30 | `30 10 * * *` | 初盤補抓備援 |
| 23:07 | `7 15 * * *` | 23:00 尾盤定盤＋盤勢變化二輪重析（避開整點尖峰） |
| 23:37 | `37 15 * * *` | 尾盤定盤補抓備援（已鎖盤不重複覆蓋） |

## 免責聲明

⚖️ 本站所有盤口整理、量化模型預測與過盤統計均由程式依公開體育數據自動運算產生，純供個人籃球數據研究與觀賽娛樂參考，絕不構成任何投注建議或獲利保證；一切盈虧結果與風險皆由使用者自行承擔。
