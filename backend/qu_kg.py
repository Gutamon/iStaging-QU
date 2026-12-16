"""Build and query the QU 1F menswear knowledge graph."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from math import log, sqrt
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unicodedata
from urllib.parse import quote

import networkx as nx

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "backend" / "output"
GRAPH_FILE = OUT / "graph.json"
QU = "https://example.org/qu-1f/"
SCHEMA = "https://schema.org/"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
XSD = "http://www.w3.org/2001/XMLSchema#"
GUIDE = "READ/QU 賣場互動導覽.html"
POSITIONS = "全景圖/採用/1F產品位置對照.csv"
MEN = "男裝清單.xlsx"
SKU = "SKU資料庫.xlsx"
STORE_WORKBOOK = "QU 1F 賣場資料.xlsx"
STORE_HEADER_ROW = 8
EN_CATEGORIES = {
    "Bottoms": "bottoms", "Top": "tops", "Outerwear": "outerwear",
    "Accessory": "accessories", "Underwear": "underwear", "Footwear": "footwear",
    "長褲": "trousers", "西裝褲": "suit trousers", "短褲": "shorts", "T恤": "t-shirts",
    "短袖": "short-sleeve tops", "長袖": "long-sleeve tops", "襯衫": "shirts",
    "內衣": "base layers", "外套": "jackets", "西裝外套": "blazers", "配件": "accessories",
    "襪": "socks", "內褲": "boxer briefs", "鞋": "shoes",
}
CATEGORIES = {
    "長褲": "Bottoms", "西裝褲": "Bottoms", "短褲": "Bottoms",
    "T恤": "Top", "短袖": "Top", "長袖": "Top", "襯衫": "Top", "內衣": "Top",
    "外套": "Outerwear", "西裝外套": "Outerwear",
    "配件": "Accessory", "襪": "Accessory", "內褲": "Underwear", "鞋": "Footwear",
}
CATEGORY_QUERIES = {name: "class/category/" + name for name in CATEGORIES}
CATEGORY_QUERIES.update(上衣="class/Top", 外套="class/Outerwear", 一般外套="class/category/外套")
ZH_CATEGORY_ALIASES = {
    "衣服": "上衣", "襪子": "襪", "鞋子": "鞋", "褲子": "褲裝", "夾克": "外套",
}
EN_CATEGORY_ALIASES = {
    "pants": "class/Bottoms", "short sleeve shirts": CATEGORY_QUERIES["短袖"],
    "long sleeve shirts": CATEGORY_QUERIES["長袖"],
    "sneakers": CATEGORY_QUERIES["鞋"], "boxers": CATEGORY_QUERIES["內褲"],
    "tee": CATEGORY_QUERIES["T恤"],
}
QUESTIONS = [
    "QU-M-PT-001 的價格是多少？",
    "QU-M-JK-003 有哪些配色？",
    "短袖POLO衫在哪些陳列位置與鏡位？",
    "粉紅色 M 號短袖POLO衫的 SKU 是什麼？可在哪些鏡位看見？",
    "鏡位 1F-10 可看到哪些上衣？",
]


def norm(value):
    return unicodedata.normalize("NFKC", str(value)).strip()


def key(value):
    return re.sub(r"\s+", "", norm(value)).casefold()


def positions(value):
    return [int(item.strip()) for item in re.split("[,、/]", norm(value))]


def workbook_rows(filename, sheet, header):
    from openpyxl import load_workbook

    workbook = load_workbook(ROOT / filename, read_only=True, data_only=True)
    try:
        rows = workbook[sheet].values
        for _ in range(header - 1):
            next(rows)
        headers = [norm(cell) for cell in next(rows)]
        for number, row in enumerate(rows, header + 1):
            yield number, dict(zip(headers, row))
    finally:
        workbook.close()


def load_labels():
    products = {}
    chinese_names, english_names = set(), set()
    for _, row in workbook_rows(STORE_WORKBOOK, "款式", STORE_HEADER_ROW):
        code = norm(row["款號"] or "").upper()
        zh = norm(row["商品名稱"] or "")
        en = norm(row["英文品名"] or "")
        if not all((code, zh, en)) or code in products or key(zh) in chinese_names or key(en) in english_names:
            raise ValueError(f"Missing or duplicate bilingual product name: {code}")
        products[code] = (zh, en)
        chinese_names.add(key(zh))
        english_names.add(key(en))
    colors = {}
    chinese_colors, english_colors = set(), set()
    for _, row in workbook_rows(STORE_WORKBOOK, "顏色", STORE_HEADER_ROW):
        code = norm(row["顏色代碼"] or "").upper()
        zh, en = (norm(row[column] or "") for column in ("中文顏色", "英文顏色"))
        if not all((code, zh, en)) or code in colors or zh in chinese_colors or key(en) in english_colors:
            raise ValueError(f"Missing or duplicate bilingual color: {zh}")
        colors[code] = (zh, en)
        chinese_colors.add(zh)
        english_colors.add(key(en))
    return products, colors


class Graph:
    def __init__(self, network):
        self.network = network
        self.hierarchy = nx.subgraph_view(network, filter_edge=self.is_subclass_edge)

    @staticmethod
    def is_subclass_edge(subject, target, relation):
        return relation == "subClassOf"

    @classmethod
    def load(cls):
        snapshot = json.loads(GRAPH_FILE.read_text(encoding="utf-8"))
        return cls(nx.node_link_graph(snapshot, edges="edges"))

    def put(self, subject, relation, target, source, kind="iri"):
        if kind == "iri":
            if not self.network.has_edge(subject, target, key=relation):
                self.network.add_edge(subject, target, key=relation, provenance=source)
        else:
            if subject not in self.network:
                self.network.add_node(subject)
            properties = self.network.nodes[subject].setdefault("properties", {})
            properties.setdefault(relation, {}).setdefault(str(target), dict(kind=kind, source=source))

    def objects(self, subject, relation):
        if subject not in self.network:
            return []
        neighbors = self.network.succ[subject]
        properties = self.network.nodes[subject].get("properties", {})
        return sorted([target for target, edges in neighbors.items() if relation in edges]
                      + list(properties.get(relation, {})))

    def subjects(self, relation, target):
        if target not in self.network:
            return []
        return sorted(subject for subject, edges in self.network.pred[target].items() if relation in edges)

    def triples(self):
        for subject, target, relation, data in self.network.edges(keys=True, data=True):
            yield subject, relation, target, "iri", data["provenance"]
        for subject, node in self.network.nodes(data=True):
            for relation, values in node.get("properties", {}).items():
                for target, data in values.items():
                    yield subject, relation, target, data["kind"], data["source"]

    def statement(self, subject, predicate, target):
        edge = self.network.get_edge_data(subject, target, key=predicate)
        if edge is None:
            data = self.network.nodes[subject]["properties"][predicate][target]
        else:
            data = dict(kind="iri", source=edge["provenance"])
        return dict(subject=subject, predicate=predicate, object=target, **data)

    def one(self, subject, relation):
        values = self.objects(subject, relation)
        if len(values) != 1:
            raise ValueError(f"Expected one {relation} for {subject}, got {values}")
        return values[0]


def build():
    graph = Graph(nx.MultiDiGraph())
    labels, colors_by_code = load_labels()
    color_names = dict(colors_by_code.values())
    put = graph.put
    zones = {}
    reference_slots = {}
    position_source = f"{STORE_WORKBOOK} / 陳列位置"
    for _, row in workbook_rows(STORE_WORKBOOK, "陳列位置", STORE_HEADER_ROW):
        slot = int(row["位置編號"])
        if slot in zones:
            raise ValueError(f"Duplicate location in {position_source}: {slot}")
        zones[slot] = norm(row["區域"])
        reference_slots[slot] = norm(row["款號"])

    if (ROOT / POSITIONS).is_file():
        with (ROOT / POSITIONS).open(encoding="utf-8-sig", newline="") as handle:
            legacy_slots = {int(row["位置"]): norm(row["款號"]) for row in csv.DictReader(handle)}
    else:
        legacy_slots = {}

    def node(identifier, class_name, label, source):
        put(identifier, "type", "class/" + class_name, source)
        put(identifier, "name", label, source, "text")

    def chunk(identifier, kind, body, data, source):
        graph.network.nodes[identifier]["chunk"] = dict(
            id=identifier, kind=kind, text=body, data=data, source=source)

    for cat, parent in CATEGORIES.items():
        put("class/category/" + cat, "subClassOf", "class/" + parent, "qu_kg.py / CATEGORIES")
    for parent in sorted(set(CATEGORIES.values())):
        put("class/" + parent, "subClassOf", "class/Style", "ontology.ttl")

    node("floor/1F", "Floor", "1F", MEN)
    style_rows = {}
    slot_rows = {}
    location_differences = []
    for row_number, row in workbook_rows(MEN, "工作表1", 1):
        if row["樓層"] != "1F" or row["性別"] != "男":
            continue
        source = f"{MEN} / 工作表1!A{row_number}:J{row_number}"
        code = norm(row["款號"])
        name, name_en = labels[code]
        category = norm(row["分類"])
        colors = [norm(token) for token in row["顏色"].split("、")]
        sizes = [norm(token) for token in row["尺寸"].split("、")]
        price = int(row["價格"])
        if code in style_rows:
            raise ValueError(f"Duplicate style {code}")
        style_rows[code] = (colors, sizes, int(row["SKU數"]), name)
        style = "style/" + code
        node(style, "category/" + category, name, source)
        put(style, "nameEn", name_en, f"{STORE_WORKBOOK} / 款式", "text")
        put(style, "identifier", code, source, "text")
        put(style, "priceTWD", price, source, "integer")
        for color in colors:
            put(style, "color", color, source, "text")
        for size in sizes:
            put(style, "size", size, source, "text")
        chunk(style, "style", f"{code} {name} {name_en} {EN_CATEGORIES[category]} {' '.join(color_names[c] for c in colors)} 分類 {category} 價格 NT$ {price} 配色 {' '.join(colors)} 尺寸 {' '.join(sizes)}",
              dict(code=code, name=name, name_en=name_en, category=category, price=price, colors=colors,
                   colors_en={c: color_names[c] for c in colors}, sizes=sizes), source)

        for slot in positions(row["賣場位置"]):
            if slot in slot_rows:
                raise ValueError(f"Multiple styles assigned to location {slot}")
            slot_rows[slot] = code
            if slot in legacy_slots and legacy_slots[slot] != code:
                location_differences.append(dict(slot=slot, menswear=code, csv=legacy_slots[slot]))
            if reference_slots.get(slot) != code:
                raise ValueError(f"Location {slot} does not match {position_source}: {code}")
            position = f"position/{slot:02}"
            zone = "zone/" + zones[slot]
            node(position, "DisplayPosition", f"陳列位置 {slot}", source)
            node(zone, "Zone", zones[slot], position_source)
            put(zone, "onFloor", "floor/1F", position_source)
            put(position, "inZone", zone, position_source)
            put(position, "displays", style, source)
            put(style, "displayedAt", position, "Derived · inverse of displays")
            chunk(position, "position", f"陳列位置 {slot} {zones[slot]} 商品款號 {code}",
                  dict(slot=slot, code=code), source)
    if set(slot_rows) != set(zones):
        raise ValueError("Location coverage mismatch")

    variant_specs = defaultdict(dict)
    excluded_sku_rows = 0
    seen_skus = set()
    for row_number, row in workbook_rows(SKU, "SKU明細", 7):
        if not row["SKU"]:
            continue
        code = norm(row["款號"])
        if code not in style_rows or row["樓層"] != "1F" or row["性別"] != "男":
            excluded_sku_rows += 1
            continue
        source = f"{SKU} / SKU明細!A{row_number}:K{row_number}"
        sku = norm(row["SKU"])
        color = norm(row["顏色"])
        size = norm(row["尺寸"])
        if sku in seen_skus or (color, size) in variant_specs[code]:
            raise ValueError(f"Duplicate variant at {source}: {sku}")
        seen_skus.add(sku)
        variant_specs[code][color, size] = sku
        variant = "variant/" + sku
        node(variant, "Variant", sku, source)
        put(variant, "identifier", sku, source, "text")
        put(variant, "color", color, source, "text")
        put(variant, "size", size, source, "text")
        put("style/" + code, "hasVariant", variant, source)
        chunk(variant, "variant", f"商品款號 {code} 色碼 {norm(row['色碼'])} 顏色 {color} 尺寸 {size} SKU {sku} {color_names[color]}",
              dict(code=code, color=color, size=size, sku=sku), source)
    for code, (colors, sizes, count, _) in style_rows.items():
        expected = {(color, size) for color in colors for size in sizes}
        observed = set(variant_specs[code])
        if expected != observed or count != len(observed):
            raise ValueError(f"{code}: expected {count}; missing {expected-observed}; extra {observed-expected}")

    # The adopted guide already consolidates the camera references and images.
    guide_text = (ROOT / GUIDE).read_text(encoding="utf-8")
    scene_data = json.loads(re.search(r'<script[^>]+id="data"[^>]*>(.*?)</script>',
                                      guide_text, re.DOTALL).group(1))
    cameras = set()
    for view in scene_data["views"]:
        code = view["code"]
        # The archived guide still includes retired tour views.
        if code in {"1F-9", "1F-12"}:
            continue
        camera = "view/" + code
        source = f"{GUIDE} / data.views[{code}]"
        slots = view["positions"]
        if code in cameras or len(set(slots)) != len(slots) or set(slots) - set(slot_rows):
            raise ValueError(f"Invalid camera or locations in {code}")
        cameras.add(code)
        node(camera, "CameraView", view["name"], source)
        put(camera, "identifier", code, source, "text")
        for slot in slots:
            position = f"position/{slot:02}"
            put(camera, "showsPosition", position, source)
            put(position, "shownBy", camera, "Derived · inverse of showsPosition")
            put(camera, "showsStyle", graph.one(position, "displays"), "Derived · showsPosition → displays")
        chunk(camera, "view", f"鏡位 {code} {view['name']} 可見陳列位置 {' '.join(map(str, slots))}",
              dict(camera=code, slots=slots), source)
    return graph, excluded_sku_rows, location_differences


def read_chunks(graph):
    return {identifier: chunk for identifier, chunk in sorted(graph.network.nodes(data="chunk"))
            if chunk is not None}


def tokens(text):
    for token in re.findall(r"[a-z0-9]+(?:[-.][a-z0-9]+)*|[\u3400-\u9fff]+", norm(text).casefold()):
        if re.fullmatch(r"[\u3400-\u9fff]+", token):
            yield from token
            yield from (token[i:i+2] for i in range(len(token)-1))
        else:
            yield token


class TextRetriever:
    """Sparse TF–IDF cosine search over source-record text chunks."""
    def __init__(self, chunks):
        self.chunks = chunks
        terms = {doc: Counter(tokens(value["text"])) for doc, value in chunks.items()}
        frequencies = Counter(term for counts in terms.values() for term in counts)
        self.idf = {term: log((1 + len(chunks)) / (1 + count)) + 1
                    for term, count in frequencies.items()}
        self.vectors = {doc: self.vector(counts) for doc, counts in terms.items()}

    def vector(self, counts):
        weights = {term: (1 + log(count)) * self.idf[term]
                   for term, count in counts.items() if term in self.idf}
        length = sqrt(sum(weight ** 2 for weight in weights.values())) or 1
        return {term: weight / length for term, weight in weights.items()}

    def retrieve(self, text, limit):
        query = self.vector(Counter(tokens(text)))
        scores = [(sum(weight * vector.get(term, 0) for term, weight in query.items()), doc)
                  for doc, vector in self.vectors.items()]
        ranked = sorted(scores, key=lambda item: (-item[0], item[1]))
        return [self.chunks[doc] for score, doc in ranked[:limit] if score > 0]


def ancestors(graph, class_id):
    return {class_id} | nx.descendants(graph.hierarchy, class_id)


def english_phrase(alias, words):
    parts = re.findall(r"[a-z0-9]+", alias.casefold())
    last = parts.pop()
    # Allow either number for catalog names such as Polo Shirt and Crew Socks.
    if last.endswith("ies"):
        parts.append(re.escape(last[:-3]) + "(?:y|ies)")
    else:
        if last.endswith("s") and not last.endswith("ss"):
            last = last[:-1]
        parts.append(re.escape(last) + "s?")
    return re.search(r"(?<![a-z0-9])" + r"[\s\-‐‑–—]+".join(parts) + r"(?![a-z0-9])", words)


def match_category(text, words, english):
    zh = dict(CATEGORY_QUERIES, 褲裝="class/Bottoms", 服飾配件="class/Accessory")
    zh.update({alias: zh[name] for alias, name in ZH_CATEGORY_ALIASES.items()})
    en = {EN_CATEGORIES[name]: target for name, target in CATEGORY_QUERIES.items()
          if name not in ("上衣", "一般外套")}
    en.update({EN_CATEGORIES[parent]: "class/" + parent for parent in CATEGORIES.values()})
    en.update(EN_CATEGORY_ALIASES, jackets="class/Outerwear")
    candidates = [(len(key(alias)), target) for alias, target in zh.items() if key(alias) in text]
    candidates.extend((len(key(alias)), target) for alias, target in en.items() if english_phrase(alias, words))
    match = max(candidates, key=lambda candidate: candidate[0], default=None)
    if match is None:
        return None
    length, target = match
    label = target.rsplit("/", 1)[1]
    if english:
        label = EN_CATEGORIES[label]
    else:
        label = {"Top": "上衣", "Bottoms": "褲子", "Outerwear": "外套", "Accessory": "配件",
                 "Underwear": "內褲", "Footwear": "鞋子", "襪": "襪子", "鞋": "鞋子"}.get(label, label)
    return length, dict(category=label, class_id=target)


def style_matches(text, words, chunks, category_length):
    names = [(row["data"]["code"], row["data"]) for row in chunks.values() if row["kind"] == "style"]
    codes = {code for code, _ in names if code.casefold() in words}
    if codes:
        return codes

    matched = [(len(key(row["name"])), code) for code, row in names if key(row["name"]) in text]
    matched.extend((len(key(row["name_en"])), code) for code, row in names
                   if english_phrase(row["name_en"], words))
    if not matched:
        for code, row in names:
            alias = key(row["name"])
            variants = {alias[:i] + alias[i + 1:] for i in range(len(alias))}
            variants.update(alias[:i] + alias[i + 2:] for i in range(2, len(alias) - 3))
            # A product name can also be referred to by its distinguishing phrase.
            variants.update(alias[start:end] for start in range(len(alias))
                            for end in range(start + 3, len(alias) + 1))
            if "polo" in alias:
                variants.add("polo衫")
                if english_phrase("polo", words):
                    matched.append((4, code))
            matched.extend((len(part), code) for part in variants
                           if len(part) >= 3 and len(part) > category_length and part in text)
            english_parts = re.findall(r"[a-z0-9]+", row["name_en"].casefold())
            for start in range(len(english_parts) - 1):
                for end in range(start + 2, len(english_parts) + 1):
                    part = " ".join(english_parts[start:end])
                    score = len(key(part))
                    if score > category_length and english_phrase(part, words):
                        matched.append((score, code))
    best = max((score for score, _ in matched), default=0)
    return {code for score, code in matched if score == best}


def match_color(text, words, colors, *, allow_short=False):
    aliases = [(color, key(color), True) for color in colors]
    aliases.extend((color, alias, False) for color, alias in colors.items())
    if allow_short:
        aliases.extend((color, key(color.removesuffix("色")), True) for color in colors)
    if "粉紅" in colors:
        aliases.extend(("粉紅", alias, True) for alias in ("粉紅色", "粉色"))
    if "深藍" in colors:
        aliases.append(("深藍", "navy", False))
    return next((color for color, alias, chinese in sorted(aliases, key=lambda row: -len(row[1]))
                 if (alias in text if chinese else english_phrase(alias, words))), None)


def parse_question(text, chunks, *, english=None):
    words = norm(text).casefold().replace("’", "'")
    if english is None:
        english = not re.search(r"[\u3400-\u9fff]", words)
    text = key(words)

    def query(**fields):
        return dict(fields, english=english)

    def error(zh, en):
        return ValueError(en if english else zh)

    if any(scope in text for scope in ("二樓", "2樓", "女裝")) or re.search(
            r"(?<![a-z0-9])2f(?![a-z0-9])|\b(?:women(?:'s|swear)?|second floor|2nd floor)\b", words):
        raise error("目前圖譜涵蓋 1F 男裝區。", "The graph covers 1F menswear.")
    cameras = tuple(dict.fromkeys(f"1F-{number}" for number in re.findall(
        r"(?<![a-z0-9])1f\s*[-－]?\s*0*([1-9][0-9]*)(?![0-9])", words)))
    if any("view/" + camera not in chunks for camera in cameras):
        raise error("此鏡位目前無法使用，請選擇其他鏡位。", "This view is unavailable. Please choose another view.")
    category_length, category = match_category(text, words, english) or (0, {})
    catalog_colors = {color: name for chunk in chunks.values() if chunk["kind"] == "style"
                      for color, name in chunk["data"]["colors_en"].items()}
    color = match_color(text, words, catalog_colors)
    highest = re.search(r"最貴|最高價|(?:價格|價錢|售價)最高", text) or re.search(
        r"\b(?:most expensive|priciest|highest[- ]priced|highest price|costs? the most)\b", words)
    lowest = re.search(r"最便宜|最低價|(?:價格|價錢|售價)最低", text) or re.search(
        r"\b(?:least expensive|cheapest|lowest[- ]priced|lowest price|costs? the least)\b", words)
    if highest or lowest:
        if highest and lowest:
            raise error("請分開詢問最貴與最便宜的商品。", "Ask about the highest and lowest prices separately.")
        if len(cameras) > 1:
            raise error("比價請指定一個鏡位。", "Specify one camera view for this price comparison.")
        scope = {"camera": cameras[0]} if cameras else {}
        return query(intent="price_extreme", highest=bool(highest), **category, **scope)
    amount = r"([0-9]+(?:,[0-9]{3})*)(?![0-9,.])"
    ceiling = re.search(
        r"(?:低於|少於|不到|未滿|\b(?:under|below|less than)\s+)(?:\s*(?:nt\s*)?\$?\s*)" + amount, words)
    inclusive = re.search(amount + r"\s*(?:元|塊)?\s*(?:以下|以內)", words)
    if ceiling or inclusive:
        color_filter = dict(color=color, color_en=catalog_colors[color]) if color else {}
        return query(intent="price_limit", limit=int((ceiling or inclusive)[1].replace(",", "")),
                     inclusive=not ceiling, **category, **color_filter)
    variant = "sku" in text or any(term in text for term in ("貨號", "商品編號", "商品代碼"))
    price = (any(term in text for term in ("價格", "多少錢", "幾錢", "幾塊", "多少元", "售價", "怎麼賣", "賣多少"))
             or re.search(r"多少[?？。！!]*$|\b(price|cost|how much)\b", words))
    colors = (any(term in text for term in ("配色", "顏色", "什麼色", "哪些色", "哪幾色", "幾種色", "有幾色"))
              or re.search(r"\bcolou?rs?\b|\bcolorways?\b", words))
    location = (any(term in text for term in ("位置", "鏡位", "哪裡", "哪兒", "哪邊", "在哪", "放哪", "擺哪",
                                              "哪找", "哪個貨架", "哪一區", "哪區", "什麼地方", "哪有", "哪買"))
                or re.search(r"\b(where|find|look(?:ing)? for|display(?:ed)?|locations?|positions?|views?|cameras?|which (?:aisle|shelf))\b", words))
    matches = style_matches(text, words, chunks, category_length)
    if color and len(matches) <= 1 and not (variant or price or colors or cameras) and (
            category or matches or location or re.search(
                r"有|哪些|哪幾|品項|商品|款式|\b(?:products?|items?|styles?|anything|have|show|list|what|which)\b",
                words)):
        size_match = re.search(r"\bsize\s+([a-z0-9.]+)|\b([a-z0-9.]+)\s*(?:號|碼|\bsize\b)", words)
        size = next(group for group in size_match.groups() if group is not None).upper() if size_match else None
        scope = dict(code=next(iter(matches))) if matches else category
        return query(intent="color_styles", color=color, color_en=catalog_colors[color],
                     size=size, locate=location, **scope)
    if cameras and not (variant or price or colors) and (
            category or matches or re.search(r"商品|品項|款式|看[得見到]|\b(?:products?|items?|styles?|visible)\b", words)):
        if len(cameras) > 1 and not re.search(r"都|共同|皆|\bboth\b|\bcommon\b", words):
            raise error("請說明是否要找各鏡位都看得到的商品。", "Specify whether the styles must be visible from all listed views.")
        scope = dict(code=next(iter(matches))) if len(matches) == 1 else category
        color_filter = dict(color=color, color_en=catalog_colors[color]) if color else {}
        return query(intent="camera_styles", cameras=cameras, **scope, **color_filter)
    if not matches:
        if category:
            if variant or price or colors:
                raise error("請提供商品款式或款號，才能查詢價格、配色或 SKU。",
                            "Enter a product name or style code to check its price, colors, or SKU.")
            if cameras:
                raise error("可以查這個品類在哪些鏡位，或查指定鏡位有哪些上衣。",
                            "Ask which views show this category, or which tops are visible in a specific view.")
            return query(intent="category_location" if location else "category", **category)
        raise error("我沒有找到對應的商品。可以試試商品名、款號或品類，例如「外套有哪幾種？」。",
                    "Enter a style code, full product name, or category, such as 'List all jackets on 1F.'")
    if len(matches) > 1:
        field = "name_en" if english else "name"
        choices = [f"{chunks['style/' + code]['data'][field]} ({code})" for code in sorted(matches)]
        raise error("有幾款符合，你想查哪一款？「" + "」、「".join(choices) + "」",
                    "Which style do you mean? " + ", ".join(choices))
    code = next(iter(matches))
    style = chunks["style/" + code]["data"]
    if variant:
        english_colors = style["colors_en"]
        color = match_color(text, words, english_colors, allow_short=True)
        size_text = re.sub(r"(?<=\d)\s+(?=cm\b)", "", words)
        size_text = size_text.replace(code.casefold(), "")
        size = next((size for size in sorted(style["sizes"], key=len, reverse=True)
                     if re.search(r"(?<![a-z0-9.])" + re.escape(size.casefold()) +
                                  r"(?![a-z0-9.])", size_text)), None)
        if not color or not size:
            raise error("SKU 查詢需要此款清單內的一個顏色和尺寸。",
                        "A SKU query needs one available color and size for this style.")
        return query(intent="variant", code=code, color=color, size=size, color_en=english_colors[color])
    if price:
        return query(intent="price", code=code)
    if colors:
        return query(intent="colors", code=code)
    if location:
        return query(intent="location", code=code)
    raise error("支援的查詢為價格、顏色、陳列位置／鏡位、指定顏色尺寸 SKU，以及鏡位內上衣。",
                "Ask about price, colors, display positions, camera views, or a SKU by color and size.")


def retrieve_graph(graph, chunks, query):
    ids = set()
    paths = []

    def add_views(style, path):
        for position in graph.objects(style, "displayedAt"):
            ids.add(position)
            cameras = graph.objects(position, "shownBy")
            ids.update(cameras)
            paths.extend(f"{path} → {position} → {camera}" for camera in cameras)

    if query["intent"] in ("color_styles", "camera_styles"):
        cameras = ["view/" + code for code in query.get("cameras", ())]
        for style, chunk in chunks.items():
            if chunk["kind"] != "style":
                continue
            if "color" in query and query["color"] not in graph.objects(style, "color"):
                continue
            if query.get("code") and style != "style/" + query["code"]:
                continue
            if "class_id" in query and query["class_id"] not in ancestors(graph, graph.one(style, "type")):
                continue
            if any(style not in graph.objects(camera, "showsStyle") for camera in cameras):
                continue
            if query.get("size"):
                variants = [variant for variant in graph.objects(style, "hasVariant")
                            if (graph.one(variant, "color"), graph.one(variant, "size")) ==
                            (query["color"], query["size"])]
                if not variants:
                    continue
                ids.update(variants)
            ids.add(style)
            if "color" in query:
                paths.append(f"{style} → color/{query['color_en'] if query['english'] else query['color']}")
            if query.get("locate"):
                add_views(style, style)
            for camera in cameras:
                ids.add(camera)
                for position in graph.objects(camera, "showsPosition"):
                    if graph.one(position, "displays") == style:
                        ids.add(position)
                        paths.append(f"{camera} → {position} → {style}")
    elif query["intent"] == "price_extreme":
        styles = [chunk["data"] for chunk in chunks.values() if chunk["kind"] == "style"]
        if "class_id" in query:
            styles = category_styles(query, styles)
        if "camera" in query:
            camera = "view/" + query["camera"]
            slots = graph.objects(camera, "showsPosition")
            visible = {graph.one(position, "displays") for position in slots}
            styles = [doc for doc in styles if "style/" + doc["code"] in visible]
            if styles:
                ids.add(camera)
                ids.update(slots)
        for doc in styles:
            style = "style/" + doc["code"]
            ids.add(style)
            paths.append(f"{style} → price/NT${doc['price']:,}")
    elif query["intent"] == "price_limit":
        styles = [chunk["data"] for chunk in chunks.values() if chunk["kind"] == "style"]
        if "class_id" in query:
            styles = category_styles(query, styles)
        for doc in styles:
            price = doc["price"]
            if "color" in query and query["color"] not in graph.objects("style/" + doc["code"], "color"):
                continue
            if price < query["limit"] or (query["inclusive"] and price == query["limit"]):
                style = "style/" + doc["code"]
                ids.add(style)
                paths.append(f"{style} → price/NT${price:,}")
    elif query["intent"] in ("category", "category_location"):
        for style, chunk in chunks.items():
            if chunk["kind"] != "style":
                continue
            category = graph.one(style, "type")
            if query["class_id"] in ancestors(graph, category):
                ids.add(style)
                path = f"{style} → {category}"
                if category != query["class_id"]:
                    path += f" ⊑ {query['class_id']}"
                if query["intent"] == "category_location":
                    add_views(style, f"{query['class_id']} → {style}")
                else:
                    paths.append(path)
    elif query["intent"] == "tops":
        camera = "view/" + query["camera"]
        if camera in chunks:
            ids.add(camera)
        for position in graph.objects(camera, "showsPosition"):
            style = graph.one(position, "displays")
            category = graph.one(style, "type")
            if "class/Top" in ancestors(graph, category):
                ids.update((position, style))
                paths.append(f"{camera} → {position} → {style} → {category} ⊑ Top")
    else:
        style = "style/" + query["code"]
        ids.add(style)
        if query["intent"] in ("location", "variant"):
            add_views(style, style)
        if query["intent"] == "variant":
            for variant in graph.objects(style, "hasVariant"):
                if (graph.one(variant, "color"), graph.one(variant, "size")) == (query["color"], query["size"]):
                    ids.add(variant)
                    color_label = query['color_en'] if query['english'] else query['color']
                    paths.insert(0, f"{style} → {variant} [{color_label}, {query['size']}]")
    return [chunks[doc] for doc in sorted(ids)], paths


def rdf_proof(graph, evidence, query):
    """Explain the retrieved answer with stored triples and the rules that connect them."""
    intent = query["intent"]
    positions = {chunk["id"] for chunk in evidence if chunk["kind"] == "position"}
    views = {chunk["id"] for chunk in evidence if chunk["kind"] == "view"}
    variants = [chunk for chunk in evidence if chunk["kind"] == "variant"]
    target_class = "class/Top" if intent == "tops" else query.get("class_id")
    proofs = []
    candidates = [chunk for chunk in evidence if chunk["kind"] == "style"]
    if intent == "price_extreme" and candidates:
        rank = -1 if query["highest"] else 1
        candidates.sort(key=lambda chunk: (rank * chunk["data"]["price"], chunk["id"]))
        extreme = candidates[0]["data"]["price"]
    for chunk in candidates:
        style = chunk["id"]
        data = chunk["data"]
        facts = {}
        steps = []

        def fact(subject, predicate, target):
            triple = (subject, predicate, target)
            if triple not in facts:
                facts[triple] = graph.statement(*triple)

        fact(style, "name", data["name"])
        if target_class:
            category = graph.one(style, "type")
            fact(style, "type", category)
            current = category
            while current != target_class:
                parent = next(parent for parent in graph.objects(current, "subClassOf")
                              if target_class in ancestors(graph, parent))
                fact(current, "subClassOf", parent)
                current = parent
            if category != target_class:
                steps.append(dict(rule="RDFS subclass inference",
                                  statement=dict(subject=style, predicate="type",
                                                 object=target_class, kind="iri")))

        if intent in ("price", "price_limit", "price_extreme"):
            fact(style, "priceTWD", str(data["price"]))
            if intent == "price_limit":
                operator = "≤" if query["inclusive"] else "<"
                steps.append(dict(rule="Numeric query filter",
                                  note=f"NT${data['price']:,} {operator} NT${query['limit']:,}"))
            if intent == "price_extreme":
                aggregation = "MAX" if query["highest"] else "MIN"
                operator = "=" if data["price"] == extreme else ("<" if query["highest"] else ">")
                steps.append(dict(rule=f"{aggregation}(qu:priceTWD) across {len(candidates)} eligible styles",
                                  note=f"NT${data['price']:,} {operator} NT${extreme:,}"))
        if intent == "colors":
            for color in graph.objects(style, "color"):
                fact(style, "color", color)
        if "color" in query and intent != "variant":
            fact(style, "color", query["color"])
            steps.append(dict(rule="Color filter", note=f"schema:color = {query['color_en']}"))
        if variants:
            style_variants = set(graph.objects(style, "hasVariant"))
            for variant in variants:
                identifier = variant["id"]
                if identifier not in style_variants:
                    continue
                fact(style, "hasVariant", identifier)
                for predicate in ("color", "size", "identifier"):
                    fact(identifier, predicate, graph.one(identifier, predicate))
                steps.append(dict(rule="SKU query filter",
                                  note=f"Color = {query['color_en']} · Size = {query['size']} · "
                                       f"SKU = {variant['data']['sku']}"))

        for position in graph.objects(style, "displayedAt"):
            if position not in positions:
                continue
            fact(position, "displays", style)
            if intent != "tops":
                steps.append(dict(rule="OWL inverse of qu:displays",
                                  statement=graph.statement(style, "displayedAt", position)))
            for camera in graph.objects(position, "shownBy"):
                if camera not in views:
                    continue
                fact(camera, "showsPosition", position)
                if intent != "tops":
                    steps.append(dict(rule="OWL inverse of qu:showsPosition",
                                      statement=graph.statement(position, "shownBy", camera)))
                steps.append(dict(rule="OWL property chain (qu:showsPosition → qu:displays)",
                                  via=position,
                                  statement=graph.statement(camera, "showsStyle", style)))
        if len(query.get("cameras", ())) > 1:
            steps.append(dict(rule="Intersection of visible styles",
                              note="Visible from every requested camera (" + ", ".join(query["cameras"]) + ")"))

        proofs.append(dict(name=data["name_en"], code=data["code"],
                           facts=list(facts.values()), steps=steps))
    return proofs


def display_and_views(code, by_kind):
    slots = {doc["slot"] for doc in by_kind["position"] if doc["code"] == code}
    cameras = sorted((doc["camera"] for doc in by_kind["view"] if slots.intersection(doc["slots"])),
                     key=lambda camera: int(camera.split("-")[1]))
    return sorted(slots), cameras


def category_styles(query, styles):
    return sorted((doc for doc in styles if query["class_id"] in (
        "class/category/" + doc["category"], "class/" + CATEGORIES[doc["category"]])),
        key=lambda doc: doc["code"])


def extreme_styles(query, styles):
    if not styles:
        return []
    aggregate = max if query["highest"] else min
    value = aggregate(doc["price"] for doc in styles)
    return [doc for doc in styles if doc["price"] == value]


def location_rows(query, retrieved):
    if query["intent"] not in ("location", "category_location") and not query.get("locate"):
        return []
    by_kind = defaultdict(list)
    for chunk in retrieved:
        by_kind[chunk["kind"]].append(chunk["data"])
    styles = by_kind["style"]
    if query["intent"] == "category_location":
        styles = category_styles(query, styles)
    elif query["intent"] == "location":
        styles = [doc for doc in styles if doc["code"] == query["code"]]
    groups = defaultdict(list)
    for style in styles:
        _, cameras = display_and_views(style["code"], by_kind)
        groups[tuple(cameras)].append(style["name_en"])
    return [dict(cameras=cameras, styles=names) for cameras, names in groups.items()]


def whereabouts(code, by_kind, *, english, show_positions):
    slots, cameras = display_and_views(code, by_kind)
    if english:
        location = "Display positions: " + ", ".join(map(str, slots)) if slots else "Display positions are unconfirmed"
        views = "Camera views: " + ", ".join(cameras) if cameras else "Camera views are unconfirmed"
        return f"{location}. {views}" if show_positions else views
    location = "陳列位置 " + "、".join(map(str, slots)) if slots else "陳列位置證據不足"
    views = "鏡位 " + "、".join(cameras) if cameras else "鏡位證據不足"
    return f"{location}。{views}" if show_positions else views


def answer(query, retrieved, *, show_positions=True):
    """Shared grounded answer generator. Only retrieved source evidence may enter the answer."""
    by_kind = defaultdict(list)
    for chunk in retrieved:
        by_kind[chunk["kind"]].append(chunk["data"])
    intent = query["intent"]
    en = query.get("english", False)
    name_field = "name_en" if en else "name"
    if intent == "color_styles":
        styles = [doc for doc in by_kind["style"] if query["color"] in doc["colors"]
                  and (not query.get("code") or query["code"] == doc["code"])]
        if "class_id" in query:
            styles = category_styles(query, styles)
        size = query.get("size")
        if size:
            variant_codes = {doc["code"] for doc in by_kind["variant"]
                             if doc["color"] == query["color"] and doc["size"] == size}
            styles = [doc for doc in styles if doc["code"] in variant_codes]
        color = query["color_en"] if en else query["color"]
        option = (f"{color}, size {size}" if en else f"{color} {size} 號") if size else color
        if not styles:
            return f"No matching styles in {option}." if en else f"查無符合的{option}款式。"
        if query.get("locate"):
            locations = [f"{doc[name_field]} — {whereabouts(doc['code'], by_kind, english=en, show_positions=show_positions)}"
                         for doc in styles]
            return ". ".join(locations) + "." if en else "。".join(locations) + "。"
        names = (", " if en else "、").join(doc[name_field] for doc in styles)
        if en:
            return f"{len(styles)} {'style' if len(styles) == 1 else 'styles'} available in {option} ({names})."
        return f"有 {len(styles)} 款提供{option}，分別為{names}。"
    if intent == "camera_styles":
        styles = by_kind["style"]
        if "class_id" in query:
            styles = category_styles(query, styles)
        names = (", " if en else "、").join(
            doc[name_field] for doc in styles
            if set(query["cameras"]).issubset(display_and_views(doc["code"], by_kind)[1])
            and (not query.get("color") or query["color"] in doc["colors"])
            and (not query.get("code") or query["code"] == doc["code"]))
        cameras = (", " if en else "、").join(query["cameras"])
        if en:
            scope = f"all of these views ({cameras})" if len(query["cameras"]) > 1 else cameras
            return f"Visible from {scope} — {names}." if names else f"No matching styles are visible from {scope}."
        return f"{cameras} 可見款式為{names}。" if names else f"{cameras} 查無符合的款式。"
    if intent == "price_extreme":
        candidates = by_kind["style"]
        winners = extreme_styles(query, candidates)
        if not winners:
            return "No styles match this scope." if en else "這個範圍內沒有符合的款式。"
        price = winners[0]["price"]
        if en:
            scope = query.get("category", "1F menswear")
            if "camera" in query:
                scope += f" visible from {query['camera']}"
            label = "Highest" if query["highest"] else "Lowest"
            names = ", ".join(doc[name_field] for doc in winners)
            return f"{label} price among {len(candidates)} styles in {scope} is NT${price:,} ({names})."
        scope = query.get("category", "1F 男裝")
        if "camera" in query:
            scope = f"{query['camera']} 可見的{scope}"
        label = "最高" if query["highest"] else "最低"
        names = "、".join(doc[name_field] for doc in winners)
        return f"{scope}比較了 {len(candidates)} 款，{names}的價格{label}，為 NT${price:,}。"
    if intent == "price_limit":
        limit = query["limit"]
        styles = by_kind["style"]
        if "class_id" in query:
            styles = category_styles(query, styles)
        count = sum((doc["price"] < limit or (query["inclusive"] and doc["price"] == limit))
                    and (not query.get("color") or query["color"] in doc["colors"])
                    for doc in styles)
        if en:
            bound = "at or below" if query["inclusive"] else "under"
            scope = query.get("category", "1F menswear")
            if "color" in query:
                scope = f"{query['color_en']} {scope}"
            return f"{count} {'style' if count == 1 else 'styles'} {bound} NT${limit:,} · {scope}"
        bound = "以下" if query["inclusive"] else "低於"
        scope = query.get("category", "款式")
        return f"1F 男裝區有 {count} 款{query.get('color', '')}{scope}符合{bound} NT${limit:,} 的條件。"
    if intent in ("category", "category_location"):
        matches = [(doc["code"], doc.get(name_field, doc["code"]))
                   for doc in category_styles(query, by_kind["style"])]
        if intent == "category_location" and matches:
            groups = defaultdict(list)
            for code, name in matches:
                groups[whereabouts(code, by_kind, english=en, show_positions=show_positions)].append(name)
            if en:
                return " ".join(f"{', '.join(names)}. {location}." for location, names in groups.items())
            return "".join(f"{'、'.join(names)}可見於{location}。" if not show_positions and location.startswith("鏡位 ")
                           else f"{'、'.join(names)}：{location}。" for location, names in groups.items())
        if en:
            names = ", ".join(f"{name} ({code})" for code, name in matches)
            return (f"1F menswear has {len(matches)} styles under {query['category']}: {names}."
                    if matches else f"The retrieved evidence does not identify any {query['category']} in 1F menswear.")
        if not matches:
            return f"1F 男裝區的檢索結果沒有足夠證據列出{query['category']}。"
        names = "、".join(f"{name}（{code}）" for code, name in matches)
        return f"1F 男裝區查得 {len(matches)} 款{query['category']}：{names}。"
    if intent == "tops":
        camera = next((doc for doc in by_kind["view"] if doc["camera"] == query["camera"]), None)
        styles = {doc["code"]: doc for doc in by_kind["style"] if CATEGORIES[doc["category"]] == "Top"}
        tops = sorted((doc["slot"], styles[doc["code"]].get(name_field, doc["code"])) for doc in by_kind["position"]
                      if camera and doc["slot"] in camera["slots"] and doc["code"] in styles)
        if tops and not show_positions:
            names = list(dict.fromkeys(name for _, name in tops))
            if en:
                return f"{query['camera']}: {', '.join(names)}."
            return f"鏡位 {query['camera']} 可看到{'、'.join(names)}。"
        if en:
            return (", ".join(f"{name} (position {slot})" for slot, name in tops)
                    or f"The retrieved evidence does not identify any tops in view {query['camera']}.")
        return "、".join(f"{name}（位置 {slot}）" for slot, name in tops) or "證據不足，無法確定此鏡位的上衣。"

    code = query["code"]
    style = next((doc for doc in by_kind["style"] if doc["code"] == code), None)
    name = style.get(name_field, code) if style else code
    if intent == "price":
        return f"{name} NT${style['price']:,}" if style else ("The retrieved evidence does not confirm the price." if en else "證據不足，無法確認價格。")
    if intent == "colors":
        if en:
            return (f"{name}: {', '.join(style['colors_en'].values())}." if style
                    else "The retrieved evidence does not confirm the colors.")
        return f"{name}：{'、'.join(style['colors'])}" if style else "證據不足，無法確認配色。"

    location = whereabouts(code, by_kind, english=en, show_positions=show_positions)
    if intent == "variant":
        variant = next((row for row in by_kind["variant"]
                        if (row["code"], row["color"], row["size"]) ==
                        (code, query["color"], query["size"])), None)
        if en:
            sku = f"SKU {variant['sku']}" if variant else "SKU is unconfirmed"
            return f"{name}: {sku}. {location}."
        sku = f"SKU {variant['sku']}" if variant else "SKU 證據不足"
        scope = "款式層級的陳列為" if show_positions else "款式可見"
        return f"{name}：{sku}。{scope}{location}。"
    if en:
        return f"{name}. {location}."
    return f"{name}：{location}。"


def analytics(graph):
    """Degree centrality on the undirected style × display-position projection."""
    styles = sorted({subject for subject, _, relation in graph.network.edges(keys=True)
                     if relation == "displayedAt"})
    slot_count = len(graph.subjects("type", "class/DisplayPosition"))
    denominator = len(styles) + slot_count - 1
    results = [dict(code=style.removeprefix("style/"), name=graph.one(style, "name"),
                    positions=[int(slot.split("/")[-1]) for slot in graph.objects(style, "displayedAt")])
               for style in styles]
    for result in results:
        result["degree"] = len(result["positions"])
        result["centrality"] = result["degree"] / denominator
    return sorted(results, key=lambda result: (-result["degree"], result["code"]))


def compare(graph, chunks, retriever, limit, text):
    query = parse_question(text, chunks)
    graph_evidence, paths = retrieve_graph(graph, chunks, query)
    baseline_evidence = retriever.retrieve(text, limit)
    baseline = answer(query, baseline_evidence) if query["intent"] != "price_extreme" else (
        "Text retrieval alone does not establish the full comparison scope." if query["english"]
        else "文字檢索的片段不足以確認完整的比價範圍。")
    return dict(question=text, intent=query["intent"], graph=answer(query, graph_evidence),
                baseline=baseline,
                paths=paths, graph_evidence=graph_evidence, baseline_evidence=baseline_evidence)


def export(graph, data):
    OUT.mkdir(exist_ok=True)
    prefixes = {
        "type": RDF + "type", "subClassOf": RDFS + "subClassOf", "name": SCHEMA + "name",
        "identifier": SCHEMA + "identifier", "color": SCHEMA + "color", "size": SCHEMA + "size",
        "hasVariant": SCHEMA + "hasVariant",
    }

    def uri(value):
        return f"<{QU}{quote(value, safe='/')}>"

    with TemporaryDirectory(dir=OUT) as temporary:
        staging = Path(temporary)
        with (staging / "graph.nt").open("w", encoding="utf-8") as file:
            for subject, predicate, target, kind, _ in sorted(graph.triples()):
                pred = f"<{prefixes[predicate]}>" if predicate in prefixes else uri(predicate)
                value = uri(target) if kind == "iri" else json.dumps(target, ensure_ascii=False)
                if kind == "integer":
                    value += f"^^<{XSD}integer>"
                file.write(f"{uri(subject)} {pred} {value} .\n")
        (staging / "results.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        snapshot = nx.node_link_data(graph.network, edges="edges")
        (staging / GRAPH_FILE.name).write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
        for name in ("graph.nt", "results.json", GRAPH_FILE.name):
            (staging / name).replace(OUT / name)


def build_outputs():
    graph, excluded, discrepancies = build()
    chunks = read_chunks(graph)
    retriever = TextRetriever(chunks)
    counts = dict(Counter(row["kind"] for row in chunks.values()))
    counts["zone"] = len(graph.subjects("type", "class/Zone"))
    counts["floor"] = 1
    data = dict(counts=counts, triples=sum(1 for _ in graph.triples()), chunks=len(chunks),
                excluded_sku_rows=excluded, location_discrepancies=discrepancies,
                categories=dict(Counter(row["data"]["category"] for row in chunks.values()
                                        if row["kind"] == "style")),
                analytics=analytics(graph), comparison=[
                    compare(graph, chunks, retriever, 3, question) for question in QUESTIONS])
    export(graph, data)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build", help="Rebuild the graph and run the five questions")
    ask_parser = sub.add_parser("ask", help="Run a live query against the built graph")
    ask_parser.add_argument("question")
    ask_parser.add_argument("--k", type=int, default=3, choices=range(1, 21), metavar="1–20")
    sub.add_parser("analytics", help="Rank styles by display degree centrality")
    args = parser.parse_args()
    if args.command == "build":
        try:
            data = build_outputs()
        except ModuleNotFoundError as error:
            if error.name != "openpyxl":
                raise
            parser.error("重建圖譜需要 openpyxl。請依專案根目錄 README.md 建立虛擬環境並安裝依賴。")
        print(json.dumps({key: value for key, value in data.items()
                          if key not in ("comparison", "analytics")}, ensure_ascii=False, indent=2))
        return
    if not GRAPH_FILE.is_file():
        parser.error("請先執行 build")
    graph = Graph.load()
    if args.command == "analytics":
        for item in analytics(graph)[:8]:
            print(f"{item['name']}  {item['code']}  degree={item['degree']}  "
                  f"centrality={item['centrality']:.4f}  positions={item['positions']}")
    else:
        chunks = read_chunks(graph)
        try:
            result = compare(graph, chunks, TextRetriever(chunks), args.k, args.question)
        except ValueError as error:
            parser.error(str(error))
        print("GraphRAG", result["graph"])
        for path in result["paths"]:
            print(" ", path)
        print("Text RAG", result["baseline"])
        for chunk in result["baseline_evidence"]:
            print(f"  {chunk['id']} · {chunk['source']}")


if __name__ == "__main__":
    main()
