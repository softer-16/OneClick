// This script is inert on ordinary localhost pages.
if (/^http:\/\/127\.0\.0\.1:\d+\/[a-f0-9]{32}#oneclick=\d+\.[a-f0-9]{32}$/.test(location.href)) {
  chrome.runtime.sendMessage({action:"launch", url:location.href}).catch(() => {});
}
