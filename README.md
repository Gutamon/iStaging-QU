# QU 虛擬服飾賣場

逛 1F 男裝 360° 虛擬賣場、挑選商品與尺寸、試穿並完成購物結帳，或挑戰限時購物任務。內建 **Ask about the store**（GraphRAG 知識圖譜問答），支援**英文與中文**查詢商品價格、配色、SKU 與陳列鏡位，並可切換檢視推理圖形（Graph）與 RDF 證據（Details）。

---

## 一、事前準備

1. **Python 3.12 以上**（建議 3.12）
   - Windows：請至 [python.org](https://www.python.org/downloads/) 下載安裝，安裝時務必勾選 **Add python.exe to PATH**。
   - macOS：可至 [python.org](https://www.python.org/downloads/) 安裝，或透過 Homebrew 執行 `brew install python@3.12`。
2. **現代瀏覽器**（建議 Chrome / Edge / Safari 最新版）。
3. **網路連線**：首次安裝 Python 套件，以及載入 iStaging 360° 全景導覽與熱點時需要網路。

---

## 二、取得專案

擇一方式下載本專案：

- **方式 A（最簡單，不需 Git）**：在 GitHub 頁面點選 **Code → Download ZIP**，下載後完整解壓縮到本機資料夾。
- **方式 B（使用 Git）**：
  ```sh
  git clone https://github.com/Gutamon/iStaging-QU.git
  cd iStaging-QU
  ```

---

## 三、安裝與啟動

> 首次啟動會自動建立 Python 虛擬環境、安裝相依套件（`networkx`、`openpyxl`），並由隨附資料建立知識圖譜與空的購物資料庫。

### 方式 1：一鍵安裝並啟動（推薦）

- **Windows**：
  在專案資料夾中直接雙擊 **`Restart-QU.bat`**。
  腳本會自動建立虛擬環境、安裝套件、啟動本機服務，並自動開啟瀏覽器前往 `http://localhost:8766/tour`。
- **macOS**：
  在專案資料夾中雙擊 **`Restart-QU.command`**，或在終端機執行：
  ```sh
  chmod +x Restart-QU.command
  ./Restart-QU.command
  ```
  > 若 macOS 提示「無法打開，因為無法驗證開發者」，請對檔案按右鍵選「打開」，或直接用上方終端機指令執行。

要停止服務時，在終端機視窗按 `Ctrl + C` 或直接關閉視窗即可。

### 方式 2：手動以命令列安裝與啟動

若想自行管理環境，請在專案根目錄執行以下指令：

**macOS / Linux**

```sh
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
backend/.venv/bin/python backend/qu_shop.py
```

**Windows PowerShell**

```powershell
py -3.12 -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\backend\.venv\Scripts\python.exe backend\qu_shop.py
```

首次安裝完成後，之後每次啟動只需執行最後一行指令，並用瀏覽器開啟 [http://localhost:8766/tour](http://localhost:8766/tour)。

---

## 四、使用方式

1. **選擇模式**：進入 [http://localhost:8766/tour](http://localhost:8766/tour) 後，選擇 **Free shopping**（自由逛店與試穿）或 **Mission**（單件購物任務）開始。
2. **查看平面圖**：點右上角 **Layout** 可展開 1F 男裝平面圖，對照紅色鏡位編號移動。
3. **知識圖譜問答（GraphRAG）**：點左上角 **`?`** 開啟 **Ask about the store**，輸入英文或中文皆可查詢，例如：
   - `Which tops are visible from camera view 1F-11?`（或：`鏡位 1F-11 可看到哪些上衣？`）
   - `What is the SKU for the pink Short-Sleeve Polo Shirt in size M, and where can I see it?`（或：`粉紅色 M 號短袖POLO衫的 SKU 是什麼？可在哪些鏡位看見？`）
   - 回答下方可切換 **Graph**（查看鏡位 → 陳列位置 → 款式 → 分類的推理路徑）與 **Details**（檢視 RDF 三元組與資料來源）。
4. **逛店、試穿與結帳**：在 360° 場景內點選商品熱點加入購物車、選擇顏色與尺寸，再前往結帳台完成結帳。
   - 若 Chrome 詢問是否允許外部場景連線至本機購物服務，請選擇**允許**。
5. **無網路／離線備案**：若 iStaging 暫時無法連線，可在導覽上方展開目前模式，從 **Catalog** 瀏覽商品並點 **Open product page**（或直接開啟 [粉紅色短袖 POLO 衫](http://localhost:8766/add/QU-M-SS-001-PK)）。購物車、試衣間、結帳與本機 GraphRAG 問答皆可離線運作。

> 如需讓鏡位名稱隨 iStaging 場景即時同步，可依 [iStaging 串接說明](backend/ISTAGING.md#遊戲模式) 載入選用的 Chrome 擴充功能。

---

## 五、常見問題排解

- **提示需要 Python 3.12 以上**：請確認已安裝 Python 3.12+；在 Windows 可執行 `py --list` 或 `python --version` 檢查版本。
- **連接埠 8766 已被占用**：可在手動啟動指令後加上 `--port 8767`，並改開 [http://localhost:8767/tour](http://localhost:8767/tour)。（注意：iStaging 場景內的購物熱點預設連向 `8766`。）
- **修改商品資料後沒有更新**：修改根目錄 Excel 或鏡位來源後，執行以下指令重建知識圖譜再重啟服務：
  - macOS / Linux：`backend/.venv/bin/python backend/qu_kg.py build`
  - Windows：`.\backend\.venv\Scripts\python.exe backend\qu_kg.py build`（若使用一鍵腳本建立在 `.venv-win`，請改用 `.\backend\.venv-win\Scripts\python.exe`）

---

## 六、資料與專案結構

| 路徑 | 用途 |
| --- | --- |
| `Restart-QU.bat` / `Restart-QU.command` | Windows / macOS 一鍵安裝、啟動並開啟瀏覽器的腳本。 |
| `backend/` | Python 購物服務、本體（`ontology.ttl`）、建圖與查詢程式（`qu_kg.py`），以及網頁介面（`shop_ui/`）。 |
| 根目錄三份 `.xlsx` | 商品、SKU、陳列位置與中英品名資料。 |
| `READ/QU 賣場互動導覽.html` | 建圖使用的鏡位與位置來源，也可直接用瀏覽器開啟參考。 |
| `backend/output/`、`backend/runtime/` | 執行時自動產生的知識圖譜、RDF、比較結果與 SQLite 購物狀態。 |

更多 CLI 查詢範例、本體設計與 GraphRAG 比較細節，請見 [知識圖譜文件](backend/README.md)。原始全景圖、模型、生成素材、課務文件與簡報影片保存在製作用工作區。
