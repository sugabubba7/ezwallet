// The toolbar popup: pick baton drop or baton pass. Only this choice is saved (never any chat),
// and the AI pages hear about it through chrome.storage.onChanged (see content.js).
const MODE_KEY = "ezw-mode";
const opts = [...document.querySelectorAll(".opt")];

function show(mode) {
  opts.forEach((b) => b.setAttribute("aria-checked", String(b.dataset.mode === mode)));
}

chrome.storage.local.get(MODE_KEY, (r) => show(r && r[MODE_KEY] === "pass" ? "pass" : "drop"));

opts.forEach((b) =>
  b.addEventListener("click", () => {
    show(b.dataset.mode);
    chrome.storage.local.set({ [MODE_KEY]: b.dataset.mode });
  })
);

// Opt-in: send the summary to the Relay MCP server running on this computer (127.0.0.1). Off by default.
const mcpBox = document.getElementById("mcp");
chrome.storage.local.get("ezw-mcp", (r) => (mcpBox.checked = !!(r && r["ezw-mcp"])));
mcpBox.addEventListener("change", () => chrome.storage.local.set({ "ezw-mcp": mcpBox.checked }));

// Hidden until the shortcut is pressed (on by default).
const hideBox = document.getElementById("hide");
chrome.storage.local.get("ezw-hide", (r) => (hideBox.checked = !(r && r["ezw-hide"] === false)));
hideBox.addEventListener("change", () => chrome.storage.local.set({ "ezw-hide": hideBox.checked }));
