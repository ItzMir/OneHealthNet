import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const baseValue = String(process.env.VITE_PUBLIC_BASE_URL || "").trim().replace(/\/+$/, "");
if (!baseValue) {
  throw new Error("Set VITE_PUBLIC_BASE_URL to the real public deployment origin before generating a sitemap.");
}

let base;
try {
  base = new URL(baseValue);
} catch {
  throw new Error("VITE_PUBLIC_BASE_URL must be a complete URL such as https://www.example.com.");
}
if (!["https:", "http:"].includes(base.protocol) || base.username || base.password || base.search || base.hash) {
  throw new Error("VITE_PUBLIC_BASE_URL must be a public HTTP(S) origin without credentials, query, or fragment.");
}

const publicPaths = ["/", "/how-it-works"];
const urls = publicPaths.map((path) => new URL(path, `${base.origin}/`).toString());
const entries = urls.map((url) => `  <url><loc>${escapeXml(url)}</loc></url>`).join("\n");
const sitemap = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${entries}\n</urlset>\n`;

const here = dirname(fileURLToPath(import.meta.url));
const publicDir = resolve(here, "../public");
await mkdir(publicDir, { recursive: true });
await writeFile(resolve(publicDir, "sitemap.xml"), sitemap, "utf8");

const robotsPath = resolve(publicDir, "robots.txt");
let robots = "User-agent: *\nAllow: /\n";
try {
  const existing = await readFile(robotsPath, "utf8");
  robots = existing.replace(/^Sitemap:\s*.*\r?\n?/gim, "").trimEnd() + `\nSitemap: ${base.origin}/sitemap.xml\n`;
} catch {
  robots += `Sitemap: ${base.origin}/sitemap.xml\n`;
}
await writeFile(robotsPath, robots, "utf8");
console.log(`Generated ${urls.length} public URLs in frontend/public/sitemap.xml`);

function escapeXml(value) {
  return value.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&apos;");
}
