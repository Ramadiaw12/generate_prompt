// Synchronise la session du site PromptCraft avec l'extension.
(() => {
  function push() {
    try {
      chrome.runtime.sendMessage({ type: "TOKEN", token: localStorage.getItem("auth_token") || null });
    } catch (e) { /* extension rechargée : ignorer */ }
  }
  push();
  window.addEventListener("storage", push);
  window.addEventListener("focus", push);
  setInterval(push, 5000);
})();
