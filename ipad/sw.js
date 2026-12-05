const release = "local-development";
const assetPrefix = "./";
const base = new URL("./", self.location.href);
const cachePrefix = "oneclick-ipad:" + base.pathname + ":";
const cacheName = cachePrefix + release;
const entry = new URL("./index.html", base);
const assets = ["style.css", "app.js", "portable.js", "device.js", "release.js", "demo.js",
  "icon-180.png", "icon-192.png", "icon-512.png"].map(file => new URL(assetPrefix + file, base).href);
const manifest = new URL("./manifest.webmanifest", base).href;
const known = new Set([entry.href, manifest, ...assets]);

self.addEventListener("install", event => {
  event.waitUntil((async () => {
    const response = await fetch(entry.href, {cache:"reload"});
    // Different CDN edges can update in either order. Cache only a matching shell.
    if (!response.ok || (release !== "local-development" &&
        !(await response.clone().text()).includes('name="oneclick-build" content="' + release + '"'))) {
      throw new Error("Release shell is not yet available");
    }
    const cache = await caches.open(cacheName);
    const metadata = await fetch(manifest, {cache:"reload"});
    if (!metadata.ok || (release !== "local-development" &&
        !(await metadata.clone().json()).icons.every(icon => icon.src.startsWith(assetPrefix)))) {
      throw new Error("Release manifest is not yet available");
    }
    await cache.addAll(assets.map(url => new Request(url, {cache:"reload"})));
    await cache.put(manifest, metadata);
    await cache.put(entry.href, response);
  })());
});

self.addEventListener("message", event => {
  if (!event.source?.url) return;
  const client = new URL(event.source.url);
  if (client.origin === base.origin && client.pathname.startsWith(base.pathname)) {
    if (event.data === "release-version") event.ports[0]?.postMessage(release);
    if (event.data === "activate-release") event.waitUntil(self.skipWaiting());
  }
});

self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    // By default a waiting worker activates after the preceding release's windows close.
    const keys = await caches.keys();
    await Promise.all(keys.filter(key => key.startsWith(cachePrefix) && key !== cacheName)
      .map(key => caches.delete(key)));
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", event => {
  if (event.request.method !== "GET") return;
  const url = new URL(event.request.url);
  if (url.origin !== base.origin) return;
  if (event.request.mode === "navigate" && (url.pathname === base.pathname || url.pathname === entry.pathname)) {
    event.respondWith(caches.match(entry.href, {cacheName}).then(shell => shell || fetch(event.request)));
  } else if (known.has(url.href)) {
    event.respondWith(caches.match(event.request, {cacheName}).then(asset => asset || fetch(event.request)));
  }
});
