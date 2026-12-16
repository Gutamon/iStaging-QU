"""QU demo shop. The catalog is read-only and cart/order state lives in SQLite."""
import argparse
from collections import deque
from contextlib import closing, contextmanager
from http import HTTPStatus
import json
import os
from pathlib import Path
import re
import secrets
from socketserver import ThreadingMixIn
import sqlite3
from wsgiref.simple_server import WSGIServer, make_server

from qu_kg import Graph, answer, category_styles, extreme_styles, location_rows, parse_question, rdf_proof, read_chunks, retrieve_graph
from qu_kg import GRAPH_FILE, build_outputs
from qu_kg import STORE_HEADER_ROW, STORE_WORKBOOK, load_labels, norm, workbook_rows

HERE = Path(__file__).resolve().parent
UI = HERE / "shop_ui"
TOUR_ORIGIN = "https://livetour.istaging.com"
SHARED_CART_ID = "qu-demo"
OPERATION_KEY = re.compile(r"[0-9a-f-]{32,36}")
DEFAULT_ANCESTORS = "'self' https://istaging.com https://*.istaging.com https://istaging.co https://*.istaging.co"
OUT_OF_SCOPE = "This question is outside the scope of our store services."
REGIONS = {
    "長褲": "bottom", "西裝褲": "bottom", "短褲": "shorts",
    "西裝外套": "jacket", "外套": "jacket", "襪": "socks", "鞋": "shoes",
    "T恤": "tee", "短袖": "tee", "長袖": "shirt", "襯衫": "shirt", "內衣": "tee",
    "內褲": "briefs",
}
ACCESSORIES = {"QU-M-AC-001": "belt", "QU-M-AC-002": "cap"}
PALETTE = {
    "深藍": "#23384e", "藍色": "#48739a", "淺藍": "#a0bfd3", "深灰": "#484d53",
    "灰色": "#8c8e91", "白色": "#f8f7f2", "米白": "#ebe4d1", "黑色": "#292b2d",
    "綠色": "#507b59", "橄欖綠": "#6f7550", "米色": "#cdbd9e", "卡其": "#b49b6f",
    "棕色": "#844f37", "紅色": "#ae493f", "粉紅": "#d890a4",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS shop_cart (
  id TEXT PRIMARY KEY,
  revision INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS shop_game (
  cart_id TEXT PRIMARY KEY REFERENCES shop_cart(id),
  game_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shop_mission (
  cart_id TEXT PRIMARY KEY REFERENCES shop_cart(id),
  goal TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shop_item (
  cart_id TEXT NOT NULL REFERENCES shop_cart(id),
  sku TEXT NOT NULL,
  product TEXT NOT NULL,
  quantity INTEGER NOT NULL CHECK (quantity BETWEEN 1 AND 99),
  PRIMARY KEY (cart_id, sku)
);
CREATE TABLE IF NOT EXISTS shop_order (
  id TEXT PRIMARY KEY,
  cart_id TEXT NOT NULL REFERENCES shop_cart(id),
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
  total_twd INTEGER NOT NULL,
  items TEXT NOT NULL,
  mission_result TEXT
);
CREATE TABLE IF NOT EXISTS shop_operation (
  cart_id TEXT NOT NULL REFERENCES shop_cart(id),
  request_id TEXT NOT NULL,
  signature TEXT NOT NULL,
  order_id TEXT REFERENCES shop_order(id),
  PRIMARY KEY (cart_id, request_id)
);
"""


class ShopError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def load_catalog(labels=None, colors_by_code=None):
    if labels is None or colors_by_code is None:
        labels, colors_by_code = load_labels()
    styles = {}
    for _, row in workbook_rows(STORE_WORKBOOK, "款式", STORE_HEADER_ROW):
        if not row["款號"]:
            continue
        code = norm(row["款號"]).upper()
        category = norm(row["分類"])
        price = row["價格(NT$)"]
        if code in styles or type(price) is not int or price < 0:
            raise ValueError(f"款式重複或售價無效：{code}")
        name, name_en = labels[code]
        styles[code] = dict(style=code, name=name, nameEn=name_en, category=category,
                            price=price, shape=ACCESSORIES.get(code) or REGIONS.get(category))
    colors_by_sku_code = {}
    for _, row in workbook_rows(STORE_WORKBOOK, "色碼對照", STORE_HEADER_ROW):
        sku_code = norm(row["色碼"] or "").upper()
        color_code = norm(row["顏色代碼"] or "").upper()
        if not sku_code or sku_code in colors_by_sku_code or color_code not in colors_by_code:
            raise ValueError(f"色碼對照無效：{sku_code} → {color_code}")
        colors_by_sku_code[sku_code] = colors_by_code[color_code]

    catalog = {}
    for _, row in workbook_rows(STORE_WORKBOOK, "SKU明細", STORE_HEADER_ROW):
        if not row["SKU"]:
            continue
        sku = norm(row["SKU"]).upper()
        if sku in catalog:
            raise ValueError(f"SKU 重複：{sku}")
        style = styles[norm(row["款號"]).upper()]
        color_code = norm(row["色碼"]).upper()
        color, color_en = colors_by_sku_code[color_code]
        variant = f"{style['style']}-{color_code}"
        catalog[sku] = dict(style, sku=sku, variant=variant, color=color,
                            size=norm(row["尺寸"]), colorEn=color_en, swatch=PALETTE.get(color))
    if not catalog:
        raise ValueError("商品目錄為空")
    return catalog


class Shop:
    def __init__(self, database):
        self.graph = Graph.load()
        self.graph_chunks = read_chunks(self.graph)
        self.labels, colors_by_code = load_labels()
        self.colors = dict(colors_by_code.values())
        self.catalog = load_catalog(self.labels, colors_by_code)
        self.variants = {}
        self.legacy_variants = {}
        for item in self.catalog.values():
            old_code = item["sku"].rsplit("-", 1)[0]
            if old_code != item["variant"]:
                self.legacy_variants[old_code] = item["variant"]
            variant = self.variants.setdefault(item["variant"], {
                "name": item["name"], "nameEn": item["nameEn"], "color": item["color"],
                "colorEn": item["colorEn"], "price": item["price"], "sizes": [],
            })
            variant["sizes"].append({"size": item["size"], "sku": item["sku"]})
        self.database = Path(database).resolve()
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self.previews = deque(maxlen=64)
        self.assets = {
            "/assets/tour.js": ("text/javascript; charset=utf-8", (UI / "tour.js").read_bytes()),
            "/assets/floor-plan-1f.png": ("image/png", (UI / "floor-plan-1f.png").read_bytes()),
            "/tour": ("text/html; charset=utf-8", (UI / "tour.html").read_bytes()),
            "/assets/shop.css": ("text/css; charset=utf-8", (UI / "shop.css").read_bytes()),
            "/assets/shop.js": ("text/javascript; charset=utf-8", (UI / "shop.js").read_bytes()),
            "/favicon.ico": ("image/png", (UI / "favicon.png").read_bytes()),
        }
        self.page = (UI / "index.html").read_bytes()
        self.ancestors = os.environ.get("QU_FRAME_ANCESTORS", DEFAULT_ANCESTORS)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript(SCHEMA)
            self.initialize_shared_cart(db)
            db.execute("INSERT OR IGNORE INTO shop_game SELECT cart_id, lower(hex(randomblob(8))) FROM shop_mission")
            cart = self.cart(db, SHARED_CART_ID)
            mission = cart["mission"]
            if mission and mission["version"] in (1, 2):
                target = mission["targets"][0]
                for candidate in mission["targets"]:
                    matches = [item for item in cart["items"] if item["variant"] == candidate["variant"]
                               and (not candidate.get("size") or item["size"] == candidate["size"])]
                    if matches:
                        target = dict(candidate, size=max(matches, key=lambda item: item["quantity"])["size"])
                        break
                if not target.get("size"):
                    target = dict(target, size=secrets.choice(self.variants[target["variant"]]["sizes"])["size"])
                target = dict(target, count=1)
                target.pop("have", None)
                goal = dict(id=mission["id"], version=3, title=mission["title"], targets=[target])
                db.execute("UPDATE shop_mission SET goal=? WHERE cart_id=?", (json.dumps(goal), SHARED_CART_ID))
                db.execute("UPDATE shop_cart SET revision=revision+1 WHERE id=?", (SHARED_CART_ID,))

    @staticmethod
    def initialize_shared_cart(db):
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM shop_cart WHERE id = ?", (SHARED_CART_ID,)).fetchone():
            return
        revision = db.execute("SELECT COALESCE(MAX(revision) + 1, 0) FROM shop_cart").fetchone()[0]
        db.execute("INSERT INTO shop_cart VALUES (?, ?)", (SHARED_CART_ID, revision))
        # Keep the earliest product snapshot when the same SKU was added from multiple pages.
        db.execute("""
            INSERT INTO shop_item (cart_id, sku, product, quantity)
            SELECT ?, sku, product, quantity FROM (
                SELECT sku, product, SUM(quantity) OVER (PARTITION BY sku) AS quantity,
                       ROW_NUMBER() OVER (PARTITION BY sku ORDER BY rowid) AS first_item
                FROM shop_item
            ) WHERE first_item = 1
            """, (SHARED_CART_ID,))
        db.execute("UPDATE shop_order SET cart_id = ?", (SHARED_CART_ID,))
        db.execute("""
            INSERT INTO shop_operation (cart_id, request_id, signature, order_id)
            SELECT ?, request_id, signature, order_id FROM shop_operation
            """, (SHARED_CART_ID,))
        db.execute("DELETE FROM shop_item WHERE cart_id <> ?", (SHARED_CART_ID,))

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.database, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db

    @staticmethod
    def revision(db, cart_id):
        row = db.execute("SELECT revision FROM shop_cart WHERE id = ?", (cart_id,)).fetchone()
        if row is None:
            raise ShopError(404, "This cart could not be found.")
        return row["revision"]

    def localize_snapshot(self, item):
        names = self.labels.get(item["style"])
        variant = item.get("variant")
        if variant in self.legacy_variants:
            item = dict(item, variant=self.legacy_variants[variant])
        return dict(item, nameEn=item.get("nameEn") or (names[1] if names else item["style"]),
                    colorEn=item.get("colorEn") or self.colors.get(item["color"], "Unlisted color"))

    def new_mission(self):
        title, groups = secrets.choice([
            ("Weekend walk", ["T恤", "長褲"]),
            ("Gym day", ["短褲", "襪", "鞋"]),
            ("Office hours", ["襯衫", "西裝褲"]),
            ("Cool evening", ["長袖", "外套"]),
            ("City break", ["配件", "短袖", "鞋"]),
        ])
        group = secrets.choice(groups)
        product = secrets.choice([p for p in self.catalog.values() if p["category"] == group])
        target = dict(variant=product["variant"], name=product["nameEn"],
                      color=product["colorEn"], size=product["size"], count=1)
        return dict(id=secrets.token_hex(8), version=3, title=title, targets=[target])

    @staticmethod
    def grade(goal, items):
        missing = []
        for target in goal["targets"]:
            target["have"] = sum(i["quantity"] for i in items if i["variant"] == target["variant"]
                                 and (not target.get("size") or i["size"] == target["size"]))
            need = target["count"] - target["have"]
            if need > 0:
                missing.append(f"{need} × {target['color']} {target['name']} · Size {target.get('size', 'Any')}")
        return dict(goal, missing=missing, passed=not missing)

    def cart(self, db, cart_id):
        revision = self.revision(db, cart_id)
        items = [self.localize_snapshot(dict(json.loads(row["product"]), quantity=row["quantity"]))
                 for row in db.execute(
                     "SELECT product, quantity FROM shop_item WHERE cart_id = ? ORDER BY rowid",
                     (cart_id,))]
        total = sum(item["price"] * item["quantity"] for item in items)
        game = db.execute("SELECT game_id FROM shop_game WHERE cart_id=?", (cart_id,)).fetchone()
        row = db.execute("SELECT goal FROM shop_mission WHERE cart_id=?", (cart_id,)).fetchone()
        return dict(revision=revision, items=items, total=total, gameId=game[0] if game else None,
                    mission=json.loads(row[0]) if row else None)

    def receipt(self, db, cart_id, order_id):
        row = db.execute("SELECT * FROM shop_order WHERE id = ? AND cart_id = ?",
                         (order_id, cart_id)).fetchone()
        if row is None:
            raise ShopError(404, "This receipt could not be found.")
        return dict(mission=json.loads(row["mission_result"] or "null"), id=row["id"], createdAt=row["created_at"], total=row["total_twd"],
                    items=[self.localize_snapshot(item) for item in json.loads(row["items"])])

    def change(self, db, cart_id, path, data):
        sku = data.get("sku")
        request_id = data.get("requestId")
        revision = data.get("revision")
        if not isinstance(request_id, str) or not OPERATION_KEY.fullmatch(request_id):
            raise ShopError(400, "Invalid request ID.")
        if path in ("add", "remove", "decrease") and not isinstance(sku, str):
            raise ShopError(400, "Choose a product SKU.")
        if path in ("checkout", "start", "normal", "exit") and (type(revision) is not int or revision < 0):
            raise ShopError(400, "Reload the cart and try again.")
        shelf = data.get("variant")
        legacy_signature = None
        if path == "decrease":
            product = self.catalog.get(sku)
            if isinstance(shelf, str):
                shelf = self.legacy_variants.get(shelf, shelf)
            if product is None or product["variant"] != shelf:
                raise ShopError(400, "Return this item at its own shelf.")
            old_code = sku.rsplit("-", 1)[0]
            if old_code != shelf:
                legacy_signature = json.dumps([path, sku, old_code])
        signature = json.dumps([path, sku, shelf] if path == "decrease"
                               else [path, sku if path in ("add", "remove") else revision])
        preview = data.get("previewId") if path == "start" else None
        if preview is not None:
            signature = json.dumps([path, revision, preview])
        db.execute("BEGIN IMMEDIATE")
        current = self.revision(db, cart_id)
        prior = db.execute(
            "SELECT signature, order_id FROM shop_operation WHERE cart_id = ? AND request_id = ?",
            (cart_id, request_id)).fetchone()
        if prior:
            if prior["signature"] not in (signature, legacy_signature):
                raise ShopError(409, "This request ID has already been used.")
            result = dict(cart=self.cart(db, cart_id))
            if prior["order_id"]:
                result["receipt"] = self.receipt(db, cart_id, prior["order_id"])
            return result

        order_id = None
        if path == "exit":
            if revision != current:
                raise ShopError(409, "Cart changed. Please try again.")
            changed = db.execute("DELETE FROM shop_game WHERE cart_id=? AND game_id=?",
                                 (cart_id, data.get("gameId"))).rowcount
            if not changed:
                raise ShopError(409, "Game already ended.")
            db.execute("DELETE FROM shop_mission WHERE cart_id=?", (cart_id,))
            db.execute("DELETE FROM shop_item WHERE cart_id=?", (cart_id,))
        elif path in ("start", "normal"):
            if db.execute("SELECT 1 FROM shop_game WHERE cart_id=?", (cart_id,)).fetchone():
                raise ShopError(409, "Exit the current game first.")
            if revision != current:
                raise ShopError(409, "Cart changed. Please try again.")
            db.execute("DELETE FROM shop_mission WHERE cart_id=?", (cart_id,))
            db.execute("INSERT INTO shop_game VALUES (?, ?)", (cart_id, secrets.token_hex(8)))
            if path == "start":
                goal = self.new_mission() if preview is None else next(
                    (g for g in tuple(self.previews) if g["id"] == preview), None)
                if goal is None:
                    raise ShopError(409, "Mission expired. Choose a mode again.")
                db.execute("INSERT INTO shop_mission VALUES (?, ?)", (cart_id, json.dumps(goal)))
            changed = True
        elif path == "add":
            product = self.catalog.get(sku)
            if product is None:
                raise ShopError(404, "This SKU is unavailable in the QU catalog.")
            changed = db.execute("""
                INSERT INTO shop_item VALUES (?, ?, ?, 1)
                ON CONFLICT (cart_id, sku) DO UPDATE SET quantity = quantity + 1
                WHERE quantity < 99
                """, (cart_id, sku, json.dumps(product, ensure_ascii=False))).rowcount
            if not changed:
                raise ShopError(409, "The cart limit is 99 units per SKU.")
        elif path == "decrease":
            changed = db.execute(
                "UPDATE shop_item SET quantity = quantity - 1 WHERE cart_id = ? AND sku = ? AND quantity > 1",
                (cart_id, sku)).rowcount
            if not changed:
                changed = db.execute("DELETE FROM shop_item WHERE cart_id = ? AND sku = ? AND quantity = 1",
                                     (cart_id, sku)).rowcount
            if not changed:
                raise ShopError(409, "This item is no longer in your cart.")
        elif path == "remove":
            changed = db.execute("DELETE FROM shop_item WHERE cart_id = ? AND sku = ?",
                                 (cart_id, sku)).rowcount
        else:
            if revision != current:
                raise ShopError(409, "Your cart has changed. Review it before checking out.")
            snapshot = self.cart(db, cart_id)
            if not snapshot["items"]:
                raise ShopError(409, "Your cart is empty.")
            mission = snapshot["mission"]
            if mission:
                mission = self.grade(mission, snapshot["items"])
            db.execute("DELETE FROM shop_game WHERE cart_id=?", (cart_id,))
            db.execute("DELETE FROM shop_mission WHERE cart_id=?", (cart_id,))
            order_id = secrets.token_hex(8)
            db.execute("INSERT INTO shop_order (id, cart_id, total_twd, items, mission_result) VALUES (?, ?, ?, ?, ?)",
                       (order_id, cart_id, snapshot["total"], json.dumps(snapshot["items"], ensure_ascii=False),
                        json.dumps(mission) if mission else None))
            db.execute("DELETE FROM shop_item WHERE cart_id = ?", (cart_id,))
            changed = True

        if changed:
            db.execute("UPDATE shop_cart SET revision = revision + 1 WHERE id = ?", (cart_id,))
        db.execute("INSERT INTO shop_operation VALUES (?, ?, ?, ?)",
                   (cart_id, request_id, signature, order_id))
        result = dict(cart=self.cart(db, cart_id))
        if order_id:
            result["receipt"] = self.receipt(db, cart_id, order_id)
        return result

    @staticmethod
    def read_json(environ):
        try:
            length = int(environ.get("CONTENT_LENGTH") or "0")
            if not 0 < length <= 4096:
                raise ValueError()
            if environ.get("CONTENT_TYPE", "").split(";")[0] != "application/json":
                raise ValueError()
            data = json.loads(environ["wsgi.input"].read(length))
            if not isinstance(data, dict):
                raise ValueError()
            return data
        except (ValueError, UnicodeError, RecursionError):
            raise ShopError(400, "Invalid request format.") from None

    def route(self, environ):
        method, path = environ["REQUEST_METHOD"], environ["PATH_INFO"]
        if method == "GET" and path in self.assets:
            return self.assets[path]
        if method == "GET" and (path in ("/", "/cart", "/fitting", "/checkout", "/links")
                                or re.fullmatch(r"/add/[A-Za-z0-9.-]{1,96}", path)):
            return "text/html; charset=utf-8", self.page
        if method == "POST" and path == "/api/ask":
            question = self.read_json(environ).get("question")
            if not isinstance(question, str) or not 1 <= len(question.strip()) <= 300:
                raise ShopError(400, "Enter a question between 1 and 300 characters.")
            graph, chunks = self.graph, self.graph_chunks
            try:
                query = parse_question(question, chunks, english=True)
            except ValueError:
                raise ShopError(400, OUT_OF_SCOPE) from None
            evidence, _ = retrieve_graph(graph, chunks, query)
            intent = query["intent"]
            candidates = [chunk["data"] for chunk in evidence if chunk["kind"] == "style"]
            locations = location_rows(query, evidence)
            if not candidates and intent not in ("price_limit", "color_styles", "camera_styles"):
                raise ShopError(400, OUT_OF_SCOPE)
            if intent in ("location", "category_location") and not any(row["cameras"] for row in locations):
                raise ShopError(400, OUT_OF_SCOPE)
            if intent == "variant" and not any(chunk["kind"] == "variant" for chunk in evidence):
                raise ShopError(400, OUT_OF_SCOPE)
            styles = []
            if intent == "category":
                styles = category_styles(query, candidates)
            elif intent == "color_styles" and not query.get("locate"):
                styles = candidates
            elif intent == "price_limit":
                styles = sorted(candidates, key=lambda doc: (doc["price"], doc["code"]))
            elif intent == "price_extreme":
                styles = extreme_styles(query, candidates)
            return None, dict(answer=answer(query, evidence, show_positions=True),
                              proof=rdf_proof(graph, evidence, query),
                              category=query.get("category"),
                              color=query["color_en"] if intent == "color_styles" else None,
                              styles=[dict(name=doc.get("name_en") or doc["code"], code=doc["code"],
                                           price=doc["price"] if intent in ("price_limit", "price_extreme") else None)
                                      for doc in styles],
                              locations=locations)
        if method == "GET" and path == "/health":
            return None, {"status": "ok"}
        if method == "GET" and path == "/api/catalog":
            return None, list(self.catalog.values())
        if method == "GET" and re.fullmatch(r"/api/options/[A-Za-z0-9.-]{1,96}", path):
            code = path.rsplit("/", 1)[1].upper()
            legacy = self.catalog.get(code)
            variant_code = legacy["variant"] if legacy else self.legacy_variants.get(code, code)
            variant = self.variants.get(variant_code)
            if variant is None:
                raise ShopError(404, "This color could not be found. Check the shelf link.")
            return None, dict(variant, code=variant_code)
        if method == "GET" and path == "/api/mission-preview":
            goal = self.new_mission()
            self.previews.append(goal)
            return None, goal
        if method == "GET" and path == "/api/cart":
            with self.connect() as db:
                db.execute("BEGIN")
                return None, self.cart(db, SHARED_CART_ID)
        if method == "POST" and path in ("/api/start", "/api/normal", "/api/exit", "/api/add", "/api/remove", "/api/decrease", "/api/checkout"):
            with self.connect() as db:
                return None, self.change(db, SHARED_CART_ID, path[5:], self.read_json(environ))
        if method == "GET" and re.fullmatch(r"/api/orders/[0-9a-f]{16}", path):
            with self.connect() as db:
                return None, self.receipt(db, SHARED_CART_ID, path.rsplit("/", 1)[1])
        raise ShopError(404, "This page or action could not be found.")

    def __call__(self, environ, start_response):
        status = 200
        try:
            content_type, body = self.route(environ)
        except ShopError as error:
            status, content_type, body = error.status, None, {"error": str(error)}
        except sqlite3.OperationalError as error:
            if getattr(error, "sqlite_errorcode", None) not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise
            status, content_type, body = 503, None, {"error": "The cart is busy. Try again."}
        if content_type is None:
            content_type = "application/json; charset=utf-8"
            body = json.dumps(body, ensure_ascii=False).encode()
        csp = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
               f"connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors {self.ancestors}")
        extra_headers = []
        if status == 200 and environ["PATH_INFO"] == "/tour":
            csp = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; "
                   f"frame-src {TOUR_ORIGIN}; frame-ancestors 'self'")
            extra_headers.append(("Permissions-Policy",
                                  f'loopback-network=(self "{TOUR_ORIGIN}"), '
                                  f'local-network-access=(self "{TOUR_ORIGIN}")'))
        start_response(f"{status} {HTTPStatus(status).phrase}", [
            ("Content-Type", content_type), ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"), ("Content-Security-Policy", csp),
            ("Referrer-Policy", "no-referrer"), ("X-Content-Type-Options", "nosniff"),
        ] + extra_headers)
        return [body]


def create_application():
    if not GRAPH_FILE.is_file():
        build_outputs()
    return Shop(os.environ.get("QU_SHOP_DB", HERE / "runtime" / "shop.sqlite3"))


class DemoServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    with make_server(args.host, args.port, create_application(), server_class=DemoServer) as server:
        print(f"QU http://{args.host}:{server.server_port}", flush=True)
        server.serve_forever()
