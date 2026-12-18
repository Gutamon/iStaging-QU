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
let paymentStep = false;
const paymentForm = {
  method: "card",
  cardholder: "QU DEMO SHOPPER",
  cardNumber: "4242 4242 4242 4242",
  expiry: "12/28",
  cvv: "888",
  email: "demo@qu-store.example",
};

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

function checkout(payment = null) {
  return run(async () => {
    let attempt = history.state?.checkout;
    if (!attempt || attempt.receiptId) {
      attempt = { revision: cart.revision, requestId: operationId() };
      saveHistory({ checkout: attempt });
    }
    try {
      if (payment) {
        status("Processing online payment…");
        await new Promise((resolve) => setTimeout(resolve, 650));
      }
      const payload = { revision: attempt.revision, requestId: attempt.requestId };
      if (payment) payload.payment = payment;
      const result = await api("checkout", payload);
      cart = result.cart;
      receipt = result.receipt;
      paymentStep = false;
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

function formatCardNumber(raw) {
  return raw.replace(/\D/g, "").slice(0, 16).replace(/(\d{4})(?=\d)/g, "$1 ");
}

function formatExpiry(raw) {
  const digits = raw.replace(/\D/g, "").slice(0, 4);
  return digits.length > 2 ? `${digits.slice(0, 2)}/${digits.slice(2)}` : digits;
}

function submitOnlinePayment() {
  const method = paymentForm.method;
  const email = paymentForm.email.trim();
  if (method === "card") {
    const holder = paymentForm.cardholder.trim();
    const digits = paymentForm.cardNumber.replace(/\D/g, "");
    const expiry = paymentForm.expiry.trim();
    const cvv = paymentForm.cvv.replace(/\D/g, "");
    if (!holder) {
      status("Please enter the cardholder name.", true);
      byId("pay-holder")?.focus();
      return;
    }
    if (digits.length < 12) {
      status("Please enter a valid 16-digit demo card number.", true);
      byId("pay-number")?.focus();
      return;
    }
    if (!/^(0[1-9]|1[0-2])\/\d{2}$/.test(expiry)) {
      status("Please enter expiry as MM/YY.", true);
      byId("pay-expiry")?.focus();
      return;
    }
    if (cvv.length < 3) {
      status("Please enter a 3-digit CVV.", true);
      byId("pay-cvv")?.focus();
      return;
    }
    return checkout({
      method: "card",
      label: "Credit / Debit Card",
      last4: digits.slice(-4),
      cardholder: holder,
      email,
    });
  }
  const labels = { linepay: "LINE Pay", applepay: "Apple Pay" };
  return checkout({
    method,
    label: labels[method] || "Online Payment",
    email,
  });
}

function onlinePaymentView() {
  const wrap = make("div", "", "payment-shell");

  const topbar = make("div", "", "payment-topbar");
  const back = button("← Back to order", () => {
    paymentStep = false;
    status();
    render();
  }, "payment-back");
  const badge = make("span", "DEMO PAYMENT", "demo-pill");
  topbar.append(back, badge);
  wrap.append(topbar);

  const units = cart.items.reduce((sum, item) => sum + item.quantity, 0);
  const summary = make("div", "", "payment-summary");
  const summaryLeft = make("div");
  summaryLeft.append(
    make("div", "QU Online Checkout", "payment-merchant"),
    make("div", `${units} ${units === 1 ? "item" : "items"} · Simulated transaction`, "muted"),
  );
  summary.append(summaryLeft, make("div", money(cart.total), "payment-amount money"));
  wrap.append(summary);

  const tabs = make("div", "", "payment-methods");
  tabs.setAttribute("role", "tablist");
  tabs.setAttribute("aria-label", "Payment method");
  const methods = [
    { id: "card", label: "Credit Card" },
    { id: "linepay", label: "LINE Pay" },
    { id: "applepay", label: "Apple Pay" },
  ];
  for (const item of methods) {
    const tab = button(item.label, () => {
      paymentForm.method = item.id;
      status();
      render();
    }, "payment-tab");
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-selected", String(paymentForm.method === item.id));
    tab.setAttribute("aria-pressed", String(paymentForm.method === item.id));
    tabs.append(tab);
  }
  wrap.append(tabs);

  const form = make("form", "", "payment-form");
  form.noValidate = true;
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    void submitOnlinePayment();
  });

  if (paymentForm.method === "card") {
    const cardPreview = make("div", "", "demo-card");
    const cardTop = make("div", "", "demo-card-top");
    cardTop.append(make("span", "QU PAY · DEMO"), make("strong", "VISA"));
    const cardNum = make("div", paymentForm.cardNumber || "•••• •••• •••• ••••", "demo-card-num");
    const cardBottom = make("div", "", "demo-card-bottom");
    const cardHolderView = make("span", (paymentForm.cardholder || "CARDHOLDER").toUpperCase());
    const cardExpView = make("span", paymentForm.expiry || "MM/YY");
    cardBottom.append(cardHolderView, cardExpView);
    cardPreview.append(cardTop, cardNum, cardBottom);
    form.append(cardPreview);

    const holderField = make("div", "", "catalog-field");
    const holderLabel = make("label", "Cardholder name");
    holderLabel.htmlFor = "pay-holder";
    const holderInput = make("input");
    holderInput.id = "pay-holder";
    holderInput.autocomplete = "off";
    holderInput.value = paymentForm.cardholder;
    holderInput.placeholder = "QU DEMO SHOPPER";
    holderInput.addEventListener("input", () => {
      paymentForm.cardholder = holderInput.value;
      cardHolderView.textContent = (holderInput.value.trim() || "CARDHOLDER").toUpperCase();
    });
    holderField.append(holderLabel, holderInput);

    const numField = make("div", "", "catalog-field");
    const numLabel = make("label", "Card number");
    numLabel.htmlFor = "pay-number";
    const numInput = make("input");
    numInput.id = "pay-number";
    numInput.inputMode = "numeric";
    numInput.autocomplete = "off";
    numInput.value = paymentForm.cardNumber;
    numInput.placeholder = "4242 4242 4242 4242";
    numInput.addEventListener("input", () => {
      numInput.value = formatCardNumber(numInput.value);
      paymentForm.cardNumber = numInput.value;
      cardNum.textContent = numInput.value || "•••• •••• •••• ••••";
    });
    numField.append(numLabel, numInput);

    const row = make("div", "", "payment-row");
    const expField = make("div", "", "catalog-field");
    const expLabel = make("label", "Expiry (MM/YY)");
    expLabel.htmlFor = "pay-expiry";
    const expInput = make("input");
    expInput.id = "pay-expiry";
    expInput.inputMode = "numeric";
    expInput.autocomplete = "off";
    expInput.value = paymentForm.expiry;
    expInput.placeholder = "12/28";
    expInput.addEventListener("input", () => {
      expInput.value = formatExpiry(expInput.value);
      paymentForm.expiry = expInput.value;
      cardExpView.textContent = expInput.value || "MM/YY";
    });
    expField.append(expLabel, expInput);

    const cvvField = make("div", "", "catalog-field");
    const cvvLabel = make("label", "Security code (CVV)");
    cvvLabel.htmlFor = "pay-cvv";
    const cvvInput = make("input");
    cvvInput.id = "pay-cvv";
    cvvInput.inputMode = "numeric";
    cvvInput.autocomplete = "off";
    cvvInput.maxLength = 4;
    cvvInput.value = paymentForm.cvv;
    cvvInput.placeholder = "888";
    cvvInput.addEventListener("input", () => {
      cvvInput.value = cvvInput.value.replace(/\D/g, "").slice(0, 4);
      paymentForm.cvv = cvvInput.value;
    });
    cvvField.append(cvvLabel, cvvInput);

    row.append(expField, cvvField);
    form.append(holderField, numField, row);
  } else if (paymentForm.method === "linepay") {
    const box = make("div", "", "wallet-box wallet-linepay");
    box.append(
      make("strong", "LINE Pay · Express Checkout"),
      make("p", `Simulated LINE Pay authorization for ${money(cart.total)}. Click below to complete your demo order immediately.`, "muted"),
    );
    form.append(box);
  } else {
    const box = make("div", "", "wallet-box wallet-applepay");
    box.append(
      make("strong", "Apple Pay · Demo Express"),
      make("p", `Simulated Apple Pay authorization for ${money(cart.total)}. Click below to confirm your demo order immediately.`, "muted"),
    );
    form.append(box);
  }

  const emailField = make("div", "", "catalog-field");
  const emailLabel = make("label", "Receipt email (optional)");
  emailLabel.htmlFor = "pay-email";
  const emailInput = make("input");
  emailInput.id = "pay-email";
  emailInput.type = "email";
  emailInput.autocomplete = "off";
  emailInput.value = paymentForm.email;
  emailInput.placeholder = "demo@qu-store.example";
  emailInput.addEventListener("input", () => {
    paymentForm.email = emailInput.value;
  });
  emailField.append(emailLabel, emailInput);
  form.append(emailField);

  const note = make("p", "Demo mode only — no real payment is processed and no card is charged.", "payment-note muted");
  const submit = make("button", busy ? "Processing payment…" : `Pay ${money(cart.total)} & Place Order`, "primary payment-submit");
  submit.type = "submit";
  submit.disabled = busy;
  form.append(note, submit);

  wrap.append(form);
  return wrap;
}

function totalRow(total) {
  const row = make("p", "", "total");
  row.append(make("span", "Total"), make("span", money(total), "money"));
  return row;
}

const slots = {
  cap: "head", tee: "top", shirt: "top", jacket: "outer",
  shorts: "bottom", bottom: "bottom", belt: "belt", shoes: "feet",
};

function trySlot(item) {
  if (!item || item.category === "內褲" || item.category === "襪") return null;
  return slots[item.shape] || null;
}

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
      const slot = trySlot(item);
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
      } else {
        const notice = make("span", "Not for try-on", "no-try");
        notice.title = "Underwear and socks cannot be tried on for hygiene reasons.";
        actions.append(notice);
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
    const item = cart.items.find((product) => product.sku === sku && trySlot(product) === slot);
    if (item) worn[slot] = item;
    else selection.delete(slot);
  }
  const preview = make("figure", "", "preview");
  const canvas = make("canvas");
  canvas.width = 560;
  canvas.height = 840;
  canvas.setAttribute("aria-label", "Preview of garment placement and colors");
  canvas.setAttribute("role", "img");
  const outfit = make("dl", "", "outfit");
  for (const [label, keys] of [["Head", ["head"]], ["Body", ["top", "outer", "bottom", "belt"]], ["Feet", ["feet"]]]) {
    const line = make("div");
    const description = keys.flatMap((slot) => worn[slot] ? [`${worn[slot].name} (${worn[slot].color})`] : []);
    line.append(make("dt", label), make("dd", description.join(", ") || "None selected"));
    outfit.append(line);
  }
  preview.append(canvas, make("figcaption", "2D fitting preview"), outfit);
  drawFigure(canvas, worn);
  return preview;
}

function hexRgb(hex) {
  const clean = (hex || "#7f7e78").replace("#", "");
  const num = parseInt(clean.length === 3 ? clean.replace(/(.)/g, "$1$1") : clean, 16);
  return [(num >> 16) & 255, (num >> 8) & 255, num & 255];
}

function isDarkColor(hex) {
  const [r, g, b] = hexRgb(hex);
  return (r * 299 + g * 587 + b * 114) / 1000 < 92;
}

function shiftColor(hex, delta) {
  const clamp = (v) => Math.max(0, Math.min(255, Math.round(v)));
  const [r, g, b] = hexRgb(hex);
  return `rgb(${clamp(r + delta)}, ${clamp(g + delta)}, ${clamp(b + delta)})`;
}

// Base color of each catalog photo in /assets/products/<STYLE>.png
const BASE_PHOTO_HEX = {
  "QU-M-AC-001": "#292b31", "QU-M-AC-002": "#314363",
  "QU-M-JK-001": "#62674a", "QU-M-JK-002": "#292b31", "QU-M-JK-003": "#607ca3", "QU-M-JK-004": "#eae3d1",
  "QU-M-LS-001": "#f8f7f1", "QU-M-LS-002": "#eae3d1",
  "QU-M-PT-001": "#314363", "QU-M-PT-002": "#c8b591", "QU-M-PT-003": "#ab946c", "QU-M-PT-004": "#795242", "QU-M-PT-005": "#292b31",
  "QU-M-SH-001": "#f8f7f1", "QU-M-SH-002": "#eae3d1",
  "QU-M-SHO-001": "#f8f7f1", "QU-M-SHO-002": "#a0a1a4",
  "QU-M-SJ-001": "#314363", "QU-M-SJ-002": "#c8b591",
  "QU-M-SP-001": "#292b31", "QU-M-SP-002": "#c8b591",
  "QU-M-SS-001": "#314363", "QU-M-SS-002": "#eae3d1",
  "QU-M-ST-001": "#c8b591", "QU-M-ST-002": "#292b31",
  "QU-M-TS-001": "#f8f7f1", "QU-M-TS-002": "#eae3d1",
  "QU-M-UW-001": "#f8f7f1", "QU-M-UW-002": "#eae3d1",
};

// Placement boxes in 280x420 logical coordinates (center x = 140)
// Proportioned to a balanced 7.5-head menswear figure:
// Head y=18..58 (h=40), Neck y=58..68, Shoulders y=70, Waist y=166, Ankles y=376, Feet y=396
const GARMENT_LAYOUT = {
  // Head
  "QU-M-AC-002": { x: 140, y: 8, w: 39, h: 38 },
  // Tops — slim base layers
  "QU-M-UW-001": { x: 140, y: 70, w: 108, h: 112 },
  "QU-M-UW-002": { x: 140, y: 69, w: 112, h: 122 },
  // Tops — regular fit
  "QU-M-TS-001": { x: 140, y: 70, w: 118, h: 116 },
  "QU-M-SS-001": { x: 140, y: 67, w: 118, h: 118 },
  "QU-M-SS-002": { x: 140, y: 69, w: 120, h: 118 },
  "QU-M-SH-001": { x: 140, y: 67, w: 122, h: 128 },
  "QU-M-LS-001": { x: 140, y: 69, w: 124, h: 126 },
  // Tops — relaxed / oversized
  "QU-M-TS-002": { x: 140, y: 69, w: 138, h: 124 },
  "QU-M-SH-002": { x: 140, y: 66, w: 138, h: 134 },
  "QU-M-LS-002": { x: 140, y: 42, w: 138, h: 152 },
  // Outerwear — tailored -> regular -> relaxed -> puffy
  "QU-M-SJ-001": { x: 140, y: 66, w: 130, h: 138 },
  "QU-M-SJ-002": { x: 140, y: 66, w: 138, h: 140 },
  "QU-M-JK-003": { x: 140, y: 67, w: 136, h: 128 },
  "QU-M-JK-001": { x: 140, y: 60, w: 144, h: 138 },
  "QU-M-JK-004": { x: 140, y: 61, w: 144, h: 134 },
  "QU-M-JK-002": { x: 140, y: 60, w: 152, h: 136 },
  // Bottoms — full-length proportions (waist y=166 down to ankle y=376, h≈210)
  "QU-M-SP-001": { x: 140, y: 166, w: 86, h: 210 },
  "QU-M-PT-002": { x: 140, y: 166, w: 92, h: 210 },
  "QU-M-SP-002": { x: 140, y: 166, w: 96, h: 210 },
  "QU-M-PT-001": { x: 140, y: 166, w: 98, h: 210 },
  "QU-M-PT-005": { x: 140, y: 166, w: 100, h: 210 },
  "QU-M-PT-004": { x: 140, y: 166, w: 108, h: 210 },
  "QU-M-PT-003": { x: 140, y: 166, w: 112, h: 210 },
  // Shorts
  "QU-M-ST-001": { x: 140, y: 166, w: 92, h: 94 },
  "QU-M-ST-002": { x: 140, y: 166, w: 88, h: 78 },
  // Feet (single left-shoe cutout mirrored cleanly onto left & right ankles)
  "QU-M-SHO-001": { x: 140, y: 364, w: 34, h: 36 },
  "QU-M-SHO-002": { x: 140, y: 362, w: 36, h: 38 },
};

const rawImageCache = new Map();
const tintedImageCache = new Map();

function loadProductImage(style) {
  if (!style) return Promise.resolve(null);
  if (rawImageCache.has(style)) return rawImageCache.get(style);
  const promise = new Promise((resolve) => {
    const img = new Image();
    img.decoding = "async";
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = `/assets/products/${encodeURIComponent(style)}.png`;
  });
  rawImageCache.set(style, promise);
  return promise;
}

function getTintedGarment(style, img, targetHex) {
  if (!img) return null;
  const baseHex = BASE_PHOTO_HEX[style];
  const normTarget = (targetHex || "").toLowerCase();
  if (!normTarget || (baseHex && baseHex.toLowerCase() === normTarget)) {
    return img;
  }
  const cacheKey = `${style}|${normTarget}`;
  if (tintedImageCache.has(cacheKey)) return tintedImageCache.get(cacheKey);

  const w = img.naturalWidth || img.width;
  const h = img.naturalHeight || img.height;
  const off = document.createElement("canvas");
  off.width = w;
  off.height = h;
  const octx = off.getContext("2d", { willReadFrequently: true });
  if (!octx) return img;
  octx.drawImage(img, 0, 0, w, h);

  const imgData = octx.getImageData(0, 0, w, h);
  const data = imgData.data;

  // Compute median-like reference luminance of the garment fabric
  const hist = new Uint32Array(256);
  let fgCount = 0;
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3] > 200) {
      const lum = Math.round(0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2]);
      hist[lum]++;
      fgCount++;
    }
  }
  let acc = 0;
  let refLum = 128;
  const half = fgCount * 0.52;
  for (let l = 0; l < 256; l++) {
    acc += hist[l];
    if (acc >= half) {
      refLum = Math.max(28, Math.min(235, l));
      break;
    }
  }

  const [tr, tg, tb] = hexRgb(normTarget);
  const targetLum = 0.299 * tr + 0.587 * tg + 0.114 * tb;
  const isBelt = style === "QU-M-AC-001";
  const isDenim = style === "QU-M-JK-003" || style === "QU-M-PT-001";

  // Contrast gain preserves folds/seams naturally across dark/light targets
  const shadeGain = targetLum < 75 ? 1.15 : targetLum > 210 ? 0.62 : 0.92;

  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4;
      const a = data[i + 3];
      if (a < 8) continue;

      const r = data[i];
      const g = data[i + 1];
      const b = data[i + 2];
      const lum = 0.299 * r + 0.587 * g + 0.114 * b;

      // Keep metallic belt buckle neutral gunmetal on belt thumbnail
      if (isBelt && x > w * 0.25 && x < w * 0.68 && y > h * 0.36 && lum > 82) {
        continue;
      }
      // Preserve warm metallic buttons & amber rivets on denim pieces
      if (isDenim && r > b + 18 && g > b + 6 && lum > 95) {
        continue;
      }

      const delta = (lum - refLum) / Math.max(58, refLum * 0.85);
      const clampedDelta = Math.max(-0.85, Math.min(0.95, delta * shadeGain));

      let nr, ng, nb;
      if (clampedDelta >= 0) {
        // Highlight toward soft warm white while keeping hue
        const lift = clampedDelta * (targetLum < 75 ? 0.42 : 0.68);
        nr = tr + (252 - tr) * lift;
        ng = tg + (250 - tg) * lift;
        nb = tb + (246 - tb) * lift;
      } else {
        // Shadow preserves rich fabric depth
        const dark = 1 + clampedDelta * (targetLum > 205 ? 0.58 : 0.82);
        nr = tr * Math.max(0.16, dark);
        ng = tg * Math.max(0.16, dark);
        nb = tb * Math.max(0.16, dark);
      }

      data[i] = Math.max(0, Math.min(255, Math.round(nr)));
      data[i + 1] = Math.max(0, Math.min(255, Math.round(ng)));
      data[i + 2] = Math.max(0, Math.min(255, Math.round(nb)));
    }
  }

  octx.putImageData(imgData, 0, 0);
  tintedImageCache.set(cacheKey, off);
  return off;
}

function drawOpenOuterLayer(ctx, item, img) {
  if (!item || !img) return;
  const box = GARMENT_LAYOUT[item.style];
  if (!box) return;
  const tinted = getTintedGarment(item.style, img, item.swatch);
  if (!tinted) return;

  const sw = tinted.naturalWidth || tinted.width;
  const sh = tinted.naturalHeight || tinted.height;
  const scale = Math.min(box.w / sw, box.h / sh);
  const dw = sw * scale;
  const dh = sh * scale;
  const dx = box.x - dw / 2;
  const dy = box.y;

  const isBlazer = item.style.startsWith("QU-M-SJ-");

  // Render onto an offscreen buffer with clean neckline & front cutout so inner shirt collar is never clipped
  const off = document.createElement("canvas");
  off.width = Math.ceil(dw * 2) + 24;
  off.height = Math.ceil(dh * 2) + 24;
  const octx = off.getContext("2d");
  if (!octx) return;

  octx.scale(2, 2);
  const ox = 6;
  const oy = 6;
  const cx = ox + dw / 2;

  if (isBlazer) {
    // Blazers already have tailored V-lapels: punch out the back-lining V-neck & open front cleanly
    octx.drawImage(tinted, ox, oy, dw, dh);
    octx.globalCompositeOperation = "destination-out";
    octx.beginPath();
    // Follow the real inner edge of the blazer lapels from collar down to button, then open to hem
    const topHalf = dw * 0.088;
    const midY = oy + dh * 0.44;
    const hemHalf = dw * 0.095;
    octx.moveTo(cx - topHalf, oy - 2);
    octx.lineTo(cx + topHalf, oy - 2);
    octx.lineTo(cx + dw * 0.06, oy + dh * 0.12);
    octx.quadraticCurveTo(cx + dw * 0.035, oy + dh * 0.30, cx + dw * 0.015, midY);
    octx.lineTo(cx + hemHalf, oy + dh + 2);
    octx.lineTo(cx - hemHalf, oy + dh + 2);
    octx.lineTo(cx - dw * 0.015, midY);
    octx.quadraticCurveTo(cx - dw * 0.035, oy + dh * 0.30, cx - dw * 0.06, oy + dh * 0.12);
    octx.closePath();
    octx.fill();
  } else {
    // Zip / button jackets: part the left & right halves smoothly from the collar opening down to the hem
    const halfSw = sw / 2;
    const halfDw = dw / 2;
    const spread = 4.5;
    octx.drawImage(tinted, 0, 0, halfSw, sh, ox - spread, oy, halfDw, dh);
    octx.drawImage(tinted, halfSw, 0, halfSw, sh, cx + spread, oy, halfDw, dh);

    // Cut out the central V/placket opening cleanly so inner collar & shirt front show intact
    octx.globalCompositeOperation = "destination-out";
    octx.beginPath();
    const neckHalf = dw * 0.095;
    const openHalf = dw * 0.092;
    const neckY = oy + dh * 0.18;
    octx.moveTo(cx - neckHalf, oy - 2);
    octx.lineTo(cx + neckHalf, oy - 2);
    octx.quadraticCurveTo(cx + neckHalf * 0.95, neckY, cx + openHalf, oy + dh * 0.28);
    octx.lineTo(cx + openHalf, oy + dh + 2);
    octx.lineTo(cx - openHalf, oy + dh + 2);
    octx.lineTo(cx - openHalf, oy + dh * 0.28);
    octx.quadraticCurveTo(cx - neckHalf * 0.95, neckY, cx - neckHalf, oy - 2);
    octx.closePath();
    octx.fill();
  }

  // Draw the cleanly masked outer layer with natural contour shadow (never bleeds below hem)
  ctx.save();
  ctx.shadowColor = "rgba(32, 28, 22, 0.24)";
  ctx.shadowBlur = 9;
  ctx.shadowOffsetY = 3;
  ctx.drawImage(off, dx - ox, dy - oy, off.width / 2, off.height / 2);
  ctx.restore();
}

function drawMannequin(ctx, hasShoes = false) {
  // Soft studio backdrop
  const bg = ctx.createLinearGradient(0, 0, 0, 420);
  bg.addColorStop(0, "#faf8f3");
  bg.addColorStop(0.75, "#f3eee4");
  bg.addColorStop(1, "#ebe4d6");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, 280, 420);

  // Subtle architectural studio floor ellipse
  ctx.save();
  const shadow = ctx.createRadialGradient(140, 400, 6, 140, 400, 64);
  shadow.addColorStop(0, "rgba(74, 66, 54, 0.20)");
  shadow.addColorStop(0.6, "rgba(74, 66, 54, 0.08)");
  shadow.addColorStop(1, "rgba(74, 66, 54, 0)");
  ctx.fillStyle = shadow;
  ctx.beginPath();
  ctx.ellipse(140, 400, 64, 12, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();

  // Warm sculpted studio mannequin gradient
  const bodyGrad = ctx.createLinearGradient(96, 0, 184, 0);
  bodyGrad.addColorStop(0, "#d9cfc1");
  bodyGrad.addColorStop(0.32, "#e8dfd2");
  bodyGrad.addColorStop(0.68, "#e3d9cb");
  bodyGrad.addColorStop(1, "#cec3b3");

  const edge = "rgba(116, 104, 88, 0.36)";

  function fillPart(pathStr) {
    const p = new Path2D(pathStr);
    ctx.fillStyle = bodyGrad;
    ctx.fill(p);
    ctx.strokeStyle = edge;
    ctx.lineWidth = 0.8;
    ctx.stroke(p);
  }

  // Legs & sculpted feet — leg centers aligned cleanly to trouser hems (left ≈ 119, right ≈ 161)
  if (hasShoes) {
    fillPart(
      "M113 166 L167 166 L172 206 L164 384 L154 384 L143 218 L137 218 L126 384 L116 384 L108 206 Z"
    );
  } else {
    fillPart(
      "M113 166 L167 166 L172 206 L165 372 Q168 384 170 392 Q170 397 160 397 " +
      "L152 397 Q149 396 151 386 L153 372 L143 218 L137 218 L127 372 " +
      "L129 386 Q131 396 128 397 L120 397 Q110 397 110 392 Q112 384 115 372 L108 206 Z"
    );
  }

  // Torso, shoulders, neck & natural relaxed arms (7.5-head menswear proportions)
  fillPart(
    "M133 56 L147 56 L148 73 Q172 76 179 95 L191 178 Q191 189 185 188 " +
    "L171 114 L165 170 Q140 176 115 170 L109 114 L95 188 Q89 189 89 178 " +
    "L101 95 Q108 76 132 73 Z"
  );

  // Head (balanced 7.5-head ratio: h=40, w=28)
  const headGrad = ctx.createRadialGradient(135, 34, 3, 140, 38, 20);
  headGrad.addColorStop(0, "#efe7db");
  headGrad.addColorStop(0.65, "#dfd5c6");
  headGrad.addColorStop(1, "#cabfad");
  const head = new Path2D("M126 37 Q126 18 140 18 Q154 18 154 37 Q153 56 140 59 Q127 56 126 37 Z");
  ctx.fillStyle = headGrad;
  ctx.fill(head);
  ctx.strokeStyle = edge;
  ctx.lineWidth = 0.8;
  ctx.stroke(head);

  // Subtle mannequin center seam line (fashion atelier aesthetic)
  ctx.save();
  ctx.strokeStyle = "rgba(130, 118, 102, 0.22)";
  ctx.lineWidth = 0.7;
  ctx.setLineDash([2.5, 3]);
  ctx.beginPath();
  ctx.moveTo(140, 74);
  ctx.lineTo(140, 170);
  ctx.stroke();
  ctx.restore();
}

function drawWornBelt(ctx, item) {
  const color = item.swatch || "#292b31";
  const y = 169;
  const x = 110;
  const w = 60;
  const h = 8;

  ctx.save();
  // Drop shadow for belt thickness
  ctx.shadowColor = "rgba(30, 26, 20, 0.28)";
  ctx.shadowBlur = 4;
  ctx.shadowOffsetY = 1.5;

  // Canvas webbing strap
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, 2);
  ctx.fill();
  ctx.restore();

  // Woven canvas diagonal twill texture (matches QU-M-AC-001)
  ctx.save();
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, 2);
  ctx.clip();
  const twill = isDarkColor(color) ? "rgba(255,255,255,0.14)" : "rgba(30,26,20,0.14)";
  ctx.strokeStyle = twill;
  ctx.lineWidth = 0.8;
  for (let gx = x - 8; gx <= x + w + 8; gx += 3.2) {
    ctx.beginPath();
    ctx.moveTo(gx, y);
    ctx.lineTo(gx - 5, y + h);
    ctx.stroke();
  }
  // Subtle top/bottom stitched border
  ctx.strokeStyle = isDarkColor(color) ? "rgba(255,255,255,0.2)" : "rgba(30,26,20,0.22)";
  ctx.lineWidth = 0.7;
  ctx.strokeRect(x + 0.5, y + 1.2, w - 1, h - 2.4);
  ctx.restore();

  // Brushed gunmetal rectangular clamp buckle (exact match to QU-M-AC-001 photo)
  const bx = 132.5;
  const by = y - 1;
  const bw = 15;
  const bh = h + 2;
  const metal = ctx.createLinearGradient(bx, by, bx + bw, by + bh);
  metal.addColorStop(0, "#9c9487");
  metal.addColorStop(0.45, "#746d63");
  metal.addColorStop(1, "#554f47");

  ctx.save();
  ctx.shadowColor = "rgba(20, 18, 15, 0.32)";
  ctx.shadowBlur = 3;
  ctx.shadowOffsetY = 1;
  ctx.fillStyle = metal;
  ctx.beginPath();
  ctx.roundRect(bx, by, bw, bh, 1.8);
  ctx.fill();
  ctx.restore();

  ctx.strokeStyle = "rgba(42, 38, 34, 0.65)";
  ctx.lineWidth = 0.75;
  ctx.beginPath();
  ctx.roundRect(bx, by, bw, bh, 1.8);
  ctx.stroke();

  // Metallic buckle hinge & tip clip
  ctx.strokeStyle = "rgba(255, 250, 240, 0.35)";
  ctx.lineWidth = 0.7;
  ctx.beginPath();
  ctx.moveTo(bx + 11.5, by + 1);
  ctx.lineTo(bx + 11.5, by + bh - 1);
  ctx.stroke();

  ctx.fillStyle = metal;
  ctx.fillRect(x + w - 2.5, y, 2.5, h);
}

function drawGarmentLayer(ctx, item, img, shadowBlur = 8, widthScale = 1) {
  if (!item || !img) return;
  const box = GARMENT_LAYOUT[item.style];
  if (!box) return;
  const tinted = getTintedGarment(item.style, img, item.swatch);
  if (!tinted) return;

  const sw = tinted.naturalWidth || tinted.width;
  const sh = tinted.naturalHeight || tinted.height;
  const scale = Math.min(box.w / sw, box.h / sh);
  const dw = sw * scale * widthScale;
  const dh = sh * scale;
  const dx = box.x - dw / 2;
  const dy = box.y;

  ctx.save();
  ctx.shadowColor = "rgba(38, 33, 26, 0.18)";
  ctx.shadowBlur = shadowBlur;
  ctx.shadowOffsetY = 3;
  ctx.drawImage(tinted, dx, dy, dw, dh);
  ctx.restore();
}

function drawShoePair(ctx, item, img) {
  if (!item || !img) return;
  const box = GARMENT_LAYOUT[item.style];
  if (!box) return;
  const tinted = getTintedGarment(item.style, img, item.swatch);
  if (!tinted) return;

  const sw = tinted.naturalWidth || tinted.width;
  const sh = tinted.naturalHeight || tinted.height;
  const scale = Math.min(box.w / sw, box.h / sh);
  const dw = sw * scale;
  const dh = sh * scale;
  const dy = 398 - dh; // plant soles firmly on studio floor line (y=398)

  // Left foot centered under left ankle (x ≈ 117), right foot mirrored under right ankle (x ≈ 163)
  ctx.save();
  ctx.shadowColor = "rgba(38, 33, 26, 0.22)";
  ctx.shadowBlur = 7;
  ctx.shadowOffsetY = 3;
  ctx.drawImage(tinted, 117 - dw / 2, dy, dw, dh);

  ctx.translate(163, 0);
  ctx.scale(-1, 1);
  ctx.drawImage(tinted, -dw / 2, dy, dw, dh);
  ctx.restore();
}

function drawFigure(canvas, worn) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const renderToken = Symbol("render");
  canvas._renderToken = renderToken;

  const renderWithImages = (loaded) => {
    if (canvas._renderToken !== renderToken) return;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.scale(2, 2);

    drawMannequin(ctx, Boolean(worn.feet && loaded.feet));

    // Layer order: feet -> bottom -> belt -> top -> outer -> head
    if (worn.feet && loaded.feet) {
      drawShoePair(ctx, worn.feet, loaded.feet);
    }
    if (worn.bottom && loaded.bottom) {
      drawGarmentLayer(ctx, worn.bottom, loaded.bottom, 7);
    }
    if (worn.top && loaded.top) {
      drawGarmentLayer(ctx, worn.top, loaded.top, 8, worn.outer ? 0.92 : 1);
    }
    if (worn.belt) {
      drawWornBelt(ctx, worn.belt);
    }
    if (worn.outer && loaded.outer) {
      if (worn.top) {
        drawOpenOuterLayer(ctx, worn.outer, loaded.outer);
      } else {
        drawGarmentLayer(ctx, worn.outer, loaded.outer, 11);
      }
    }
    if (worn.head && loaded.head) {
      drawGarmentLayer(ctx, worn.head, loaded.head, 6);
    }
  };

  // Draw mannequin immediately so there is no blank flash
  renderWithImages({});

  const entries = ["feet", "bottom", "top", "outer", "head"]
    .filter((slot) => worn[slot]?.style)
    .map((slot) => loadProductImage(worn[slot].style).then((img) => [slot, img]));

  if (!entries.length) return;
  Promise.all(entries).then((pairs) => {
    const loaded = Object.fromEntries(pairs);
    renderWithImages(loaded);
  });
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

  if (mode === "checkout") {
    byId("title").textContent = (!cart.mission && paymentStep && cart.items.length) ? "Online Payment" : titles.checkout;
  }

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
      const result = make("div", "", "result win");
      const symbol = make("span", "✓", "symbol");
      symbol.setAttribute("aria-hidden", "true");
      result.append(symbol, make("h2", "Order Confirmed"), make("strong", "Payment successful (Demo)"));
      result.setAttribute("role", "status");
      slip.append(result);

      const meta = make("dl", "", "order-meta");
      const payLabel = receipt.payment
        ? (receipt.payment.last4 ? `${receipt.payment.label} •••• ${receipt.payment.last4}` : receipt.payment.label)
        : "Online Payment";
      const rows = [
        ["Order ID", `#${receipt.id.toUpperCase()}`],
        ["Payment", payLabel],
        ["Status", "Paid · Simulated"],
      ];
      if (receipt.payment?.email) rows.push(["Receipt to", receipt.payment.email]);
      for (const [k, v] of rows) {
        const line = make("div");
        line.append(make("dt", k), make("dd", v));
        meta.append(line);
      }
      slip.append(meta);
    }
    slip.append(pagedItems(receipt, {}, receipt.mission ? "Receipt items" : "Order items"), make("p", "Receipt " + receipt.id, "sku"));
    section.append(slip);
  }
  if (!cart.items.length) {
    paymentStep = false;
    if (!receipt) {
      const message = make("div", "", "empty-cart");
      message.append(make("h2", mode === "fitting" ? "Nothing to try on yet" : "Your cart is empty"),
        make("p", "Select “Take one” at a shelf, then choose a size.", "muted"));
      section.append(message);
    }
  } else if (mode === "checkout" && !cart.mission && paymentStep) {
    section.append(onlinePaymentView());
  } else {
    section.append(pagedItems(cart, { tryOn: mode === "fitting" }));
    if (mode === "checkout") {
      const footer = make("div", "", "submit-order");
      if (cart.mission) {
        footer.append(make("p", "Checkout ends this game and clears your cart.", "muted"),
          button("Check out & see results", () => checkout(), "primary"));
      } else {
        footer.append(make("p", "Proceed to simulated online payment to place your order.", "muted"),
          button("Proceed to online payment", () => {
            paymentStep = true;
            status();
            window.scrollTo(0, 0);
            render();
          }, "primary"));
      }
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
      section.append(button("Check last checkout result", () => checkout(), "primary"));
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
    let ancestor = window.parent;
    while (ancestor && ancestor !== window) {
      try {
        ancestor.postMessage({type:"qu:shop", open:true}, location.origin);
      } catch {}
      if (ancestor === window.top) break;
      ancestor = ancestor.parent;
    }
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
