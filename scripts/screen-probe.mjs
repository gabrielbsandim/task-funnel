#!/usr/bin/env node
// Opens each changed route in a real browser and measures what a diff cannot show.
// `kit screens --probe` calls it with a plan on stdin: baseUrl, routes, viewports, out, auth.
// No dependency: it drives an installed Chrome or Chromium over the DevTools protocol.
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { delimiter, join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

const SETTLE_MS = 500;
const LOAD_MS = 20000;
const STATE_MS = 5000;
const REVEAL_MS = 1500;
const MAX_TABS = 40;
const TOGETHER = 4;

function findBrowser() {
  const named = process.env.KIT_BROWSER || process.env.CHROME_PATH;
  if (named) return existsSync(named) ? named : null;
  const cache = join(homedir(), ".cache/ms-playwright");
  const cached = existsSync(cache)
    ? readdirSync(cache).sort().reverse().flatMap((d) => [
        join(cache, d, "chrome-headless-shell-linux64/chrome-headless-shell"),
        join(cache, d, "chrome-linux64/chrome"),
        join(cache, d, "chrome-linux/headless_shell"),
        join(cache, d, "chrome-linux/chrome"),
      ])
    : [];
  const onPath = (process.env.PATH || "").split(delimiter).flatMap((dir) =>
    ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"].map((n) => join(dir, n)));
  const mac = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"];
  return [...cached, ...onPath, ...mac].find((p) => existsSync(p)) || null;
}

async function launch(binary) {
  const profile = mkdtempSync(join(tmpdir(), "kit-probe-"));
  const child = spawn(binary, ["--headless=new", "--no-sandbox", "--disable-gpu", "--no-first-run",
    "--disable-dev-shm-usage", "--hide-scrollbars", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "about:blank"],
    { stdio: "ignore" });
  const close = async () => {
    child.kill("SIGKILL");
    await sleep(100);
    rmSync(profile, { recursive: true, force: true, maxRetries: 5 });
  };
  const portFile = join(profile, "DevToolsActivePort");
  for (let i = 0; i < 150 && !existsSync(portFile); i++) await sleep(100);
  if (!existsSync(portFile)) {
    await close();
    throw new Error(`${binary} did not start`);
  }
  await sleep(50);
  const [port, path] = readFileSync(portFile, "utf8").trim().split("\n");
  const socket = new WebSocket(`ws://127.0.0.1:${port}${path}`);
  await new Promise((ok, no) => {
    socket.onopen = ok;
    socket.onerror = () => no(new Error("the browser refused the DevTools connection"));
  });
  return { socket, close };
}

function protocol(socket) {
  let id = 0;
  const waiting = new Map();
  const listeners = new Set();
  socket.onmessage = ({ data }) => {
    const message = JSON.parse(data);
    if (!message.id) {
      for (const listener of listeners) listener(message);
      return;
    }
    const { ok, no } = waiting.get(message.id);
    waiting.delete(message.id);
    if (message.error) no(new Error(message.error.message));
    else ok(message.result);
  };
  const send = (method, params = {}, sessionId) =>
    new Promise((ok, no) => {
      id += 1;
      waiting.set(id, { ok, no });
      socket.send(JSON.stringify({ id, method, params, sessionId }));
    });
  return { send, listeners };
}

// Runs in the page. Returns { rule: [what, ...] }.
function measure() {
  const ink = Object.assign(document.createElement("canvas"), { width: 1, height: 1 })
    .getContext("2d", { willReadFrequently: true });
  const rgba = (c) => {
    ink.clearRect(0, 0, 1, 1);
    ink.fillStyle = c;
    ink.fillRect(0, 0, 1, 1);
    const p = ink.getImageData(0, 0, 1, 1).data;
    return [p[0], p[1], p[2], p[3] / 255];
  };
  const over = (top, under) => [0, 1, 2].map((i) => top[i] * top[3] + under[i] * (1 - top[3])).concat(1);
  const lum = (c) => c.slice(0, 3)
    .map((v) => (v / 255 <= 0.03928 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4))
    .reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0);
  const ratio = (a, b) => {
    const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
    return (x + 0.05) / (y + 0.05);
  };
  const name = (e) => {
    const id = e.id ? `#${e.id}` : "";
    const cls = !id && typeof e.className === "string" && e.className ? `.${e.className.trim().split(/\s+/)[0]}` : "";
    const text = (e.textContent || "").trim().replace(/\s+/g, " ").slice(0, 30);
    return `${e.tagName.toLowerCase()}${id}${cls}${text ? ` "${text}"` : ""}`;
  };
  const chain = (e) => {
    const up = [];
    for (let n = e; n; n = n.parentElement) up.unshift(n);
    return up;
  };
  const backdrop = (e) => {
    let bg = [255, 255, 255, 1];
    let image = false;
    for (const n of chain(e)) {
      const s = getComputedStyle(n);
      const c = rgba(s.backgroundColor);
      if (c[3] > 0) bg = over(c, bg);
      if (c[3] === 1) image = false;
      if (s.backgroundImage !== "none") image = true;
    }
    return { bg, image };
  };
  const visible = (e) => {
    const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && getComputedStyle(e).visibility !== "hidden";
  };
  const scrolls = (e) => chain(e).slice(0, -1).some((n) =>
    n !== document.documentElement && n !== document.body && /auto|scroll/.test(getComputedStyle(n).overflowX));
  const all = [...document.querySelectorAll("body *")].filter(visible);
  const texts = all.filter((e) => [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()));
  const found = { "low-contrast": [], "tiny-text": [], "cut-text": [], "past-the-edge": [], "sideways-scroll": [],
    "small-target": [], "broken-image": [], "skipped-heading": [] };

  for (const e of texts) {
    const s = getComputedStyle(e);
    const size = parseFloat(s.fontSize);
    const alpha = chain(e).reduce((a, n) => a * +getComputedStyle(n).opacity, 1);
    const off = e.closest(":disabled, [aria-disabled='true'], [aria-hidden='true']");
    if (alpha === 0 || off) continue;
    if (size < 12) found["tiny-text"].push(`${name(e)} ${size}px`);
    if (e.scrollWidth > e.clientWidth + 1 && /hidden|clip/.test(s.overflowX) && s.textOverflow !== "ellipsis")
      found["cut-text"].push(name(e));
    const { bg, image } = backdrop(e);
    if (image) continue;
    const fg = rgba(s.color);
    fg[3] *= alpha;
    const large = size >= 24 || (size >= 18.66 && parseInt(s.fontWeight) >= 700);
    const r = ratio(over(fg, bg), bg);
    if (r < (large ? 3 : 4.5)) found["low-contrast"].push(`${name(e)} ${r.toFixed(2)}:1, needs ${large ? 3 : 4.5}`);
  }

  const width = document.documentElement.clientWidth;
  if (document.documentElement.scrollWidth > width + 1)
    found["sideways-scroll"].push(`the page is ${document.documentElement.scrollWidth}px wide in ${width}px`);
  const past = all.filter((e) => e.getBoundingClientRect().right > width + 1 && getComputedStyle(e).position !== "fixed" && !scrolls(e));
  for (const e of past.filter((x) => !past.some((y) => y !== x && x.contains(y)))) found["past-the-edge"].push(name(e));

  const controls = [...document.querySelectorAll('a[href], button, input:not([type="hidden"]), select, textarea, [role="button"], [role="link"]')].filter(visible);
  const boxes = controls.map((e) => e.getBoundingClientRect());
  controls.forEach((e, i) => {
    const r = boxes[i];
    if (r.width >= 24 && r.height >= 24) return;
    if (e.tagName === "A" && e.closest("p, li")) return;
    if (/^(checkbox|radio)$/.test(e.type) && e.labels?.length) return;
    // WCAG 2.5.8: a small target passes when a 24px circle on it touches no other target.
    const [cx, cy] = [r.x + r.width / 2, r.y + r.height / 2];
    const crowded = boxes.some((b, j) => j !== i &&
      Math.hypot(Math.max(b.left - cx, 0, cx - b.right), Math.max(b.top - cy, 0, cy - b.bottom)) < 12);
    if (crowded) found["small-target"].push(`${name(e)} ${Math.round(r.width)}x${Math.round(r.height)}`);
  });

  for (const i of document.images)
    if (i.complete && i.getAttribute("src") && !i.naturalWidth) found["broken-image"].push(i.getAttribute("src").slice(0, 80));
  let last = 0;
  for (const h of [...document.querySelectorAll("h1, h2, h3, h4, h5, h6")].filter(visible)) {
    const n = +h.tagName[1];
    if (last && n > last + 1) found["skipped-heading"].push(`h${last} to ${name(h)}`);
    last = n;
  }
  return found;
}

// Runs in the page. Text a person never gets to read: transparent for good, or under
// something opaque. Each piece is scrolled to first, because many appear only then.
async function unread(waitMs) {
  const up = (e) => {
    const list = [];
    for (let n = e; n; n = n.parentElement) list.push(n);
    return list;
  };
  const say = (e) => `${e.tagName.toLowerCase()}${e.id ? `#${e.id}` : ""} "${e.textContent.trim().replace(/\s+/g, " ").slice(0, 30)}"`;
  const opacity = (e) => up(e).reduce((a, n) => a * +getComputedStyle(n).opacity, 1);
  const boxesOf = (e) => {
    const range = document.createRange();
    return [...e.childNodes].filter((n) => n.nodeType === 3 && n.textContent.trim())
      .flatMap((n) => { range.selectNodeContents(n); return [...range.getClientRects()]; })
      .filter((r) => r.width > 1 && r.height > 1);
  };
  const LATER = "[aria-hidden='true'], [inert], [hidden], [role='tooltip'], [popover], dialog:not([open]), a, button, [role='button']";
  const OPENS = /:(hover|focus|focus-within|focus-visible|checked|target|active)\b/;
  const reveals = [];
  const collect = (rules) => {
    for (const r of rules) {
      if (r.cssRules?.length) collect(r.cssRules);
      if (r.selectorText && OPENS.test(r.selectorText) && r.style?.opacity) reveals.push(r.selectorText.replace(/:(hover|focus-within|focus-visible|focus|checked|target|active)\b/g, ""));
    }
  };
  for (const sheet of document.styleSheets) {
    try {
      collect(sheet.cssRules);
    } catch {
      continue;
    }
  }
  const onDemand = (e) => e.closest(LATER) || getComputedStyle(e).pointerEvents === "none" || reveals.some((selector) => {
    try {
      return e.closest(selector);
    } catch {
      return false;
    }
  });
  const inside = (p, e) => p.x >= 0 && p.y >= 0 && p.x < innerWidth && p.y < innerHeight && up(e).every((n) => {
    if (getComputedStyle(n).overflow === "visible" || n === document.body || n === document.documentElement) return true;
    const b = n.getBoundingClientRect();
    return p.x >= b.left && p.x <= b.right && p.y >= b.top && p.y <= b.bottom;
  });
  const solid = (e) => {
    const s = getComputedStyle(e);
    if (opacity(e) < 0.9) return false;
    if (/^(IMG|VIDEO|CANVAS|IFRAME)$/.test(e.tagName)) return true;
    const alpha = s.backgroundColor.match(/^rgba\(.*,\s*([\d.]+)\)$|\/\s*([\d.]+)\)$/);
    return s.backgroundColor !== "transparent" && (!alpha || +(alpha[1] || alpha[2]) >= 0.9);
  };
  // Slides, tabs and skeletons share one box on purpose, and what is pinned to the
  // window moves off the text as the page scrolls.
  const onPurpose = (e, cover) => {
    const mine = up(e);
    const theirs = up(cover);
    const common = theirs.find((n) => mine.includes(n));
    const above = theirs.slice(0, theirs.indexOf(common));
    if (above.some((n) => /fixed|sticky/.test(getComputedStyle(n).position) || n.matches("dialog, [role='dialog'], [popover]"))) return true;
    const [a, b] = [mine[mine.indexOf(common) - 1], above.at(-1)].map((n) => n?.getBoundingClientRect());
    return Boolean(a && b) && ["left", "top", "width", "height"].every((k) => Math.abs(a[k] - b[k]) <= 2);
  };
  const coverOf = (e) => {
    const points = boxesOf(e).flatMap((r) => [0.1, 0.3, 0.5, 0.7, 0.9].map((f) => ({ x: r.left + r.width * f, y: r.top + r.height / 2 })))
      .filter((p) => inside(p, e));
    const covers = points.map((p) => {
      const top = document.elementFromPoint(p.x, p.y);
      return top && !top.contains(e) && !e.contains(top) && solid(top) && !onPurpose(e, top) ? top : null;
    }).filter(Boolean);
    return covers.length && covers.length >= points.length / 2 ? covers[0] : null;
  };

  const found = { "invisible-text": [], "covered-text": [] };
  const texts = [...document.querySelectorAll("body *")].filter((e) => !/^(SCRIPT|STYLE|OPTION|NOSCRIPT)$/.test(e.tagName) && !e.closest("svg")
    && boxesOf(e).length && getComputedStyle(e).visibility === "visible");
  const start = [scrollX, scrollY];
  const roots = new Map();
  for (const e of texts.filter((x) => opacity(x) === 0 && !onDemand(x)))
    roots.set(up(e).findLast((n) => +getComputedStyle(n).opacity === 0), e);
  for (const [root, e] of [...roots].slice(0, 10)) {
    e.scrollIntoView({ block: "center", behavior: "instant" });
    for (let t = 0; t < waitMs && opacity(e) === 0; t += 50) await new Promise((ok) => setTimeout(ok, 50));
    const r = root.getBoundingClientRect();
    const stacked = [...(root.parentElement?.children || [])].some((n) => n !== root && opacity(n) > 0
      && ["left", "top", "width"].every((k) => Math.abs(n.getBoundingClientRect()[k] - r[k]) <= 2));
    if (opacity(e) === 0 && !stacked) found["invisible-text"].push(say(e));
  }
  // A label drawn over its field often lets the pointer through, and would read as covered.
  const hit = document.head.appendChild(Object.assign(document.createElement("style"), { textContent: "*{pointer-events:auto!important}" }));
  for (const e of texts.filter((x) => opacity(x) > 0 && !x.closest("[aria-hidden='true'], [inert]"))) {
    e.scrollIntoView({ block: "center", behavior: "instant" });
    const cover = coverOf(e);
    if (cover) found["covered-text"].push(`${say(e)} is under ${say(cover)}`);
  }
  hit.remove();
  scrollTo({ left: start[0], top: start[1], behavior: "instant" });
  return found;
}

// Runs in the page before the first Tab: remembers how every control looks at rest.
function rememberRest() {
  const look = (e) => {
    const s = getComputedStyle(e);
    return [s.outlineStyle === "none" ? "" : s.outlineWidth + s.outlineColor, s.boxShadow, s.borderColor, s.borderWidth,
      s.backgroundColor, s.textDecorationLine, s.color].join("|");
  };
  window.__kitLook = (e) => [e, e.parentElement, e.nextElementSibling].filter(Boolean).map(look).join("#");
  window.__kitRest = new Map([...document.querySelectorAll("*")].filter((e) => e.tabIndex >= 0).map((e) => [e, window.__kitLook(e)]));
  document.activeElement?.blur?.();
}

function atFocus() {
  const e = document.activeElement;
  if (!e || e === document.body) return null;
  const rest = window.__kitRest.get(e);
  const text = (e.textContent || e.getAttribute("aria-label") || e.name || "").trim().replace(/\s+/g, " ").slice(0, 30);
  const first = !e.dataset.kitSeen;
  e.dataset.kitSeen = "1";
  return { what: `${e.tagName.toLowerCase()}${e.id ? `#${e.id}` : ""}${text ? ` "${text}"` : ""}`, first,
    seen: rest === undefined || rest !== window.__kitLook(e) };
}

const NAMED_ROLES = new Set(["button", "link", "textbox", "searchbox", "combobox", "checkbox", "radio", "switch", "slider", "spinbutton", "image", "dialog"]);
const isJson = (type) => /\bjson\b/i.test(type || "");

function emptied(value) {
  if (Array.isArray(value)) return [];
  if (!value || typeof value !== "object") return value;
  return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, Array.isArray(v) ? [] : v]));
}

async function openPage(cdp, viewport) {
  const { targetId } = await cdp.send("Target.createTarget", { url: "about:blank" });
  const { sessionId } = await cdp.send("Target.attachToTarget", { targetId, flatten: true });
  const send = (method, params) => cdp.send(method, params, sessionId);
  const seen = { status: 0, inflight: new Map(), last: Date.now(), loaded: false, thrown: [], failed: [], data: [], mode: "live" };

  const onPaused = async ({ requestId, request, resourceType, responseStatusCode, responseHeaders }) => {
    const next = () => send("Fetch.continueRequest", { requestId });
    const reads = ["XHR", "Fetch"].includes(resourceType) && request.method === "GET";
    if (!reads || seen.mode === "live" || !seen.targets?.has(request.url)) return next();
    if (seen.mode === "pending") return undefined;
    const headers = [{ name: "content-type", value: "application/json" }, { name: "access-control-allow-origin", value: "*" }];
    const [code, body] = seen.mode === "failing" ? [500, '{"error":"kit probe"}'] : [200, seen.targets.get(request.url)];
    return send("Fetch.fulfillRequest", { requestId, responseCode: code, responseHeaders: headers, body: Buffer.from(body).toString("base64") });
  };

  const on = {
    "Page.loadEventFired": () => { seen.loaded = true; },
    "Runtime.exceptionThrown": ({ exceptionDetails: d }) =>
      seen.thrown.push((d.exception?.description || d.text).split("\n")[0].slice(0, 160)),
    "Network.requestWillBeSent": ({ requestId, request, type }) => {
      if (["WebSocket", "EventSource"].includes(type)) return;
      seen.inflight.set(requestId, request);
      seen.last = Date.now();
    },
    "Network.responseReceived": ({ requestId, response, type }) => {
      if (type === "Document" && !seen.status) seen.status = response.status;
      const request = seen.inflight.get(requestId);
      if (response.status >= 400 && type !== "Image" && !/favicon/.test(response.url))
        seen.failed.push(`${response.status} ${new URL(response.url).pathname}`);
      if (["XHR", "Fetch"].includes(type) && request?.method === "GET" && isJson(response.mimeType) && response.status < 300)
        seen.data.push({ requestId, url: response.url });
      if (/event-stream/.test(response.mimeType)) seen.inflight.delete(requestId);
    },
    "Network.loadingFinished": ({ requestId }) => { seen.inflight.delete(requestId); seen.last = Date.now(); },
    "Network.loadingFailed": ({ requestId }) => { seen.inflight.delete(requestId); seen.last = Date.now(); },
    "Page.javascriptDialogOpening": () => send("Page.handleJavaScriptDialog", { accept: false }).catch(() => {}),
    "Fetch.requestPaused": (p) => onPaused(p)?.catch(() => {}),
  };
  const listener = (m) => m.sessionId === sessionId && on[m.method]?.(m.params);
  cdp.listeners.add(listener);
  await Promise.all(["Page.enable", "Network.enable", "Runtime.enable", "Accessibility.enable"].map((m) => send(m)));
  await send("Emulation.setDeviceMetricsOverride", { width: viewport.width, height: viewport.height, deviceScaleFactor: 1, mobile: false });
  await send("Emulation.setFocusEmulationEnabled", { enabled: true });
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });

  const run = async (fn, ...args) => {
    const { result, exceptionDetails } = await send("Runtime.evaluate",
      { expression: `(${fn})(${args.map((a) => JSON.stringify(a)).join(",")})`, returnByValue: true, awaitPromise: true });
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description || exceptionDetails.text);
    return result.value;
  };
  const settle = async (limit) => {
    const end = Date.now() + limit;
    while (Date.now() < end) {
      if (seen.loaded && !seen.inflight.size && Date.now() - seen.last > SETTLE_MS) return true;
      await sleep(50);
    }
    return false;
  };
  const go = async (url, limit = LOAD_MS) => {
    Object.assign(seen, { status: 0, loaded: false, last: Date.now(), thrown: [], failed: [], data: [] });
    seen.inflight.clear();
    const { errorText } = await send("Page.navigate", { url });
    if (errorText) throw new Error(`${url}: ${errorText}`);
    return settle(limit);
  };
  const shot = async (file) => {
    const { data } = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(file, Buffer.from(data, "base64"));
    return file;
  };
  const close = async () => {
    cdp.listeners.delete(listener);
    await cdp.send("Target.closeTarget", { targetId });
  };
  return { send, seen, run, settle, go, shot, close };
}

async function unnamed(page) {
  const { nodes } = await page.send("Accessibility.getFullAXTree");
  const bare = nodes.filter((n) => !n.ignored && NAMED_ROLES.has(n.role?.value) && !(n.name?.value || "").trim());
  const out = [];
  for (const n of bare.slice(0, 20)) {
    const { node } = await page.send("DOM.describeNode", { backendNodeId: n.backendDOMNodeId }).catch(() => ({}));
    if (!node) continue;
    const pairs = node.attributes || [];
    const at = pairs.findIndex((v, i) => i % 2 === 0 && ["id", "name", "class", "src"].includes(v));
    out.push(`${n.role.value} <${node.localName}${at >= 0 ? ` ${pairs[at]}="${pairs[at + 1].slice(0, 40)}"` : ""}>`);
  }
  return out;
}

async function hiddenFocus(page) {
  await page.run(rememberRest);
  const out = [];
  for (let i = 0; i < MAX_TABS; i++) {
    for (const type of ["rawKeyDown", "keyUp"])
      await page.send("Input.dispatchKeyEvent", { type, key: "Tab", code: "Tab", windowsVirtualKeyCode: 9 });
    await sleep(20);
    const now = await page.run(atFocus);
    if (!now || !now.first) break;
    if (!now.seen) out.push(now.what);
  }
  return out;
}

const pageText = () => document.body.innerText.replace(/\s+/g, " ").trim();

// Loads the route again with its data requests held, failing and emptied, and compares what
// the person reads. Only for a page that fetches JSON itself: a server-rendered one has none.
async function states(page, url, shotAt) {
  const targets = new Map();
  for (const { requestId, url: from } of page.seen.data) {
    const got = await page.send("Network.getResponseBody", { requestId }).catch(() => null);
    if (!got) continue;
    try {
      const body = got.base64Encoded ? Buffer.from(got.body, "base64").toString() : got.body;
      targets.set(from, JSON.stringify(emptied(JSON.parse(body))));
    } catch {
      continue;
    }
  }
  if (!targets.size) return null;
  const read = { loaded: await page.run(pageText) };
  page.seen.targets = targets;
  await page.send("Fetch.enable", { patterns: [{ urlPattern: "*" }] });
  const found = {};
  const say = (rule, what) => { (found[rule] ||= []).push(what); };
  for (const mode of ["pending", "failing", "empty"]) {
    page.seen.mode = mode;
    await page.go(url, mode === "pending" ? 2000 : STATE_MS);
    read[mode] = await page.run(pageText);
    await page.shot(shotAt(mode));
    if (mode !== "pending" && page.seen.thrown.length) say("state-crash", `${mode} data: ${page.seen.thrown[0]}`);
  }
  await page.send("Fetch.disable");
  page.seen.mode = "live";
  if (!read.failing) say("state-blank", "nothing on the page when its data fails to load");
  else if (read.failing === read.pending) say("state-error-missing", "when its data fails the page still looks like it is loading");
  else if (read.failing === read.empty) say("state-error-missing", "when its data fails the page reads the same as an empty list");
  if (read.empty && read.empty === read.pending && read.empty !== read.loaded)
    say("state-empty-missing", "with no data the page still looks like it is loading");
  return found;
}

function fillLogin(user, pass) {
  const put = (e, v) => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(e, v);
    e.dispatchEvent(new Event("input", { bubbles: true }));
    e.dispatchEvent(new Event("change", { bubbles: true }));
  };
  const secret = document.querySelector('input[type="password"]');
  const who = document.querySelector('input[type="email"], input[name*="user" i], input[name*="mail" i], input[type="text"]');
  if (!secret || !who) return false;
  put(who, user);
  put(secret, pass);
  const form = secret.closest("form");
  if (form) form.requestSubmit();
  else document.querySelector("button")?.click();
  return true;
}

async function logIn(cdp, plan) {
  const { loginPath, user, pass } = plan.auth || {};
  if (!loginPath) return "";
  if (!user || !pass) return "the login variables have no value, so a route behind the login is not measured";
  const page = await openPage(cdp, plan.viewports[0]);
  try {
    await page.go(new URL(loginPath, plan.baseUrl).href);
    if (!(await page.run(fillLogin, user, pass))) return `${loginPath} has no login form`;
    page.seen.last = Date.now();
    await sleep(SETTLE_MS);
    await page.settle(LOAD_MS);
    const still = await page.run(() => location.pathname);
    return still === loginPath ? `the test login did not leave ${loginPath}` : "";
  } finally {
    await page.close();
  }
}

// WCAG 1.4.10: no sideways scroll at 320px, whatever viewports the repository names.
const REFLOW = 320;
const TOO_WIDE = ["sideways-scroll", "past-the-edge"];

async function probeRoute(cdp, plan, route) {
  const url = new URL(route, plan.baseUrl).href;
  const slug = route.replace(/[^\w-]+/g, "-").replace(/^-|-$/g, "") || "home";
  const result = { route, shots: [], findings: [], notes: [] };
  const add = (rule, whats, width) => {
    for (const what of new Set(whats)) {
      const known = result.findings.find((f) => f.rule === rule && f.what === what);
      if (known) known.widths.push(width);
      else result.findings.push({ rule, what, widths: [width] });
    }
  };
  for (const [index, viewport] of plan.viewports.entries()) {
    const page = await openPage(cdp, viewport);
    try {
      const settled = await page.go(url);
      const landed = await page.run(() => location.pathname);
      if (landed !== new URL(url).pathname) {
        result.blocked = `it redirects to ${landed}`;
        return result;
      }
      if (page.seen.status >= 400) {
        result.blocked = `it answers ${page.seen.status}`;
        return result;
      }
      if (!settled && !index) result.notes.push("the network never went quiet");
      result.shots.push(await page.shot(join(plan.out, `${slug}-${viewport.width}.png`)));
      add("page-error", page.seen.thrown, viewport.width);
      add("failed-request", page.seen.failed, viewport.width);
      for (const [rule, whats] of Object.entries(await page.run(measure))) add(rule, whats, viewport.width);
      for (const [rule, whats] of Object.entries(await page.run(unread, REVEAL_MS))) add(rule, whats, viewport.width);
      if (index) continue;
      add("no-name", await unnamed(page), viewport.width);
      const forced = await states(page, url, (mode) => join(plan.out, `${slug}-${mode}.png`));
      if (!forced) result.notes.push("it fetches no JSON in the browser, so loading, empty and error were not forced");
      for (const [rule, whats] of Object.entries(forced || {})) add(rule, whats, viewport.width);
      if (forced) result.shots.push(...["pending", "failing", "empty"].map((m) => join(plan.out, `${slug}-${m}.png`)));
      await page.go(url);
      add("focus-not-visible", await hiddenFocus(page), viewport.width);
      const known = plan.viewports.some((v) => v.width <= REFLOW) || result.findings.some((f) => TOO_WIDE.includes(f.rule));
      if (known) continue;
      await page.send("Emulation.setDeviceMetricsOverride", { width: REFLOW, height: 700, deviceScaleFactor: 1, mobile: false });
      await sleep(SETTLE_MS);
      const narrow = await page.run(measure);
      for (const rule of TOO_WIDE) add(rule, narrow[rule], REFLOW);
    } finally {
      await page.close();
    }
  }
  return result;
}

async function main() {
  if (typeof WebSocket === "undefined") throw new Error(`node ${process.version} has no WebSocket; 22 or newer is needed`);
  const plan = JSON.parse(readFileSync(0, "utf8"));
  const binary = findBrowser();
  if (!binary) throw new Error("no Chrome or Chromium found; set KIT_BROWSER to its path");
  mkdirSync(plan.out, { recursive: true });
  const { socket, close } = await launch(binary);
  try {
    const cdp = protocol(socket);
    const login = await logIn(cdp, plan);
    const routes = [];
    const queue = [...plan.routes.entries()];
    const work = async () => {
      for (let next = queue.shift(); next; next = queue.shift()) {
        const [index, route] = next;
        routes[index] = await probeRoute(cdp, plan, route)
          .catch((e) => ({ route, shots: [], findings: [], notes: [], blocked: e.message.split("\n")[0] }));
      }
    };
    await Promise.all(Array.from({ length: TOGETHER }, work));
    console.log(JSON.stringify({ login, routes }));
  } finally {
    socket.close();
    await close();
  }
}

main().then(() => process.exit(0), (error) => {
  console.error(error.message.split("\n")[0]);
  process.exit(2);
});
