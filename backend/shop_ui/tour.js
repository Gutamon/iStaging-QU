"use strict";

const dialog = document.querySelector("#qa");
const form = dialog.querySelector("form");
const submit = form.querySelector("button");
const question = form.querySelector("#question");
const output = document.querySelector("#answer");
const evidence = document.querySelector("#evidence");
const proofFormats = evidence.querySelectorAll(".proof-switch button");
let pendingQuestion;

function showProofFormat(format) {
  evidence.dataset.format = format;
  for (const button of proofFormats) {
    button.setAttribute("aria-pressed", String(button.dataset.format === format));
  }
}

for (const button of proofFormats) {
  button.onclick = () => showProofFormat(button.dataset.format);
}

function resetQuestion() {
  pendingQuestion?.abort();
  pendingQuestion = undefined;
  form.reset();
  submit.disabled = false;
  output.replaceChildren();
  renderProof([]);
  showProofFormat("graph");
  evidence.querySelector(".prefixes").open = false;
}

document.querySelector("#help").onclick = () => {
  resetQuestion();
  dialog.showModal();
  dialog.querySelector(".qa-body").scrollTop = 0;
};
document.querySelector("#close").onclick = () => dialog.close();
dialog.addEventListener("close", () => {
  if (!dialog.open) resetQuestion();
});

function renderAnswer(result) {
  if (result.styles?.length) {
    const summary = document.createElement("p");
    const count = result.styles.length;
    summary.className = "answer-summary";
    summary.textContent = result.color || result.styles[0].price != null ? result.answer :
      `${count} ${count === 1 ? "style" : "styles"} in ${result.category} · 1F menswear`;
    const list = document.createElement("ul");
    list.className = "answer-styles";
    for (const style of result.styles) {
      const row = document.createElement("li");
      const name = document.createElement("strong");
      const code = document.createElement("span");
      name.textContent = style.name;
      code.textContent = style.price == null ? style.code : `${style.code} · NT$${style.price.toLocaleString()}`;
      row.append(name, code);
      list.append(row);
    }
    output.replaceChildren(summary, list);
    return;
  }
  if (!result.locations?.length) {
    output.textContent = result.answer;
    return;
  }
  const heading = document.createElement("h3");
  heading.textContent = "Camera views";
  const list = document.createElement("dl");
  list.className = "location-list";
  for (const {cameras, styles} of result.locations) {
    const row = document.createElement("div");
    row.className = "location-row";
    const views = document.createElement("dt");
    views.className = "location-views";
    for (const camera of cameras.length ? cameras : ["Unconfirmed"]) {
      const label = document.createElement("span");
      label.textContent = camera;
      views.append(label);
    }
    const products = document.createElement("dd");
    products.className = "location-styles";
    const names = document.createElement("ul");
    names.setAttribute("role", "list");
    for (const style of styles) {
      const name = document.createElement("li");
      name.textContent = style;
      names.append(name);
    }
    products.append(names);
    row.append(views, products);
    list.append(row);
  }
  output.replaceChildren(heading, list);
}

const rdfNamespaces = {
  qu: "https://example.org/qu-1f/",
  style: "https://example.org/qu-1f/style/",
  pos: "https://example.org/qu-1f/position/",
  view: "https://example.org/qu-1f/view/",
  sku: "https://example.org/qu-1f/variant/",
  cls: "https://example.org/qu-1f/class/",
  cat: "https://example.org/qu-1f/class/category/",
  rdf: "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
  rdfs: "http://www.w3.org/2000/01/rdf-schema#",
  schema: "https://schema.org/",
};
const iriPrefixes = {
  "class/category": "cat", class: "cls", style: "style", position: "pos", view: "view", variant: "sku",
};
const rdfPredicates = {
  type: "rdf:type", subClassOf: "rdfs:subClassOf", name: "schema:name",
  color: "schema:color", identifier: "schema:identifier", hasVariant: "schema:hasVariant",
};

function rdfNode(id) {
  const split = id.lastIndexOf("/");
  const prefix = iriPrefixes[id.slice(0, split)];
  const encode = value => encodeURIComponent(value).replace(/[!'()*]/g, character =>
    "%" + character.charCodeAt(0).toString(16).toUpperCase());
  return prefix ? prefix + ":" + encode(id.slice(split + 1)) :
    "<" + rdfNamespaces.qu + id.split("/").map(encode).join("/") + ">";
}

function rdfStatement(triple) {
  const line = document.createElement("code");
  line.className = "rdf-statement";
  const object = triple.kind === "iri" ? rdfNode(triple.object) :
    triple.kind === "integer" ? triple.object : JSON.stringify(triple.object);
  for (const value of [rdfNode(triple.subject),
    rdfPredicates[triple.predicate] || "qu:" + triple.predicate, object + " ."]) {
    const term = document.createElement("span");
    term.textContent = value;
    if (value.startsWith("cat:")) term.title = decodeURIComponent(value);
    line.append(term);
  }
  return line;
}

function proofSection(parent, title, rows, inferred = false) {
  if (!rows.length) return;
  const heading = document.createElement("h4");
  heading.textContent = title;
  const list = document.createElement("ol");
  for (const item of rows) {
    const row = document.createElement("li");
    const detail = document.createElement("small");
    detail.textContent = inferred ? item.rule : item.source;
    if (item.via) detail.append(" · via " + rdfNode(item.via));
    if (item.note) {
      const note = document.createElement("span");
      note.textContent = item.note;
      row.append(note);
    } else {
      row.append(rdfStatement(item.statement || item));
    }
    row.append(detail);
    list.append(row);
  }
  parent.append(heading, list);
}

evidence.querySelector("pre").textContent = Object.entries(rdfNamespaces)
  .map(([prefix, uri]) => `@prefix ${prefix}: <${uri}> .`).join("\n");

const nodeTypes = {
  view: "Camera view", position: "Display position", style: "Product style",
  variant: "SKU", "class/category": "Category", class: "Class",
};
const relationLabels = {
  showsPosition: "shows", displays: "displays", type: "type", subClassOf: "subclass",
  hasVariant: "has SKU", showsStyle: "shows style",
};
const propertyLabels = {priceTWD: "Price", color: "Color", size: "Size", identifier: "ID"};

function svgElement(tag, attributes, label) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
  if (label) element.textContent = label;
  return element;
}

function proofGraph(record, index) {
  const nodes = new Map();
  function node(id) {
    if (!nodes.has(id)) nodes.set(id, {id, layer: 0, attributes: new Map()});
    return nodes.get(id);
  }

  const facts = [];
  for (const fact of record.facts) {
    const from = node(fact.subject);
    if (fact.kind === "iri") {
      facts.push({from, to: node(fact.object), relation: fact.predicate});
    } else if (fact.predicate !== "name" && !(fact.predicate === "identifier" && from.id.endsWith("/" + fact.object))) {
      const values = from.attributes.get(fact.predicate) ?? [];
      values.push(fact.predicate === "priceTWD" ? `NT$${Number(fact.object).toLocaleString("en-US")}` : fact.object);
      from.attributes.set(fact.predicate, values);
    }
  }

  const inferred = new Map();
  for (const {statement, rule} of record.steps) {
    if (!statement || !["type", "showsStyle"].includes(statement.predicate)) continue;
    const {subject, predicate, object} = statement;
    const key = JSON.stringify([subject, predicate, object]);
    inferred.set(key, {from: node(subject), to: node(object), relation: predicate, rule});
  }

  // Give each asserted relation a left-to-right direction. Inferences use a separate lane above it.
  for (let pass = 1; pass < nodes.size; pass++) {
    let changed = false;
    for (const {from, to} of facts) {
      if (to.layer > from.layer) continue;
      to.layer = from.layer + 1;
      changed = true;
    }
    if (!changed) break;
  }

  const top = 16 + inferred.size * 23;
  const nodeWidth = 122;
  const columnWidth = 177;
  const columns = new Map();
  for (const item of nodes.values()) {
    const column = columns.get(item.layer) ?? [];
    item.height = 70 + [...item.attributes.values()].reduce((height, values) =>
      height + 15 * Math.ceil((values.join(", ").length + 8) / 17), 0);
    column.push(item);
    columns.set(item.layer, column);
  }
  const totals = [...columns.values()].map(column => column.reduce((total, item) => total + item.height + 14, -14));
  const bodyHeight = Math.max(...totals);
  for (const [layer, column] of columns) {
    let y = top + (bodyHeight - column.reduce((total, item) => total + item.height + 14, -14)) / 2;
    for (const item of column) {
      item.x = 11 + layer * columnWidth;
      item.y = y;
      y += item.height + 14;
    }
  }

  const width = 22 + Math.max(...columns.keys()) * columnWidth + nodeWidth;
  const height = top + bodyHeight + 15;
  const graph = document.createElement("div");
  graph.className = "proof-graph";
  const scroll = document.createElement("div");
  scroll.className = "graph-scroll";
  scroll.tabIndex = 0;
  scroll.setAttribute("role", "region");
  scroll.setAttribute("aria-label", `Reasoning graph for ${record.name}`);
  const stage = document.createElement("div");
  stage.className = "graph-stage";
  Object.assign(stage.style, {width: `${width}px`, height: `${height}px`});
  const svg = svgElement("svg", {class: "graph-edges", width, height, "aria-hidden": "true"});
  const defs = svgElement("defs", {});
  for (const [kind, color] of [["fact", "#577366"], ["inferred", "#685291"]]) {
    const marker = svgElement("marker", {id: `proof-${index}-${kind}`, markerWidth: 7, markerHeight: 7,
      refX: 6, refY: 3.5, orient: "auto"});
    marker.append(svgElement("path", {d: "M0,0 L7,3.5 L0,7 Z", fill: color}));
    defs.append(marker);
  }
  svg.append(defs);

  function edge(path, x, y, relation, rule) {
    const kind = rule ? "inferred" : "fact";
    const group = svgElement("g", {class: kind, "data-relation": relation});
    group.append(svgElement("path", {d: path, fill: "none", stroke: "currentColor",
      "stroke-width": 1.5, "marker-end": `url(#proof-${index}-${kind})`}),
    svgElement("text", {x, y, "text-anchor": "middle"}, relationLabels[relation] || relation));
    svg.append(group);
  }
  for (const {from, to, relation} of facts) {
    const x1 = from.x + nodeWidth;
    const y1 = from.y + from.height / 2;
    const y2 = to.y + to.height / 2;
    const middle = (x1 + to.x) / 2;
    edge(`M${x1},${y1} C${middle},${y1} ${middle},${y2} ${to.x - 2},${y2}`,
      middle, (y1 + y2) / 2 - 8, relation);
  }
  for (const [lane, {from, to, relation, rule}] of [...inferred.values()].entries()) {
    const x1 = from.x + nodeWidth / 2 + 16;
    const x2 = to.x + nodeWidth / 2 - 16;
    const y = 20 + lane * 23;
    edge(`M${x1},${from.y} V${y} H${x2} V${to.y - 2}`, (x1 + x2) / 2, y - 5, relation, rule);
  }
  stage.append(svg);

  for (const item of nodes.values()) {
    const split = item.id.lastIndexOf("/");
    const key = item.id.slice(0, split);
    const value = item.id.slice(split + 1);
    const card = document.createElement("div");
    card.className = "graph-node";
    card.dataset.type = nodeTypes[key] || "Entity";
    Object.assign(card.style, {left: `${item.x}px`, top: `${item.y}px`, width: `${nodeWidth}px`, height: `${item.height}px`});
    const type = document.createElement("small");
    type.textContent = card.dataset.type;
    const label = document.createElement("strong");
    label.textContent = key === "style" ? record.name : key === "position" ? `Position ${Number(value)}` : value;
    card.append(type, label);
    if (key === "style") {
      const id = document.createElement("code");
      id.textContent = value;
      card.append(id);
    }
    for (const [property, values] of item.attributes) {
      const text = document.createElement("small");
      text.textContent = `${propertyLabels[property] || property} · ${values.join(", ")}`;
      card.append(text);
    }
    stage.append(card);
  }
  scroll.append(stage);
  graph.append(scroll);
  if (inferred.size) {
    const legend = document.createElement("div");
    legend.className = "graph-legend";
    for (const [kind, label] of [["fact", "Source fact"], ["inferred", "Inferred relationship"]]) {
      const entry = document.createElement("span");
      entry.className = kind;
      entry.textContent = label;
      legend.append(entry);
    }
    graph.append(legend);
  }
  return graph;
}

function renderProof(proof) {
  const groups = document.createDocumentFragment();
  for (const [index, record] of proof.entries()) {
    const group = document.createElement("details");
    group.className = "proof";
    group.open = index === 0;
    const summary = document.createElement("summary");
    summary.textContent = `${record.name} · ${record.code}`;
    const details = document.createElement("div");
    details.className = "proof-details";
    proofSection(details, "1. Source facts", record.facts);
    proofSection(details, "2. Rules and conclusions", record.steps, true);
    group.append(summary, proofGraph(record, index), details);
    groups.append(group);
  }
  evidence.querySelector(".proofs").replaceChildren(groups);
  evidence.hidden = !proof.length;
}

form.onsubmit = async (event) => {
  event.preventDefault();
  if (submit.disabled) return;
  const request = new AbortController();
  pendingQuestion = request;
  submit.disabled = true;
  renderProof([]);
  output.textContent = "Searching…";
  try {
    const response = await fetch("/api/ask", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({question: question.value.trim()}),
      signal: request.signal,
    });
    const result = await response.json().catch(() => ({error: "Invalid store response (" + response.status + ")."}));
    if (request.signal.aborted || !dialog.open) return;
    if (result.error) {
      output.textContent = result.error;
      return;
    }
    if (response.ok) {
      renderAnswer(result);
      renderProof(result.proof);
    } else {
      output.textContent = result.error;
    }
  } catch (error) {
    if (request.signal.aborted || !dialog.open) return;
    console.error("Store question failed", error);
    output.textContent = "Unable to load the answer. " + error.message;
  } finally {
    if (pendingQuestion === request) {
      pendingQuestion = undefined;
      submit.disabled = false;
    }
  }
};

const ui = id => document.getElementById(id);
const panel = ui("quest");
const floorPlan = ui("floor-plan");
const warning = panel.querySelector("[role=alert]");
let state, polling;
function togglePanel(open) {
  if (open) floorPlan.open = false;
  panel.hidden = !open;
  ui("mode").setAttribute("aria-expanded", String(open));
}
ui("mode").onclick = () => togglePanel(panel.hidden);
ui("fold").onclick = () => togglePanel(false);
floorPlan.addEventListener("toggle", () => {
  if (floorPlan.open) togglePanel(false);
});
document.addEventListener("keydown", e => {
  if (e.key !== "Escape" || dialog.open) return;
  togglePanel(false);
  if (floorPlan.open) {
    floorPlan.open = false;
    floorPlan.querySelector("summary").focus();
  }
});
function playGame(cart) {
  state = cart;
  const m = cart.mission;
  ui("mode").textContent = m ? "Mission ▾" : "Free shopping ▾";
  ui("goal").textContent = m?.title || "Free shopping";
  ui("tasks").replaceChildren();
  for (const t of m?.targets || []) {
    const row = document.createElement("li");
    row.textContent = t.color + " · " + t.name + " · Size " + (t.size || "Any") + " × " + t.count;
    ui("tasks").append(row);
  }
  ui("tip").textContent = m ? "Buy one in the listed color and size, then check out." : "Check out when you’re ready.";
  document.querySelector(".tour-controls").hidden = false;
  entry.close();
  polling = setInterval(refreshGame, 2000);
}

async function refreshGame() {
  if (document.hidden || !state) return;
  try {
    const cart = await request("cart");
    if (!state || cart.revision < state.revision) return;
    if (cart.gameId !== state.gameId) {
      clearInterval(polling);
      state = null;
      ui("mode").textContent = "Game over ▾";
      ui("goal").textContent = "Game over";
      ui("tasks").replaceChildren();
      ui("tip").textContent = "Close the checkout window after reading your receipt.";
      ui("views").hidden = true;
    } else {
      state = cart;
    }
  } catch (error) {
    warning.textContent = error.message;
  }
}

ui("leave").onclick = async () => {
  if (!state) return location.reload();
  if (!confirm("Exit this game? Your cart will be emptied.")) return;
  ui("leave").disabled = true;
  try {
    const cart = await request("cart");
    if (cart.gameId === state?.gameId && cart.gameId) {
      await request("exit", {requestId:crypto.randomUUID(), gameId:cart.gameId, revision:cart.revision});
    }
    location.reload();
  } catch (error) {
    warning.textContent = error.message;
    ui("leave").disabled = false;
  }
};

const entry = ui("entry");
const frame = document.querySelector(".tour");
const viewBadge = ui("views");
window.addEventListener("message", event => {
  if (event.origin === location.origin && event.data?.type === "qu:shop" && event.data.open) {
    togglePanel(false);
    floorPlan.open = false;
  }
});
const tourOrigin = new URL(frame.dataset.src).origin;
window.addEventListener("message", event => {
  if (event.source !== frame.contentWindow || event.origin !== tourOrigin) return;
  const payload = event.data;
  if (payload?.type !== "qu:current-view" ||
      typeof payload.scene !== "string" || !/^1F-(?:[1-9]|1[0-4])$/.test(payload.scene)) return;
  if (!state && !entry.open) return;
  viewBadge.textContent = payload.scene;
  viewBadge.hidden = false;
});

const entryError = entry.querySelector("[role=alert]");
let preview, revision;
entry.oncancel = event => event.preventDefault();
entry.showModal();

async function request(path, body) {
  const response = await fetch("/api/" + path, body ? {
    method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify(body)
  } : {cache:"no-store"});
  const data = await response.json();
  if (!response.ok) throw Error(data.error || "Please try again.");
  return data;
}

function resetEntry(error) {
  entry.classList.add("menu");
  ui("entryTitle").textContent = "Choose your mode";
  ui("brief").hidden = true;
  ui("choices").hidden = false;
  entryError.textContent = error.message;
  ui("free").focus();
}

async function chooseMode(mission) {
  ui("choices").hidden = true;
  entryError.textContent = "";
  ui("entryTitle").textContent = "Opening store…";
  if (!frame.hasAttribute("src")) frame.src = frame.dataset.src;
  try {
    const [cart, goal] = await Promise.all([
      request("cart"), mission ? request("mission-preview") : null
    ]);
    if (cart.gameId) return playGame(cart);
    revision = cart.revision;
    preview = goal;
    ui("entryTitle").textContent = goal?.title || "Free shopping";
    ui("items").replaceChildren();
    for (const item of goal?.targets || []) {
      const row = document.createElement("li");
      const detail = document.createElement("span");
      detail.textContent = item.color + " · Size " + (item.size || "Any") + " · Qty " + item.count;
      row.append(item.name, detail);
      ui("items").append(row);
    }
    ui("rules").textContent = (goal ? "Buy one in the listed color and size, then check out." :
      "Pick what you like and visit the checkout counter when you’re ready.") +
      (cart.total ? " Your cart carries over (NT$" + cart.total.toLocaleString() + ")." : "");
    entry.classList.remove("menu");
    ui("brief").hidden = false;
    ui("begin").focus();
  } catch (error) {
    resetEntry(error);
  }
}
ui("free").onclick = () => chooseMode(false);
ui("challenge").onclick = () => chooseMode(true);
ui("begin").onclick = async () => {
  ui("begin").disabled = true;
  try {
    const {cart} = await request(preview ? "start" : "normal", {
      requestId: crypto.randomUUID(), revision, previewId: preview?.id
    });
    playGame(cart);
  } catch (error) {
    resetEntry(error);
  } finally {
    ui("begin").disabled = false;
  }
};

async function initialize() {
  try {
    const cart = await request("cart");
    if (cart.gameId) {
      frame.src = frame.dataset.src;
      playGame(cart);
    } else {
      resetEntry({message:""});
    }
  } catch (error) {
    resetEntry(error);
  }
}
initialize();
