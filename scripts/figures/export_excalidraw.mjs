#!/usr/bin/env node
/**
 * Export an .excalidraw scene file to an .svg (and optional .png preview)
 * using @excalidraw/excalidraw@0.18.0 inside headless Google Chrome over CDP.
 *
 * Usage:
 *   node scripts/figures/export_excalidraw.mjs <input.excalidraw> <output.svg> [preview.png]
 */

import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { spawn } from "node:child_process";

const [, , inArg, outArg, pngArg] = process.argv;
if (!inArg || !outArg) {
  console.error("Usage: node scripts/figures/export_excalidraw.mjs <input.excalidraw> <output.svg> [preview.png]");
  process.exit(1);
}

const inPath = path.resolve(inArg);
const outPath = path.resolve(outArg);
const pngPath = pngArg ? path.resolve(pngArg) : null;
const scene = fs.readFileSync(inPath, "utf8");

const html = `<!doctype html>
<html>
<head><meta charset="utf-8"></head>
<body style="margin:0;padding:0;background:#ffffff;">
<script type="module">
  import { exportToSvg } from "https://esm.sh/@excalidraw/excalidraw@0.18.0?bundle";
  window.__scene = ${scene};
  window.__runExport = async () => {
    const svg = await exportToSvg({
      elements: window.__scene.elements,
      appState: {
        exportWithDarkMode: false,
        exportBackground: true,
        viewBackgroundColor: window.__scene.appState?.viewBackgroundColor || "#ffffff",
        ...(window.__scene.appState || {}),
      },
      files: window.__scene.files || {},
      exportPadding: 24,
    });
    document.body.innerHTML = "";
    document.body.appendChild(svg);
    const rect = svg.getBoundingClientRect();
    return {
      svg: svg.outerHTML,
      width: Math.ceil(rect.width),
      height: Math.ceil(rect.height),
    };
  };
  window.__ready = true;
</script>
</body>
</html>`;

const server = http.createServer((_req, res) => {
  res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
  res.end(html);
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const port = server.address().port;

const chrome = spawn("google-chrome", [
  "--headless=new",
  "--disable-gpu",
  "--no-sandbox",
  "--remote-debugging-port=0",
  "--window-size=1920,1200",
  `http://127.0.0.1:${port}/`,
], { stdio: ["ignore", "pipe", "pipe"] });

try {
  let wsUrl = null;
  await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("Timed out waiting for Chrome DevTools")), 15000);
    chrome.stderr.on("data", (chunk) => {
      const m = chunk.toString().match(/DevTools listening on (ws:\/\/\S+)/);
      if (m) {
        wsUrl = m[1];
        clearTimeout(timer);
        resolve();
      }
    });
  });

  const baseHttp = wsUrl.replace(/^ws:/, "http:").replace(/\/devtools\/browser\/.*$/, "");
  let pageWs = null;
  for (let i = 0; i < 30; i++) {
    const targets = await (await fetch(`${baseHttp}/json/list`)).json();
    const page = targets.find((t) => t.type === "page" && t.url.includes(`127.0.0.1:${port}`));
    if (page && page.webSocketDebuggerUrl) {
      pageWs = page.webSocketDebuggerUrl;
      break;
    }
    await new Promise((r) => setTimeout(r, 150));
  }
  if (!pageWs) throw new Error("Could not find page target");

  const ws = new WebSocket(pageWs);
  await new Promise((r) => ws.addEventListener("open", r));
  let msgId = 0;
  function send(method, params = {}) {
    const id = ++msgId;
    return new Promise((resolve, reject) => {
      const onMsg = (ev) => {
        const data = JSON.parse(ev.data);
        if (data.id === id) {
          ws.removeEventListener("message", onMsg);
          if (data.error) reject(new Error(data.error.message));
          else resolve(data.result);
        }
      };
      ws.addEventListener("message", onMsg);
      ws.send(JSON.stringify({ id, method, params }));
    });
  }

  for (let i = 0; i < 120; i++) {
    const res = await send("Runtime.evaluate", { expression: "Boolean(window.__ready)", returnByValue: true });
    if (res.result.value) break;
    await new Promise((r) => setTimeout(r, 250));
  }

  const evalRes = await send("Runtime.evaluate", {
    expression: "window.__runExport()",
    awaitPromise: true,
    returnByValue: true,
  });
  if (evalRes.exceptionDetails) {
    throw new Error(JSON.stringify(evalRes.exceptionDetails));
  }

  const { svg, width, height } = evalRes.result.value;
  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  fs.writeFileSync(outPath, svg + "\n", "utf8");
  console.log(`Exported ${outPath} (${svg.length} bytes, ${width}x${height})`);

  if (pngPath) {
    await send("Emulation.setDeviceMetricsOverride", {
      width: Math.max(width, 100),
      height: Math.max(height, 100),
      deviceScaleFactor: 1,
      mobile: false,
    });
    await new Promise((r) => setTimeout(r, 250));
    const shot = await send("Page.captureScreenshot", { format: "png" });
    fs.mkdirSync(path.dirname(pngPath), { recursive: true });
    fs.writeFileSync(pngPath, Buffer.from(shot.data, "base64"));
    console.log(`Preview PNG: ${pngPath}`);
  }

  ws.close();
} finally {
  chrome.kill("SIGTERM");
  server.close();
}
