const API = "https://promptcraft.today";
const SITE_ORIGIN = "https://prompt-craft26.netlify.app";
const AI_ORIGINS = ["https://chatgpt.com", "https://claude.ai"];
const JWT_SHAPE = /^[\w-]+\.[\w-]+\.[\w-]+$/;

function originOf(url) {
  try { return new URL(url).origin; } catch (e) { return ""; }
}

function targetFor(url) {
  const o = originOf(url);
  if (o === "https://claude.ai") return "claude";
  if (o === "https://chatgpt.com") return "chatgpt";
  return "";
}

async function improve(text, url) {
  const { token } = await chrome.storage.local.get("token");
  if (!token) return { error: "Ouvrez une fois le site PromptCraft et connectez-vous." };
  const clean = (text || "").trim().slice(0, 2000);
  if (!clean) return { error: "Écrivez d'abord votre idée dans la zone de saisie." };
  try {
    const res = await fetch(API + "/generate-prompt", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Authorization": "Bearer " + token },
      body: JSON.stringify({ user_input: clean, mode: "complet", lang: "fr", options: "", target: targetFor(url) })
    });
    if (res.status === 401) {
      await chrome.storage.local.remove("token");
      return { error: "Session expirée : rouvrez le site PromptCraft." };
    }
    if (res.status === 429) return { error: "Trop de demandes, patientez une minute." };
    const data = await res.json();
    if (!res.ok) return { error: typeof data.detail === "string" ? data.detail : "Requête refusée." };
    return { prompt: data.full_prompt };
  } catch (e) {
    return { error: "Connexion impossible." };
  }
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  const origin = originOf(sender.url || "");

  if (msg && msg.type === "TOKEN" && origin === SITE_ORIGIN) {
    if (typeof msg.token === "string" && msg.token.length < 4096 && JWT_SHAPE.test(msg.token)) {
      chrome.storage.local.set({ token: msg.token });
    } else {
      chrome.storage.local.remove("token");
    }
    return false;
  }

  if (msg && msg.type === "IMPROVE" && AI_ORIGINS.includes(origin)) {
    improve(msg.text, sender.url).then(sendResponse);
    return true;
  }
  return false;
});

chrome.runtime.onInstalled.addListener(() => {
  if (!chrome.contextMenus) return; // absent sur Firefox Android
  chrome.contextMenus.create({
    id: "pc-improve",
    title: "Transformer en prompt avec PromptCraft",
    contexts: ["selection"],
    documentUrlPatterns: ["https://chatgpt.com/*", "https://claude.ai/*"]
  });
});

if (chrome.contextMenus) chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId !== "pc-improve" || !tab || !tab.id) return;
  const result = await improve(info.selectionText, tab.url);
  chrome.tabs.sendMessage(tab.id, Object.assign({ type: "RESULT" }, result));
});
