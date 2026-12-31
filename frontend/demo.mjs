import { readFileSync, writeFileSync } from "node:fs";

const out = "../build/relay-it-support-demo/";
const html = readFileSync("../src/ai_agent/static/index.html", "utf8");
if (/relay-live|relay-api/.test(html)) throw new Error("Expected offline template");
writeFileSync(out + "index.html", html.replace("<title>", "<title>Demo · "));
const headers = {
  "Content-Security-Policy": "default-src 'self'; connect-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
  "X-Robots-Tag": "noindex, nofollow",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
};
writeFileSync(out + "vercel.json", JSON.stringify({
  framework: null,
  outputDirectory: ".",
  headers: [{ source: "/(.*)", headers: Object.entries(headers).map(([key, value]) => ({key, value})) }],
}, null, 2));
