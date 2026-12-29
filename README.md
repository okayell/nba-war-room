# 🏀 NBA 戰情室（NBA War Room）

獨立版 NBA 盤口與數據分析戰情室，原自開心學園（[`okayell/okayell.github.io`](https://github.com/okayell/okayell.github.io)）的 `nba-betting-iq` 獨立拆出，移除校園導覽耦合（`campus_nav.js`），並配置專屬的 GitHub Actions 每日排程更新與 GitHub Pages 自動部署。

- **線上網址（GitHub Pages）**：https://okayell.github.io/nba-war-room/
- **資料庫種子**：`data/seed-nba.db.xz`（由 `okayell/okayell.github.io` 初始匯出，CI 冷啟動自動還原）

## 主要功能

- **讓分／大小分量化模型**：整合多項量化因子（近況戰力、體能背靠背、傷兵影響、盤勢變化與話題戲碼等），提供分級解盤參考。
- **每日 18:00 初盤 ＋ 23:00 尾盤鎖定**：每日台灣時間 18:00 擷取初盤並執行第一輪解盤；23:00 鎖定尾盤並比較 18:00 → 23:00 盤勢變化重析。
- **跨場串關試算**：自動產生 2串1／3串1／3串4 複式組合並提供自選試算器（公開版統一以台灣運彩 1.75x 試算）。
- **傷兵與先發雷達**：整合 ESPN 官方傷兵報告、RotoWire 預計先發與 GTD 名單以及中英文新聞聚合。
- **賽後自動對獎與模型進化**：依時間序（Walk-Forward）逐場結算與歸納失誤原因，動態追蹤因子權重演進。
- **30 隊球隊專區與數據排行**：提供逐場 Boxscore、連莊盤路雷達與球員／球隊傳統數據排行。

## 本機建置與預覽

專案僅使用 **Python 3.12 標準函式庫**，無須安裝額外 pip 套件。

```bash
# 快速建置（若無 data/nba_betting.db，會自動從 data/seed-nba.db.xz 還原並重編 snapshot.json 與單檔 HTML）
python3 ci_update.py --mode rebuild --out _site

# 立即抓最新賽事／傷兵／新聞並建置
python3 ci_update.py --mode auto --out _site

# 本機靜態預覽
python3 -m http.server 8000 -d _site
```

## GitHub Actions 每日排程（台灣時間 UTC+8）

Workflow 定義於 [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml)，會透過 Actions Cache 保存持續更新的 SQLite 資料庫（`nba_betting.db`）。

| 台灣時間 | UTC Cron | 說明 |
| --- | --- | --- |
| 06:40 | `40 22 * * *` | 賽前傷兵／先發名單更新 |
| 11:40 | `40 3 * * *` | 賽果與 Boxscore 結算 |
| 14:15 | `15 6 * * *` | 完整對獎＋模型進化 |
| 18:02 | `2 10 * * *` | 18:00 初盤擷取＋第一輪解盤 |
| 18:30 | `30 10 * * *` | 初盤補抓備援 |
| 23:03 | `3 15 * * *` | 23:00 尾盤定盤＋盤勢變化二輪重析 |

亦可於 GitHub Actions 手動觸發 `workflow_dispatch`，選擇執行模式：`auto` / `update` / `odds` / `rebuild`。

## 來源與免責聲明

- 本 repo 由開心學園（`okayell/okayell.github.io`）中的 `nba-betting-iq` 獨立拆出，原始站點不受影響。
- ⚖️ **免責與風險自負聲明**：本站所有盤口整理、量化模型預測與統計數據均由程式依公開體育數據自動運算產生，純供個人籃球數據研究與觀賽娛樂參考，絕不構成任何投注建議、招攬、勸誘或獲利保證。使用者應遵守所在地法令並自行承擔一切決策風險與盈虧。
