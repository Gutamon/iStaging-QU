# QU 1F 賣場知識圖譜

購物車、試衣間、收銀台及任務模式設計見 [QU × iStaging 購物流程](ISTAGING.md)。

在 QU 1F 男裝區，購物者知道款號、品名、配色或尺寸時，如何查到款式的陳列位置和可查看該位置的全景鏡位？第二個問題是，哪些款式跨陳列位置，改動配置時需要同時核對多處？

## 執行與現場展示

先依 [專案啟動說明](../README.md) 安裝依賴並啟動服務。以下命令從 QU 根目錄執行，查詢會載入已建好的 NetworkX 圖譜。

```sh
backend/.venv/bin/python backend/qu_kg.py ask '粉紅色 M 號短袖POLO衫的 SKU 是什麼？可在哪些鏡位看見？'
backend/.venv/bin/python backend/qu_kg.py ask 'Which tops are visible from camera view 1F-11?'
backend/.venv/bin/python backend/qu_kg.py ask '全部賣場有哪幾款外套？'
backend/.venv/bin/python backend/qu_kg.py analytics
```

品類查詢的賣場範圍是 1F 男裝。查「外套」會沿 `Outerwear` 階層納入一般外套與西裝外套。可用「一般外套」或「西裝外套」查各自的來源品類。文字 RAG 的清單只反映檢索片段中的款式。

來源工作簿更新時，執行下列指令並重啟購物服務。

```sh
backend/.venv/bin/python backend/qu_kg.py build
```

現場可執行 `./Restart-QU.command`，在 `/tour` 開啟 **Ask about the store**，輸入 **Which tops are visible from camera view 1F-11?**。回答下方預設顯示 **Graph**。沿 POLO 圖譜的箭頭依序核對鏡位 `1F-11`、陳列位置 `29`、款式 `QU-M-SS-001`、`短袖` 子類與 `Top` 上位類別。切換到 **Details** 可檢視 RDF 三元組、資料來源和推導規則。接著可問 **What is the SKU for the pink Short-Sleeve Polo Shirt in size M, and where can I see it?**，驗證款號對上 `QU-M-SS-001-PK-M`，以及款式陳列於位置 `29`、`33`，可從鏡位 `1F-11`、`1F-14` 查看。

建圖輸出位於 `backend/output/`。`graph.json` 是 NetworkX `MultiDiGraph` 的持久化檔案，保留關係、屬性、來源與文字片段。CLI 與 `/api/ask` 皆載入此檔執行圖查詢。`graph.nt` 是可匯入 RDF 工具的實例資料，`results.json` 保留五題比較及圖分析結果。[ontology.ttl](ontology.ttl) 定義本體與 SHACL 限制。建圖程式透過 Python 規則驗證來源一致性並產生衍生邊。

| 評分細項 | 展示內容 |
| --- | --- |
| 系統架構 | 下方流程圖涵蓋來源資料、依本體抽取、圖儲存、圖檢索與答案生成。 |
| 依本體建圖 | 依款號整合男裝清單、商品名稱、陳列位置與 SKU。相同鏡位和位置以各自編號加入圖譜，並檢查款號衝突及 SKU 色碼尺寸是否唯一。 |
| 圖儲存與查詢 | 以 NetworkX `MultiDiGraph` 儲存有向關係。下方查詢同時走鏡位與陳列關係，以及 `rdfs:subClassOf` 類別階層。 |
| GraphRAG 與多跳 | 在 `/tour` 實際回答鏡位上衣或 POLO SKU 問題，展開答案的關係、來源及推導規則。 |

## 四項貢獻

1. 以款式、色碼尺寸 SKU、陳列位置與鏡位建模，讓同款跨位置及款式層級可見性都可以表達。
2. 從 Excel 與全景導覽建出 691 個領域實體及 4,419 筆三元組，保留每筆來源及位置衝突資訊。
3. 以帶證據的多跳查詢將 SKU 和陳列鏡位串起，並對相同五題執行文字向量檢索比較。
4. 在款式與位置投影圖執行程度中心性，找到唯一具有兩處陳列的款式及其位置。

Lewis 等人提出將向量檢索的文字交給模型作答。Edge 等人的 GraphRAG 用實體圖及社群摘要支援長文本全局問答。QU 聚焦零售中的結構化目錄與有型別的局部路徑查詢，以小型、可離線重跑的設計展示款式、位置和鏡位如何連起來。類別分布只用作描述性 EDA，知識發現來自位置與款式的跨來源關聯。 [Lewis et al., 2020](https://arxiv.org/abs/2005.11401) · [Edge et al., 2024](https://arxiv.org/abs/2404.16130)

## 來源、範圍與清理

| 來源 | 對應與清理 |
| --- | --- |
| 男裝清單.xlsx / 工作表1 | 款號合併 Style，以賣場位置拆分後建立 DisplayPosition 與 displays 邊；價格、配色與尺寸作款式屬性。 |
| SKU資料庫.xlsx / SKU明細 | SKU 作 Variant 唯一鍵，透過款號建立 hasVariant；正規化空白與全形字元，驗證顏色 × 尺寸對應及 SKU 筆數。 |
| QU 1F 賣場資料.xlsx / 款式、顏色 | 依款號取得中英品名，依中文顏色取得對應英文名稱。 |
| QU 1F 賣場資料.xlsx / 陳列位置 | 以位置號查區域，建立 inZone 與 onFloor，並核對男裝清單的款號。若有舊位置 CSV，另記錄款號差異。 |
| QU 賣場互動導覽 / data.views | 以鏡位代碼合併 CameraView，使用採用視角表整理後的可見位置陣列。 |

資料包含 1 個樓層、10 個區域、33 個位置、12 個鏡位、32 款及 603 個 SKU。32 款跨 14 個來源品類，長褲、外套各 4 款，其餘各 2 款。SKU 明細中排除 580 筆不符合本次 1F 男裝陳列款式選取條件的有值記錄。款式、價格、陳列和鏡位均取自單一示範快照。可見性指導覽記錄有標註該款的位置，特定顏色與尺碼的現場陳列及庫存仍需另有資料確認。

中英品名和顏色名稱統一在 QU 根目錄的《QU 1F 賣場資料.xlsx》維護。更新名稱後，重建圖譜並重啟購物服務。

## 本體與流程

本體由人工定義。`ontology.ttl` 記錄核心概念與關係，`qu_kg.py` 依《男裝清單》的分類欄建立細分類與上位類別的對應，再從上方來源匯入實例與關係。問句解析和答案生成採規則，文字檢索用同一批資料建立 TF–IDF 索引。

```mermaid
flowchart LR
  View[CameraView] -->|showsPosition| Pos[DisplayPosition]
  Pos -->|displays| Style[Style]
  Pos -->|inZone| Zone[Zone]
  Zone -->|onFloor| Floor[Floor]
  Style -->|schema:hasVariant| Variant[Variant]
  Tshirt[T-shirt] -->|is-a| Top[Top]
  Top -->|is-a| Style
  View -.->|showsStyle: inferred| Style
```

```mermaid
flowchart TD
  Source[Workbooks and adopted tour] --> ETL[Normalize, resolve IDs, validate]
  Model[Ontology and source priority] --> ETL
  ETL --> KG[NetworkX MultiDiGraph]
  ETL --> Chunks[Source-record text chunks]
  KG --> Paths[Relation and class traversal]
  Chunks --> Vector[TF–IDF cosine search]
  Paths --> Gen[Shared evidence-grounded answer generator]
  Vector --> Gen
  KG --> Degree[Display degree centrality]
```

**建模選擇。** Style 對齊 Schema.org ProductGroup，Variant 對齊 Product。位置、區域、樓層以 Place 表達，包含關係對齊 containedInPlace。沿用 hasVariant、name、identifier、color、size。新增 displays、displayedAt、showsPosition、shownBy、showsStyle 等關係表達陳列和鏡位。款式的 priceTWD 為 xsd:integer。名稱、識別碼、顏色、尺寸為文字，尺寸同時容納 M、28 與 25.5CM 等不同尺碼表示。 [Schema.org ProductGroup](https://schema.org/ProductGroup) · [Schema.org Place](https://schema.org/Place)

**規則與推理。** 每個 1F 位置有一個款式和一個區域，每個 SKU 對應一個款式及唯一色碼尺寸組合。由 `position displays style` 反推 `style displayedAt position`。由 `camera showsPosition position → position displays style` 衍生 `camera showsStyle style`。例如 1F-11 → 29 → QU-M-SS-001，產生 1F-11 可查看 POLO 款式的事實。查詢「上衣」時，沿子類階層尋找 Top，所以 T 恤款式能被找到。

下列範例查出 1F-11 可見的上衣，使用和 GraphRAG 相同的 `showsPosition`、`displays`、`type` 及 `subClassOf` 路徑。`ancestors` 使用 NetworkX 沿子類邊找出上位類別。

```sh
PYTHONPATH=backend backend/.venv/bin/python - <<'PY'
from qu_kg import Graph, ancestors

graph = Graph.load()
for position in graph.objects("view/1F-11", "showsPosition"):
    style = graph.one(position, "displays")
    category = graph.one(style, "type")
    if "class/Top" in ancestors(graph, category):
        print(position, graph.one(style, "nameEn"), category)
PY
```

輸出為位置 `29` 的 Short-Sleeve Polo Shirt 與位置 `30` 的 Short-Sleeve Henley，兩者都經由 `短袖` 找到上位類別 `Top`。

## 五題檢索比較

傳統 RAG 用 680 個來源記錄文字片段，以字元一、二元詞及英數詞項建立 TF–IDF 向量，取餘弦相似度前 3。GraphRAG 依款號、商品名稱或鏡位定位起點，走有型別的關係查詢，取回可達的相關來源片段。兩者共用同一個問題解析器及以證據產生答案的規則式模板。沒有使用 LLM，圖路徑的證據數依匹配而變。比較適用於本資料、這五題與這組檢索設定。

| 問題 | 傳統 RAG | GraphRAG | 判定和原因 |
| --- | --- | --- | --- |
| QU-M-PT-001 的價格是多少？ | 直筒牛仔長褲 NT$990 | 直筒牛仔長褲 NT$990 | 平手。款式片段包含價格。 |
| QU-M-JK-003 有哪些配色？ | 配色證據不足 | 藍色、深藍、淺藍、黑色 | 圖較完整。文字前三個片段是同款單一顏色的 SKU，沒有完整款式配色片段。 |
| 短袖POLO衫在哪些陳列位置與鏡位？ | 位置和鏡位證據不足 | 29、33。1F-11、1F-14 | 圖較完整。透過 displayedAt → shownBy 接起原本分散的記錄。 |
| 粉紅色 M 號短袖POLO衫的 SKU 是什麼？可在哪些鏡位看見？ | QU-M-SS-001-PK-M。缺位置與鏡位 | QU-M-SS-001-PK-M。款式位置 29、33，鏡位 1F-11、1F-14 | 圖較完整。從款式分別找到指定顏色尺寸的 SKU 及陳列路徑。 |
| 鏡位 1F-10 可看到哪些上衣？ | 上衣證據不足 | 位置 26 寬版口袋 T 恤 | 圖較完整。需鏡位 → 位置 → 款式，再沿分類階層判定上衣。 |

## 圖分析結果

在 32 款式 × 33 位置構成的無向二分投影圖上，使用度數除以 64 得到正規化程度中心性。短袖 POLO 衫是唯一連到兩處位置的款式（0.03125），其餘 31 款都連一處（0.015625）。兩處位於大桌與小中島南側，跨區陳列調整時應同步核對兩處。結果衡量示範配置的覆蓋範圍，熱度與銷售表現需要客流或交易資料才能研究。下一步可加入位置與 SKU 的實際庫存關係及不同日期的陳列快照。

## EMI 展示準備

- 先用簡報交代品名、SKU 和展示位置三種識別層次，再用粉紅 M 號 POLO 問題說明兩條查詢分支。
- 口頭結論可說 “The graph joins a SKU lookup to style-level display evidence. The pink medium SKU exists in the catalog, and the style is visible from 1F-11 and 1F-14.”
- 團隊姓名、實際分工及正式上台時間待組員確認。資料範圍是 1F 男裝與示範 SKU。

## 簡報與影片

英文簡報及展示影片保存在製作用工作區的 `期末專案成果/`。
