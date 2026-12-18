/* colab_autostart.js — Google Colab Pro Worker Notebook Auto-Wake Trigger (Shadow DOM & TR/EN UI) */

(function () {
  if (window.__ytStudioColabAutostartLoaded) return;
  window.__ytStudioColabAutostartLoaded = true;
  console.log("[YT-OTO] Colab Pro Worker otomatik başlatma dinleyicisi hazır.");

  let triggered = false;

  function queryAllDeep(root = document) {
    const out = [];
    const stack = [root];
    while (stack.length) {
      const node = stack.pop();
      if (!node) continue;
      if (node.nodeType === 1) out.push(node);
      if (node.shadowRoot) stack.push(node.shadowRoot);
      const children = node.children || [];
      for (let i = children.length - 1; i >= 0; i--) {
        stack.push(children[i]);
      }
    }
    return out;
  }

  function clearHashTag() {
    try {
      const cleanUrl = window.location.href.replace(/#?yt_studio_autostart=1/g, "");
      window.history.replaceState(null, "", cleanUrl);
    } catch (_) {}
  }

  function clickConfirmIfPresent() {
    for (const el of queryAllDeep(document)) {
      const tag = (el.tagName || "").toLowerCase();
      if (tag !== "button" && tag !== "md-text-button" && tag !== "md-filled-button" && el.getAttribute("role") !== "button") {
        continue;
      }
      const txt = (el.textContent || "").trim().toLowerCase();
      if (txt.includes("run anyway") || txt.includes("yine de çalıştır") || txt === "ok" || txt === "tamam") {
        el.click();
        return true;
      }
    }
    return false;
  }

  function findMenuItemRunAll() {
    for (const el of queryAllDeep(document)) {
      const cmd = (el.getAttribute && (el.getAttribute("command") || "")) || "";
      if (cmd.toLowerCase() === "runall") return el;
      const role = el.getAttribute ? el.getAttribute("role") : "";
      const tag = (el.tagName || "").toLowerCase();
      if (role === "menuitem" || tag.includes("menu-item") || tag.includes("list-item")) {
        const txt = (el.textContent || "").replace(/\s+/g, " ").trim().toLowerCase();
        if (txt.startsWith("tümünü çalıştır") || txt.startsWith("run all")) {
          return el;
        }
      }
    }
    return null;
  }

  function findRuntimeMenuButton() {
    const direct = document.querySelector("#runtime-menu-button");
    if (direct) return direct;
    for (const el of queryAllDeep(document)) {
      const txt = (el.textContent || "").replace(/\s+/g, " ").trim().toLowerCase();
      if (txt === "çalışma zamanı" || txt === "runtime") {
        const role = el.getAttribute ? el.getAttribute("role") : "";
        const tag = (el.tagName || "").toLowerCase();
        if (role === "menuitem" || role === "button" || tag === "button" || tag.includes("menu")) {
          return el;
        }
      }
    }
    return null;
  }

  function clickCellRunButtonsFallback() {
    let clicked = 0;
    for (const el of queryAllDeep(document)) {
      const tag = (el.tagName || "").toLowerCase();
      const aria = (el.getAttribute && (el.getAttribute("aria-label") || "")) || "";
      if (
        tag === "colab-run-button" ||
        aria.toLowerCase().includes("run cell") ||
        aria.toLowerCase().includes("hücreyi çalıştır")
      ) {
        const innerBtn = (el.shadowRoot && el.shadowRoot.querySelector("button, [role='button']")) || el;
        setTimeout(() => {
          try { innerBtn.click(); } catch (_) {}
        }, clicked * 450);
        clicked += 1;
        if (clicked >= 4) break;
      }
    }
    return clicked > 0;
  }

  function executeRunAllSequence() {
    const existingCmd = findMenuItemRunAll();
    if (existingCmd) {
      existingCmd.click();
      return;
    }

    const runtimeBtn = findRuntimeMenuButton();
    if (runtimeBtn) {
      runtimeBtn.click();
      setTimeout(() => {
        const runAllItem = findMenuItemRunAll();
        if (runAllItem) {
          runAllItem.click();
        } else {
          clickCellRunButtonsFallback();
        }
      }, 450);
    } else {
      clickCellRunButtonsFallback();
    }
  }

  function tryStartNotebook(attempt) {
    if (triggered) return;
    const allEls = queryAllDeep(document);
    const hasUi = allEls.some((el) => {
      const t = (el.tagName || "").toLowerCase();
      return t === "colab-run-button" || el.id === "runtime-menu-button" || t === "colab-cell";
    });

    if (!hasUi) {
      if (attempt < 35) {
        setTimeout(() => tryStartNotebook(attempt + 1), 1000);
      }
      return;
    }

    triggered = true;
    clearHashTag();
    setTimeout(() => {
      executeRunAllSequence();
      for (const delayMs of [1200, 2500, 4500, 7000]) {
        setTimeout(clickConfirmIfPresent, delayMs);
      }
      chrome.runtime.sendMessage({ type: "COLAB_AUTOSTART_TRIGGERED", url: window.location.href }, () => {
        void chrome.runtime.lastError;
      });
    }, 800);
  }

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg && msg.type === "TRIGGER_COLAB_RUN_ALL") {
      triggered = false;
      tryStartNotebook(0);
      sendResponse({ ok: true });
      return true;
    }
  });

  if (window.location.hash && window.location.hash.includes("yt_studio_autostart=1")) {
    tryStartNotebook(0);
  }
})();
