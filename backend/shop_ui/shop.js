"use strict";

const byId = (id) => document.getElementById(id);
const path = location.pathname;
const addCode = path.startsWith("/add/") ? path.split("/")[2].toUpperCase() : "";
const mode = addCode ? "add" : path.slice(1) || "cart";
const titles = { add: "Add to Cart", cart: "Cart", fitting: "Fitting Room", checkout: "Checkout", links: "iStaging Product Links" };
const empty = { items: [], total: 0, revision: 0 };
const view = byId("view");
const money = (value) => `NT$ ${value.toLocaleString("en-US")}`;
const localize = (item) => ({ ...item, name: item.nameEn, color: item.colorEn });
const selection = new Map();

let cart = empty;
let receipt = null;
let busy = false;
let variant = null;

function make(tag, content = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = content;
  if (className) node.className = className;
  return node;
}

function button(label, action, className = "") {
  const control = make("button", label, className);
  control.type = "button";
  control.addEventListener("click", action);
  return control;
}

function status(message = "", isError = false) {
  byId("status").textContent = message;
  byId("status").classList.toggle("error", isError);
}

function saveHistory(fields) {
  history.replaceState({ ...history.state, ...fields }, "");
}

function operationId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (digit) => digit.toString(16).padStart(2, "0")).join("");
}

async function api(route, data) {
  const headers = new Headers();
  if (data !== undefined) headers.set("Content-Type", "application/json");
  const reply = await fetch(`/api/${route}`, {
    method: data === undefined ? "GET" : "POST",
    headers,
    credentials: "omit",
    body: data === undefined ? undefined : JSON.stringify(data),
  });
  const payload = await reply.json();
  if (!reply.ok) {
    const error = new Error(payload.error);
    error.status = reply.status;
    throw error;
  }
  if (route === "catalog") return payload;
  if (route.startsWith("options/")) return localize(payload);
  if (payload.items) payload.items = payload.items.map(localize);
  for (const part of [payload.cart, payload.receipt]) {
    if (part?.items) part.items = part.items.map(localize);
  }
  return payload;
}

function showError(error) {
  status(error.status ? error.message : "Connection lost. Check your network and try again.", true);
}

async function run(action) {
  if (busy) return;
  busy = true;
  view.setAttribute("aria-busy", "true");
  if (mode === "add") {
    syncAddControls();
    for (const control of byId("add-cart-items").querySelectorAll("button")) control.disabled = true;
  }
  try {
    await action();
  } catch (error) {
    showError(error);
  } finally {
    busy = false;
    view.removeAttribute("aria-busy");
    render();
  }
}

function addSelected() {
  const sku = byId("add-size").value;
  const size = variant.sizes.find((option) => option.sku === sku)?.size;
  if (!size || history.state?.decrease) return;
  return run(async () => {
    status("Adding to cart…");
    try {
      let pending = history.state?.add;
      if (pending?.sku !== sku || pending.done) {
        pending = { sku, requestId: operationId() };
        saveHistory({ add: pending });
      }
      const result = await api("add", { sku, requestId: pending.requestId });
      cart = result.cart;
      saveHistory({ add: { ...pending, done: true } });
      showAdded(size);
    } catch (error) {
      const rejected = error.status >= 400 && error.status < 500 && error.status !== 408;
      if (rejected) saveHistory({ add: null });
      status(rejected ? `Could not add to cart. ${error.message}` : "Could not confirm the addition. Try again.", true);
    }
  });
}

function showAdded(size) {
  status(`Added 1 to cart: ${variant.name} (${variant.color} · ${size}).`);
}

function syncAddControls() {
  const size = byId("add-size");
  if (!size) return;
  const attempt = history.state?.add;
  const submit = byId("add-submit");
  const returning = Boolean(history.state?.decrease);
  const pending = Boolean(attempt && !attempt.done);
  size.disabled = busy || pending || returning;
  submit.disabled = busy || returning || !size.value;
  submit.textContent = pending ? "Retry adding to cart" : "Add to cart";
}

async function showAddOptions() {
  status("Loading sizes…");
  view.replaceChildren();
  try {
    variant = await api(`options/${encodeURIComponent(addCode)}`);
  } catch (error) {
    showError(error);
    if (error.status !== 404) view.append(button("Reload sizes", showAddOptions));
    return;
  }
  byId("title").textContent = variant.name;
  document.title = `QU · ${variant.name} · ${variant.color}`;
  const summary = make("p", "", "product-line add-product");
  summary.append(make("strong", variant.color), make("span", money(variant.price), "money"));
  const field = make("div", "", "catalog-field");
  const label = make("label", "Size");
  label.htmlFor = "add-size";
  const size = make("select");
  size.id = "add-size";
  const placeholder = new Option("Select a size", "", true, true);
  placeholder.disabled = true;
  size.append(placeholder, ...variant.sizes.map((option) => new Option(option.size, option.sku)));
  size.addEventListener("change", () => {
    status();
    syncAddControls();
  });
  field.append(label, size);
  const submit = button("Add to cart", addSelected, "primary");
  submit.id = "add-submit";
  const buy = make("div", "", "buy");
  buy.append(field, submit);
  view.replaceChildren(summary, buy);
  const attempt = history.state?.add;
  const previous = variant.sizes.find((option) => option.sku === attempt?.sku);
  status();
  if (previous) {
    size.value = previous.sku;
    if (attempt.done) showAdded(previous.size);
    else status("The last addition is unconfirmed. Try again.", true);
  } else if (attempt) {
    saveHistory({ add: null });
  }
  render();
}

function putBack(sku) {
  const option = variant.sizes.find((size) => size.sku === sku);
  if (!option) return;
  return run(async () => {
    const pending = history.state?.decrease || { sku, requestId: operationId() };
    saveHistory({ decrease: pending });
    try {
      const result = await api("decrease", { sku, variant: variant.code, requestId: pending.requestId });
      cart = result.cart;
      saveHistory({ decrease: null });
      status(`Returned 1 to the shelf: ${variant.name} (${variant.color} · ${option.size}).`);
    } catch (error) {
      if (error.status >= 400 && error.status < 500 && error.status !== 408) {
        saveHistory({ decrease: null });
        status(error.message, true);
      } else {
        status("Could not confirm the return. Try again.", true);
      }
    }
  });
}

function returnButton(sku, size) {
  const retry = history.state?.decrease;
  const control = button(retry?.sku === sku ? "Retry return" : "Return 1 to shelf", () => putBack(sku), "remove");
  control.disabled = busy || Boolean(history.state?.add && !history.state.add.done) || Boolean(retry && retry.sku !== sku);
  control.setAttribute("aria-label", `${control.textContent}, ${variant.name} ${variant.color} ${size}`);
  return control;
}

function removeItem(item) {
  return run(async () => {
    const result = await api("remove", { sku: item.sku, requestId: operationId() });
    cart = result.cart;
    status(`Removed ${item.name} (${item.color} · ${item.size}).`);
  });
}

function checkout() {
  return run(async () => {
    let attempt = history.state?.checkout;
    if (!attempt || attempt.receiptId) {
      attempt = { revision: cart.revision, requestId: operationId() };
      saveHistory({ checkout: attempt });
    }
    try {
      const result = await api("checkout", { revision: attempt.revision, requestId: attempt.requestId });
      cart = result.cart;
      receipt = result.receipt;
      window.scrollTo(0, 0);
      saveHistory({ checkout: { ...attempt, receiptId: receipt.id } });
      status();
    } catch (error) {
      if (error.status >= 400 && error.status < 500) {
        saveHistory({ checkout: null });
        cart = await api("cart");
      }
      throw error;
    }
  });
}

function totalRow(total) {
  const row = make("p", "", "total");
  row.append(make("span", "Total"), make("span", money(total), "money"));
  return row;
}

const slots = {
  cap: "head", tee: "top", shirt: "top", jacket: "outer",
  briefs: "bottom", shorts: "bottom", bottom: "bottom", belt: "belt", socks: "socks", shoes: "feet",
};

function itemList(items, { tryOn = false, returnAtShelf = false } = {}) {
  const list = make("ul", "", "items");
  for (const item of items) {
    const row = make("li");
    const line = make("div", "", "product-line");
    const description = make("div");
    description.append(make("strong", item.name), make("div", `${item.color} · ${item.size} · ${item.quantity} in cart`));
    description.append(make("div", item.sku, "sku"));
    line.append(description, make("span", money(item.price * item.quantity), "money"));
    row.append(line);
    if (returnAtShelf && variant?.sizes.some((option) => option.sku === item.sku)) {
      const actions = make("div", "", "actions");
      actions.append(returnButton(item.sku, item.size));
      row.append(actions);
    }
    if (tryOn) {
      const actions = make("div", "", "actions");
      const slot = slots[item.shape];
      if (slot) {
        const worn = selection.get(slot) === item.sku;
        const toggle = button(worn ? "Take off" : "Try on", () => {
          if (selection.get(slot) === item.sku) selection.delete(slot);
          else selection.set(slot, item.sku);
          view.querySelector(".preview").replaceWith(figure());
          for (const control of view.querySelectorAll("[data-try]")) {
            const selected = selection.get(control.dataset.slot) === control.dataset.try;
            control.textContent = selected ? "Take off" : "Try on";
            control.setAttribute("aria-pressed", String(selected));
          }
        });
        toggle.dataset.try = item.sku;
        toggle.dataset.slot = slot;
        toggle.setAttribute("aria-pressed", String(worn));
        toggle.setAttribute("aria-label", `Try on ${item.name}, ${item.color}, ${item.size}`);
        actions.append(toggle);
      }
      const remove = button("Remove", () => {
        void removeItem(item).then(() => {
          const target = view.querySelector(".items button") || byId("title");
          target.focus();
        });
      }, "remove");
      remove.setAttribute("aria-label", `Remove ${item.name}, ${item.color}, ${item.size}`);
      actions.append(remove);
      row.append(actions);
    }
    list.append(row);
  }
  return list;
}

function figure() {
  const worn = {};
  for (const [slot, sku] of selection) {
    const item = cart.items.find((product) => product.sku === sku);
    if (item) worn[slot] = item;
    else selection.delete(slot);
  }
  const preview = make("figure", "", "preview");
  const canvas = make("canvas");
  canvas.width = 420;
  canvas.height = 620;
  canvas.setAttribute("aria-label", "Preview of garment placement and colors");
  canvas.setAttribute("role", "img");
  const outfit = make("dl", "", "outfit");
  for (const [label, keys] of [["Head", ["head"]], ["Body", ["top", "outer", "bottom", "belt"]], ["Feet", ["socks", "feet"]]]) {
    const line = make("div");
    const description = keys.flatMap((slot) => worn[slot] ? [`${worn[slot].name} (${worn[slot].color})`] : []);
    line.append(make("dt", label), make("dd", description.join(", ") || "None selected"));
    outfit.append(line);
  }
  preview.append(canvas, make("figcaption", "2D fitting preview"), outfit);
  drawFigure(canvas, worn);
  return preview;
}

function drawFigure(canvas, worn) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.scale(2, 2);
  ctx.lineWidth = 1;
  ctx.lineJoin = "round";
  const skin = "#d2bdab";
  const outline = "#4a443b";

  function paint(path, color, stroke = outline) {
    const shape = new Path2D(path);
    ctx.fillStyle = color;
    ctx.strokeStyle = stroke;
    ctx.fill(shape);
    ctx.stroke(shape);
  }

  const shade = (slot) => worn[slot]?.swatch || "#7f7e78";

  paint("M75 279 Q105 268 135 279 Q139 288 105 288 Q71 288 75 279Z", "#dbd3c5", "#dbd3c5");
  paint("M88 136 L122 136 L126 162 L118 261 Q123 270 122 275 L107 275 L105 173 L103 275 L88 275 Q87 270 92 261 L84 162Z", skin);
  paint("M99 60 L111 60 L112 71 Q137 72 141 91 L149 145 Q148 156 143 155 L130 103 L123 142 Q106 150 87 142 L80 103 L67 155 Q62 156 61 145 L69 91 Q73 73 98 71Z", skin);
  paint("M90 44 Q90 28 105 28 Q120 28 120 44 Q119 63 105 66 Q91 63 90 44Z", skin);

  if (worn.socks) {
    paint("M92 248 L103 248 L104 275 L88 275 Q87 270 92 261Z M107 248 L118 248 L118 261 Q123 270 122 275 L106 275Z", shade("socks"));
  }
  if (worn.bottom) {
    const bottoms = {
      bottom: "M87 135 L123 135 L127 161 L120 256 L106 256 L105 171 L104 256 L90 256 L83 161Z",
      shorts: "M87 135 L123 135 L127 161 L125 184 L107 184 L105 167 L103 184 L85 184 L83 161Z",
      briefs: "M87 135 L123 135 L126 162 Q115 171 107 165 L105 160 L103 165 Q95 171 84 162Z",
    };
    paint(bottoms[worn.bottom.shape], shade("bottom"));
  }
  if (worn.top || worn.outer) {
    const layers = [
      ["top", worn.top?.shape === "tee"
        ? "M95 72 Q105 84 115 72 Q136 74 141 101 L127 105 L124 140 L86 140 L83 105 L69 101 Q74 76 95 72Z"
        : "M96 72 Q105 81 114 72 Q134 74 140 90 L149 142 L138 146 L128 105 L123 141 L87 141 L82 105 L72 146 L61 142 L70 90 Q75 76 96 72Z"],
      ["outer", "M97 71 Q76 74 70 87 L60 143 L73 146 L82 108 L82 143 L102 143 L103 91Z M113 71 Q134 74 140 87 L150 143 L137 146 L128 108 L128 143 L108 143 L107 91Z"],
    ];
    for (const [slot, layer] of layers) {
      if (worn[slot]) paint(layer, shade(slot));
    }
  }
  if (worn.belt) {
    paint("M85 137 H125 V143 H85Z", shade("belt"));
    paint("M102 136 H109 V144 H102Z", "#c4a967");
  }
  if (worn.feet) {
    paint("M91 263 L103 265 L105 279 L84 279 Q81 274 91 263Z M107 265 L119 263 Q129 274 126 279 L105 279Z", shade("feet"));
  }
  if (worn.head) {
    paint("M88 42 Q89 25 104 24 Q119 24 122 40 L130 44 Q128 47 119 47 L88 46Z", shade("head"));
  }
}

function setupAddLayout() {
  const main = document.querySelector("main");
  const product = make("div");
  product.append(byId("title"), byId("status"), view);
  const sidebar = make("aside", "", "add-cart");
  sidebar.setAttribute("aria-label", "Cart items");
  const contents = make("div");
  contents.id = "add-cart-items";
  sidebar.append(contents);
  main.classList.add("add-layout");
  main.append(product, sidebar);
}

function renderAddCart(message = "", isError = false) {
  const contents = byId("add-cart-items");
  contents.replaceChildren();
  if (message || !cart.items.length) {
    contents.append(make("p", message || "Your cart is empty.", isError ? "error" : "muted"));
  } else {
    contents.append(pagedItems(cart, { returnAtShelf: true }));
  }
  const retry = history.state?.decrease;
  const size = variant?.sizes.find((option) => option.sku === retry?.sku);
  if (size && !cart.items.some((item) => item.sku === size.sku)) {
    contents.append(returnButton(size.sku, size.size));
  }
}

const itemPages = new Map();

function pagedItems(order, options, title = "Cart items") {
  const block = make("div", "", "order");
  const heading = make("h2", title);
  const list = make("div");
  list.setAttribute("aria-live", "polite");
  const count = order.items.length;
  const counter = make("span");
  function show(index) {
    itemPages.set(title, index);
    counter.textContent = `${index + 1} / ${count}`;
    list.replaceChildren(itemList([order.items[index]], options));
  }
  if (!options.tryOn && mode !== "add") {
    const units = order.items.reduce((sum, item) => sum + item.quantity, 0);
    heading.append(make("span", units + (units === 1 ? " item" : " items"), "units"));
    block.append(heading, itemList(order.items, options), totalRow(order.total));
    return block;
  }
  if (count > 1) {
    const pager = make("span", "", "pager");
    for (const step of [-1, 1]) {
      const control = button(step < 0 ? "‹" : "›", () => {
        show((itemPages.get(title) + step + count) % count);
      });
      control.setAttribute("aria-label", step < 0 ? "Previous item" : "Next item");
      if (step > 0) pager.append(counter);
      pager.append(control);
    }
    heading.append(pager);
  }
  if (count) show(Math.min(itemPages.get(title) || 0, count - 1));
  block.append(heading, list, totalRow(order.total));
  return block;
}

function render() {
  if (mode === "links") return;
  if (mode === "add") {
    syncAddControls();
    renderAddCart();
    return;
  }
  view.replaceChildren();

  const section = make("section");
  if (receipt) {
    const slip = make("section", "", "receipt");
    if (receipt.mission) {
      const m = receipt.mission;
      const result = make("div", "", m.passed ? "result win" : "result loss");
      const symbol = make("span", m.passed ? "✓" : "×", "symbol");
      symbol.setAttribute("aria-hidden", "true");
      result.append(symbol, make("h2", m.passed ? "Mission complete!" : "Mission failed"), make("strong", m.title));
      result.setAttribute("role", "status");
      slip.append(result);
      for (const t of m.targets) {
        const met = t.have >= t.count;
        const row = make("div", "", met ? "match" : "match missed");
        const details = make("div");
        details.append(make("strong", t.name), make("div", t.color + " · Size " + (t.size || "Any"), "muted"));
        row.append(make("b", met ? "✓" : "✕"), details, make("strong", t.have + " / " + t.count));
        slip.append(row);
      }
    } else {
      slip.append(make("h2", "✓ Checkout complete"));
    }
    slip.append(pagedItems(receipt, {}, "Receipt items"), make("p", "Receipt " + receipt.id, "sku"));
    section.append(slip);
  }
  if (!cart.items.length) {
    if (!receipt) {
      const message = make("div", "", "empty-cart");
      message.append(make("h2", mode === "fitting" ? "Nothing to try on yet" : "Your cart is empty"),
        make("p", "Select “Take one” at a shelf, then choose a size.", "muted"));
      section.append(message);
    }
  } else {
    section.append(pagedItems(cart, { tryOn: mode === "fitting" }));
    if (mode === "checkout") {
      const footer = make("div", "", "submit-order");
      footer.append(make("p", "Checkout ends this game and clears your cart.", "muted"),
        button(cart.mission ? "Check out & see results" : "Confirm checkout", checkout, "primary"));
      section.append(footer);
    }
  }
  if (mode === "fitting") {
    const layout = make("div", "", "fitting");
    layout.append(figure(), section);
    view.append(layout);
  } else {
    const attempt = history.state?.checkout;
    if (mode === "checkout" && attempt && !attempt.receiptId && !cart.items.length) {
      section.append(button("Check last checkout result", checkout, "primary"));
    }
    view.append(section);
  }
}

async function copyField(field, success, report) {
  try {
    await navigator.clipboard.writeText(field.value);
    report(success);
  } catch {
    field.focus();
    field.select();
    report("Text selected. Use your browser’s copy command.");
  }
}

async function showCatalog() {
  const catalog = await api("catalog");
  const variants = new Map();
  for (const item of catalog) {
    if (!variants.has(item.variant)) variants.set(item.variant, { item, sizes: new Set() });
    variants.get(item.variant).sizes.add(item.size);
  }

  const query = make("input");
  query.id = "catalog-query";
  query.placeholder = "e.g. Straight-Leg Jeans, Navy, QU-M-PT-001";
  const select = make("select");
  select.id = "catalog-results";
  const outputs = make("section");
  outputs.hidden = true;

  function addField(container, text, control, copy) {
    const field = make("div", "", "catalog-field");
    const label = make("label", text);
    label.htmlFor = control.id;
    field.append(label);
    if (copy) {
      const row = make("div", "", "copy-field");
      row.append(control, copy);
      field.append(row);
    } else {
      field.append(control);
    }
    container.append(field);
  }
  function copyable(text, id) {
    const input = make("input");
    input.id = id;
    input.readOnly = true;
    const copy = button("Copy", () => copyField(input, `Copied ${text.toLowerCase()}.`, status));
    copy.setAttribute("aria-label", `Copy ${text.toLowerCase()}`);
    addField(outputs, text, input, copy);
    return input;
  }

  addField(view, "Search products", query);
  addField(view, "Select a style and color", select);
  const name = copyable("Product name", "catalog-name");
  const color = copyable("Color", "catalog-color");
  const sizes = copyable("Sizes", "catalog-sizes");
  const price = copyable("Price", "catalog-price");
  const url = copyable("Take one link", "catalog-url");
  const productLink = make("a", "Open product page", "button");
  outputs.append(productLink);
  view.append(outputs);

  function selectVariant() {
    const selection = variants.get(select.value);
    outputs.hidden = !selection;
    status();
    if (!selection) return;
    const { item, sizes: available } = selection;
    name.value = item.nameEn;
    color.value = item.colorEn;
    sizes.value = [...available].join(" ");
    price.value = money(item.price);
    url.value = new URL(`/add/${encodeURIComponent(item.variant)}`, location.origin).href;
    productLink.href = url.value;
  }
  function search() {
    const terms = query.value.trim().toLowerCase().split(/\s+/);
    const matching = new Set(catalog.filter((item) => {
      const searchable = [item.sku, item.name, item.nameEn, item.color, item.colorEn, item.size].join(" ").toLowerCase();
      return terms.every((term) => searchable.includes(term));
    }).map((item) => item.variant));
    const previous = select.value;
    select.replaceChildren(...Array.from(matching, (code) => {
      const { item } = variants.get(code);
      return new Option(`${item.nameEn} · ${item.colorEn} · ${code}`, code);
    }));
    if (matching.has(previous)) select.value = previous;
    if (!matching.size) select.append(new Option("No matching products", ""));
    select.disabled = !matching.size;
    selectVariant();
  }
  query.addEventListener("input", search);
  select.addEventListener("change", selectVariant);
  search();
}

async function refresh() {
  if (busy || document.hidden) return;
  const previous = cart;
  try {
    const updated = await api("cart");
    if (busy || cart !== previous) return;
    if (cart === empty || updated.revision !== cart.revision || (mode === "add" && byId("add-cart-items").querySelector(".error"))) {
      cart = updated;
      render();
    }
  } catch (error) {
    if (busy || cart !== previous) return;
    if (mode === "add") {
      renderAddCart("Could not load the cart. Retrying automatically.", true);
    } else {
      showError(error);
    }
  }
}

async function start() {
  document.documentElement.classList.toggle("link-editor", mode === "links");
  document.documentElement.classList.toggle("fitting-room", mode === "fitting");
  byId("title").textContent = titles[mode];
  byId("title").tabIndex = -1;
  document.title = `QU · ${titles[mode]}`;
  if (mode === "links") {
    try {
      await showCatalog();
    } catch {
      status("Could not load products. Refresh the page to try again.", true);
    }
    return;
  }
  document.body.dataset.page = mode;
  if (window.top !== window) {
    window.top.postMessage({type:"qu:shop", open:true}, location.origin);
  }
  if (mode === "add") {
    setupAddLayout();
    renderAddCart("Loading cart…");
    await Promise.all([showAddOptions(), refresh()]);
    if (cart === empty && !byId("add-cart-items").querySelector(".error")) renderAddCart();
  } else {
    await run(async () => {
      cart = await api("cart");
      if (mode === "checkout" && history.state?.checkout?.receiptId) {
        receipt = await api(`orders/${history.state.checkout.receiptId}`);
      }
    });
  }
  window.addEventListener("focus", refresh);
  document.addEventListener("visibilitychange", refresh);
  window.addEventListener("pageshow", refresh);
  window.setInterval(refresh, 5000);
}

if (document.prerendering) document.addEventListener("prerenderingchange", start, { once: true });
else void start();
