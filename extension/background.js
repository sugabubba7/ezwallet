// Relay background worker. Keeps recorded conversations in chrome.storage.session:
// held in memory only, so a page reload keeps them and quitting the browser erases them.
// Content scripts talk to this worker by message instead of touching storage directly.
const PREFIX = "conv:";
const MAX_BYTES = 8 * 1024 * 1024; // storage.session allows about 10 MB
const LEADOFF = "leadoff"; // the first AI used in this browser session; cleared with the rest when it ends

let queue = Promise.resolve();
const serial = (fn) => (queue = queue.then(fn, fn));

async function save(conv) {
  const key = PREFIX + conv.host + ":" + conv.id;
  await chrome.storage.session.set({ [key]: conv });
  if (!(await chrome.storage.session.get(LEADOFF))[LEADOFF]) {
    await chrome.storage.session.set({ [LEADOFF]: { host: conv.host, source: conv.source, at: Date.now() } });
  }
  // Over budget: drop the least recently updated conversations, never the one just saved.
  let used = await chrome.storage.session.getBytesInUse(null);
  if (used <= MAX_BYTES) return;
  const all = await chrome.storage.session.get(null);
  const old = Object.entries(all)
    .filter(([k]) => k.startsWith(PREFIX) && k !== key)
    .sort((a, b) => a[1].updatedAt - b[1].updatedAt);
  for (const [k] of old) {
    await chrome.storage.session.remove(k);
    used = await chrome.storage.session.getBytesInUse(null);
    if (used <= MAX_BYTES) break;
  }
}

async function load(host, id) {
  const key = PREFIX + host + ":" + id;
  return (await chrome.storage.session.get(key))[key] || null;
}

// Most recently updated conversation from a site other than `host`.
async function latestOther(host) {
  const all = await chrome.storage.session.get(null);
  return (
    Object.entries(all)
      .filter(([k, v]) => k.startsWith(PREFIX) && v.host !== host && v.messages?.length)
      .map(([, v]) => v)
      .sort((a, b) => b.updatedAt - a.updatedAt)[0] || null
  );
}

async function list() {
  const all = await chrome.storage.session.get(null);
  return Object.entries(all)
    .filter(([k]) => k.startsWith(PREFIX))
    .map(([, v]) => ({ host: v.host, source: v.source, id: v.id, title: v.title, count: v.messages.length, updatedAt: v.updatedAt }))
    .sort((a, b) => b.updatedAt - a.updatedAt);
}

// Tabs where Relay is active go into one blue "Relay" tab group, which colours their titles in the tab strip.
// Chrome has no other way for an extension to tint the tab bar. Turn it off with the popup checkbox ("ezw-group").
async function markTab(tab) {
  try {
    if (!tab || tab.id == null || !chrome.tabGroups) return;
    if ((await chrome.storage.local.get("ezw-group"))["ezw-group"] === false) return;
    if (tab.groupId != null && tab.groupId !== -1) return; // already in a group (maybe ours, maybe the user's)
    const key = "relaygroup:" + tab.windowId;
    const stored = (await chrome.storage.session.get(key))[key];
    let groupId;
    try {
      groupId = await chrome.tabs.group(stored ? { tabIds: [tab.id], groupId: stored } : { tabIds: [tab.id] });
    } catch {
      groupId = await chrome.tabs.group({ tabIds: [tab.id] });
    }
    await chrome.storage.session.set({ [key]: groupId });
    await chrome.tabGroups.update(groupId, { title: "Relay", color: "blue" });
  } catch {}
}

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (msg.type === "bridge") {
    // Opt-in: hand the anonymized summary to the local Relay MCP server on this computer (127.0.0.1 only).
    chrome.storage.local.get("ezw-mcp", (r) => {
      if (r && r["ezw-mcp"] === true && msg.handoff) {
        fetch("http://127.0.0.1:8765/handoff", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(msg.handoff),
        }).catch(() => {}); // server not running: fine
      }
    });
    return false;
  }
  if (msg.type === "badge") {
    // Shows on the toolbar icon for that tab: how many messages Relay can read there.
    if (sender.tab) {
      chrome.action.setBadgeText({ tabId: sender.tab.id, text: String(msg.count) });
      chrome.action.setBadgeBackgroundColor({ tabId: sender.tab.id, color: msg.count ? "#2A2A2E" : "#B00020" });
    }
    return false;
  }
  serial(async () => {
    if (msg.type === "save") {
      await save(msg.conv);
      return void (await markTab(sender.tab));
    }
    if (msg.type === "load") return load(msg.host, msg.id);
    if (msg.type === "latest") return latestOther(msg.host);
    if (msg.type === "list") return list();
    if (msg.type === "leadoff") return (await chrome.storage.session.get(LEADOFF))[LEADOFF] || null;
  }).then(reply, () => reply(null));
  return true;
});

// On macOS the browser keeps running with no windows, so the session store would
// outlive the last window. Clear it then too: closing every window erases the data.
chrome.windows.onRemoved.addListener(async () => {
  const left = await chrome.windows.getAll();
  if (left.length === 0) await chrome.storage.session.clear();
});

// Keyboard shortcut: tell the page in the active tab to summon Relay and start the transfer.
chrome.commands.onCommand.addListener(async (command) => {
  if (command !== "summon") return;
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (tab?.id == null) return;
  // No answer means this page was opened before the extension loaded (or is not a supported AI site):
  // show "Rld" on the toolbar icon as a hint to reload the page.
  chrome.tabs.sendMessage(tab.id, { type: "summon" }).catch(() => {
    chrome.action.setBadgeText({ tabId: tab.id, text: "Rld" });
    chrome.action.setBadgeBackgroundColor({ tabId: tab.id, color: "#B00020" });
  });
});
