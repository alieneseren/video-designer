/* colab_autostart.js — Google Colab Pro Worker Notebook Auto-Wake Trigger */

(function () {
  if (!window.location.hash || !window.location.hash.includes("yt_studio_autostart=1")) {
    return;
  }

  console.log("[YT-OTO] Colab Pro Worker otomatik başlatma tetiklendi...");

  let triggered = false;

  function clearHashTag() {
    try {
      const cleanUrl = window.location.href.replace(/#?yt_studio_autostart=1/g, "");
      window.history.replaceState(null, "", cleanUrl);
    } catch (_) {}
  }

  function clickConfirmIfPresent() {
    const dialogs = document.querySelectorAll("md-dialog button, mwc-dialog button, colab-dialog button, paper-button");
    for (const btn of dialogs) {
      const txt = (btn.textContent || "").trim().toLowerCase();
      if (txt.includes("run anyway") || txt.includes("yine de çalıştır") || txt.includes("continue") || txt === "ok") {
        btn.click();
        return true;
      }
    }
    return false;
  }

  function dispatchRunAllShortcut() {
    const targets = [document.body, document.documentElement, document];
    for (const t of targets) {
      try {
        t.dispatchEvent(new KeyboardEvent("keydown", { key: "F9", code: "F9", keyCode: 120, ctrlKey: true, bubbles: true, cancelable: true }));
        t.dispatchEvent(new KeyboardEvent("keydown", { key: "F9", code: "F9", keyCode: 120, metaKey: true, bubbles: true, cancelable: true }));
      } catch (_) {}
    }
  }

  function tryStartNotebook(attempt) {
    if (triggered) return;
    const readyEl =
      document.querySelector("colab-run-button") ||
      document.querySelector("#runtime-menu-button") ||
      document.querySelector(".notebook-cell-list");

    if (!readyEl) {
      if (attempt < 35) {
        setTimeout(() => tryStartNotebook(attempt + 1), 1000);
      }
      return;
    }

    triggered = true;
    clearHashTag();
    setTimeout(() => {
      dispatchRunAllShortcut();
      // Fallback: open Runtime menu and click Run all
      setTimeout(() => {
        clickConfirmIfPresent();
        const runtimeBtn = document.querySelector("#runtime-menu-button, [command='runall']");
        if (runtimeBtn && !document.querySelector("colab-run-button[running]")) {
          const cmdRunAll = document.querySelector("[command='runall'], mwc-list-item[command='runall']");
          if (cmdRunAll) {
            cmdRunAll.click();
          }
        }
        setTimeout(clickConfirmIfPresent, 1500);
        setTimeout(clickConfirmIfPresent, 3500);
      }, 1200);

      chrome.runtime.sendMessage({ type: "COLAB_AUTOSTART_TRIGGERED", url: window.location.href }, () => {
        void chrome.runtime.lastError;
      });
    }, 1500);
  }

  tryStartNotebook(0);
})();
