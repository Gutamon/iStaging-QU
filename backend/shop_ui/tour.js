"use strict";

const dialog = document.querySelector("#qa");
const form = dialog.querySelector("form");
const submit = form.querySelector("button");
const question = form.querySelector("#question");
const thoughtWrap = document.querySelector("#thought-wrap");
const decompositionBox = document.querySelector("#decomposition");
const output = document.querySelector("#answer");
const toggleGraphBtn = document.querySelector("#toggle-graph");
const evidence = document.querySelector("#evidence");
const proofTitle = document.querySelector("#proof-title");
const kgStats = document.querySelector("#kg-stats");
const kgCanvas = document.querySelector("#kg-canvas");
const kgInspector = document.querySelector("#kg-inspector");
const kgFocusBtn = document.querySelector("#kg-focus");
const kgResetBtn = document.querySelector("#kg-reset");
const proofFormats = evidence.querySelectorAll(".proof-switch button");
let pendingQuestion;
let kgPromise;
let kgState = null;

function showProofFormat(format) {
  evidence.dataset.format = format;
  for (const button of proofFormats) {
    button.setAttribute("aria-pressed", String(button.dataset.format === format));
  }
}

for (const button of proofFormats) {
  button.onclick = () => showProofFormat(button.dataset.format);
}

function setGraphCollapsed(collapsed) {
  dialog.classList.toggle("graph-collapsed", collapsed);
  toggleGraphBtn.setAttribute("aria-expanded", String(!collapsed));
  toggleGraphBtn.textContent = collapsed ? "Show graph" : "Hide graph";
}

toggleGraphBtn.onclick = () => {
  const nextCollapsed = !dialog.classList.contains("graph-collapsed");
  setGraphCollapsed(nextCollapsed);
  if (!nextCollapsed) ensureKnowledgeGraph();
};

function renderDecomposition(decomp) {
  thoughtWrap?.classList.remove("is-thinking");
  if (!decomp) {
    decompositionBox.replaceChildren();
    return;
  }
  const card = document.createElement("details");
  card.className = "decomp-card";
  card.open = true;
  const summary = document.createElement("summary");
  summary.textContent = "How GraphRAG decomposed this question";
  card.append(summary);

  const meta = document.createElement("div");
  meta.className = "decomp-meta";
  const intentBadge = document.createElement("span");
  intentBadge.className = "decomp-badge";
  intentBadge.textContent = decomp.intent;
  const langBadge = document.createElement("span");
  langBadge.className = "decomp-badge lang";
  langBadge.textContent = decomp.language;
  meta.append(intentBadge, langBadge);
  card.append(meta);

  if (decomp.subqueries?.length) {
    const sublist = document.createElement("div");
    sublist.className = "decomp-sublist";
    for (const sub of decomp.subqueries) {
      const box = document.createElement("div");
      box.className = "decomp-sub";
      const title = document.createElement("strong");
      title.textContent = sub.title;
      box.append(title);
      if (sub.filters?.length) {
        const chips = document.createElement("div");
        chips.className = "decomp-chips";
        for (const text of sub.filters) {
          const chip = document.createElement("span");
          chip.className = "decomp-chip";
          chip.textContent = text;
          chips.append(chip);
        }
        box.append(chips);
      }
      if (sub.traversal) {
        const path = document.createElement("code");
        path.className = "decomp-path";
        path.textContent = sub.traversal;
        box.append(path);
      }
      sublist.append(box);
    }
    card.append(sublist);
  }

  if (decomp.steps?.length) {
    const list = document.createElement("ol");
    list.className = "decomp-steps";
    for (const step of decomp.steps) {
      const li = document.createElement("li");
      const label = document.createElement("b");
      label.textContent = step.stage + ": ";
      li.append(label, step.detail);
      list.append(li);
    }
    card.append(list);
  }

  decompositionBox.replaceChildren(card);
}

function resetQuestion() {
  pendingQuestion?.abort();
  pendingQuestion = undefined;
  form.reset();
  submit.disabled = false;
  renderDecomposition(null);
  output.replaceChildren();
  renderProof([]);
  clearReasoningTrace();
  showProofFormat("graph");
  setGraphCollapsed(true);
  evidence.querySelector(".prefixes").open = false;
}

document.querySelector("#help").onclick = () => {
  resetQuestion();
  dialog.showModal();
  dialog.querySelector(".qa-body").scrollTop = 0;
  ensureKnowledgeGraph();
};
document.querySelector("#close").onclick = () => dialog.close();
dialog.addEventListener("close", () => {
  if (!dialog.open) resetQuestion();
});

function renderAnswer(result) {
  if (result.groups?.length) {
    const fragment = document.createDocumentFragment();
    if (result.sharedViews?.length) {
      const box = document.createElement("div");
      box.className = "outfit-shared";
      const heading = document.createElement("h3");
      heading.textContent = "Same-view outfit picks";
      const list = document.createElement("ul");
      list.className = "answer-styles";
      for (const item of result.sharedViews) {
        const row = document.createElement("li");
        const cam = document.createElement("strong");
        cam.textContent = item.camera;
        const combo = document.createElement("span");
        combo.textContent = item.picks.map(p => p.styles.join(" / ")).join(" + ");
        row.append(cam, combo);
        list.append(row);
      }
      box.append(heading, list);
      fragment.append(box);
    }
    for (const group of result.groups) {
      const heading = document.createElement("h3");
      heading.className = "outfit-heading";
      heading.textContent = `${group.title} (${group.styles.length})`;
      fragment.append(heading);
      if (!group.styles.length) {
        const empty = document.createElement("p");
        empty.className = "answer-summary";
        empty.textContent = "No matching styles found in 1F menswear.";
        fragment.append(empty);
        continue;
      }
      const list = document.createElement("ul");
      list.className = "answer-styles";
      for (const style of group.styles) {
        const row = document.createElement("li");
        const name = document.createElement("strong");
        name.textContent = style.name;
        const meta = document.createElement("span");
        const parts = [style.code];
        if (style.colors?.length) parts.push(style.colors.join(", "));
        if (style.cameras?.length) parts.push(style.cameras.join(", "));
        meta.textContent = parts.join(" · ");
        row.append(name, meta);
        list.append(row);
      }
      fragment.append(list);
    }
    output.replaceChildren(fragment);
    return;
  }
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
  zone: "https://example.org/qu-1f/zone/",
  view: "https://example.org/qu-1f/view/",
  sku: "https://example.org/qu-1f/variant/",
  cls: "https://example.org/qu-1f/class/",
  cat: "https://example.org/qu-1f/class/category/",
  rdf: "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
  rdfs: "http://www.w3.org/2000/01/rdf-schema#",
  schema: "https://schema.org/",
};
const iriPrefixes = {
  "class/category": "cat", class: "cls", style: "style", position: "pos", zone: "zone", view: "view", variant: "sku",
};
const rdfPredicates = {
  type: "rdf:type", subClassOf: "rdfs:subClassOf", name: "schema:name",
  color: "schema:color", size: "schema:size", identifier: "schema:identifier", hasVariant: "schema:hasVariant",
};

function rdfNode(id) {
  const split = id.lastIndexOf("/");
  const prefix = iriPrefixes[id.slice(0, split)];
  const encode = value => encodeURIComponent(value).replace(/[!'()*]/g, character =>
    "%" + character.charCodeAt(0).toString(16).toUpperCase());
  return prefix ? prefix + ":" + encode(id.slice(split + 1)) :
    "<" + rdfNamespaces.qu + id.split("/").map(encode).join("/") + ">";
}

function rdfExpression(triple) {
  const subject = rdfNode(triple.subject);
  const object = triple.kind === "iri" ? rdfNode(triple.object) :
    triple.kind === "integer" ? triple.object : JSON.stringify(triple.object);
  if (triple.predicate === "type") return `${subject} ∈ ${object}`;
  if (triple.predicate === "subClassOf") return `${subject} ⊑ ${object}`;
  const predicate = rdfPredicates[triple.predicate] || "qu:" + triple.predicate;
  return `${predicate}(${subject}, ${object})`;
}

function proofSection(parent, title, rows) {
  if (!rows.length) return;
  const heading = document.createElement("h4");
  heading.textContent = title;
  const list = document.createElement("ul");
  for (const {expressions, label} of rows) {
    const row = document.createElement("li");
    for (const expression of expressions) {
      const line = document.createElement("code");
      line.className = "rdf-expression";
      line.textContent = expression;
      row.append(line);
    }
    const detail = document.createElement("small");
    detail.textContent = label;
    row.append(detail);
    list.append(row);
  }
  parent.append(heading, list);
}

function inferenceExpressions(step, facts) {
  const result = step.statement;
  if (!result) return [step.note];
  const {subject, predicate, object} = result;
  const iri = (subject, predicate, object) => rdfExpression({subject, predicate, object, kind: "iri"});
  let premises = [];
  if (predicate === "type") {
    premises = facts.filter(fact => fact.predicate === "type" || fact.predicate === "subClassOf")
      .map(rdfExpression);
  } else if (predicate === "displayedAt") {
    premises = [iri(object, "displays", subject)];
  } else if (predicate === "shownBy") {
    premises = [iri(object, "showsPosition", subject)];
  } else if (predicate === "showsStyle" && step.via) {
    premises = [iri(subject, "showsPosition", step.via), iri(step.via, "displays", object)];
  }
  const conclusion = rdfExpression(result);
  return premises.length ? [premises.join(" ∧ "), `⇒ ${conclusion}`] : [conclusion];
}

evidence.querySelector("pre").textContent = Object.entries(rdfNamespaces)
  .map(([prefix, uri]) => `@prefix ${prefix}: <${uri}> .`).join("\n");

const relationLabels = {
  showsPosition: "shows", displays: "displays", type: "type", subClassOf: "subClassOf",
  hasVariant: "hasVariant", showsStyle: "showsStyle (OWL)",
};
const BASE_KG_WIDTH = 1160;
const BASE_KG_HEIGHT = 804;
const DEFAULT_INSPECTOR = "Hover any node to inspect its details, or ask a question to trace the reasoning path.";

function svgElement(tag, attributes, label) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
  if (label) element.textContent = label;
  return element;
}

function truncateText(text, maxChars) {
  return text.length > maxChars ? text.slice(0, maxChars - 1) + "…" : text;
}

function edgeCurve(from, to, {reverse = false} = {}) {
  const x1 = reverse ? from.x : from.x + from.w;
  const y1 = from.y + from.h / 2;
  const x2 = reverse ? to.x + to.w : to.x;
  const y2 = to.y + to.h / 2;
  const mid = (x1 + x2) / 2;
  return {
    d: `M${x1},${y1} C${mid},${y1} ${mid},${y2} ${x2},${y2}`,
    mx: mid,
    my: (y1 + y2) / 2,
  };
}

function arcCurve(from, to, offset = -28) {
  const x1 = from.x + from.w / 2;
  const x2 = to.x + to.w / 2;
  const y1 = from.y;
  const y2 = to.y;
  const cy = Math.min(y1, y2) + offset;
  const mx = (x1 + x2) / 2;
  return {
    d: `M${x1},${y1} Q${mx},${cy} ${x2},${y2}`,
    mx,
    my: (y1 + y2) / 4 + cy / 2,
  };
}

function computeGraphLayout(data) {
  const byKind = {view: [], position: [], style: [], category: [], superclass: [], root: []};
  const nodes = new Map();
  for (const raw of data.nodes) {
    const item = {...raw};
    nodes.set(item.id, item);
    if (byKind[item.kind]) byKind[item.kind].push(item);
  }

  const topPad = 42;
  const bottomPad = 18;
  const usable = BASE_KG_HEIGHT - topPad - bottomPad;

  // Column geometry (left to right: View -> Position -> Style -> Category -> Superclass -> Root)
  const cols = {
    view:       {x: 18,   w: 84,  h: 26, title: `Views (${byKind.view.length})`},
    position:   {x: 162,  w: 62,  h: 18, title: `Positions (${byKind.position.length})`},
    style:      {x: 288,  w: 222, h: 19, title: `Product Styles (${byKind.style.length})`},
    category:   {x: 598,  w: 152, h: 24, title: `Categories (${byKind.category.length})`},
    superclass: {x: 828,  w: 118, h: 28, title: `Superclasses (${byKind.superclass.length})`},
    root:       {x: 1022, w: 116, h: 34, title: "Ontology Root"},
  };

  function placeEvenly(list, col) {
    const step = usable / Math.max(list.length, 1);
    list.forEach((item, index) => {
      item.x = col.x;
      item.w = col.w;
      item.h = col.h;
      item.y = topPad + index * step + (step - col.h) / 2;
    });
  }

  // Place styles and positions evenly (already ordered by superclass/category from /api/graph)
  placeEvenly(byKind.style, cols.style);
  placeEvenly(byKind.position, cols.position);

  // Align categories to average y of their styles, then resolve overlaps
  function placeByNeighbors(list, col, neighborOf) {
    for (const item of list) {
      const ys = neighborOf(item).map(n => n.y + n.h / 2);
      item.x = col.x;
      item.w = col.w;
      item.h = col.h;
      const target = ys.length ? ys.reduce((a, b) => a + b, 0) / ys.length : topPad + usable / 2;
      item.y = target - col.h / 2;
    }
    const gap = 8;
    for (let i = 1; i < list.length; i++) {
      const prev = list[i - 1];
      if (list[i].y < prev.y + prev.h + gap) list[i].y = prev.y + prev.h + gap;
    }
    const maxY = BASE_KG_HEIGHT - bottomPad;
    for (let i = list.length - 1; i >= 0; i--) {
      if (list[i].y + list[i].h > maxY) list[i].y = maxY - list[i].h;
      if (i > 0 && list[i - 1].y + list[i - 1].h + gap > list[i].y) {
        list[i - 1].y = list[i].y - gap - list[i - 1].h;
      }
    }
  }

  const incoming = new Map();
  const outgoing = new Map();
  for (const edge of data.edges) {
    (outgoing.get(edge.source) || outgoing.set(edge.source, []).get(edge.source)).push(edge);
    (incoming.get(edge.target) || incoming.set(edge.target, []).get(edge.target)).push(edge);
  }

  placeByNeighbors(byKind.category, cols.category,
    item => (incoming.get(item.id) || []).map(e => nodes.get(e.source)).filter(Boolean));
  placeByNeighbors(byKind.superclass, cols.superclass,
    item => (incoming.get(item.id) || []).map(e => nodes.get(e.source)).filter(Boolean));
  placeByNeighbors(byKind.view, cols.view,
    item => (outgoing.get(item.id) || []).map(e => nodes.get(e.target)).filter(Boolean));
  placeEvenly(byKind.root, cols.root);

  return {nodes, edges: data.edges, cols, stats: data.stats};
}

function setGraphViewBox(box) {
  if (!kgState) return;
  kgState.currentBox = box;
  kgState.svg.setAttribute("viewBox", `${box.x} ${box.y} ${box.w} ${box.h}`);
}

function buildUnifiedGraph(data) {
  const layout = computeGraphLayout(data);
  const svg = svgElement("svg", {
    class: "kg-svg",
    viewBox: `0 0 ${BASE_KG_WIDTH} ${BASE_KG_HEIGHT}`,
    role: "img",
    "aria-label": "QU 1F Menswear Knowledge Graph",
  });
  const defs = svgElement("defs", {});
  for (const [kind, color] of [["fact", "#166647"], ["inferred", "#6c4eb6"], ["variant", "#b87e14"]]) {
    const marker = svgElement("marker", {
      id: `kg-arrow-${kind}`, markerWidth: 7, markerHeight: 7, refX: 6, refY: 3.5, orient: "auto",
    });
    marker.append(svgElement("path", {d: "M0,0 L7,3.5 L0,7 Z", fill: color}));
    defs.append(marker);
  }
  svg.append(defs);

  // Column headers
  const headers = svgElement("g", {class: "kg-headers"});
  for (const col of Object.values(layout.cols)) {
    headers.append(svgElement("text", {
      class: "kg-col-title", x: col.x + col.w / 2, y: 24, "text-anchor": "middle",
    }, col.title));
  }
  svg.append(headers);

  // Base edges
  const baseEdgesLayer = svgElement("g", {class: "kg-base-edges"});
  const edgeElements = [];
  for (const edge of layout.edges) {
    const from = layout.nodes.get(edge.source);
    const to = layout.nodes.get(edge.target);
    if (!from || !to) continue;
    const {d} = edgeCurve(from, to);
    const path = svgElement("path", {
      class: "kg-edge", d, "data-source": edge.source, "data-target": edge.target, "data-rel": edge.relation,
    });
    baseEdgesLayer.append(path);
    edgeElements.push({edge, el: path});
  }
  svg.append(baseEdgesLayer);

  // Base nodes
  const baseNodesLayer = svgElement("g", {class: "kg-base-nodes"});
  const nodeElements = new Map();
  const maxCharsByKind = {view: 9, position: 6, style: 29, category: 19, superclass: 14, root: 12};
  for (const item of layout.nodes.values()) {
    const g = svgElement("g", {class: "kg-node", "data-id": item.id, "data-kind": item.kind});
    g.append(svgElement("rect", {x: item.x, y: item.y, width: item.w, height: item.h}));
    const label = truncateText(item.label, maxCharsByKind[item.kind] || 18);
    const text = svgElement("text", {
      x: item.kind === "style" ? item.x + 8 : item.x + item.w / 2,
      y: item.y + item.h / 2 + 3.5,
      "text-anchor": item.kind === "style" ? "start" : "middle",
    }, label);
    g.append(text);
    const title = svgElement("title", {}, `${item.label} (${item.id})\n${item.subtitle || ""}`);
    g.append(title);

    g.addEventListener("mouseenter", () => {
      kgInspector.textContent = item.subtitle ? `${item.label} — ${item.subtitle}` : `${item.label} (${item.id})`;
      svg.classList.add("has-hover");
      g.classList.add("is-hover-neighbor");
      for (const {edge, el} of edgeElements) {
        if (edge.source === item.id || edge.target === item.id) {
          el.classList.add("is-hover-edge");
          nodeElements.get(edge.source)?.classList.add("is-hover-neighbor");
          nodeElements.get(edge.target)?.classList.add("is-hover-neighbor");
        }
      }
    });
    g.addEventListener("mouseleave", () => {
      kgInspector.textContent = kgState?.traceSummary || DEFAULT_INSPECTOR;
      svg.classList.remove("has-hover");
      for (const el of svg.querySelectorAll(".is-hover-edge,.is-hover-neighbor")) {
        el.classList.remove("is-hover-edge", "is-hover-neighbor");
      }
    });

    baseNodesLayer.append(g);
    nodeElements.set(item.id, g);
  }
  svg.append(baseNodesLayer);

  // Dynamic reasoning overlay layers (edges + dynamic SKU nodes)
  const traceLayer = svgElement("g", {class: "kg-trace-layer"});
  const dynamicNodesLayer = svgElement("g", {class: "kg-dynamic-nodes"});
  svg.append(traceLayer, dynamicNodesLayer);

  kgCanvas.replaceChildren(svg);
  const s = layout.stats;
  kgStats.textContent = `${s.views} views · ${s.positions} positions · ${s.styles} styles · ${s.categories + s.superclasses} classes · ${s.variants} SKUs`;
  kgState = {
    svg, layout, nodeElements, edgeElements, traceLayer, dynamicNodesLayer,
    fullBox: {x: 0, y: 0, w: BASE_KG_WIDTH, h: BASE_KG_HEIGHT},
    focusBox: null,
    currentBox: {x: 0, y: 0, w: BASE_KG_WIDTH, h: BASE_KG_HEIGHT},
    traceSummary: null,
  };
  return kgState;
}

async function ensureKnowledgeGraph() {
  if (kgState) return kgState;
  if (!kgPromise) {
    kgInspector.textContent = "Loading QU 1F Knowledge Graph…";
    kgPromise = fetch("/api/graph")
      .then(r => { if (!r.ok) throw new Error("Failed to load graph"); return r.json(); })
      .then(data => buildUnifiedGraph(data))
      .catch(err => {
        kgPromise = undefined;
        kgInspector.textContent = "Unable to load knowledge graph overview.";
        console.error(err);
        return null;
      });
  }
  return kgPromise;
}

function clearReasoningTrace() {
  proofTitle.textContent = "Knowledge Graph";
  kgFocusBtn.disabled = true;
  kgFocusBtn.setAttribute("aria-pressed", "false");
  kgResetBtn.disabled = true;
  if (!kgState) return;
  kgState.traceSummary = null;
  kgState.focusBox = null;
  kgState.svg.classList.remove("has-trace");
  for (const el of kgState.nodeElements.values()) {
    el.classList.remove("is-active", "is-hub");
  }
  kgState.traceLayer.replaceChildren();
  kgState.dynamicNodesLayer.replaceChildren();
  kgState.fullBox = {x: 0, y: 0, w: BASE_KG_WIDTH, h: BASE_KG_HEIGHT};
  setGraphViewBox(kgState.fullBox);
  kgInspector.textContent = DEFAULT_INSPECTOR;
}

async function highlightReasoningTrace(result) {
  const state = await ensureKnowledgeGraph();
  if (!state) return;
  clearReasoningTrace();
  const proof = result.proof || [];
  if (!proof.length) return;

  const {svg, layout, nodeElements, traceLayer, dynamicNodesLayer} = state;
  const activeIds = new Set();
  const factEdges = new Map();
  const inferredEdges = new Map();
  const variantNodes = new Map();

  const styleBadges = new Map();
  for (const record of proof) {
    for (const fact of record.facts) {
      if (layout.nodes.has(fact.subject)) activeIds.add(fact.subject);
      if (fact.kind === "iri") {
        activeIds.add(fact.object);
        const key = `${fact.subject}|${fact.predicate}|${fact.object}`;
        if (!factEdges.has(key)) factEdges.set(key, fact);
        if (fact.object.startsWith("variant/")) {
          const entry = variantNodes.get(fact.object) || {id: fact.object, styleId: fact.subject, attrs: {}};
          variantNodes.set(fact.object, entry);
        }
      } else if (fact.subject.startsWith("variant/")) {
        const entry = variantNodes.get(fact.subject) || {id: fact.subject, styleId: null, attrs: {}};
        entry.attrs[fact.predicate] = fact.object;
        variantNodes.set(fact.subject, entry);
      } else if (fact.subject.startsWith("style/") && (fact.predicate === "priceTWD" || fact.predicate === "color")) {
        const list = styleBadges.get(fact.subject) || [];
        const text = fact.predicate === "priceTWD" ? `NT$${Number(fact.object).toLocaleString("en-US")}` : fact.object;
        if (!list.includes(text)) list.push(text);
        styleBadges.set(fact.subject, list);
      }
    }
    for (const step of record.steps) {
      const st = step.statement;
      if (!st || !["type", "showsStyle"].includes(st.predicate)) continue;
      activeIds.add(st.subject);
      activeIds.add(st.object);
      const key = `${st.subject}|${st.predicate}|${st.object}`;
      if (!inferredEdges.has(key)) inferredEdges.set(key, {statement: st, rule: step.rule});
    }
  }

  // Place dynamic SKU variant nodes cleanly in a dedicated bottom track if present
  const dynamicBoxes = new Map();
  let totalHeight = BASE_KG_HEIGHT;
  if (variantNodes.size) {
    const list = [...variantNodes.values()];
    const boxW = 248;
    const boxH = 38;
    const gap = 16;
    const rowY = BASE_KG_HEIGHT + 16;
    totalHeight = rowY + boxH + 20;
    const totalW = list.length * boxW + (list.length - 1) * gap;
    let startX = Math.max(24, (BASE_KG_WIDTH - totalW) / 2);
    for (const entry of list) {
      const box = {id: entry.id, x: startX, y: rowY, w: boxW, h: boxH};
      dynamicBoxes.set(entry.id, box);
      startX += boxW + gap;
      const g = svgElement("g", {class: "kg-node is-active", "data-id": entry.id, "data-kind": "variant"});
      g.append(svgElement("rect", {x: box.x, y: box.y, width: box.w, height: box.h}));
      const skuCode = entry.id.replace(/^variant\//, "");
      const meta = [entry.attrs.color, entry.attrs.size].filter(Boolean).join(" · ");
      g.append(svgElement("text", {x: box.x + 10, y: box.y + 15, "font-weight": "700"}, skuCode));
      g.append(svgElement("text", {x: box.x + 10, y: box.y + 30, fill: "#7d5510"}, `SKU Variant · ${meta || "Matched"}`));
      dynamicNodesLayer.append(g);
    }
  }

  state.fullBox = {x: 0, y: 0, w: BASE_KG_WIDTH, h: totalHeight};
  setGraphViewBox(state.fullBox);

  // Mark active nodes & shared-view hubs
  const hubViews = new Set((result.sharedViews || []).map(v => "view/" + v.camera));
  svg.classList.add("has-trace");
  for (const id of activeIds) {
    const el = nodeElements.get(id);
    if (!el) continue;
    el.classList.add("is-active");
    if (hubViews.has(id)) el.classList.add("is-hub");
  }

  function getBox(id) {
    return layout.nodes.get(id) || dynamicBoxes.get(id);
  }

  // Draw animated source-fact edges on top of the unified graph
  const showEdgeLabels = factEdges.size <= 14;
  let edgeIndex = 0;
  for (const fact of factEdges.values()) {
    const from = getBox(fact.subject);
    const to = getBox(fact.object);
    if (!from || !to) continue;
    const isVariant = fact.predicate === "hasVariant";
    let d, mx, my;
    if (isVariant) {
      const x1 = from.x + from.w / 2;
      const y1 = from.y + from.h;
      const x2 = to.x + to.w / 2;
      const y2 = to.y;
      const midY = (y1 + y2) / 2;
      d = `M${x1},${y1} C${x1},${midY} ${x2},${midY} ${x2},${y2 - 2}`;
      mx = (x1 + x2) / 2;
      my = midY - 6;
    } else {
      const curve = edgeCurve(from, to, {reverse: from.x > to.x});
      d = curve.d;
      mx = curve.mx;
      my = curve.my - 5;
    }
    const kind = isVariant ? "variant" : "fact";
    const path = svgElement("path", {
      class: `kg-trace-edge ${kind}`,
      d,
      "marker-end": `url(#kg-arrow-${kind})`,
    });
    traceLayer.append(path);
    const len = Math.ceil(path.getTotalLength?.() || 260);
    path.style.strokeDasharray = `${len}`;
    path.style.strokeDashoffset = `${len}`;
    path.style.animationDelay = `${Math.min(edgeIndex * 45, 420)}ms`;
    edgeIndex++;

    if (showEdgeLabels || isVariant) {
      traceLayer.append(svgElement("text", {
        class: `kg-trace-label ${kind}`, x: mx, y: my, "text-anchor": "middle",
      }, relationLabels[fact.predicate] || fact.predicate));
    }
  }

  // Draw inferred OWL / RDFS dashed arcs on the same graph
  const showInferredLabels = inferredEdges.size <= 8;
  let arcIndex = 0;
  for (const {statement} of inferredEdges.values()) {
    const from = getBox(statement.subject);
    const to = getBox(statement.object);
    if (!from || !to) continue;
    const lift = -24 - (arcIndex % 3) * 14;
    const {d, mx, my} = arcCurve(from, to, lift);
    const path = svgElement("path", {
      class: "kg-trace-edge inferred",
      d,
      "marker-end": "url(#kg-arrow-inferred)",
    });
    path.style.animationDelay = `${Math.min(220 + arcIndex * 55, 620)}ms`;
    traceLayer.append(path);
    arcIndex++;

    if (showInferredLabels) {
      const label = statement.predicate === "showsStyle" ? "showsStyle (OWL)" : "rdf:type (RDFS)";
      traceLayer.append(svgElement("text", {
        class: "kg-trace-label inferred", x: mx, y: my - 4, "text-anchor": "middle",
      }, label));
    }
  }

  // Show compact attribute callouts beside styles when no outgoing IRI edges were drawn (e.g. price / colors)
  if (!factEdges.size && styleBadges.size) {
    for (const [styleId, values] of styleBadges.entries()) {
      const box = layout.nodes.get(styleId);
      if (!box) continue;
      const label = truncateText(values.join(", "), 34);
      traceLayer.append(svgElement("text", {
        class: "kg-trace-label",
        x: box.x + box.w + 10,
        y: box.y + box.h / 2 + 3.5,
        "text-anchor": "start",
      }, `→ ${label}`));
    }
  }

  // Compute tight focus bounding box around all active nodes for one-click zoom
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  for (const id of activeIds) {
    const box = getBox(id);
    if (!box) continue;
    minX = Math.min(minX, box.x);
    minY = Math.min(minY, box.y);
    maxX = Math.max(maxX, box.x + box.w);
    maxY = Math.max(maxY, box.y + box.h);
  }
  if (Number.isFinite(minX)) {
    const padX = 56, padY = 58;
    const x = Math.max(0, minX - padX);
    const y = Math.max(0, minY - padY);
    const w = Math.min(BASE_KG_WIDTH - x, Math.max(420, maxX - minX + padX * 2));
    const h = Math.min(totalHeight - y, Math.max(240, maxY - minY + padY * 2));
    state.focusBox = {x, y, w, h};
  }

  proofTitle.textContent = "Reasoning Path on Knowledge Graph";
  kgFocusBtn.disabled = !state.focusBox;
  kgFocusBtn.setAttribute("aria-pressed", "false");
  kgResetBtn.disabled = false;
  state.traceSummary = `Traced ${activeIds.size} nodes · ${factEdges.size} source facts · ${inferredEdges.size} inferred links` +
    (hubViews.size ? ` · ${hubViews.size} same-view hub${hubViews.size > 1 ? "s" : ""}` : "");
  kgInspector.textContent = state.traceSummary;
}

kgFocusBtn.onclick = () => {
  if (!kgState?.focusBox) return;
  const focused = kgFocusBtn.getAttribute("aria-pressed") === "true";
  if (focused) {
    setGraphViewBox(kgState.fullBox);
    kgFocusBtn.setAttribute("aria-pressed", "false");
  } else {
    setGraphViewBox(kgState.focusBox);
    kgFocusBtn.setAttribute("aria-pressed", "true");
  }
};

kgResetBtn.onclick = () => {
  if (!kgState) return;
  setGraphViewBox(kgState.fullBox);
  kgFocusBtn.setAttribute("aria-pressed", "false");
};

function renderProof(proof) {
  const container = evidence.querySelector(".proofs");
  if (!proof.length) {
    const note = document.createElement("p");
    note.className = "proof-empty";
    note.textContent = "Ask a question above to inspect the retrieved RDF triples and inference rules.";
    container.replaceChildren(note);
    return;
  }
  const groups = document.createDocumentFragment();
  for (const [index, record] of proof.entries()) {
    const group = document.createElement("details");
    group.className = "proof";
    group.open = index === 0;
    const summary = document.createElement("summary");
    summary.textContent = `${record.name} · ${record.code}`;
    const details = document.createElement("div");
    details.className = "proof-details-body";
    const factsBySource = new Map();
    for (const fact of record.facts) {
      const facts = factsBySource.get(fact.source) || [];
      facts.push(fact);
      factsBySource.set(fact.source, facts);
    }
    proofSection(details, "Facts", [...factsBySource].map(([label, facts]) => {
      const shown = facts.filter(fact => fact.predicate !== "name" || fact.object !== record.name);
      return {label, expressions: (shown.length ? shown : facts).map(rdfExpression)};
    }));
    proofSection(details, "Inferences", record.steps.map(step => ({
      label: step.rule,
      expressions: inferenceExpressions(step, record.facts),
    })));
    group.append(summary, details);
    groups.append(group);
  }
  container.replaceChildren(groups);
}

form.onsubmit = async (event) => {
  event.preventDefault();
  if (submit.disabled) return;
  const request = new AbortController();
  pendingQuestion = request;
  submit.disabled = true;
  renderDecomposition(null);
  thoughtWrap?.classList.add("is-thinking");
  const thinking = document.createElement("p");
  thinking.className = "qa-thought-thinking";
  thinking.textContent = "Thinking & traversing the knowledge graph…";
  decompositionBox.replaceChildren(thinking);
  renderProof([]);
  clearReasoningTrace();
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
      renderDecomposition(null);
      output.textContent = result.error;
      return;
    }
    if (response.ok) {
      renderDecomposition(result.decomposition);
      renderAnswer(result);
      renderProof(result.proof);
      await highlightReasoningTrace(result);
    } else {
      renderDecomposition(null);
      output.textContent = result.error;
    }
  } catch (error) {
    if (request.signal.aborted || !dialog.open) return;
    console.error("Store question failed", error);
    renderDecomposition(null);
    output.textContent = "Unable to load the answer. " + error.message;
  } finally {
    thoughtWrap?.classList.remove("is-thinking");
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
  if (e.key !== "Escape" || dialog.open || confirmLeave.open) return;
  togglePanel(false);
  if (floorPlan.open) {
    floorPlan.open = false;
    floorPlan.querySelector("summary").focus();
  }
});
function routeMode() {
  const path = location.pathname.replace(/\/+$/, "");
  if (path === "/tour/free") return "free";
  if (path === "/tour/game") return "game";
  return null;
}

function setRouteMode(mode) {
  const target = mode === "free" ? "/tour/free" : mode === "game" ? "/tour/game" : "/tour";
  if (location.pathname !== target) history.replaceState(null, "", target);
}

function playGame(cart) {
  state = cart;
  const m = cart.mission;
  setRouteMode(m ? "game" : "free");
  ui("mode").textContent = m ? "Mission ▾" : "Free shopping ▾";
  ui("goal").textContent = m?.title || "Free shopping";
  ui("tasks").replaceChildren();
  for (const t of m?.targets || []) {
    const row = document.createElement("li");
    row.textContent = t.color + " · " + t.name + " · Size " + (t.size || "Any") + " × " + t.count;
    ui("tasks").append(row);
  }
  ui("tip").textContent = m ? "Buy one in the listed color and size, then check out." : "Pick what you like, then visit the cashier to pay and place your order.";
  ui("leave").textContent = m ? "Exit game" : "Switch mode";
  document.querySelector(".tour-controls").hidden = false;
  entry.close();
  clearInterval(polling);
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

const confirmLeave = ui("confirm-leave");
const confirmLeaveTitle = ui("confirm-leave-title");
const confirmLeaveMsg = ui("confirm-leave-msg");
const confirmLeaveOk = ui("confirm-leave-ok");
const confirmLeaveCancel = ui("confirm-leave-cancel");

function askLeaveConfirm(title, message, okLabel) {
  return new Promise(resolve => {
    confirmLeaveTitle.textContent = title;
    confirmLeaveMsg.textContent = message;
    confirmLeaveOk.textContent = okLabel;
    const cleanup = result => {
      confirmLeaveOk.removeEventListener("click", onOk);
      confirmLeaveCancel.removeEventListener("click", onCancel);
      confirmLeave.removeEventListener("cancel", onCancel);
      confirmLeave.removeEventListener("click", onBackdrop);
      if (confirmLeave.open) confirmLeave.close();
      resolve(result);
    };
    const onOk = () => cleanup(true);
    const onCancel = e => { if (e) e.preventDefault(); cleanup(false); };
    const onBackdrop = e => { if (e.target === confirmLeave) cleanup(false); };
    confirmLeaveOk.addEventListener("click", onOk);
    confirmLeaveCancel.addEventListener("click", onCancel);
    confirmLeave.addEventListener("cancel", onCancel);
    confirmLeave.addEventListener("click", onBackdrop);
    confirmLeave.showModal();
    confirmLeaveCancel.focus();
  });
}

function returnToMenu() {
  clearInterval(polling);
  state = null;
  togglePanel(false);
  floorPlan.open = false;
  warning.textContent = "";
  ui("leave").disabled = false;
  ui("views").hidden = false;
  document.querySelector(".tour-controls").hidden = true;
  if (!entry.open) entry.showModal();
  resetEntry({message: ""});
}

ui("leave").onclick = async () => {
  if (!state) return returnToMenu();
  const isMission = Boolean(state.mission);
  const title = isMission ? "Exit game?" : "Switch mode?";
  const prompt = isMission
    ? "Exit this game? Your cart will be emptied."
    : "Exit free shopping and return to mode selection? Your cart will be emptied.";
  const okLabel = isMission ? "Exit game" : "Switch mode";
  if (!(await askLeaveConfirm(title, prompt, okLabel))) return;
  ui("leave").disabled = true;
  try {
    const cart = await request("cart");
    if (cart.gameId === state?.gameId && cart.gameId) {
      await request("exit", {requestId:crypto.randomUUID(), gameId:cart.gameId, revision:cart.revision});
    }
    returnToMenu();
  } catch (error) {
    warning.textContent = error.message;
    ui("leave").disabled = false;
  }
};

const entry = ui("entry");
const frame = document.querySelector(".tour");
const viewBadge = ui("views");

function openTourAtStart() {
  viewBadge.textContent = "Start · 1F-13";
  viewBadge.hidden = false;
  frame.src = frame.dataset.src;
}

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
let preview, revision, switchRequested = false;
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
  switchRequested = false;
  setRouteMode(null);
  entry.classList.add("menu");
  ui("entryTitle").textContent = "Choose your mode";
  ui("brief").hidden = true;
  ui("choices").hidden = false;
  entryError.textContent = error.message;
  ui("free").focus();
}

async function chooseMode(mission, {switchMode = false} = {}) {
  ui("choices").hidden = true;
  entryError.textContent = "";
  ui("entryTitle").textContent = "Opening store…";
  openTourAtStart();
  try {
    const [cart, goal] = await Promise.all([
      request("cart"), mission ? request("mission-preview") : null
    ]);
    if (cart.gameId && !switchMode) return playGame(cart);
    revision = cart.revision;
    preview = goal;
    switchRequested = Boolean(switchMode && cart.gameId);
    setRouteMode(mission ? "game" : "free");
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
      requestId: crypto.randomUUID(), revision, previewId: preview?.id, switch: switchRequested
    });
    switchRequested = false;
    playGame(cart);
  } catch (error) {
    resetEntry(error);
  } finally {
    ui("begin").disabled = false;
  }
};

async function initialize() {
  try {
    const requested = routeMode();
    const cart = await request("cart");
    if (requested === "free") {
      openTourAtStart();
      if (cart.gameId && !cart.mission) {
        playGame(cart);
      } else {
        const {cart: started} = await request("normal", {
          requestId: crypto.randomUUID(), revision: cart.revision, switch: Boolean(cart.gameId)
        });
        playGame(started);
      }
    } else if (requested === "game") {
      if (cart.gameId && cart.mission) {
        openTourAtStart();
        playGame(cart);
      } else {
        await chooseMode(true, {switchMode: Boolean(cart.gameId)});
      }
    } else if (cart.gameId) {
      openTourAtStart();
      playGame(cart);
    } else {
      resetEntry({message:""});
    }
  } catch (error) {
    resetEntry(error);
  }
}
initialize();
