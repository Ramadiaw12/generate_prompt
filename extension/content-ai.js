(() => {
  if (window.__pcLoaded) return;
  window.__pcLoaded = true;

  const host = document.createElement("div");
  host.style.cssText = "all:initial;position:fixed;right:12px;bottom:calc(110px + env(safe-area-inset-bottom,0px));z-index:2147483647;";
  const root = host.attachShadow({ mode: "closed" });

  const style = document.createElement("style");
  style.textContent = `
    *{box-sizing:border-box}
    button{font:600 13px system-ui,sans-serif;cursor:pointer;border:0;border-radius:999px;padding:9px 14px;background:#e8740c;color:#fff;box-shadow:0 4px 14px rgba(0,0,0,.25)}
    button.ghost{background:#2a2620;box-shadow:none}
    button:disabled{opacity:.6;cursor:wait}
    .panel{display:none;position:absolute;right:0;bottom:48px;width:min(360px,86vw);background:#1a1612;color:#f0ece4;border-radius:14px;padding:12px;font:13px/1.5 system-ui,sans-serif;box-shadow:0 8px 30px rgba(0,0,0,.4)}
    .panel pre{white-space:pre-wrap;word-break:break-word;max-height:240px;overflow:auto;margin:0 0 10px;font:12px/1.5 ui-monospace,monospace}
    .row{display:flex;gap:8px;justify-content:flex-end}
    .toast{display:none;position:absolute;right:0;bottom:48px;background:#1a1612;color:#fff;padding:8px 12px;border-radius:10px;font:12px system-ui,sans-serif;max-width:300px}
  `;

  const btn = document.createElement("button");
  btn.textContent = "✨ Améliorer";

  const toastEl = document.createElement("div");
  toastEl.className = "toast";

  const panel = document.createElement("div");
  panel.className = "panel";
  const pre = document.createElement("pre");
  const row = document.createElement("div");
  row.className = "row";
  const copyBtn = document.createElement("button");
  copyBtn.textContent = "Copier";
  const closeBtn = document.createElement("button");
  closeBtn.className = "ghost";
  closeBtn.textContent = "Fermer";
  row.append(copyBtn, closeBtn);
  panel.append(pre, row);

  root.append(style, panel, toastEl, btn);
  document.documentElement.appendChild(host);

  let toastTimer;
  function toast(msg) {
    toastEl.textContent = msg;
    toastEl.style.display = "block";
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toastEl.style.display = "none"; }, 3500);
  }

  function showPanel(text) {
    pre.textContent = text;
    panel.style.display = "block";
  }

  copyBtn.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(pre.textContent); toast("Prompt copié ✔"); }
    catch (e) { toast("Copie impossible"); }
  });
  closeBtn.addEventListener("click", () => { panel.style.display = "none"; });

  function editor() {
    return document.querySelector("#prompt-textarea")
        || document.querySelector('div[contenteditable="true"]')
        || document.querySelector("textarea");
  }

  function readText(el) {
    return ((el.value !== undefined ? el.value : el.innerText) || "").trim();
  }

  function writeText(el, text) {
    el.focus();
    if (el.tagName === "TEXTAREA") {
      el.value = text;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      return true;
    }
    document.execCommand("selectAll", false, null);
    return document.execCommand("insertText", false, text);
  }

  btn.addEventListener("click", async () => {
    const el = editor();
    const text = el ? readText(el) : "";
    if (!text) { toast("Écrivez d'abord votre idée dans la zone de saisie."); return; }
    btn.disabled = true;
    btn.textContent = "Amélioration…";
    try {
      const res = await chrome.runtime.sendMessage({ type: "IMPROVE", text });
      if (!res || res.error) { toast((res && res.error) || "Erreur."); return; }
      if (writeText(el, res.prompt)) toast("Prompt amélioré ✔ (Ctrl+Z pour annuler)");
      else showPanel(res.prompt);
    } catch (e) {
      toast("Extension indisponible, rechargez la page.");
    } finally {
      btn.disabled = false;
      btn.textContent = "✨ Améliorer";
    }
  });

  chrome.runtime.onMessage.addListener(msg => {
    if (!msg || msg.type !== "RESULT") return;
    if (msg.error) toast(msg.error); else showPanel(msg.prompt);
  });
})();
