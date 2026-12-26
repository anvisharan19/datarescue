// Records docs/demo.gif from the real app: node scripts/record_demo.mjs
// Needs the system running, Node 22 or newer, Chrome or Edge, and Python with Pillow.
import { spawn, spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const URL = process.env.APP_URL ?? "http://localhost:8110/";
const [WIDTH, HEIGHT] = [1000, 880];
const BROWSER = [
  process.env.CHROME,
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "/usr/bin/google-chrome",
  "/usr/bin/chromium",
].find((p) => p && existsSync(p));
if (!BROWSER) throw new Error("Set CHROME to the path of Chrome or Edge");

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const folder = mkdtempSync(join(tmpdir(), "datarescue-demo-"));
const browser = spawn(BROWSER, [
  "--headless=new", "--remote-debugging-port=0", "--no-first-run", "--hide-scrollbars",
  `--user-data-dir=${join(folder, "profile")}`, `--window-size=${WIDTH},${HEIGHT}`, "about:blank",
]);

try {
  const port = await new Promise((resolve, reject) => {
    browser.stderr.on("data", (d) => {
      const found = /127\.0\.0\.1:(\d+)\//.exec(d);
      if (found) resolve(found[1]);
    });
    browser.on("exit", () => reject(new Error("The browser closed early")));
  });
  const page = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === "page");
  const socket = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((r) => (socket.onopen = r));
  const waiting = new Map();
  let calls = 0;
  socket.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    waiting.get(m.id)?.(m);
    waiting.delete(m.id);
  };
  const send = async (method, params = {}) => {
    const id = ++calls;
    const reply = new Promise((r) => waiting.set(id, r));
    socket.send(JSON.stringify({ id, method, params }));
    const m = await reply;
    if (m.error) throw new Error(`${method}: ${m.error.message}`);
    return m.result;
  };
  const run = async (expression) => {
    const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? "script error");
    return r.result.value;
  };

  const frames = [];
  const shoot = async (ms) => {
    const { data } = await send("Page.captureScreenshot", { format: "png" });
    const file = join(folder, `${String(frames.length).padStart(3, "0")}.png`);
    writeFileSync(file, Buffer.from(data, "base64"));
    frames.push([file, ms]);
  };
  const until = async (text) => {
    for (let n = 0; n < 100; n++) {
      if (await run(`document.querySelector("main")?.innerText.includes(${JSON.stringify(text)})`)) return sleep(150);
      await sleep(100);
    }
    throw new Error(`Never saw "${text}"`);
  };
  let at = [WIDTH * 0.7, HEIGHT * 0.75];
  const pointer = ([x, y]) =>
    run(`(() => {
      let p = document.getElementById("demo-pointer");
      if (!p) {
        p = document.createElement("div");
        p.id = "demo-pointer";
        p.innerHTML = '<svg width="26" height="32" viewBox="0 0 26 32"><path d="M2 2v23l6-5 4 10 5-2-4-10h8z" fill="#fff" stroke="#111" stroke-width="2"/></svg>';
        p.style.cssText = "position:fixed;z-index:99;pointer-events:none;left:0;top:0";
        document.body.append(p);
      }
      p.style.transform = "translate(${x}px,${y}px)";
    })()`);
  const click = async (selector, text = "") => {
    const to = await run(`(() => {
      const e = [...document.querySelectorAll(${JSON.stringify(selector)})]
        .find((e) => e.textContent.trim().startsWith(${JSON.stringify(text)}));
      if (!e) throw new Error("Nothing to click: ${selector} ${text}");
      e.scrollIntoView({ block: "nearest" });
      const b = e.getBoundingClientRect();
      return [b.x + Math.min(b.width / 2, 90), b.y + b.height / 2];
    })()`);
    const from = at;
    for (const t of [0.35, 0.75, 0.95, 1]) {
      await pointer([from[0] + (to[0] - from[0]) * t, from[1] + (to[1] - from[1]) * t]);
      await shoot(t === 1 ? 450 : 60);
    }
    at = to;
    const mouse = { x: to[0], y: to[1], button: "left", clickCount: 1 };
    await send("Input.dispatchMouseEvent", { type: "mousePressed", ...mouse });
    await send("Input.dispatchMouseEvent", { type: "mouseReleased", ...mouse });
  };

  await send("Emulation.setDeviceMetricsOverride", { width: WIDTH, height: HEIGHT, deviceScaleFactor: 1, mobile: false });
  await send("Page.enable");
  await send("Page.navigate", { url: URL });
  await until("Try the sample list");
  await run("document.fonts.ready.then(() => true)");
  await pointer(at);
  await shoot(1600);

  await click("button", "Try the sample list");
  await until("Check what each column holds");
  await shoot(2400);
  await click("button", "Clean this list");
  await until("Are these the same person?");
  await shoot(3200);
  await click("button", "Same person");
  for (let n = 0; n < 4; n++) await shoot(80); // the pink copy slides onto the original
  await until("merged.");
  await shoot(3200);
  await click("button", "Different people");
  await until("Every pair is answered");
  await shoot(1400);

  await click("[role=tab]", "Merged");
  await until("The least certain merges");
  await shoot(1200);
  await click("summary", "Pooja");
  await sleep(150);
  await shoot(3000);
  await click(".merges > li > button", "Undo");
  await until("Undone");
  await shoot(1800);

  await click("[role=tab]", "Final list");
  await until("This is what you'll download");
  await shoot(2400);
  await click("button", "Approve this list");
  await until("Download the clean list");
  await shoot(3500);

  writeFileSync(join(folder, "frames.json"), JSON.stringify(frames));
  const python = process.platform === "win32" ? "python" : "python3";
  const made = spawnSync(python, ["scripts/make_gif.py", join(folder, "frames.json"), "docs/demo.gif"], { stdio: "inherit" });
  if (made.status !== 0) throw new Error("The GIF could not be made");
  socket.close();
} finally {
  const closed = new Promise((r) => browser.on("close", r));
  browser.kill();
  await Promise.race([closed, sleep(3000)]);
  rmSync(folder, { recursive: true, force: true, maxRetries: 5, retryDelay: 300 });
}
