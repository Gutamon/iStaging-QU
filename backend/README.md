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

現場可執行 `./Restart-QU.command`，在 `/tour` 開啟 **Ask about the store**，輸入英文或中文皆可推理（例如 **Which tops are visible from camera view 1F-11?** 或 **鏡位 1F-11 可看到哪些上衣？**）。回答下方預設顯示 **Graph**。沿 POLO 圖譜的箭頭依序核對鏡位 `1F-11`、陳列位置 `29`、款式 `QU-M-SS-001`、`ShortSleeveTop` 子類與 `Top` 上位類別。切換到 **Details** 可檢視全英文 RDF 三元組、資料來源和推導規則。接著可問 **What is the SKU for the pink Short-Sleeve Polo Shirt in size M, and where can I see it?**（或中文 **粉紅色 M 號短袖POLO衫的 SKU 是什麼？可在哪些鏡位看見？**），驗證中文問句也能透過本體對齊至全英文圖譜，對上 `QU-M-SS-001-PK-M`，以及款式陳列於位置 `29`、`33`，可從鏡位 `1F-11`、`1F-14` 查看。

建圖輸出位於 `backend/output/`。`graph.json` 是 NetworkX `MultiDiGraph` 的持久化檔案，保留關係、屬性、來源與文字片段。CLI 與 `/api/ask` 皆載入此檔執行圖查詢。`graph.nt` 是可匯入 RDF 工具的實例資料，`results.json` 保留五題比較及圖分析結果。[ontology.ttl](ontology.ttl) 定義本體與 SHACL 限制。建圖程式透過 Python 規則驗證來源一致性並產生衍生邊。

| 評分細項 | 展示內容 |
| --- | --- |
| 系統架構 | 下方流程圖涵蓋來源資料、依本體抽取、圖儲存、圖檢索與答案生成。 |
| 依本體建圖 | 依款號整合男裝清單、商品名稱、陳列位置與 SKU。相同鏡位和位置以各自編號加入圖譜，並檢查款號衝突及 SKU 色碼尺寸是否唯一。 |
| 圖儲存與查詢 | 以 NetworkX `MultiDiGraph` 儲存有向關係。下方查詢同時走鏡位與陳列關係，以及 `rdfs:subClassOf` 類別階層。 |
| GraphRAG 與多跳 | 在 `/tour` 實際回答鏡位上衣或 POLO SKU 問題，展開答案的關係、來源及推導規則。 |

## 四項貢獻

1. **Ontology：** 設計對齊 Schema.org 的全英文零售與全景陳列本體（26 個英文類別、8 種物件關係、5 種資料屬性與 4 類 OWL／SHACL 規則限制），並附雙語標籤以支援跨語言（中文）推理。
2. **知識圖譜：** 建立以本體為指引的 ETL 與實體消歧流程，從三份工作簿與全景導覽建出 716 個領域實體及 5,192 筆全英文三元組（含標準 RDF `graph.nt` 匯出），保留每筆來源出處及位置衝突檢查。
3. **GraphRAG：** 實作帶 SVG 推理圖與 RDF 證據的多跳查詢系統，以全英文知識圖譜為核心並支援中英文提問推理，並以相同五題英文問題與 TF–IDF 文字向量檢索進行對照比較。
4. **知識發現：** 運用 NetworkX 程度中心性、連通分量、介數中心性與模組度社群偵測，找出唯一雙陳列款式、3 個視野孤島（`BackWall` 與鞋區 `1F-8`）、單點視覺橋樑（`view/1F-10`／`position/26`）以及 7 個跨品類空間穿搭社群（Modularity = 0.7705）。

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

款式和 SKU 透過 `hasColor` 連到顏色節點，顏色再透過 `inColorGroup` 連到色系。深藍同時屬於藍色系和深色群組，淺藍同時屬於藍色系和淺色群組。導購會把「藍色系」、「藍色調」和 `shades of blue` 對應到同一群組，再從圖譜找群組成員。查指定深藍 SKU 時仍依清單中的顏色和尺寸精確比對。導購的 **Details** 會列出色系匹配使用的 RDF 關係。色系成員由 `qu_kg.py` 的色系對照維護，更新後需重建圖譜並重啟服務。

## 本體與流程

本體由人工先於抽取前設計，完整形式化定義於 [ontology.ttl](ontology.ttl)（共 28 個全英文類別：8 個核心概念類別、6 個服飾上位類別與 14 個英文細分類；10 種物件關係；5 種資料屬性；以及 OWL 公理與 SHACL 基數約束）。**知識圖譜內儲存的所有節點 IRI、三元組字面值（品名、顏色、區域、鏡位、陳列位置）與文字片段皆為標準英文**；同時透過本體雙語標籤與中文別名解析層，讓使用者可直接輸入**中文問題**映射到英文實體、顏色與類別階層進行多跳推理。問句解析和答案生成採確定性規則（無 LLM，離線可重現、零幻覺），文字檢索用同一批英文資料建立 TF–IDF 索引。

```mermaid
flowchart LR
  View[CameraView] -->|showsPosition| Pos[DisplayPosition]
  Pos -->|displays| Style[Style]
  Pos -->|inZone| Zone[Zone]
  Zone -->|onFloor| Floor[Floor]
  Style -->|schema:hasVariant| Variant[Variant]
  Leaf["14 Leaf Categories (e.g. TShirt, ShortSleeveTop)"] -->|rdfs:subClassOf| Mid["6 Superclasses (Top, Bottoms, Outerwear, Accessory, Underwear, Footwear)"]
  Mid -->|rdfs:subClassOf| Style
  View -.->|showsStyle: inferred| Style
```

```mermaid
flowchart TD
  Source[Workbooks and adopted tour] --> ETL[Normalize to English, resolve IDs, validate]
  Model[Ontology and source priority] --> ETL
  ETL --> KG[English NetworkX MultiDiGraph + RDF graph.nt]
  ETL --> Chunks[English source-record text chunks]
  Query["EN / ZH Question"] --> Align[Cross-lingual ontology & entity alignment]
  Align --> Paths[Relation and class traversal on English KG]
  Chunks --> Vector[TF–IDF cosine search]
  Paths --> Gen[Shared evidence-grounded answer generator]
  Vector --> Gen
  KG --> ML[Degree / Betweenness / Components / Communities]
```

**建模選擇與設計理由。**
- **為何拆分 `Style` 與 `Variant`（互斥類別）：** 實體賣場以「款式」分配陳列位置與價格，而購物車與庫存則精細到「色碼 × 尺碼」SKU；拆成 `Style ⊑ schema:ProductGroup` 與 `Variant ⊑ schema:Product`（`owl:disjointWith`）能避免陳列關係在 603 個 SKU 上重複膨脹，也能誠實區分「款式層級可見性」與「單一 SKU 庫存」。
- **為何拆分 `CameraView` 與 `DisplayPosition`：** 一個全景鏡位可拍到多個陳列位置，一個陳列位置也可出現在多個鏡位中；將空間階層（`DisplayPosition → Zone → Floor`，均對齊 `schema:Place`）與觀測視角（`CameraView`）解耦後，即可透過屬性鏈 `showsStyle` 自動推導鏡位與款式的可見關聯。
- **為何採「全英文資料＋中文跨語言推理」：** 圖譜 IRI 與三元組（`graph.nt`、`graph.json`、`results.json`）維持 100% 英文，符合 EMI 展示與語意網無編碼亂碼的規範；同時透過中文詞彙對齊層（如 `短袖POLO衫 → style/QU-M-SS-001`、`粉紅色 → "Pink"`、`上衣 → class/Top`），保留以中文提問並在英文知識圖譜上完成多跳推理的能力。
- **重用與新增對照：** 重用 Schema.org 的 `ProductGroup`、`Product`、`Place`、`containedInPlace`、`hasVariant`、`name`、`identifier`、`color`、`size`；新增賣場陳列與全景專有詞彙 `displays`、`displayedAt`、`showsPosition`、`shownBy`、`showsStyle`、`priceTWD`。

| 屬性名稱 | 類型 | Domain | Range / 型別 | 來源與規則 |
| --- | --- | --- | --- | --- |
| `qu:displays` / `qu:displayedAt` | ObjectProperty | `DisplayPosition` ↔ `Style` | `Style` ↔ `DisplayPosition` | 新增；`owl:inverseOf` |
| `qu:showsPosition` / `qu:shownBy` | ObjectProperty | `CameraView` ↔ `DisplayPosition` | `DisplayPosition` ↔ `CameraView` | 新增；`owl:inverseOf` |
| `qu:showsStyle` | ObjectProperty | `CameraView` | `Style` | 新增；`owl:propertyChainAxiom (showsPosition displays)` |
| `qu:inZone` / `qu:onFloor` | ObjectProperty | `DisplayPosition` / `Zone` | `Zone` / `Floor` | 新增；`rdfs:subPropertyOf schema:containedInPlace` |
| `schema:hasVariant` | ObjectProperty | `schema:ProductGroup` (`Style`) | `schema:Product` (`Variant`) | 重用 Schema.org |
| `qu:priceTWD` | DatatypeProperty | `Style` | `xsd:integer` | 新增 |
| `schema:name` | DatatypeProperty | `owl:Thing` | `xsd:string` | 重用 Schema.org（存英文標準名稱） |
| `schema:identifier` | DatatypeProperty | `Style ∪ Variant ∪ CameraView` | `xsd:string` | 重用 Schema.org |
| `schema:color` / `schema:size` | DatatypeProperty | `Style ∪ Variant` | `xsd:string` | 重用 Schema.org（英文色名；尺寸容納 `M`、`28`、`25.5CM`） |

[Schema.org ProductGroup](https://schema.org/ProductGroup) · [Schema.org Place](https://schema.org/Place)

**規則與推理。** [ontology.ttl](ontology.ttl) 以 OWL 與 SHACL 定義四類規則約束，並於 `qu_kg.py` 建圖階段以 Python 規則落實檢查與物化：(1) `Variant owl:disjointWith Style`；(2) SHACL 基數約束：每個 `DisplayPosition` 恰陳列 1 款 `Style` 與屬於 1 個 `Zone`，每個 `Variant` 恰屬於 1 款 `Style` 且具有唯一色碼尺寸組合；(3) 反向關係推論：`displays` ⇄ `displayedAt`、`showsPosition` ⇄ `shownBy`；(4) 屬性鏈推論：`camera showsPosition position ∧ position displays style ⇒ camera showsStyle style`（例如 `1F-11 → 29 → QU-M-SS-001` 推導出 `1F-11 showsStyle QU-M-SS-001`）。查詢上位類（如英文 `tops` 或中文「上衣」）時，皆映射到 `class/Top` 並沿 `rdfs:subClassOf` 階層推理納入 `TShirt`、`ShortSleeveTop` 等 5 個子類。

下列範例查出 1F-11 可見的上衣，使用和 GraphRAG 相同的 `showsPosition`、`displays`、`type` 及 `subClassOf` 路徑。`ancestors` 使用 NetworkX 沿子類邊找出上位類別。

```sh
PYTHONPATH=backend backend/.venv/bin/python - <<'PY'
from qu_kg import Graph, ancestors

graph = Graph.load()
for position in graph.objects("view/1F-11", "showsPosition"):
    style = graph.one(position, "displays")
    category = graph.one(style, "type")
    if "class/Top" in ancestors(graph, category):
        print(position, graph.one(style, "name"), category)
PY
```

輸出為位置 `29` 的 `Short-Sleeve Polo Shirt` 與位置 `30` 的 `Short-Sleeve Henley`，兩者都經由 `class/category/ShortSleeveTop` 找到上位類別 `class/Top`。

## 五題檢索比較

傳統 RAG 用 680 個全英文來源記錄文字片段，以詞項建立 TF–IDF 向量，取餘弦相似度前 3。GraphRAG 依款號、商品名稱（英文或中文別名）或鏡位定位起點，在全英文圖譜上走有型別的關係查詢，取回可達的相關來源片段。兩者共用同一個問題解析器及以證據產生答案的規則式模板，皆以相同 5 題英文問題進行公平對照（中文提問亦可透過 `qu_kg.py ask` 或 `/tour` 直接以中文完成跨語言推理）。

| 問題 | 傳統 RAG | GraphRAG | 判定和原因 |
| --- | --- | --- | --- |
| What is the price of Straight-Leg Jeans (QU-M-PT-001)? | Straight-Leg Jeans NT$990 | Straight-Leg Jeans NT$990 | 平手。單一 Style 文字片段即包含品名與價格。 |
| What colors are available for QU-M-JK-003? | The retrieved evidence does not confirm the colors. | Casual Denim Jacket: Blue, Dark Blue, Light Blue, Black. | GraphRAG 勝。603 筆 SKU 片段稀釋 Style 片段，前 3 筆皆為單一藍色 SKU；圖譜直接讀取 `style/QU-M-JK-003` 的 `schema:color`。 |
| Where is the Short-Sleeve Polo Shirt displayed, and which camera views show it? | Display positions & camera views unconfirmed | Display positions: 29, 33. Camera views: 1F-11, 1F-14. | GraphRAG 勝。透過 `displayedAt → shownBy` 跨表串接原本分散的記錄。 |
| What is the SKU for the pink Short-Sleeve Polo Shirt in size M, and which camera views show it? | SKU, display positions & camera views unconfirmed | SKU QU-M-SS-001-PK-M. Display positions: 29, 33. Camera views: 1F-11, 1F-14. | GraphRAG 勝。從 `style/QU-M-SS-001` 分支走 `hasVariant` 找 `Pink`/`M` SKU，同時走 `displayedAt → shownBy` 查鏡位。 |
| Which tops are visible from camera view 1F-10? | No matching styles are visible from 1F-10. | Visible from 1F-10 — Relaxed-Fit Pocket T-Shirt (position 26). | GraphRAG 勝。需走 `view/1F-10 → position/26 → style/QU-M-TS-002`，再沿 `TShirt ⊑ Top` 類別階層判定上衣。 |

## 圖機器學習與圖分析結果

使用 NetworkX 在全英文知識圖譜上執行四項互補的圖分析（完整結果見 `backend/output/results.json` 的 `analytics` 與 `graph_ml`，或執行 `qu_kg.py analytics`）：

1. **程度中心性（`nx.degree_centrality`，32 Styles × 33 DisplayPositions 無向二分圖）：** `Short-Sleeve Polo Shirt`（`QU-M-SS-001`）是唯一連到兩處陳列位置的款式（位置 29 `MainTable` 與位置 33 `SmallIslandSouth`，`degree = 2`，`centrality = 0.03125`），其餘 31 款皆為 1 處（`0.015625`）。跨區陳列調整時必須同步核對兩處。進一步比對衍生邊 `showsStyle` 的獨立鏡位曝光數發現，由於 `1F-14`（`In Front of Checkout`）同時涵蓋位置 29 與 33，POLO 衫的獨立鏡位覆蓋數仍為 2（`1F-11`、`1F-14`），與僅佔 1 處位置的 `Short-Sleeve Henley`（位置 30）、`Athletic Shorts`（位置 28）與 `Relaxed-Fit Pocket T-Shirt`（位置 26）並列——顯示第二處陳列的效果是強化結帳前重複曝光，而非開拓新鏡位覆蓋。
2. **連通分量分析（`nx.connected_components`，87 節點、103 邊之空間陳列圖 `CameraView–DisplayPosition–Style–Zone`）：** 全場視覺—陳列圖分裂為 **3 個互無視野重疊的連通分量**：主幹區塊（69 節點、9 鏡位、7 區域）、**後牆孤島**（11 節點：`1F-1`/`1F-2` 與 `BackWall` 的長褲與配件）、以及**鞋區孤島**（7 節點：僅由 `1F-8` 連結 `SmallIslandEastNorth`／`SmallIslandWestNorth` 兩款鞋）。在 VR 導覽中，這兩個孤島與主幹零視野重疊，較容易成為顧客遺漏的盲區。
3. **介數中心性（`nx.betweenness_centrality`，87 節點空間陳列圖）：** 全場視覺路徑樞紐集中在 `zone/Island1`（`0.3174`）與通道鏡位 `view/1F-3`、`view/1F-4`（各 `0.3105`）；更重要的是 `view/1F-10`（`West Side of Main Table`，`0.2553`）與 `position/26`（`Display Position 26`，`0.2520`）構成 `MainTable`/`SmallIslandSouth` 通往 `LeftWall`/`Island1–3`/`RightWall` 的**唯一視覺橋樑**，調整該鏡位或位置會直接切斷主幹區塊的視野連通性。
4. **社群偵測（`nx.community.greedy_modularity_communities`）：** 在空間陳列圖上識別出 **7 個高模組度社群（Modularity = 0.7705）**，揭示「空間動線搭配群組」與「商品分類樹（Taxonomy）」的結構差異——例如 C1（`MainTable`＋`SmallIslandSouth`，19 節點）自然聚合成 `TShirt`＋`ShortSleeveTop`＋`Shorts` 的夏季休閒套裝群，C2（`RightWall`，`1F-6`，14 節點）聚合成 `BaseLayer`＋`BoxerBriefs`＋`Socks` 的貼身補貨群，C3／C4（`Island1–3`）則串起 `Shirt`＋`SuitTrousers`＋`Blazer`＋`Jacket` 的正裝與換季帶，呈現單看原始 Excel 表格無法直接察覺的跨品類陳列結構。

**限制與未來工作。** 以上分析反映單一示範配置快照的空間與視野拓撲，並未包含真實客流軌跡、商品銷量或即時庫存，因此高中心性或高曝光不等同於高轉化率。未來工作可：(1) 引入即時庫存與位置—SKU 實物對應，區分缺貨與現場缺色；(2) 納入多期陳列快照追蹤換季重排對視覺孤島的影響；(3) 結合 VR 導覽點擊紀錄進行連結預測（Link Prediction）以推薦跨區搭配商品。

## EMI 展示準備

- 先用簡報交代品名、SKU 和展示位置三種識別層次，再用粉紅 M 號 POLO 問題說明兩條查詢分支。
- 口頭結論可說 “The graph joins a SKU lookup to style-level display evidence. The pink medium SKU exists in the catalog, and the style is visible from 1F-11 and 1F-14.”
- 團隊姓名、實際分工及正式上台時間待組員確認。資料範圍是 1F 男裝與示範 SKU。

## 簡報與影片

英文簡報及展示影片保存在製作用工作區的 `期末專案成果/`。
