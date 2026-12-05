const cacheName = "oneclick-ipad-shell-1";
const files = ["./index.html", "./style.css", "./app.js", "./portable.js", "./device.js", "./manifest.webmanifest",
  "./icon-180.png", "./icon-192.png", "./icon-512.png"];
const shell = new URL("./index.html", self.location).href;
self.addEventListener("install", event => {
  event.waitUntil(caches.open(cacheName).then(cache => cache.addAll(files)));
});
self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key =>
    key.startsWith("oneclick-ipad-shell-") && key !== cacheName).map(key => caches.delete(key))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", event => {
  if (event.request.method !== "GET") return;
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin) return;
  const asset = files.some(file => url.href === new URL(file, self.location).href);
  if (event.request.mode === "navigate" &&
      [new URL("./", self.location).pathname, new URL(shell).pathname].includes(url.pathname)) {
    event.respondWith(fetch(event.request).catch(() => caches.match(shell, {cacheName})));
  } else if (asset) {
    event.respondWith(caches.match(event.request, {cacheName}).then(value => value || fetch(event.request)));
  }
});
