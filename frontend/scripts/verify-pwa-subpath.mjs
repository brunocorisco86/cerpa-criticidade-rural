import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const distDir = path.resolve(import.meta.dirname, "../dist");
const read = (file) => fs.readFileSync(path.join(distDir, file), "utf-8");

// 1. Manifest checks
const manifest = JSON.parse(read("manifest.webmanifest"));
assert.equal(manifest.start_url, "/cerpa/", "manifest.start_url must be /cerpa/");
assert.equal(manifest.scope, "/cerpa/", "manifest.scope must be /cerpa/");
assert.equal(manifest.id, "/cerpa/", "manifest.id must be /cerpa/");
assert.equal(manifest.lang, "pt-BR", "manifest.lang must be pt-BR");
assert.ok(
  manifest.icons.every((icon) => icon.src.startsWith("/cerpa/")),
  "manifest icons must be rooted under /cerpa/"
);

// 2. Service Worker registration checks
const registerSw = read("registerSW.js");
assert.ok(
  registerSw.includes("'/cerpa/sw.js'") && registerSw.includes("scope: '/cerpa/'"),
  "registerSW.js must register /cerpa/sw.js with scope /cerpa/"
);

// 3. Generated SW checks (no API caching, proper denylist)
const sw = read("sw.js");
assert.ok(sw.includes("/cerpa/index.html"), "sw.js must use /cerpa/index.html fallback");
assert.ok(sw.includes("denylist"), "sw.js must include navigateFallbackDenylist");
assert.ok(sw.includes("NetworkOnly"), "sw.js must enforce NetworkOnly for API requests");
assert.ok(sw.includes("/cerpa/api/"), "sw.js must exclude /cerpa/api/ from navigation fallback");

// 4. HTML asset paths
const html = read("index.html");
assert.ok(html.includes('href="/cerpa/manifest.webmanifest"'), "index.html must reference subpath manifest");
assert.ok(html.includes('src="/cerpa/registerSW.js"'), "index.html must reference subpath registerSW.js");

// 5. No hardcoded localhost or production host in main JS bundle
const jsAssets = fs
  .readdirSync(path.join(distDir, "assets"))
  .filter((name) => name.startsWith("index-") && name.endsWith(".js"));
assert.ok(jsAssets.length === 1, "Expected exactly one main index-*.js bundle");
const mainBundle = fs.readFileSync(path.join(distDir, "assets", jsAssets[0]), "utf-8");
assert.ok(mainBundle.includes("/cerpa/"), "Main bundle must contain subpath base /cerpa/");
assert.ok(!mainBundle.includes("http://localhost:8000"), "Main bundle must not hardcode localhost API");
assert.ok(!mainBundle.includes("brunoconter.tech"), "Main bundle must not hardcode production domain");

console.log("PWA subpath verification OK (/cerpa/): manifest, registerSW, sw.js, index.html, bundle.");
