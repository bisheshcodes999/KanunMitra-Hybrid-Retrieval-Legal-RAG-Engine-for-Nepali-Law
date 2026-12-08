/* KanunMitra web UI: talks to api.py's /status, /handbook and /ask/stream.
   No build step, no dependencies, nothing loaded from the internet. */
"use strict";

// ---------- copy, in both languages ----------

const STRINGS = {
  en: {
    coverage: "Employee handbook, Labour Act 2017 and the Constitution",
    viewAsk: "Ask",
    viewHandbook: "Handbook",
    scopeLabel: "Search in",
    scopeAll: "Handbook and law",
    scopeHandbook: "Handbook only",
    scopeLaw: "Law only",
    contents: "Contents",
    findLabel: "Find a policy",
    findPlaceholder: "e.g. leave, notice, laptop",
    findNone: "No policy matches that. Try a shorter word, or ask the question instead.",
    handbookMeta: (o) => `Version ${o.version}, in effect from ${new Date(o.effective).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })}. Maintained by the ${o.owner}.`,
    askAbout: "Ask about this policy",
    askAboutPrefix: (id, title) => `Policy ${id} (${title}): `,
    openInHandbook: "Open in the handbook",
    checking: "Checking model",
    ready: "Model ready",
    down: "Model offline",
    newChat: "New conversation",
    welcomeTitle: "Ask about your office rules and your rights at work.",
    welcomeLead: "Answers quote the handbook policy and the section of law they come from, so you can check both yourself. Ask in English or Nepali.",
    askLabel: "Your question",
    placeholder: "e.g. How many days of sick leave do I get in a year?",
    ask: "Ask",
    stop: "Stop",
    disclaimer: "Answers come from your organisation's handbook and the official text of the law. This is information, not legal advice: for your own case, speak to People & Culture, a lawyer or your District Labour Office.",
    provisions: "Provisions",
    close: "Close",
    marginEmpty: "The policies, sections and articles an answer relies on will appear here, in full, so you can check them.",
    marginFor: "For: ",
    searching: "Searching the handbook and the law…",
    cited: "Cited in the answer",
    alsoSearched: "Also searched, not cited",
    retrieved: "Found for this question",
    readText: "Read the text",
    showProvisions: (n) => `Show provisions (${n})`,
    copy: "Copy answer",
    copied: "Copied",
    unverified: "This citation is not in the text KanunMitra retrieved. Check it before relying on it.",
    errNoModel: "KanunMitra couldn't reach the language model, so this question wasn't answered. Start Ollama with bge-m3 and your chat model (or configure a hosted model), then ask again.",
    errCut: "The answer stopped before it finished. Ask again to get the full answer.",
    errStopped: "Stopped.",
    details: "Technical details",
    starterGroups: [
      { act: "Pandey Innovations handbook", items: [
        "How many days a week can I work from home?",
        "What notice do I have to give if I resign?",
        "How do I claim travel expenses, and by when?",
        "Does the company's maternity leave match what the law requires?",
      ]},
      { act: "Labour Act, 2017", items: [
        "How much sick leave am I entitled to each year?",
        "How is gratuity calculated and paid?",
      ]},
      { act: "Constitution of Nepal", items: [
        "What does the Constitution say about the right to equality?",
        "What rights do workers have under the Constitution?",
      ]},
    ],
  },
  ne: {
    coverage: "कर्मचारी पुस्तिका, श्रम ऐन २०७४ र संविधान",
    viewAsk: "सोध्नुहोस्",
    viewHandbook: "पुस्तिका",
    scopeLabel: "कहाँ खोज्ने",
    scopeAll: "पुस्तिका र कानुन",
    scopeHandbook: "पुस्तिका मात्र",
    scopeLaw: "कानुन मात्र",
    contents: "विषयसूची",
    findLabel: "नीति खोज्नुहोस्",
    findPlaceholder: "जस्तै: बिदा, सूचना, ल्यापटप",
    findNone: "यससँग मिल्ने नीति भेटिएन। छोटो शब्द प्रयोग गर्नुहोस्, वा प्रश्न सोध्नुहोस्।",
    handbookMeta: (o) => `संस्करण ${o.version}, ${o.effective} देखि लागू। ${o.owner} ले व्यवस्थापन गर्छ।`,
    askAbout: "यो नीतिबारे सोध्नुहोस्",
    askAboutPrefix: (id, title) => `नीति ${id} (${title}): `,
    openInHandbook: "पुस्तिकामा खोल्नुहोस्",
    checking: "मोडेल जाँच गर्दै",
    ready: "मोडेल तयार",
    down: "मोडेल बन्द",
    newChat: "नयाँ कुराकानी",
    welcomeTitle: "कार्यालयका नियम र कामसम्बन्धी आफ्ना हकबारे सोध्नुहोस्।",
    welcomeLead: "हरेक उत्तरले आफू आधारित पुस्तिकाको नीति र कानुनको दफा उल्लेख गर्छ, ताकि तपाईं दुवै आफैं जाँच्न सक्नुहुन्छ। नेपाली वा अंग्रेजीमा सोध्नुहोस्।",
    askLabel: "तपाईंको प्रश्न",
    placeholder: "जस्तै: मलाई वर्षमा कति दिन बिरामी बिदा पाइन्छ?",
    ask: "सोध्नुहोस्",
    stop: "रोक्नुहोस्",
    disclaimer: "उत्तरहरू संस्थाको कर्मचारी पुस्तिका र कानुनको आधिकारिक पाठमा आधारित छन्। यो जानकारी हो, कानुनी सल्लाह होइन। आफ्नो मुद्दाका लागि People & Culture टोली, वकिल वा जिल्ला श्रम कार्यालयसँग सम्पर्क गर्नुहोस्।",
    provisions: "प्रावधानहरू",
    close: "बन्द गर्नुहोस्",
    marginEmpty: "उत्तरले आधार लिएका नीति, दफा र धाराहरू यहाँ पूरा देखिनेछन्, ताकि तपाईं जाँच गर्न सक्नुहुन्छ।",
    marginFor: "प्रश्न: ",
    searching: "पुस्तिका र कानुन खोज्दै…",
    cited: "उत्तरमा उल्लेख गरिएका",
    alsoSearched: "खोजिएका तर उल्लेख नगरिएका",
    retrieved: "यस प्रश्नका लागि भेटिएका",
    readText: "पाठ पढ्नुहोस्",
    showProvisions: (n) => `प्रावधानहरू हेर्नुहोस् (${n})`,
    copy: "उत्तर कपी गर्नुहोस्",
    copied: "कपी भयो",
    unverified: "यो उद्धरण कानुनमित्रले भेटेको पाठमा छैन। भरोसा गर्नुअघि जाँच गर्नुहोस्।",
    errNoModel: "कानुनमित्र भाषा मोडेलसम्म पुग्न सकेन, त्यसैले यो प्रश्नको उत्तर आएन। bge-m3 र च्याट मोडेलसहित Ollama सुरु गर्नुहोस् (वा होस्टेड मोडेल मिलाउनुहोस्), अनि फेरि सोध्नुहोस्।",
    errCut: "उत्तर पूरा हुनुअघि नै रोकियो। पूरा उत्तरका लागि फेरि सोध्नुहोस्।",
    errStopped: "रोकियो।",
    details: "प्राविधिक विवरण",
    starterGroups: [
      { act: "Pandey Innovations पुस्तिका", items: [
        "हप्तामा कति दिन घरबाट काम गर्न पाइन्छ?",
        "राजीनामा दिँदा कति अगाडि सूचना दिनुपर्छ?",
        "यात्रा खर्च कसरी र कहिलेसम्म दाबी गर्ने?",
        "कम्पनीको प्रसूति बिदा कानुनअनुसार छ?",
      ]},
      { act: "श्रम ऐन, २०७४", items: [
        "मलाई वर्षमा कति दिन बिरामी बिदा पाइन्छ?",
        "उपदान कसरी हिसाब गरिन्छ र दिइन्छ?",
      ]},
      { act: "नेपालको संविधान", items: [
        "समानताको हकबारे संविधानले के भन्छ?",
        "संविधानअनुसार श्रमिकका के हकहरू छन्?",
      ]},
    ],
  },
};

let lang = localStorage.getItem("km-lang") === "ne" ? "ne" : "en";
const t = (key) => STRINGS[lang][key];

// ---------- state ----------

const turns = [];          // {question, answer, sources, intent, error, done}
let activeTurn = -1;       // whose provisions the margin is showing
let controller = null;     // AbortController for the answer in progress

const $ = (sel) => document.querySelector(sel);
const thread = $("#thread");
const form = $("#composer");
const input = $("#question");
const askBtn = $("#ask");
const margin = $("#margin");
const provisionsEl = $("#provisions");

// ---------- text helpers ----------

const escapeHtml = (s) => s.replace(/[&<>"]/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const DEVA_DIGITS = "०१२३४५६७८९";
const toAscii = (s) => s.replace(/[०-९]/g, (d) => String(DEVA_DIGITS.indexOf(d)));

const isConstitution = (act) => /constitution|संविधान/i.test(act || "");
const isPolicy = (src) => src.content_type === "policy";

// Matches "Section 45", "Section 45(1)", "Article 16(2)", "दफा ४५", "धारा १६",
// "Policy 3.2", "नीति ३.२" and "Table (page 12)" — the citation forms
// rag.py's prompt asks for.
const CITE_RE = /(Section|Article|दफा|धारा)\s*([0-9०-९]+)((?:\s?\([0-9०-९a-z]+\))*)|(Policy|नीति)\s*([0-9०-९]+[.][0-9०-९]+)|Table \(page ([0-9]+)\)/g;

function parseCite(match) {
  const [, word, num, sub, , policyNum, tablePage] = match;
  if (tablePage) return { kind: "table", num: tablePage };
  if (policyNum) return { kind: "policy", num: toAscii(policyNum) };
  const kind = /Article|धारा/.test(word) ? "article" : "section";
  return { kind, num: toAscii(num), sub };
}

function findSource(cite, sources) {
  if (cite.kind === "table") {
    return sources.findIndex((s) => s.content_type === "table"
      && new RegExp(`page ${cite.num}\\b`).test(s.label));
  }
  if (cite.kind === "policy") {
    return sources.findIndex((s) => isPolicy(s) && String(s.section) === cite.num);
  }
  const exact = sources.findIndex((s) => String(s.section) === cite.num
    && s.content_type !== "table" && !isPolicy(s)
    && (cite.kind === "article") === isConstitution(s.act));
  if (exact !== -1) return exact;
  const loose = sources.filter((s) => String(s.section) === cite.num && !isPolicy(s));
  return loose.length === 1 ? sources.indexOf(loose[0]) : -1;
}

// Minimal markdown: paragraphs, bullet/numbered lists, **bold**. Citations
// become buttons that open the provision in the margin.
function renderAnswer(text, sources, turnIndex) {
  const inline = (s) => escapeHtml(s)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(CITE_RE, (...m) => {
      const cite = parseCite(m);
      const idx = findSource(cite, sources);
      if (idx === -1) {
        return `<button type="button" class="cite unverified" title="${escapeHtml(t("unverified"))}">${m[0]}</button>`;
      }
      return `<button type="button" class="cite${cite.kind === "policy" ? " policy" : ""}" data-turn="${turnIndex}" data-src="${idx}" aria-controls="margin">${m[0]}</button>`;
    });

  return text.trim().split(/\n\s*\n/).map((block) => {
    const lines = block.split("\n").filter((l) => l.trim());
    if (lines.length && lines.every((l) => /^\s*[-*•]\s+/.test(l))) {
      return "<ul>" + lines.map((l) => `<li>${inline(l.replace(/^\s*[-*•]\s+/, ""))}</li>`).join("") + "</ul>";
    }
    if (lines.length && lines.every((l) => /^\s*\d+[.)]\s+/.test(l))) {
      return "<ol>" + lines.map((l) => `<li>${inline(l.replace(/^\s*\d+[.)]\s+/, ""))}</li>`).join("") + "</ol>";
    }
    return `<p>${lines.map(inline).join("<br>")}</p>`;
  }).join("");
}

function citedIndexes(text, sources) {
  const found = new Set();
  for (const m of text.matchAll(CITE_RE)) {
    const idx = findSource(parseCite(m), sources);
    if (idx !== -1) found.add(idx);
  }
  return found;
}

// Provision text from the PDFs is hard-wrapped; re-flow it into one
// paragraph per subsection, proviso and explanation.
function renderProvisionText(src) {
  if (src.content_type === "table") return renderTable(src.text);
  if (isPolicy(src)) return renderPolicyBody(src.text.replace(/^[^:\n]{2,120}:\s*/, ""));
  const body = (src.text || "")
    .replace(/^\s*\d+\.\s+[^:\n]{2,120}:\s*/, "")   // the heading is shown above
    .replace(/\s*\n\s*/g, " ")
    .replace(/\s{2,}/g, " ")
    .replace(/(\w)- (?=\w)/g, "$1-")               // "sub- section" from a wrap
    .trim();
  // New paragraph at a subsection marker only when it starts a sentence,
  // so "referred to in sub-section (1) shall..." stays in one piece.
  return body
    .split(/(?<=[.:;])\s(?=\(\d+\)\s)|\s(?=Provided that)|\s(?=Explanation:)/)
    .map((p) => `<p${/^(Provided that|Explanation:)/.test(p) ? ' class="proviso"' : ""}>${escapeHtml(p)}</p>`)
    .join("");
}

// Handbook policies are written with real paragraph breaks.
function renderPolicyBody(body) {
  return (body || "").trim().split(/\n\s*\n/)
    .map((p) => `<p>${escapeHtml(p.trim())}</p>`).join("");
}

function renderTable(md) {
  const rows = (md || "").trim().split("\n")
    .filter((r) => !/^\|\s*-{3}/.test(r))
    .map((r) => r.replace(/^\||\|$/g, "").split("|").map((c) => escapeHtml(c.trim())));
  if (!rows.length) return "";
  const [head, ...body] = rows;
  return `<table><thead><tr>${head.map((c) => `<th>${c}</th>`).join("")}</tr></thead><tbody>${
    body.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}

function provisionNumber(src) {
  if (src.content_type === "table") return `p.${(src.label.match(/\d+/) || ["?"])[0]}`;
  return escapeHtml(String(src.section));
}

function provisionKind(src) {
  if (src.content_type === "table") return src.act;
  if (isPolicy(src)) return `${src.act}, Policy ${src.section}`;
  return `${src.act}, ${isConstitution(src.act) ? "Article" : "Section"} ${src.section}`;
}

// ---------- the margin ----------

function renderMargin(turnIndex) {
  activeTurn = turnIndex;
  const turn = turns[turnIndex];
  if (!turn || !turn.sources.length) {
    provisionsEl.innerHTML = `<p class="margin-empty">${escapeHtml(t("marginEmpty"))}</p>`;
    $("#margin-title").textContent = t("provisions");
    return;
  }
  $("#margin-title").innerHTML = `${escapeHtml(t("provisions"))}<span class="sub">${
    escapeHtml(t("marginFor") + turn.question)}</span>`;

  const provision = (src, i, cited) => {
    const id = `prov-${turnIndex}-${i}`;
    const head = `
      <div class="provision-num" aria-hidden="true">${provisionNumber(src)}</div>
      <div>
        <h3 class="provision-title">${escapeHtml(src.title || src.label)}</h3>
        <p class="provision-act">${escapeHtml(provisionKind(src))}${isPolicy(src)
          ? ` <button type="button" class="link" data-open-policy="${escapeHtml(src.section)}">${escapeHtml(t("openInHandbook"))}</button>` : ""}</p>`;
    const text = `<div class="provision-text">${renderProvisionText(src)}</div>`;
    const cls = `provision${src.content_type === "table" ? " table-provision" : ""}${isPolicy(src) ? " policy-provision" : ""}${cited ? "" : " uncited"}`;
    return cited
      ? `<article class="${cls}" id="${id}">${head}${text}</div></article>`
      : `<article class="${cls}" id="${id}">${head}<details><summary>${escapeHtml(t("readText"))}</summary>${text}</details></div></article>`;
  };

  let html;
  if (!turn.done) {
    html = `<h3 class="provision-group-title">${escapeHtml(t("retrieved"))}</h3>`
      + turn.sources.map((s, i) => provision(s, i, true)).join("");
  } else {
    const cited = citedIndexes(turn.answer, turn.sources);
    const citedList = turn.sources.map((s, i) => [s, i]).filter(([, i]) => cited.has(i));
    const rest = turn.sources.map((s, i) => [s, i]).filter(([, i]) => !cited.has(i));
    html = "";
    if (citedList.length) {
      html += `<h3 class="provision-group-title">${escapeHtml(t("cited"))}</h3>`
        + citedList.map(([s, i]) => provision(s, i, true)).join("");
    }
    if (rest.length) {
      html += `<h3 class="provision-group-title">${escapeHtml(citedList.length ? t("alsoSearched") : t("retrieved"))}</h3>`
        + rest.map(([s, i]) => provision(s, i, !citedList.length)).join("");
    }
  }
  provisionsEl.innerHTML = html;
  provisionsEl.scrollTop = 0;
}

function showProvision(turnIndex, srcIndex) {
  if (activeTurn !== turnIndex) renderMargin(turnIndex);
  margin.classList.add("open");
  const el = document.getElementById(`prov-${turnIndex}-${srcIndex}`);
  if (!el) return;
  const details = el.querySelector("details");
  if (details) details.open = true;
  el.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  el.classList.add("flash");
  setTimeout(() => el.classList.remove("flash"), 1400);
}

// ---------- the thread ----------

function turnElement(i) {
  let el = document.getElementById(`turn-${i}`);
  if (!el) {
    el = document.createElement("article");
    el.className = "turn";
    el.id = `turn-${i}`;
    thread.appendChild(el);
  }
  return el;
}

function renderTurn(i) {
  const turn = turns[i];
  const el = turnElement(i);
  let body;
  if (turn.error && !turn.answer) {
    body = `<div class="error" role="alert"><p>${escapeHtml(turn.error.message)}</p>${
      turn.error.detail ? `<details><summary>${escapeHtml(t("details"))}</summary>${escapeHtml(turn.error.detail)}</details>` : ""}</div>`;
  } else if (!turn.answer && !turn.done) {
    body = `<p class="searching">${escapeHtml(t("searching"))}</p>`;
  } else {
    body = `<div class="answer${turn.done ? "" : " pending"}">${renderAnswer(turn.answer, turn.sources, i)}</div>`;
    if (turn.error) body += `<div class="error" role="alert"><p>${escapeHtml(turn.error.message)}</p></div>`;
    if (turn.done) {
      body += `<div class="turn-tools">${
        turn.sources.length ? `<button type="button" class="ghost" data-show="${i}">${escapeHtml(t("showProvisions")(turn.sources.length))}</button>` : ""}
        <button type="button" class="ghost" data-copy="${i}">${escapeHtml(t("copy"))}</button></div>`;
    }
  }
  el.innerHTML = `<h2 class="question">${escapeHtml(turn.question)}</h2>${body}`;
}

function scrollToBottom() {
  thread.scrollTop = thread.scrollHeight;
}

function historyForModel() {
  return turns.filter((x) => x.done && !x.error && x.answer)
    .slice(-3)
    .flatMap((x) => [{ role: "user", content: x.question },
                     { role: "assistant", content: x.answer }]);
}

async function ask(question) {
  question = question.trim();
  if (!question || controller) return;
  $("#welcome")?.remove();

  const history = historyForModel();
  const i = turns.push({ question, answer: "", sources: [], intent: "", error: null, done: false }) - 1;
  renderTurn(i);
  scrollToBottom();
  setBusy(true);

  controller = new AbortController();
  let frame = 0;
  const paint = () => {
    if (frame) return;
    frame = requestAnimationFrame(() => { frame = 0; renderTurn(i); scrollToBottom(); });
  };

  try {
    const res = await fetch("/ask/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, history, scope: currentScope() }),
      signal: controller.signal,
    });
    if (!res.ok) {
      throw Object.assign(new Error(`HTTP ${res.status}`), { noModel: true, detail: await res.text() });
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let gotMeta = false;
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      if (!gotMeta) {
        const nl = buffer.indexOf("\n");
        if (nl === -1) continue;
        const meta = JSON.parse(buffer.slice(0, nl));
        turns[i].sources = meta.sources || [];
        turns[i].intent = meta.intent;
        buffer = buffer.slice(nl + 1);
        gotMeta = true;
        if (turns[i].sources.length) renderMargin(i);
      }
      turns[i].answer += buffer;
      buffer = "";
      paint();
    }
    turns[i].answer += decoder.decode();
    if (!gotMeta) throw Object.assign(new Error("Empty response"), { noModel: true });
  } catch (err) {
    if (err.name === "AbortError") {
      turns[i].error = { message: t("errStopped") };
    } else if (err.noModel || !turns[i].answer) {
      turns[i].error = { message: t("errNoModel"), detail: err.detail || String(err) };
    } else {
      turns[i].error = { message: t("errCut"), detail: String(err) };
    }
  } finally {
    cancelAnimationFrame(frame);
    turns[i].done = true;
    controller = null;
    setBusy(false);
    renderTurn(i);
    if (turns[i].sources.length) renderMargin(i);
    scrollToBottom();
    input.focus();
  }
}

function currentScope() {
  return document.querySelector('input[name="scope"]:checked')?.value || "all";
}

function setBusy(busy) {
  askBtn.textContent = busy ? t("stop") : t("ask");
  askBtn.classList.toggle("stop", busy);
  askBtn.type = busy ? "button" : "submit";
}

// ---------- welcome ----------

function renderStarters() {
  const box = $("#starters");
  if (!box) return;
  box.innerHTML = t("starterGroups").map((g) => `
    <div class="starter-group">
      <h2>${escapeHtml(g.act)}</h2>
      <ul class="starter-list">${g.items.map((q) =>
        `<li><button type="button" class="starter">${escapeHtml(q)}</button></li>`).join("")}</ul>
    </div>`).join("");
}

// ---------- language ----------

function applyLanguage() {
  document.documentElement.lang = lang === "ne" ? "ne" : "en";
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const v = t(el.dataset.i18n);
    if (typeof v === "string") el.textContent = v;
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    el.placeholder = t(el.dataset.i18nPlaceholder);
  });
  document.querySelectorAll(".lang-switch button").forEach((b) => {
    b.setAttribute("aria-pressed", String(b.dataset.lang === lang));
  });
  renderStarters();
  updateStatusText();
  setBusy(Boolean(controller));
  turns.forEach((_, i) => renderTurn(i));
  if (activeTurn !== -1) renderMargin(activeTurn);
  if (handbook) renderHandbookHead();
}

// ---------- model status ----------

let modelReady = null;

function updateStatusText() {
  const el = $("#status");
  el.classList.toggle("ready", modelReady === true);
  el.classList.toggle("down", modelReady === false);
  el.querySelector(".status-text").textContent =
    modelReady === null ? t("checking") : modelReady ? t("ready") : t("down");
  el.title = el.querySelector(".status-text").textContent;
}

async function checkStatus() {
  try {
    const res = await fetch("/status");
    const data = await res.json();
    modelReady = Boolean(data.model_ready);
    if (data.org) $("#org-name").textContent = data.org.name;
  } catch {
    modelReady = false;
  }
  updateStatusText();
}

// ---------- the handbook ----------

let handbook = null;       // /handbook response, loaded on first visit
let handbookLoad = null;   // the one in-flight load, shared by every caller

function loadHandbook() {
  handbookLoad ??= fetch("/handbook")
    .then((res) => {
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return res.json();
    })
    .then((data) => { handbook = data; renderHandbook(); return data; })
    .catch((err) => { handbookLoad = null; throw err; });
  return handbookLoad;
}

function renderHandbookHead() {
  const o = handbook.org;
  $("#handbook-head").innerHTML = `
    <h1>${escapeHtml(o.document)}</h1>
    <p class="handbook-org">${escapeHtml(o.name)}, ${escapeHtml(o.office)}</p>
    <p class="handbook-meta">${escapeHtml(t("handbookMeta")(o))}</p>
    ${o.sample ? `<p class="handbook-sample">${escapeHtml(o.note)}</p>` : ""}`;
}

function renderHandbook() {
  renderHandbookHead();
  $("#toc").innerHTML = handbook.chapters.map((c) => `
    <li><a href="#chapter-${c.num}"><span class="toc-num">${c.num}</span>${escapeHtml(c.title)}</a></li>`).join("");
  $("#chapters").innerHTML = handbook.chapters.map((c) => `
    <section class="chapter" id="chapter-${c.num}" aria-labelledby="chapter-${c.num}-title">
      <h2 id="chapter-${c.num}-title"><span class="chapter-num">${c.num}</span>${escapeHtml(c.title)}</h2>
      ${c.policies.map((p) => `
        <article class="provision policy-provision" id="policy-${p.id}" data-find="${escapeHtml(`${p.id} ${p.title} ${p.body}`.toLowerCase())}">
          <div class="provision-num" aria-hidden="true">${p.id}</div>
          <div>
            <h3 class="provision-title"><span class="visually-hidden">Policy ${p.id}: </span>${escapeHtml(p.title)}</h3>
            <div class="provision-text">${renderPolicyBody(p.body)}</div>
            <button type="button" class="ghost ask-about" data-ask-policy="${p.id}" data-title="${escapeHtml(p.title)}">${escapeHtml(t("askAbout"))}</button>
          </div>
        </article>`).join("")}
    </section>`).join("");
}

function filterHandbook(term) {
  const words = term.toLowerCase().split(/\s+/).filter(Boolean);
  let shown = 0;
  document.querySelectorAll("#chapters .chapter").forEach((ch) => {
    let inChapter = 0;
    ch.querySelectorAll(".provision").forEach((p) => {
      const hit = words.every((w) => p.dataset.find.includes(w));
      p.hidden = !hit;
      if (hit) inChapter++;
    });
    ch.hidden = inChapter === 0;
    shown += inChapter;
  });
  $("#handbook-none").hidden = shown > 0;
}

function showView(view) {
  const isHandbook = view === "handbook";
  $("#ask-view").hidden = isHandbook;
  $("#handbook").hidden = !isHandbook;
  document.querySelectorAll(".views button").forEach((b) => {
    if (b.dataset.view === view) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  if (isHandbook) loadHandbook().catch(() => {
    $("#chapters").innerHTML = `<p class="error">The handbook could not be loaded. Check that the KanunMitra server is running, then reload the page.</p>`;
  });
}

async function openPolicy(id) {
  showView("handbook");
  await loadHandbook();
  $("#find").value = "";
  filterHandbook("");
  const el = document.getElementById(`policy-${id}`);
  if (!el) return;
  // instant: a smooth scroll across the whole handbook is slow to arrive
  el.scrollIntoView({ block: "start", behavior: "instant" });
  el.classList.add("flash");
  setTimeout(() => el.classList.remove("flash"), 1400);
}

// ---------- events ----------

form.addEventListener("submit", (e) => {
  e.preventDefault();
  if (controller) return;   // an answer is still streaming; keep the draft
  const q = input.value;
  input.value = "";
  autosize();
  ask(q);
});

askBtn.addEventListener("click", () => {
  if (controller) controller.abort();
});

input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    form.requestSubmit();
  }
});

function autosize() {
  input.style.height = "auto";
  input.style.height = `${input.scrollHeight}px`;
}
input.addEventListener("input", autosize);

document.addEventListener("click", async (e) => {
  const starter = e.target.closest(".starter");
  if (starter) { ask(starter.textContent); return; }

  const cite = e.target.closest(".cite[data-src]");
  if (cite) { showProvision(Number(cite.dataset.turn), Number(cite.dataset.src)); return; }

  const show = e.target.closest("[data-show]");
  if (show) { renderMargin(Number(show.dataset.show)); margin.classList.add("open"); return; }

  const copy = e.target.closest("[data-copy]");
  if (copy) {
    await navigator.clipboard.writeText(turns[Number(copy.dataset.copy)].answer);
    copy.textContent = t("copied");
    setTimeout(() => { copy.textContent = t("copy"); }, 1500);
    return;
  }

  const viewBtn = e.target.closest("[data-view]");
  if (viewBtn) { showView(viewBtn.dataset.view); return; }

  const openBtn = e.target.closest("[data-open-policy]");
  if (openBtn) { margin.classList.remove("open"); openPolicy(openBtn.dataset.openPolicy); return; }

  const askPolicy = e.target.closest("[data-ask-policy]");
  if (askPolicy) {
    showView("ask");
    input.value = t("askAboutPrefix")(askPolicy.dataset.askPolicy, askPolicy.dataset.title);
    autosize();
    input.focus();
    input.setSelectionRange(input.value.length, input.value.length);
    return;
  }

  const langBtn = e.target.closest(".lang-switch button");
  if (langBtn) {
    lang = langBtn.dataset.lang;
    localStorage.setItem("km-lang", lang);
    applyLanguage();
  }
});

$("#close-margin").addEventListener("click", () => margin.classList.remove("open"));
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") margin.classList.remove("open");
});

$("#new-chat").addEventListener("click", () => {
  if (controller) controller.abort();
  turns.length = 0;
  activeTurn = -1;
  thread.innerHTML = "";
  const welcome = document.createElement("div");
  welcome.className = "welcome";
  welcome.id = "welcome";
  welcome.innerHTML = `<h1 data-i18n="welcomeTitle"></h1><p class="welcome-lead" data-i18n="welcomeLead"></p><div class="starters" id="starters"></div>`;
  thread.appendChild(welcome);
  renderMargin(-1);
  applyLanguage();
  input.focus();
});

$("#find").addEventListener("input", (e) => filterHandbook(e.target.value));

applyLanguage();
if (location.hash === "#handbook") showView("handbook");
checkStatus();
setInterval(checkStatus, 30000);
