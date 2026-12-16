# QU 虛擬服飾賣場

逛 1F 男裝賣場、挑選商品和尺寸，或挑戰單件購物任務。也可以用 **Ask about the store** 查商品、SKU 與陳列鏡位，並在答案下方切換圖形和 RDF 證據。

## 本機啟動

準備 Python 3.12 以上的版本（建議 3.12）與近期版本的瀏覽器。從 GitHub clone 或下載 ZIP 並解壓縮後，在這份 README 所在的目錄執行。首次安裝 Python 套件需要網路。

**macOS／Linux**

```sh
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
backend/.venv/bin/python backend/qu_shop.py
```

macOS 也可直接執行 `./Restart-QU.command` 安裝、啟動並開啟瀏覽器。

**Windows PowerShell**

```powershell
py -3.12 -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\backend\.venv\Scripts\python.exe backend/qu_shop.py
```

瀏覽器開啟 [QU 虛擬服飾賣場](http://localhost:8766/tour)。服務首次啟動會從隨附資料建立知識圖譜和空的購物資料庫。之後只需重跑各平台最後一行。按 `Ctrl+C` 停止服務。若連接埠 8766 已被占用，可在啟動指令後加 `--port 8767`，並改開 [8767 的導覽頁](http://localhost:8767/tour)。使用 iStaging 場景內的購物連結時請用預設的 8766。

## 試玩

1. 進入導覽，選 **Free shopping** 或 **Mission** 並開始。
2. 點左上角的 **?**，輸入 `Which tops are visible from camera view 1F-11?`。在 **Graph** 查看 POLO 衫的鏡位、位置、款式與分類路徑，在 **Details** 查看 RDF 三元組和來源。
3. 在場景內選商品並確認尺寸，再到結帳台結帳。全景走動與場景熱點依賴 iStaging LiveTour，需要網路。若 Chrome 詢問是否允許場景連到本機購物服務，選擇允許。
4. 網路或 iStaging 無法使用時，可在導覽上方展開目前模式，從 **Catalog** 選款色並按 **Open product page**。也可以直接試用 [粉紅色短袖 POLO 衫](http://localhost:8766/add/QU-M-SS-001-PK)。同一選單有購物車、試衣間和結帳捷徑，本機問答也可繼續使用。

鏡位名稱如需隨場景同步，可依 [iStaging 串接說明](backend/ISTAGING.md#遊戲模式) 載入選用的 Chrome 擴充功能。

## 資料與維護

| 路徑 | 用途 |
| --- | --- |
| `backend/` | Python 購物服務、本體、建圖與查詢程式，以及網頁介面。 |
| 根目錄的三份 `.xlsx` | 商品、SKU、陳列位置與中英品名資料。 |
| `READ/QU 賣場互動導覽.html` | 建圖使用的鏡位與位置來源，也可直接用瀏覽器開啟參考。 |
| `backend/output/`、`backend/runtime/` | 執行時產生的圖譜、RDF、比較結果與 SQLite 購物狀態。 |

修改 Excel 或鏡位來源後，使用上面同一個虛擬環境的 Python 執行 `backend/qu_kg.py build`，再重啟服務。CLI 查詢範例與建模細節見 [知識圖譜文件](backend/README.md)。原始全景圖、模型、生成素材、課務文件與簡報影片保存在製作用工作區。
