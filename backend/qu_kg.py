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
CATEGORY_IDS = {
    "長褲": "Trousers", "西裝褲": "SuitTrousers", "短褲": "Shorts",
    "T恤": "TShirt", "短袖": "ShortSleeveTop", "長袖": "LongSleeveTop",
    "襯衫": "Shirt", "內衣": "BaseLayer",
    "外套": "Jacket", "西裝外套": "Blazer",
    "配件": "FashionAccessory", "襪": "Socks",
    "內褲": "BoxerBriefs", "鞋": "Shoes",
}
CATEGORY_PARENTS = {
    "Trousers": "Bottoms", "SuitTrousers": "Bottoms", "Shorts": "Bottoms",
    "TShirt": "Top", "ShortSleeveTop": "Top", "LongSleeveTop": "Top",
    "Shirt": "Top", "BaseLayer": "Top",
    "Jacket": "Outerwear", "Blazer": "Outerwear",
    "FashionAccessory": "Accessory", "Socks": "Accessory",
    "BoxerBriefs": "Underwear", "Shoes": "Footwear",
}
EN_CATEGORIES = {
    "Bottoms": "bottoms", "Top": "tops", "Outerwear": "outerwear",
    "Accessory": "accessories", "Underwear": "underwear", "Footwear": "footwear",
    "Trousers": "trousers", "SuitTrousers": "suit trousers", "Shorts": "shorts",
    "TShirt": "t-shirts", "ShortSleeveTop": "short-sleeve tops",
    "LongSleeveTop": "long-sleeve tops", "Shirt": "shirts", "BaseLayer": "base layers",
    "Jacket": "jackets", "Blazer": "blazers", "FashionAccessory": "accessories",
    "Socks": "socks", "BoxerBriefs": "boxer briefs", "Shoes": "shoes",
}
ZH_CATEGORIES = {
    "Bottoms": "褲子", "Top": "上衣", "Outerwear": "外套",
    "Accessory": "配件", "Underwear": "內褲", "Footwear": "鞋子",
    "Trousers": "長褲", "SuitTrousers": "西裝褲", "Shorts": "短褲",
    "TShirt": "T恤", "ShortSleeveTop": "短袖", "LongSleeveTop": "長袖",
    "Shirt": "襯衫", "BaseLayer": "內衣", "Jacket": "一般外套",
    "Blazer": "西裝外套", "FashionAccessory": "配件", "Socks": "襪子",
    "BoxerBriefs": "內褲", "Shoes": "鞋子",
}
ZONES_EN = {
    "後牆": ("BackWall", "Back Wall"),
    "左牆": ("LeftWall", "Left Wall"),
    "右牆": ("RightWall", "Right Wall"),
    "第一座中島": ("Island1", "Island 1"),
    "第二座中島": ("Island2", "Island 2"),
    "第三座中島": ("Island3", "Island 3"),
    "大桌": ("MainTable", "Main Table"),
    "小中島南側": ("SmallIslandSouth", "Small Island South"),
    "小中島東/北側": ("SmallIslandEastNorth", "Small Island East/North"),
    "小中島西/北側": ("SmallIslandWestNorth", "Small Island West/North"),
}
VIEWS_EN = {
    "1F-1": "Back Wall Trousers",
    "1F-2": "Back Wall Accessories",
    "1F-3": "Between Left Wall and Island 1",
    "1F-4": "Between Island 1 and Island 2",
    "1F-5": "Between Island 2 and Island 3",
    "1F-6": "Between Island 3 and Right Wall",
    "1F-7": "North Aisle of Main Table",
    "1F-8": "North Aisle of Small Island",
    "1F-10": "West Side of Main Table",
    "1F-11": "East Side of Main Table",
    "1F-13": "South Side of Main Table",
    "1F-14": "In Front of Checkout",
}
CATEGORY_QUERIES = {zh: "class/category/" + cat_id for zh, cat_id in CATEGORY_IDS.items()}
CATEGORY_QUERIES.update(上衣="class/Top", 外套="class/Outerwear", 一般外套="class/category/Jacket")
CATEGORY_SYNONYMS = json.loads(Path(__file__).with_name("category_synonyms.json").read_text(encoding="utf-8"))
EN_COLOR_ALIASES = {
    "Olive Green": ("olive", "army green", "military green"),
    "Dark Blue": ("navy", "navy blue", "midnight blue"),
    "Light Blue": ("sky blue", "baby blue"),
    "Gray": ("grey",),
    "Dark Gray": ("dark grey", "charcoal", "charcoal gray", "charcoal grey"),
    "Off-White": ("offwhite", "cream", "ivory"),
    "Beige": ("tan", "sand"),
    "Brown": ("coffee", "chocolate"),
}
COLOR_FAMILIES = {
    "Green": ("Green", "Olive Green"),
    "Blue": ("Blue", "Dark Blue", "Light Blue"),
    "Gray": ("Gray", "Dark Gray"),
    "White": ("White", "Off-White"),
    "Pink": ("Pink",),
    "Red": ("Red",),
}
COLOR_GROUPS = {
    "dark": dict(
        en="dark-color", zh="深色",
        colors=("Black", "Dark Blue", "Dark Gray", "Brown", "Olive Green"),
        en_aliases=("dark-colored", "dark-color", "dark colored", "dark colors", "dark color", "dark-toned", "dark tone", "dark"),
        zh_aliases=("深色系", "深色的", "深色", "暗色系", "暗色"),
    ),
    "light": dict(
        en="light-color", zh="淺色",
        colors=("White", "Off-White", "Light Blue", "Beige", "Pink"),
        en_aliases=("light-colored", "light-color", "light colored", "light colors", "light color", "light-toned", "light tone", "pale", "pastel", "light"),
        zh_aliases=("淺色系", "淺色的", "淺色", "亮色系", "亮色"),
    ),
    "neutral": dict(
        en="neutral-color", zh="中性色",
        colors=("Black", "White", "Off-White", "Gray", "Dark Gray", "Beige", "Khaki"),
        en_aliases=("neutral-colored", "neutral-color", "neutral colors", "neutral color", "neutral"),
        zh_aliases=("中性色系", "中性色", "百搭色", "基本色"),
    ),
    "earth": dict(
        en="earth-tone", zh="大地色",
        colors=("Beige", "Khaki", "Brown", "Olive Green"),
        en_aliases=("earth-toned", "earth-tone", "earth tones", "earth-color", "earth color", "earthy"),
        zh_aliases=("大地色系", "大地色"),
    ),
}
QUESTIONS = [
    "What is the price of Straight-Leg Jeans (QU-M-PT-001)?",
    "What colors are available for QU-M-JK-003?",
    "Where is the Short-Sleeve Polo Shirt displayed, and which camera views show it?",
    "What is the SKU for the pink Short-Sleeve Polo Shirt in size M, and which camera views show it?",
    "Which tops are visible from camera view 1F-10?",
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
        graph = cls(nx.node_link_graph(snapshot, edges="edges"))
        if not graph.subjects("type", "class/Color"):
            add_color_graph(graph)
        return graph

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


def add_color_graph(graph):
    """Link the catalog's colors and materialize curated group membership."""
    colors = set()
    for identifier, chunk in read_chunks(graph).items():
        if chunk["kind"] not in ("style", "variant"):
            continue
        for color in graph.objects(identifier, "color"):
            graph.put(identifier, "hasColor", "color/" + color,
                      graph.statement(identifier, "color", color)["source"])
            colors.add(color)

    for color in sorted(colors):
        node = "color/" + color
        graph.put(node, "type", "class/Color", "QU color taxonomy")
        graph.put(node, "name", color, "QU color taxonomy", "text")
    groups = {**COLOR_FAMILIES, **{key: spec["colors"] for key, spec in COLOR_GROUPS.items()}}
    for group, members in groups.items():
        node = "color-group/" + group
        graph.put(node, "type", "class/ColorGroup", "QU color taxonomy")
        graph.put(node, "name", COLOR_GROUPS[group]["en"] if group in COLOR_GROUPS else group + " family",
                  "QU color taxonomy", "text")
        for color in sorted(colors.intersection(members)):
            graph.put("color/" + color, "inColorGroup", node, "QU color taxonomy")


def group_colors(graph, group):
    return tuple(graph.one(node, "name")
                 for node in graph.subjects("inColorGroup", "color-group/" + group))


def build():
    graph = Graph(nx.MultiDiGraph())
    labels, colors_by_code = load_labels()
    color_names = dict(colors_by_code.values())
    put = graph.put
    zones = {}
    reference_slots = {}
    position_source = "QU 1F Store Data / Display Positions"
    for _, row in workbook_rows(STORE_WORKBOOK, "陳列位置", STORE_HEADER_ROW):
        slot = int(row["位置編號"])
        if slot in zones:
            raise ValueError(f"Duplicate location in {position_source}: {slot}")
        zone_zh = norm(row["區域"])
        if zone_zh not in ZONES_EN:
            raise ValueError(f"Missing English zone mapping for: {zone_zh}")
        zones[slot] = ZONES_EN[zone_zh]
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

    for cat_id, parent in CATEGORY_PARENTS.items():
        put("class/category/" + cat_id, "subClassOf", "class/" + parent, "ontology.ttl")
    for parent in sorted(set(CATEGORY_PARENTS.values())):
        put("class/" + parent, "subClassOf", "class/Style", "ontology.ttl")

    node("floor/1F", "Floor", "1F", "Menswear Catalog")
    style_rows = {}
    slot_rows = {}
    location_differences = []
    for row_number, row in workbook_rows(MEN, "工作表1", 1):
        if row["樓層"] != "1F" or row["性別"] != "男":
            continue
        source = f"Menswear Catalog · Row {row_number}"
        code = norm(row["款號"])
        name_zh, name_en = labels[code]
        category_zh = norm(row["分類"])
        cat_id = CATEGORY_IDS[category_zh]
        colors_zh = [norm(token) for token in row["顏色"].split("、")]
        colors_en = [color_names[c] for c in colors_zh]
        sizes = [norm(token) for token in row["尺寸"].split("、")]
        price = int(row["價格"])
        if code in style_rows:
            raise ValueError(f"Duplicate style {code}")
        style_rows[code] = (colors_zh, sizes, int(row["SKU數"]), name_en)
        style = "style/" + code
        node(style, "category/" + cat_id, name_en, source)
        put(style, "identifier", code, source, "text")
        put(style, "priceTWD", price, source, "integer")
        for color_en in colors_en:
            put(style, "color", color_en, source, "text")
        for size in sizes:
            put(style, "size", size, source, "text")
        chunk(style, "style",
              f"{code} {name_en} {EN_CATEGORIES[cat_id]} category {cat_id} "
              f"price NT$ {price} colors {' '.join(colors_en)} sizes {' '.join(sizes)}",
              dict(code=code, name=name_en, name_en=name_en, name_zh=name_zh,
                   category=cat_id, category_zh=category_zh, price=price,
                   colors=colors_en, colors_zh={color_names[c]: c for c in colors_zh},
                   sizes=sizes), source)

        for slot in positions(row["賣場位置"]):
            if slot in slot_rows:
                raise ValueError(f"Multiple styles assigned to location {slot}")
            slot_rows[slot] = code
            if slot in legacy_slots and legacy_slots[slot] != code:
                location_differences.append(dict(slot=slot, menswear=code, csv=legacy_slots[slot]))
            if reference_slots.get(slot) != code:
                raise ValueError(f"Location {slot} does not match {position_source}: {code}")
            position = f"position/{slot:02}"
            zone_id, zone_en = zones[slot]
            zone = "zone/" + zone_id
            node(position, "DisplayPosition", f"Display Position {slot}", source)
            node(zone, "Zone", zone_en, position_source)
            put(zone, "onFloor", "floor/1F", position_source)
            put(position, "inZone", zone, position_source)
            put(position, "displays", style, source)
            put(style, "displayedAt", position, "Derived · inverse of displays")
            chunk(position, "position", f"Display Position {slot} {zone_en} style {code}",
                  dict(slot=slot, code=code, zone=zone_en), source)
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
        source = f"SKU Database · Row {row_number}"
        sku = norm(row["SKU"])
        color_zh = norm(row["顏色"])
        color_en = color_names[color_zh]
        size = norm(row["尺寸"])
        if sku in seen_skus or (color_zh, size) in variant_specs[code]:
            raise ValueError(f"Duplicate variant at {source}: {sku}")
        seen_skus.add(sku)
        variant_specs[code][color_zh, size] = sku
        variant = "variant/" + sku
        node(variant, "Variant", sku, source)
        put(variant, "identifier", sku, source, "text")
        put(variant, "color", color_en, source, "text")
        put(variant, "size", size, source, "text")
        put("style/" + code, "hasVariant", variant, source)
        chunk(variant, "variant",
              f"Style {code} color code {norm(row['色碼'])} color {color_en} size {size} SKU {sku}",
              dict(code=code, color=color_en, color_zh=color_zh, size=size, sku=sku), source)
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
        source = f"Interactive Tour · data.views[{code}]"
        slots = view["positions"]
        if code in cameras or len(set(slots)) != len(slots) or set(slots) - set(slot_rows):
            raise ValueError(f"Invalid camera or locations in {code}")
        cameras.add(code)
        view_en = VIEWS_EN[code]
        node(camera, "CameraView", view_en, source)
        put(camera, "identifier", code, source, "text")
        for slot in slots:
            position = f"position/{slot:02}"
            put(camera, "showsPosition", position, source)
            put(position, "shownBy", camera, "Derived · inverse of showsPosition")
            put(camera, "showsStyle", graph.one(position, "displays"), "Derived · showsPosition → displays")
        chunk(camera, "view",
              f"Camera View {code} {view_en} visible display positions {' '.join(map(str, slots))}",
              dict(camera=code, name=view_en, slots=slots), source)
    add_color_graph(graph)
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
    zh = dict(CATEGORY_QUERIES, 褲裝="class/Bottoms")
    zh.update(CATEGORY_SYNONYMS["zh"])
    en = {EN_CATEGORIES[cat_id]: "class/category/" + cat_id for cat_id in CATEGORY_PARENTS}
    en.update({EN_CATEGORIES[parent]: "class/" + parent for parent in CATEGORY_PARENTS.values()})
    en.update(CATEGORY_SYNONYMS["en"])
    candidates = [(len(key(alias)), target) for alias, target in zh.items() if key(alias) in text]
    candidates.extend((len(key(alias)), target) for alias, target in en.items() if english_phrase(alias, words))
    match = max(candidates, key=lambda candidate: candidate[0], default=None)
    if match is None:
        return None
    length, target = match
    label = target.rsplit("/", 1)[1]
    label = EN_CATEGORIES[label] if english else ZH_CATEGORIES.get(label, label)
    return length, dict(category=label, class_id=target)


def style_matches(text, words, chunks, category_length):
    names = [(row["data"]["code"], row["data"]) for row in chunks.values() if row["kind"] == "style"]
    codes = {code for code, _ in names if code.casefold() in words}
    if codes:
        return codes

    matched = [(len(key(row["name_zh"])), code) for code, row in names if key(row["name_zh"]) in text]
    matched.extend((len(key(row["name_en"])), code) for code, row in names
                   if english_phrase(row["name_en"], words))
    if not matched and english_phrase("jeans", words):
        matched.extend((len("jeans"), code) for code, row in names
                       if english_phrase("jeans", row["name_en"].casefold()))
    if not matched:
        for code, row in names:
            alias = key(row["name_zh"])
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
                           if len(part) >= 3 and len(part) > category_length
                           and (english_phrase(part, words) if part.isascii() else part in text))
            english_parts = re.findall(r"[a-z0-9]+", row["name_en"].casefold())
            for start in range(len(english_parts) - 1):
                for end in range(start + 2, len(english_parts) + 1):
                    part = " ".join(english_parts[start:end])
                    score = len(key(part))
                    if score > category_length and english_phrase(part, words):
                        matched.append((score, code))
    best = max((score for score, _ in matched), default=0)
    return {code for score, code in matched if score == best}


def edit_distance_le_one(a, b):
    """Return True if two words differ by at most 1 edit (insert, delete, substitute, or adjacent swap)."""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1 or min(la, lb) < 4:
        return False
    if la == lb:
        diffs = [i for i in range(la) if a[i] != b[i]]
        if len(diffs) == 1:
            return True
        if len(diffs) == 2 and diffs[1] == diffs[0] + 1:
            i, j = diffs
            return a[i] == b[j] and a[j] == b[i]
        return False
    short, long = (a, b) if la < lb else (b, a)
    i = j = diffs = 0
    while i < len(short) and j < len(long):
        if short[i] == long[j]:
            i += 1
            j += 1
        else:
            diffs += 1
            if diffs > 1:
                return False
            j += 1
    return True


def fuzzy_english_phrase(alias, words):
    """Match an English phrase allowing 1 typo per word of length >= 4 (e.g. 'oliver green' -> 'olive green')."""
    alias_parts = re.findall(r"[a-z0-9]+", alias.casefold())
    word_parts = re.findall(r"[a-z0-9]+", words.casefold())
    if not alias_parts or len(word_parts) < len(alias_parts):
        return False
    for start in range(len(word_parts) - len(alias_parts) + 1):
        window = word_parts[start:start + len(alias_parts)]
        if all(edit_distance_le_one(a, w) for a, w in zip(alias_parts, window)):
            return True
    return False


def match_color(text, words, colors_zh_by_en, *, allow_short=False):
    """Map either English or Chinese color mentions (with common aliases and typo tolerance) to canonical English."""
    aliases = [(color_en, key(color_zh), True) for color_en, color_zh in colors_zh_by_en.items()]
    aliases.extend((color_en, color_en, False) for color_en in colors_zh_by_en)
    for color_en, extras in EN_COLOR_ALIASES.items():
        if color_en in colors_zh_by_en:
            aliases.extend((color_en, extra, False) for extra in extras)
    if allow_short:
        aliases.extend((color_en, key(color_zh.removesuffix("色")), True)
                       for color_en, color_zh in colors_zh_by_en.items())
    if "Pink" in colors_zh_by_en:
        aliases.extend(("Pink", alias, True) for alias in ("粉紅色", "粉色"))
    ordered = sorted(aliases, key=lambda row: -len(row[1]))
    # Pass 1: exact multi-word / phrase match, prioritizing longer phrases (e.g. "olive green" before "green")
    # Also check fuzzy multi-word English phrases before single-word exact matches so "oliver green" beats "green".
    multi_word_en = [(c, a) for c, a, zh in ordered if not zh and " " in a]
    for color_en, alias in multi_word_en:
        if english_phrase(alias, words) or fuzzy_english_phrase(alias, words):
            return color_en
    exact = next((color_en for color_en, alias, chinese in ordered
                  if (alias in text if chinese else english_phrase(alias, words))), None)
    if exact:
        return exact
    # Pass 2: single-word English typo tolerance (length >= 4)
    return next((color_en for color_en, alias, chinese in ordered
                 if not chinese and " " not in alias and fuzzy_english_phrase(alias, words)), None)


def match_color_spec(text, words, colors_zh_by_en, graph):
    """Match either an exact color or a semantic color group (e.g. dark-color, light-color)."""
    exact = match_color(text, words, colors_zh_by_en)
    for base in COLOR_FAMILIES:
        if base not in colors_zh_by_en or (exact and exact != base):
            continue
        color_zh = colors_zh_by_en[base].removesuffix("色")
        stems = (color_zh, "粉") if base == "Pink" else (color_zh,)
        zh_aliases = (stem + suffix for stem in stems for suffix in ("色系", "色調", "系"))
        en_aliases = (f"shades of {base}", f"{base} tones", f"{base} family")
        if any(key(alias) in text for alias in zh_aliases) or any(
            english_phrase(alias, words) for alias in en_aliases
        ):
            return dict(color=None, color_en=base, color_zh=color_zh + "色系",
                        color_values=group_colors(graph, base), color_group="family", color_group_id=base)
    if exact:
        return dict(color=exact, color_en=exact, color_zh=colors_zh_by_en[exact],
                    color_values=(exact,), color_group=None)
    candidates = []
    for group_id, spec in COLOR_GROUPS.items():
        for alias in spec["zh_aliases"]:
            if key(alias) in text:
                candidates.append((len(key(alias)), group_id, spec))
        for alias in spec["en_aliases"]:
            if english_phrase(alias, words):
                candidates.append((len(key(alias)), group_id, spec))
    if not candidates:
        return None
    _, group_id, spec = max(candidates, key=lambda item: item[0])
    return dict(color=None, color_en=spec["en"], color_zh=spec["zh"],
                color_values=group_colors(graph, group_id), color_group=group_id, color_group_id=group_id)


def parse_outfit_clauses(raw_words, chunks, catalog_colors, english, graph):
    """Detect compound multi-item requests such as 'a pink top and dark-color bottoms'."""
    parts = [part.strip() for part in re.split(
        r"\s*(?:,\s*and\s+|\band\b|\bwith\b|\bplus\b|&|以及|加上|搭配|和|跟|與|配|、)\s*",
        raw_words) if part.strip()]
    if len(parts) < 2 or len(parts) > 3:
        return None
    items = []
    for part in parts:
        part_text = key(part)
        # Skip trailing question clauses like "and which camera views show it?"
        if re.search(r"鏡位|位置|sku|貨號|價格|多少錢|\b(?:sku|price|cost|views?|cameras?|positions?|where|show it|see it)\b", part):
            return None
        cat_len, cat = match_category(part_text, part, english) or (0, {})
        matches = style_matches(part_text, part, chunks, cat_len)
        color_spec = match_color_spec(part_text, part, catalog_colors, graph)
        if not cat and len(matches) != 1:
            return None
        size_match = re.search(r"\bsize\s+([a-z0-9.]+)|\b([a-z0-9.]+)\s*(?:號|碼|\bsize\b)", part)
        size = next(group for group in size_match.groups() if group is not None).upper() if size_match else None
        item = {}
        exact_style = (
            len(matches) == 1 and (
                next(iter(matches)).casefold() in part
                or key(chunks["style/" + next(iter(matches))]["data"]["name_zh"]) in part_text
                or english_phrase(chunks["style/" + next(iter(matches))]["data"]["name_en"], part)
            )
        )
        if exact_style or (len(matches) == 1 and not cat):
            item["code"] = next(iter(matches))
        elif cat:
            item.update(cat)
        if color_spec:
            item.update(color_spec)
        if size:
            item["size"] = size
        items.append(item)
    return items if len(items) >= 2 else None


def parse_question(text, chunks, *, graph, english=None):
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
    camera_matches = re.findall(
        r"(?<![a-z0-9])1f\s*[-－]?\s*0*([1-9][0-9]*)(?![0-9])"
        r"|鏡位\s*0*([1-9][0-9]*)(?![0-9f])"
        r"|(?<![0-9])0*([1-9][0-9]*)\s*號?\s*鏡位"
        r"|\b(?:camera\s+view|camera|view)\s*#?\s*0*([1-9][0-9]*)(?![0-9f])",
        words,
    )
    cameras = tuple(dict.fromkeys(
        f"1F-{next(num for num in groups if num)}" for groups in camera_matches
    ))
    if any("view/" + camera not in chunks for camera in cameras):
        raise error("此鏡位目前無法使用，請選擇其他鏡位。", "This view is unavailable. Please choose another view.")
    category_length, category = match_category(text, words, english) or (0, {})
    catalog_colors = {color_en: color_zh for chunk in chunks.values() if chunk["kind"] == "style"
                      for color_en, color_zh in chunk["data"]["colors_zh"].items()}
    color_spec = match_color_spec(text, words, catalog_colors, graph)
    color = color_spec["color"] if color_spec else None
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
        color_filter = color_spec if color_spec else {}
        return query(intent="price_limit", limit=int((ceiling or inclusive)[1].replace(",", "")),
                     inclusive=not ceiling, **category, **color_filter)
    variant = "sku" in text or any(term in text for term in ("貨號", "商品編號", "商品代碼"))
    price = (any(term in text for term in ("價格", "多少錢", "幾錢", "幾塊", "多少元", "售價", "怎麼賣", "賣多少"))
             or re.search(r"多少[?？。！!]*$|\b(price|cost|how much)\b", words))
    colors_words = re.sub(r"\b(?:dark|light|neutral|earth)[- ]+colou?r(?:ed|s)?\b", "", words)
    colors = (any(term in text for term in ("配色", "顏色", "什麼色", "哪些色", "哪幾色", "幾種色", "有幾色"))
              or re.search(r"\bcolou?rs?\b|\bcolorways?\b", colors_words))
    location = (any(term in text for term in ("位置", "鏡位", "哪裡", "哪兒", "哪邊", "在哪", "放哪", "擺哪",
                                              "哪找", "哪個貨架", "哪一區", "哪區", "什麼地方", "哪有", "哪買"))
                or re.search(r"\b(where|find|look(?:ing)? for|display(?:ed)?|locations?|positions?|views?|cameras?|which (?:aisle|shelf))\b", words))
    if not (variant or price or colors or cameras):
        outfit_items = parse_outfit_clauses(words, chunks, catalog_colors, english, graph)
        if outfit_items:
            return query(intent="outfit", items=outfit_items, locate=location)
        if color_spec and not category and re.search(r"一套|整套|全套|\boutfits?\b", words):
            category_labels = EN_CATEGORIES if english else ZH_CATEGORIES
            outfit_items = [
                dict(color_spec, class_id="class/" + part, category=category_labels[part])
                for part in ("Top", "Bottoms")
            ]
            return query(intent="outfit", items=outfit_items, locate=location,
                         allow_neutral_pairing=True)
    matches = style_matches(text, words, chunks, category_length)
    if color_spec and len(matches) <= 1 and not (variant or price or colors or cameras) and (
            category or matches or location or color_spec["color_group"] or re.search(
                r"有|哪些|哪幾|品項|商品|款式|需要|想要|找|推薦|搭配|穿搭|\b(?:products?|items?|styles?|anything|have|show|list|what|which|need|want|recommend|outfit|wear|buy|get)\b",
                words)):
        size_match = re.search(r"\bsize\s+([a-z0-9.]+)|\b([a-z0-9.]+)\s*(?:號|碼|\bsize\b)", words)
        size = next(group for group in size_match.groups() if group is not None).upper() if size_match else None
        scope = dict(code=next(iter(matches))) if matches else category
        return query(intent="color_styles", **color_spec,
                     size=size, locate=location, **scope)
    if cameras and not (variant or price or colors) and (
            category or matches or re.search(
                r"商品|品項|款式|看[得見到]|有[什甚]麼|有哪些|有哪幾|賣[什甚]麼|擺[什甚]麼|放[什甚]麼|陳列|展示"
                r"|\b(?:products?|items?|styles?|visible|what(?:'s|\s+is|\s+are|\s+can|\s+does)?|show(?:s|ing)?|see|display(?:ed)?|list)\b",
                words)):
        if len(cameras) > 1 and not re.search(r"都|共同|皆|\bboth\b|\bcommon\b", words):
            raise error("請說明是否要找各鏡位都看得到的商品。", "Specify whether the styles must be visible from all listed views.")
        scope = dict(code=next(iter(matches))) if len(matches) == 1 else category
        color_filter = color_spec if color_spec else {}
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
        field = "name_en" if english else "name_zh"
        choices = [f"{chunks['style/' + code]['data'][field]} ({code})" for code in sorted(matches)]
        raise error("有幾款符合，你想查哪一款？「" + "」、「".join(choices) + "」",
                    "Which style do you mean? " + ", ".join(choices))
    code = next(iter(matches))
    style = chunks["style/" + code]["data"]
    if variant:
        style_colors = style["colors_zh"]
        color = match_color(text, words, style_colors, allow_short=True)
        size_text = re.sub(r"(?<=\d)\s+(?=cm\b)", "", words)
        size_text = size_text.replace(code.casefold(), "")
        size = next((size for size in sorted(style["sizes"], key=len, reverse=True)
                     if re.search(r"(?<![a-z0-9.])" + re.escape(size.casefold()) +
                                  r"(?![a-z0-9.])", size_text)), None)
        if not color or not size:
            raise error("SKU 查詢需要此款清單內的一個顏色和尺寸。",
                        "A SKU query needs one available color and size for this style.")
        return query(intent="variant", code=code, color=color, size=size,
                     color_en=color, color_zh=style_colors[color])
    if price:
        return query(intent="price", code=code)
    if colors:
        return query(intent="colors", code=code)
    if location:
        return query(intent="location", code=code)
    raise error("支援的查詢為價格、顏色、陳列位置／鏡位、指定顏色尺寸 SKU，以及鏡位內上衣。",
                "Ask about price, colors, display positions, camera views, or a SKU by color and size.")


def matched_colors(style_colors, item):
    if "color_values" in item:
        return [color for color in style_colors if color in item["color_values"]]
    if item.get("color"):
        return [item["color"]] if item["color"] in style_colors else []
    return list(style_colors)


def retrieve_graph(graph, chunks, query):
    ids = set()
    paths = []

    def add_views(style, path):
        for position in graph.objects(style, "displayedAt"):
            ids.add(position)
            cameras = graph.objects(position, "shownBy")
            ids.update(cameras)
            paths.extend(f"{path} → {position} → {camera}" for camera in cameras)

    if query["intent"] == "outfit":
        for item in query["items"]:
            def collect_outfit_item(spec):
                found = []
                for style, chunk in chunks.items():
                    if chunk["kind"] != "style":
                        continue
                    if spec.get("code") and style != "style/" + spec["code"]:
                        continue
                    if "class_id" in spec and spec["class_id"] not in ancestors(graph, graph.one(style, "type")):
                        continue
                    colors_hit = matched_colors(graph.objects(style, "color"), spec)
                    if "color_values" in spec and not colors_hit:
                        continue
                    variants = []
                    if spec.get("size"):
                        variants = [variant for variant in graph.objects(style, "hasVariant")
                                    if graph.one(variant, "color") in colors_hit
                                    and graph.one(variant, "size") == spec["size"]]
                        if not variants:
                            continue
                    found.append((style, colors_hit, variants))
                return found

            rows = collect_outfit_item(item)
            if not rows and not item.get("color_group") and item.get("color") in COLOR_FAMILIES:
                family = group_colors(graph, item["color"])
                fallback_rows = collect_outfit_item(dict(item, color_values=family, color_group="family"))
                if fallback_rows:
                    item["color_values"] = family
                    item["color_group"] = "family"
                    item["color_group_id"] = item["color"]
                    rows = fallback_rows

            if not rows and ids and query.get("allow_neutral_pairing") and item["class_id"] == "class/Bottoms":
                neutral = COLOR_GROUPS["neutral"]
                alternative = dict(item, color=None, color_en=neutral["en"], color_zh=neutral["zh"],
                                   color_values=group_colors(graph, "neutral"), color_group="neutral", color_group_id="neutral")
                rows = collect_outfit_item(alternative)
                if rows:
                    query["missing_bottom_color"] = item["color_en" if query.get("english") else "color_zh"]
                    item.update(alternative)

            for style, colors_hit, variants in rows:
                ids.update(variants)
                ids.add(style)
                category = graph.one(style, "type")
                if "class_id" in item:
                    class_path = f"{style} → {category}" + (
                        f" ⊑ {item['class_id']}" if category != item["class_id"] else "")
                    paths.append(class_path)
                if item.get("color_values"):
                    tag = item["color_en"] if item.get("color_group") else colors_hit[0]
                    paths.append(f"{style} → color/{tag} ({', '.join(colors_hit)})"
                                 if item.get("color_group") else f"{style} → color/{tag}")
                add_views(style, style)
    elif query["intent"] in ("color_styles", "camera_styles"):
        cameras = ["view/" + code for code in query.get("cameras", ())]

        def collect_color_styles(color_spec):
            found = []
            for style, chunk in chunks.items():
                if chunk["kind"] != "style":
                    continue
                colors_hit = matched_colors(graph.objects(style, "color"), color_spec)
                if "color_values" in color_spec and not colors_hit:
                    continue
                if query.get("code") and style != "style/" + query["code"]:
                    continue
                if "class_id" in query and query["class_id"] not in ancestors(graph, graph.one(style, "type")):
                    continue
                if any(style not in graph.objects(camera, "showsStyle") for camera in cameras):
                    continue
                variants = []
                if query.get("size"):
                    variants = [variant for variant in graph.objects(style, "hasVariant")
                                if graph.one(variant, "color") in colors_hit
                                and graph.one(variant, "size") == query["size"]]
                    if not variants:
                        continue
                found.append((style, colors_hit, variants))
            return found

        matched_rows = collect_color_styles(query)
        # If an exact base color (e.g. "Green" for "green pants") has no exact match, expand to its color family.
        if (not matched_rows and not query.get("color_group") and query.get("color") in COLOR_FAMILIES):
            family = group_colors(graph, query["color"])
            expanded = dict(query, color_values=family, color_group="family")
            fallback_rows = collect_color_styles(expanded)
            if fallback_rows:
                query["color_values"] = family
                query["color_group"] = "family"
                query["color_group_id"] = query["color"]
                matched_rows = fallback_rows

        for style, colors_hit, variants in matched_rows:
            ids.update(variants)
            ids.add(style)
            if query.get("color_values"):
                paths.append(f"{style} → color/{query['color_en']} ({', '.join(colors_hit)})"
                             if query.get("color_group") else f"{style} → color/{query['color_en']}")
            if query.get("locate"):
                add_views(style, style)
            for camera in cameras:
                ids.add(camera)
                for position in graph.objects(camera, "showsPosition"):
                    if graph.one(position, "displays") == style:
                        ids.add(position)
                        path = f"{camera} → {position} → {style}"
                        if "class_id" in query:
                            category = graph.one(style, "type")
                            path += f" → {category}"
                            if category != query["class_id"]:
                                path += f" ⊑ {query['class_id']}"
                        paths.append(path)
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
            if "color_values" in query and not matched_colors(graph.objects("style/" + doc["code"], "color"), query):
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
                    paths.insert(0, f"{style} → {variant} [{query['color_en']}, {query['size']}]")
    return [chunks[doc] for doc in sorted(ids)], paths


def explain_decomposition(graph, question, query, evidence, paths):
    """Describe how GraphRAG parsed, aligned, expanded, and traversed the user's question."""
    intent = query["intent"]
    has_zh = bool(re.search(r"[\u3400-\u9fff]", question))
    intent_labels = {
        "outfit": "Compound outfit recommendation",
        "variant": "SKU lookup & display visibility",
        "camera_styles": "Camera-view visibility & filtering",
        "color_styles": "Color & category filtering",
        "location": "Style display & camera routing",
        "category": "Category hierarchy lookup",
        "category_location": "Category display & camera routing",
        "price": "Style price lookup",
        "colors": "Style colorway lookup",
        "price_limit": "Price-bound filtering",
        "price_extreme": "Price extrema aggregation",
    }

    def class_desc(class_id):
        if not class_id:
            return None
        short = class_id.rsplit("/", 1)[1]
        if class_id.startswith("class/category/"):
            return f"cat:{short}"
        subs = sorted(sub.rsplit("/", 1)[1] for sub in graph.subjects("subClassOf", class_id))
        if subs:
            return f"cls:{short} (rdfs:subClassOf → {', '.join(subs)})"
        return f"cls:{short}"

    def color_desc(spec):
        if not spec.get("color_values"):
            return None
        if spec.get("color_group") == "family":
            return f"{spec['color_en']} family → {{{', '.join(spec['color_values'])}}}"
        if spec.get("color_group"):
            return f"{spec['color_en']} group → {{{', '.join(spec['color_values'])}}}"
        return f"schema:color = {spec['color_en']}"

    subqueries = []
    if intent == "outfit":
        for idx, item in enumerate(query["items"], 1):
            filters = []
            if item.get("code"):
                filters.append(f"Style: style:{item['code']}")
            if item.get("class_id"):
                filters.append(f"Class: {class_desc(item['class_id'])}")
            cd = color_desc(item)
            if cd:
                filters.append(f"Color: {cd}")
            if item.get("size"):
                filters.append(f"Size: {item['size']}")
            label = " ".join(p for p in (item.get("color_en"), item.get("category") or item.get("code")) if p)
            subqueries.append(dict(
                title=f"Sub-query {idx} · {label or 'Item filter'}",
                filters=filters,
                traversal="Style → displayedAt → DisplayPosition → shownBy → CameraView",
            ))
    elif intent == "variant":
        subqueries.append(dict(
            title="Branch A · SKU variant resolution",
            filters=[f"Style: style:{query['code']}", f"Color: {query['color_en']}", f"Size: {query['size']}"],
            traversal=f"style:{query['code']} → schema:hasVariant → Variant",
        ))
        subqueries.append(dict(
            title="Branch B · Display & camera visibility",
            filters=[f"Style: style:{query['code']}"],
            traversal=f"style:{query['code']} → qu:displayedAt → DisplayPosition → qu:shownBy → CameraView",
        ))
    elif intent == "camera_styles":
        cams = ", ".join("view:" + c for c in query["cameras"])
        filters = [f"Camera: {cams}"]
        if query.get("code"):
            filters.append(f"Style: style:{query['code']}")
        if query.get("class_id"):
            filters.append(f"Class: {class_desc(query['class_id'])}")
        cd = color_desc(query)
        if cd:
            filters.append(f"Color: {cd}")
        traversal = "CameraView → qu:showsPosition → DisplayPosition → qu:displays → Style"
        if query.get("class_id"):
            traversal += " → rdf:type / rdfs:subClassOf"
        subqueries.append(dict(title="Graph traversal query", filters=filters, traversal=traversal))
    else:
        filters = []
        if query.get("code"):
            filters.append(f"Style: style:{query['code']}")
        if query.get("camera"):
            filters.append(f"Camera: view:{query['camera']}")
        if query.get("class_id"):
            filters.append(f"Class: {class_desc(query['class_id'])}")
        cd = color_desc(query)
        if cd:
            filters.append(f"Color: {cd}")
        if query.get("size"):
            filters.append(f"Size: {query['size']}")
        if intent == "price_limit":
            op = "≤" if query["inclusive"] else "<"
            filters.append(f"Constraint: qu:priceTWD {op} NT${query['limit']:,}")
        elif intent == "price_extreme":
            filters.append("Aggregation: MAX(qu:priceTWD)" if query["highest"] else "Aggregation: MIN(qu:priceTWD)")
        traversal_map = {
            "price": f"style:{query.get('code', '')} → qu:priceTWD",
            "colors": f"style:{query.get('code', '')} → schema:color",
            "location": f"style:{query.get('code', '')} → qu:displayedAt → DisplayPosition → qu:shownBy → CameraView",
            "category": "Style → rdf:type → Category ⊑ Superclass",
            "category_location": "Superclass ⊒ Category ← Style → displayedAt → Position → shownBy → CameraView",
            "color_styles": "Style → schema:color" + (" → displayedAt → Position → shownBy → CameraView" if query.get("locate") else ""),
            "price_limit": "Style → qu:priceTWD (filter)",
            "price_extreme": ("CameraView → showsPosition → displays → " if query.get("camera") else "") + "Style → qu:priceTWD (aggregate)",
        }
        subqueries.append(dict(
            title="Structured KG query",
            filters=filters or ["Scope: 1F Menswear Styles"],
            traversal=traversal_map.get(intent, "Knowledge Graph lookup"),
        ))

    by_kind = Counter(chunk["kind"] for chunk in evidence)
    steps = [
        dict(
            stage="1. Parse & Align",
            detail=("Chinese input aligned to English ontology & entities" if has_zh
                    else "English input parsed into canonical KG entities")
                   + f" · Intent: {intent_labels.get(intent, intent)}",
        ),
    ]
    expansions = []
    specs = query["items"] if intent == "outfit" else [query]
    for spec in specs:
        if spec.get("class_id") and not spec["class_id"].startswith("class/category/"):
            expansions.append(class_desc(spec["class_id"]))
        if spec.get("color_group"):
            expansions.append(color_desc(spec))
    if expansions:
        steps.append(dict(stage="2. Ontology & Semantic Expansion", detail=" ; ".join(dict.fromkeys(expansions))))
    steps.append(dict(
        stage=f"{len(steps) + 1}. Graph Traversal",
        detail=f"Retrieved {by_kind.get('style', 0)} style(s), {by_kind.get('position', 0)} position(s), "
               f"{by_kind.get('view', 0)} view(s)"
               + (f", {by_kind['variant']} SKU(s)" if by_kind.get("variant") else "")
               + (f" across {len(paths)} path(s)" if paths else ""),
    ))
    if intent == "outfit":
        _, shared = outfit_groups(query, evidence, english=True)
        steps.append(dict(
            stage=f"{len(steps) + 1}. Cross-Query Join",
            detail=(f"Found {len(shared)} shared camera view(s): {', '.join(v['camera'] for v in shared)}"
                    if shared else "Grouped matching styles per sub-query with display views"),
        ))
    return dict(
        input=question.strip(),
        language="Chinese → English KG" if has_zh else "English → English KG",
        intent=intent_labels.get(intent, intent),
        subqueries=subqueries,
        steps=steps,
    )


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
        matched_item = None
        if intent == "outfit":
            for item in query["items"]:
                if item.get("code") and item["code"] != data["code"]:
                    continue
                if "class_id" in item and item["class_id"] not in ancestors(graph, graph.one(style, "type")):
                    continue
                if "color_values" in item and not matched_colors(graph.objects(style, "color"), item):
                    continue
                matched_item = item
                break
        effective_target_class = (matched_item.get("class_id") if matched_item else target_class)
        if effective_target_class:
            category = graph.one(style, "type")
            fact(style, "type", category)
            current = category
            while current != effective_target_class:
                parent = next(parent for parent in graph.objects(current, "subClassOf")
                              if effective_target_class in ancestors(graph, parent))
                fact(current, "subClassOf", parent)
                current = parent
            if category != effective_target_class:
                steps.append(dict(rule="RDFS subclass",
                                  statement=dict(subject=style, predicate="type",
                                                 object=effective_target_class, kind="iri")))

        if intent in ("price", "price_limit", "price_extreme"):
            fact(style, "priceTWD", str(data["price"]))
            if intent == "price_limit":
                operator = "≤" if query["inclusive"] else "<"
                steps.append(dict(rule="Price filter",
                                  note=f"NT${data['price']:,} {operator} NT${query['limit']:,}"))
            if intent == "price_extreme":
                aggregation = "MAX" if query["highest"] else "MIN"
                operator = "=" if data["price"] == extreme else ("<" if query["highest"] else ">")
                steps.append(dict(rule=f"{aggregation}(qu:priceTWD) across {len(candidates)} eligible styles",
                                  note=f"NT${data['price']:,} {operator} NT${extreme:,}"))
        if intent == "colors":
            for color in graph.objects(style, "color"):
                fact(style, "color", color)
        color_source = matched_item if matched_item is not None else query
        if color_source.get("color_values") and intent != "variant":
            colors_hit = matched_colors(graph.objects(style, "color"), color_source)
            for color_hit in colors_hit:
                fact(style, "color", color_hit)
                if group := color_source.get("color_group_id"):
                    color_node = "color/" + color_hit
                    fact(style, "hasColor", color_node)
                    fact(color_node, "inColorGroup", "color-group/" + group)
            if color_source.get("color_group"):
                steps.append(dict(
                    rule=color_source["color_en"],
                    note=f"Colors(style:{data['code']}) ∩ "
                         f"{{{', '.join(color_source['color_values'])}}} = {{{', '.join(colors_hit)}}}"))
            elif colors_hit:
                steps.append(dict(rule="Color filter", note=f"schema:color = {colors_hit[0]}"))
        if variants:
            style_variants = set(graph.objects(style, "hasVariant"))
            for variant in variants:
                identifier = variant["id"]
                if identifier not in style_variants:
                    continue
                fact(style, "hasVariant", identifier)
                for predicate in ("color", "size", "identifier"):
                    fact(identifier, predicate, graph.one(identifier, predicate))
                steps.append(dict(rule="SKU filter",
                                  note=f"color = {graph.one(identifier, 'color')} ∧ "
                                       f"size = {graph.one(identifier, 'size')} ⇒ {variant['data']['sku']}"))

        for position in graph.objects(style, "displayedAt"):
            if position not in positions:
                continue
            fact(position, "displays", style)
            if intent != "tops":
                steps.append(dict(rule="OWL inverse",
                                  statement=graph.statement(style, "displayedAt", position)))
            for camera in graph.objects(position, "shownBy"):
                if camera not in views:
                    continue
                fact(camera, "showsPosition", position)
                if intent != "tops":
                    steps.append(dict(rule="OWL inverse",
                                      statement=graph.statement(position, "shownBy", camera)))
                steps.append(dict(rule="OWL property chain",
                                  via=position,
                                  statement=graph.statement(camera, "showsStyle", style)))
        if len(query.get("cameras", ())) > 1:
            cameras = " ∩ ".join(f"Visible(view:{camera})" for camera in query["cameras"])
            steps.append(dict(rule="Shared visibility", note=f"style:{data['code']} ∈ {cameras}"))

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
        "class/category/" + doc["category"], "class/" + CATEGORY_PARENTS[doc["category"]])),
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


def outfit_groups(query, retrieved, *, english=True):
    """Build structured style groups and shared-view outfit pairings for compound queries."""
    if query["intent"] != "outfit":
        return [], []
    by_kind = defaultdict(list)
    for chunk in retrieved:
        by_kind[chunk["kind"]].append(chunk["data"])
    name_field = "name_en" if english else "name_zh"
    groups = []
    for item in query["items"]:
        styles = by_kind["style"]
        if item.get("code"):
            styles = [doc for doc in styles if doc["code"] == item["code"]]
        elif "class_id" in item:
            styles = category_styles(item, styles)
        matched = []
        for doc in styles:
            colors_hit = matched_colors(doc["colors"], item)
            if "color_values" in item and not colors_hit:
                continue
            if item.get("size"):
                variant_ok = any(
                    v["code"] == doc["code"] and v["color"] in colors_hit and v["size"] == item["size"]
                    for v in by_kind["variant"])
                if not variant_ok:
                    continue
            slots, cameras = display_and_views(doc["code"], by_kind)
            display_colors = colors_hit if english else [doc["colors_zh"][c] for c in colors_hit]
            matched.append(dict(
                code=doc["code"], name=doc[name_field], name_en=doc["name_en"],
                colors=display_colors, slots=slots, cameras=cameras))
        color_label = (item.get("color_en") if english else item.get("color_zh")) or ""
        cat_label = item.get("category") or (
            matched[0]["name"] if item.get("code") and matched else ("styles" if english else "款式"))
        if english:
            title = f"{color_label} {cat_label}".strip()
            title = title[:1].upper() + title[1:]
        else:
            title = f"{color_label}{cat_label}"
        groups.append(dict(title=title, styles=matched))

    shared_views = []
    if len(groups) >= 2 and all(group["styles"] for group in groups):
        view_sets = [{cam for style in group["styles"] for cam in style["cameras"]} for group in groups]
        common = sorted(set.intersection(*view_sets), key=lambda cam: int(cam.split("-")[1]))
        for cam in common:
            picks = [
                dict(group=group["title"],
                     styles=[style["name"] for style in group["styles"] if cam in style["cameras"]])
                for group in groups
            ]
            shared_views.append(dict(camera=cam, picks=picks))
    return groups, shared_views


def answer(query, retrieved, *, show_positions=True):
    """Shared grounded answer generator. Only retrieved source evidence may enter the answer."""
    by_kind = defaultdict(list)
    for chunk in retrieved:
        by_kind[chunk["kind"]].append(chunk["data"])
    intent = query["intent"]
    en = query.get("english", False)
    name_field = "name_en" if en else "name_zh"
    if intent == "outfit":
        groups, shared_views = outfit_groups(query, retrieved, english=en)
        parts = []
        for group in groups:
            if not group["styles"]:
                parts.append(f"{group['title']}: no matching styles found" if en else f"{group['title']}：查無符合款式")
                continue
            entries = []
            for s in group["styles"]:
                detail = []
                if s["colors"]:
                    detail.append((", " if en else "、").join(s["colors"]))
                if s["cameras"]:
                    detail.append(("views " if en else "鏡位 ") + (", " if en else "、").join(s["cameras"]))
                entries.append(f"{s['name']} ({'; '.join(detail)})" if en else f"{s['name']}（{'；'.join(detail)}）")
            parts.append(f"{group['title']} ({len(group['styles'])}): " + ", ".join(entries)
                         if en else f"{group['title']}（{len(group['styles'])} 款）：" + "、".join(entries))
        summary = ". ".join(parts) + "." if en else "。".join(parts) + "。"
        if missing_color := query.get("missing_bottom_color"):
            summary = (f"The catalog has no {missing_color.lower()} bottoms. "
                       f"You can pair the top with neutral-color bottoms. {summary}" if en else
                       f"清單目前沒有{missing_color}褲子，上衣可以搭配中性色褲子。{summary}")
        if shared_views:
            if en:
                pair_text = "; ".join(
                    f"{v['camera']} (" + " + ".join("/".join(p["styles"]) for p in v["picks"]) + ")"
                    for v in shared_views)
                summary += f" Same-view outfit options: {pair_text}."
            else:
                pair_text = "；".join(
                    f"{v['camera']}（" + " ＋ ".join("／".join(p["styles"]) for p in v["picks"]) + "）"
                    for v in shared_views)
                summary += f" 同一鏡位可同時看到的搭配：{pair_text}。"
        return summary
    if intent == "color_styles":
        styles = [doc for doc in by_kind["style"] if matched_colors(doc["colors"], query)
                  and (not query.get("code") or query["code"] == doc["code"])]
        if "class_id" in query:
            styles = category_styles(query, styles)
        size = query.get("size")
        if size:
            variant_codes = {doc["code"] for doc in by_kind["variant"]
                             if doc["color"] in (query.get("color_values") or ()) and doc["size"] == size}
            styles = [doc for doc in styles if doc["code"] in variant_codes]
        color = query["color_en"] if en else query["color_zh"]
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
        matched_styles = [
            doc for doc in styles
            if set(query["cameras"]).issubset(display_and_views(doc["code"], by_kind)[1])
            and ("color_values" not in query or matched_colors(doc["colors"], query))
            and (not query.get("code") or query["code"] == doc["code"])
        ]
        single_camera = query["cameras"][0] if len(query["cameras"]) == 1 else None
        camera_slots = (
            set(next((doc["slots"] for doc in by_kind["view"] if doc["camera"] == single_camera), ()))
            if single_camera else set()
        )
        formatted = []
        for doc in matched_styles:
            label = doc[name_field]
            if show_positions and single_camera:
                slots = [slot for slot in display_and_views(doc["code"], by_kind)[0] if slot in camera_slots]
                if slots:
                    slot_text = (", " if en else "、").join(map(str, slots))
                    label += f" (position {slot_text})" if en else f"（位置 {slot_text}）"
            formatted.append(label)
        names = (", " if en else "、").join(formatted)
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
                    and ("color_values" not in query or matched_colors(doc["colors"], query))
                    for doc in styles)
        if en:
            bound = "at or below" if query["inclusive"] else "under"
            scope = query.get("category", "1F menswear")
            if "color" in query:
                scope = f"{query['color_en']} {scope}"
            return f"{count} {'style' if count == 1 else 'styles'} {bound} NT${limit:,} · {scope}"
        bound = "以下" if query["inclusive"] else "低於"
        scope = query.get("category", "款式")
        return f"1F 男裝區有 {count} 款{query.get('color_zh', '')}{scope}符合{bound} NT${limit:,} 的條件。"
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
        styles = {doc["code"]: doc for doc in by_kind["style"] if CATEGORY_PARENTS[doc["category"]] == "Top"}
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
            return (f"{name}: {', '.join(style['colors'])}." if style
                    else "The retrieved evidence does not confirm the colors.")
        return (f"{name}：{'、'.join(style['colors_zh'][c] for c in style['colors'])}" if style
                else "證據不足，無法確認配色。")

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
    """Degree centrality on the undirected style × display-position bipartite projection."""
    bipartite = nx.Graph()
    styles = sorted({subject for subject, _, relation in graph.network.edges(keys=True)
                     if relation == "displayedAt"})
    slots = sorted(graph.subjects("type", "class/DisplayPosition"))
    bipartite.add_nodes_from(styles, bipartite="style")
    bipartite.add_nodes_from(slots, bipartite="position")
    for style in styles:
        for slot in graph.objects(style, "displayedAt"):
            bipartite.add_edge(style, slot)
    centrality = nx.degree_centrality(bipartite)
    results = [dict(code=style.removeprefix("style/"), name=graph.one(style, "name"),
                    positions=[int(slot.split("/")[-1]) for slot in graph.objects(style, "displayedAt")],
                    degree=bipartite.degree(style), centrality=centrality[style])
               for style in styles]
    return sorted(results, key=lambda result: (-result["degree"], result["code"]))


def spatial_analytics(graph):
    """Graph ML & structural analytics on the CameraView–DisplayPosition–Style–Zone graph."""
    spatial = nx.Graph()
    views = sorted(graph.subjects("type", "class/CameraView"))
    slots = sorted(graph.subjects("type", "class/DisplayPosition"))
    styles = sorted({subject for subject, _, relation in graph.network.edges(keys=True)
                     if relation == "displayedAt"})
    for view in views:
        spatial.add_node(view, kind="view", label=graph.one(view, "name"))
        for slot in graph.objects(view, "showsPosition"):
            spatial.add_edge(view, slot, relation="showsPosition")
    for slot in slots:
        spatial.add_node(slot, kind="position", label=graph.one(slot, "name"))
        style = graph.one(slot, "displays")
        zone = graph.one(slot, "inZone")
        spatial.add_node(style, kind="style", label=graph.one(style, "name"))
        spatial.add_node(zone, kind="zone", label=graph.one(zone, "name"))
        spatial.add_edge(slot, style, relation="displays")
        spatial.add_edge(slot, zone, relation="inZone")

    components = []
    for index, members in enumerate(
            sorted(nx.connected_components(spatial), key=lambda nodes: (-len(nodes), sorted(nodes)[0])), 1):
        components.append(dict(
            id=index,
            size=len(members),
            views=sorted(node.removeprefix("view/") for node in members if node.startswith("view/")),
            zones=sorted(node.removeprefix("zone/") for node in members if node.startswith("zone/")),
            styles=sorted(node.removeprefix("style/") for node in members if node.startswith("style/")),
        ))

    betweenness = nx.betweenness_centrality(spatial)
    top_bridges = [
        dict(id=node, kind=spatial.nodes[node]["kind"], label=spatial.nodes[node]["label"],
             betweenness=round(score, 6))
        for node, score in sorted(betweenness.items(), key=lambda item: (-item[1], item[0]))[:10]
    ]

    raw_communities = sorted(
        nx.community.greedy_modularity_communities(spatial),
        key=lambda nodes: (-len(nodes), sorted(nodes)[0]),
    )
    modularity = nx.community.modularity(spatial, raw_communities)
    communities = []
    for index, members in enumerate(raw_communities, 1):
        style_nodes = sorted(node for node in members if node.startswith("style/"))
        communities.append(dict(
            id=index,
            size=len(members),
            views=sorted(node.removeprefix("view/") for node in members if node.startswith("view/")),
            zones=sorted(node.removeprefix("zone/") for node in members if node.startswith("zone/")),
            categories=sorted({graph.one(node, "type").removeprefix("class/category/") for node in style_nodes}),
            styles=[dict(code=node.removeprefix("style/"), name=graph.one(node, "name")) for node in style_nodes],
        ))

    visual_exposure = sorted(
        [
            dict(code=style.removeprefix("style/"), name=graph.one(style, "name"),
                 positions=[int(slot.split("/")[-1]) for slot in graph.objects(style, "displayedAt")],
                 views=sorted(view.removeprefix("view/") for view in graph.subjects("showsStyle", style)),
                 view_count=len(graph.subjects("showsStyle", style)))
            for style in styles
        ],
        key=lambda item: (-item["view_count"], -len(item["positions"]), item["code"]),
    )

    return dict(
        nodes=spatial.number_of_nodes(),
        edges=spatial.number_of_edges(),
        connected_components=components,
        betweenness_top=top_bridges,
        community_detection=dict(
            method="greedy_modularity_communities",
            modularity=round(modularity, 6),
            count=len(communities),
            communities=communities,
        ),
        style_visual_exposure=visual_exposure[:8],
    )


def compare(graph, chunks, retriever, limit, text):
    query = parse_question(text, chunks, graph=graph)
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
    counts["color"] = len(graph.subjects("type", "class/Color"))
    counts["color_group"] = len(graph.subjects("type", "class/ColorGroup"))
    data = dict(counts=counts, triples=sum(1 for _ in graph.triples()), chunks=len(chunks),
                excluded_sku_rows=excluded, location_discrepancies=discrepancies,
                categories=dict(Counter(row["data"]["category"] for row in chunks.values()
                                        if row["kind"] == "style")),
                analytics=analytics(graph), graph_ml=spatial_analytics(graph), comparison=[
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
                          if key not in ("comparison", "analytics", "graph_ml")}, ensure_ascii=False, indent=2))
        return
    if not GRAPH_FILE.is_file():
        parser.error("請先執行 build")
    graph = Graph.load()
    if args.command == "analytics":
        print("[1] Display Degree Centrality (Style × DisplayPosition bipartite graph)")
        for item in analytics(graph)[:6]:
            print(f"  {item['name']}  {item['code']}  degree={item['degree']}  "
                  f"centrality={item['centrality']:.4f}  positions={item['positions']}")
        ml = spatial_analytics(graph)
        print(f"\n[2] Visual Connectivity ({ml['nodes']} nodes, {ml['edges']} edges · "
              f"{len(ml['connected_components'])} connected components)")
        for comp in ml["connected_components"]:
            print(f"  Component {comp['id']}: size={comp['size']}  views={comp['views']}  zones={comp['zones']}")
        print("\n[3] Visual Bridge Hubs (Betweenness Centrality, top 8)")
        for node in ml["betweenness_top"][:8]:
            print(f"  {node['id']:18s} ({node['kind']:8s})  {node['label']:10s}  "
                  f"betweenness={node['betweenness']:.4f}")
        cd = ml["community_detection"]
        print(f"\n[4] Spatial Merchandising Communities ({cd['method']}, "
              f"count={cd['count']}, modularity={cd['modularity']:.4f})")
        for comm in cd["communities"]:
            print(f"  C{comm['id']} (n={comm['size']}): views={comm['views']}  zones={comm['zones']}  "
                  f"categories={comm['categories']}")
        print("\n[5] Top Style Visual Exposure (inferred showsStyle degree)")
        for item in ml["style_visual_exposure"][:6]:
            print(f"  {item['name']}  {item['code']}  views={item['view_count']} {item['views']}  "
                  f"positions={item['positions']}")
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
