/* background.js — Service Worker */

let instagramSchedulePollRunning = false;

async function pollDueInstagramSchedule() {
  if (instagramSchedulePollRunning) return;
  instagramSchedulePollRunning = true;
  let claimedSchedule = null;
  try {
    const saved = await chrome.storage.local.get(["apiUrl", "instagram_active_schedule"]);
    const active = saved.instagram_active_schedule;
    if (active && Date.now() - active.claimedAt < 2 * 60 * 60 * 1000) return;
    if (active) await chrome.storage.local.remove("instagram_active_schedule");

    const apiUrl = (saved.apiUrl || "http://127.0.0.1:8000").replace(/\/$/, "");
    const response = await fetch(`${apiUrl}/api/instagram/schedules/claim`, { method: "POST" });
    if (!response.ok) throw new Error(`Plan kuyruğu alınamadı (HTTP ${response.status})`);
    const { schedule } = await response.json();
    if (!schedule) return;
    claimedSchedule = schedule;

    await chrome.storage.local.set({
      instagram_active_schedule: { ...schedule, claimedAt: Date.now() }
    });
    const matchingTabs = await chrome.tabs.query({ url: "https://www.instagram.com/*" });
    const tab = matchingTabs[0] || await chrome.tabs.create({
      url: "https://www.instagram.com/",
      active: true
    });
    if (matchingTabs.length) {
      await chrome.tabs.update(tab.id, { active: true });
    } else {
      await waitForInstagramTab(tab.id, schedule, 0);
      return;
    }
    setTimeout(() => sendInstagramSchedule(tab.id, schedule, 0), 500);
  } catch (error) {
    console.error("[YT-OTO] Instagram zamanlayıcı hatası:", error);
    if (claimedSchedule) {
      reportInstagramScheduleResult(
        claimedSchedule.id,
        false,
        error.message || "Instagram zamanlayıcısı sekmeyi hazırlayamadı."
      );
    }
  } finally {
    instagramSchedulePollRunning = false;
  }
}

function waitForInstagramTab(tabId, schedule, attempts) {
  if (attempts > 40) {
    reportInstagramScheduleResult(schedule.id, false, "Instagram sekmesi yüklenemedi.");
    return;
  }
  chrome.tabs.get(tabId, tab => {
    if (chrome.runtime.lastError || !tab) {
      reportInstagramScheduleResult(schedule.id, false, "Instagram sekmesi bulunamadı.");
      return;
    }
    if (tab.status === "complete") {
      sendInstagramSchedule(tabId, schedule, 0);
    } else {
      setTimeout(() => waitForInstagramTab(tabId, schedule, attempts + 1), 500);
    }
  });
}

function sendInstagramSchedule(tabId, schedule, attempts) {
  chrome.tabs.sendMessage(tabId, { type: "RUN_INSTAGRAM_SCHEDULE", schedule }, response => {
    if (chrome.runtime.lastError) {
      if (attempts < 5) {
        setTimeout(() => sendInstagramSchedule(tabId, schedule, attempts + 1), 1500);
      } else {
        reportInstagramScheduleResult(schedule.id, false, "Instagram eklenti betiğine ulaşılamadı; sayfayı yenileyip planı tekrar deneyin.");
      }
      return;
    }
    if (response?.ok === false) {
      reportInstagramScheduleResult(schedule.id, false, response.error || "Instagram yüklemesi başlatılamadı.");
    }
  });
}

async function reportInstagramScheduleResult(scheduleId, success, error = "", uncertain = false) {
  try {
    const { apiUrl = "http://127.0.0.1:8000" } = await chrome.storage.local.get("apiUrl");
    const response = await fetch(`${apiUrl.replace(/\/$/, "")}/api/instagram/schedules/${encodeURIComponent(scheduleId)}/result`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ success, error, uncertain })
    });
    if (!response.ok) throw new Error(`Plan sonucu kaydedilemedi (HTTP ${response.status})`);
    await chrome.storage.local.remove("instagram_active_schedule");
    pollDueInstagramSchedule();
  } catch (reportError) {
    console.error("[YT-OTO] Instagram sonucu kaydedilemedi:", reportError);
  }
}

async function ensureColabWorkerAwake(forceOpen = false) {
  const cfg = await chrome.storage.local.get([
    "oracleBrokerUrl",
    "oracleBrokerToken",
    "colabNotebookUrl",
    "autoWakeColab",
    "lastColabWakeAt",
  ]);
  const brokerUrl = String(cfg.oracleBrokerUrl || "").trim().replace(/\/$/, "");
  const token = String(cfg.oracleBrokerToken || "").trim();
  const notebookUrl = String(cfg.colabNotebookUrl || "").trim();
  if (!brokerUrl || !token || !notebookUrl || cfg.autoWakeColab === false) {
    return { woke: false, reason: "config_missing_or_disabled" };
  }

  try {
    const res = await fetch(`${brokerUrl}/api/gpu-broker/health`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) return { woke: false, reason: `http_${res.status}` };
    const health = await res.json();
    if (!forceOpen && Number(health.queued_count || 0) <= 0) {
      return { woke: false, reason: "queue_empty" };
    }
    if (health.worker_online) {
      return { woke: false, reason: "worker_already_online" };
    }

    const existingTabs = await chrome.tabs.query({ url: "https://colab.research.google.com/*" });
    const baseNotebook = notebookUrl.split("#")[0];
    const openTab = existingTabs.find((t) => (t.url || "").startsWith(baseNotebook));

    const now = Date.now();
    if (!forceOpen && cfg.lastColabWakeAt && now - cfg.lastColabWakeAt < 180_000) {
      return { woke: false, reason: openTab ? "tab_already_open_throttled" : "throttled" };
    }

    await chrome.storage.local.set({ lastColabWakeAt: now });
    const wakeUrl = `${baseNotebook}#yt_studio_autostart=1`;

    if (openTab) {
      await chrome.tabs.update(openTab.id, { active: true });
      let sent = await new Promise((resolve) => {
        chrome.tabs.sendMessage(openTab.id, { type: "TRIGGER_COLAB_RUN_ALL" }, (resp) => {
          resolve(!chrome.runtime.lastError && Boolean(resp?.ok));
        });
      });
      if (!sent && chrome.scripting?.executeScript) {
        await chrome.scripting.executeScript({
          target: { tabId: openTab.id },
          files: ["colab_autostart.js"],
        }).catch(() => {});
        sent = await new Promise((resolve) => {
          chrome.tabs.sendMessage(openTab.id, { type: "TRIGGER_COLAB_RUN_ALL" }, (resp) => {
            resolve(!chrome.runtime.lastError && Boolean(resp?.ok));
          });
        });
      }
      if (!sent) {
        await chrome.tabs.update(openTab.id, { url: wakeUrl, active: true });
      }
      console.log("[YT-OTO] ⚡ Açık Colab Pro sekmesine Run All sinyali gönderildi.");
      return { woke: true, mode: "existing_tab" };
    }

    await chrome.tabs.create({ url: wakeUrl, active: false });
    console.log("[YT-OTO] ⚡ Kuyrukta iş algılandı; Colab Pro Worker otomatik uyandırıldı.");
    return { woke: true, mode: "new_tab" };
  } catch (err) {
    return { woke: false, reason: err.message };
  }
}

chrome.alarms.onAlarm.addListener(alarm => {
  if (alarm.name === "instagram-schedule-poll") pollDueInstagramSchedule();
  if (alarm.name === "colab-queue-watch") ensureColabWorkerAwake(false);
});

chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create("instagram-schedule-poll", { periodInMinutes: 1 });
  chrome.alarms.create("colab-queue-watch", { periodInMinutes: 1 });
});

chrome.runtime.onStartup.addListener(() => {
  chrome.alarms.create("instagram-schedule-poll", { periodInMinutes: 1 });
  chrome.alarms.create("colab-queue-watch", { periodInMinutes: 1 });
  pollDueInstagramSchedule();
  ensureColabWorkerAwake(false);
});

// Popup veya Content Script'ten gelen mesajları dinle
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.type === "GET_LATEST_ZIP_DOWNLOAD") {
    chrome.downloads.search({ orderBy: ["-startTime"], limit: 15 }, (items) => {
      const zipItem = (items || []).find(
        (it) => it && it.state === "complete" && String(it.filename || "").toLowerCase().endsWith(".zip")
      );
      sendResponse({
        ok: true,
        item: zipItem ? { filename: zipItem.filename, url: zipItem.url, endTime: zipItem.endTime || "" } : null
      });
    });
    return true;
  }

  if (msg.type === "ENSURE_COLAB_WORKER_AWAKE") {
    ensureColabWorkerAwake(Boolean(msg.forceOpen)).then((res) => sendResponse(res));
    return true;
  }

  if (msg.type === "BROKER_FETCH") {
    (async () => {
      try {
        const cfg = await chrome.storage.local.get(["oracleBrokerUrl", "oracleBrokerToken"]);
        const base = String(cfg.oracleBrokerUrl || "").trim().replace(/\/$/, "");
        const token = String(cfg.oracleBrokerToken || "").trim();
        if (!base || !token) throw new Error("Oracle GPU Broker URL/Token ayarlı değil.");
        const targetUrl = msg.url && /^https?:\/\//i.test(msg.url) ? msg.url : `${base}${msg.path || ""}`;
        const opts = Object.assign({}, msg.options || {});
        opts.headers = Object.assign({}, opts.headers || {}, { Authorization: `Bearer ${token}` });
        if (opts.body && !opts.headers["Content-Type"]) {
          opts.headers["Content-Type"] = "application/json";
        }
        const res = await fetch(targetUrl, opts);
        const text = await res.text();
        let data = null;
        try { data = JSON.parse(text); } catch (_) { data = text; }
        if (!res.ok) {
          sendResponse({ ok: false, error: data?.detail || `HTTP ${res.status}: ${text.slice(0, 200)}` });
          return;
        }
        sendResponse({ ok: true, data });
      } catch (err) {
        sendResponse({ ok: false, error: err.message });
      }
    })();
    return true;
  }

  if (msg.type === "BROKER_UPLOAD_ZIP") {
    (async () => {
      try {
        const cfg = await chrome.storage.local.get(["oracleBrokerUrl", "oracleBrokerToken"]);
        const base = String(cfg.oracleBrokerUrl || "").trim().replace(/\/$/, "");
        const token = String(cfg.oracleBrokerToken || "").trim();
        if (!base || !token) throw new Error("Oracle GPU Broker URL/Token ayarlı değil.");
        const b64 = String(msg.base64 || "").split(",").pop() || "";
        const binStr = atob(b64);
        const bytes = new Uint8Array(binStr.length);
        for (let i = 0; i < binStr.length; i++) bytes[i] = binStr.charCodeAt(i);
        const fd = new FormData();
        fd.append("file", new Blob([bytes], { type: "application/zip" }), msg.filename || "gemini_project.zip");
        fd.append("meta", JSON.stringify(msg.meta || {}));
        const res = await fetch(`${base}/api/gpu-broker/jobs`, {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
          body: fd,
        });
        const text = await res.text();
        let data = null;
        try { data = JSON.parse(text); } catch (_) { data = text; }
        if (!res.ok) {
          sendResponse({ ok: false, error: data?.detail || `HTTP ${res.status}: ${text.slice(0, 200)}` });
          return;
        }
        sendResponse({ ok: true, data });
      } catch (err) {
        sendResponse({ ok: false, error: err.message });
      }
    })();
    return true;
  }

  if (msg.type === "UPLOAD_ZIP_BASE64") {
    (async () => {
      try {
        const b64 = String(msg.base64 || "").split(",").pop() || "";
        const binStr = atob(b64);
        const bytes = new Uint8Array(binStr.length);
        for (let i = 0; i < binStr.length; i++) bytes[i] = binStr.charCodeAt(i);
        const fd = new FormData();
        fd.append("file", new Blob([bytes], { type: "application/zip" }), msg.filename || "gemini_project.zip");
        if (msg.channelId) fd.append("channel_id", String(msg.channelId));
        if (msg.seriesSlug) fd.append("series_slug", String(msg.seriesSlug));
        const res = await fetch(msg.url, { method: "POST", body: fd });
        const text = await res.text();
        let data = null;
        try { data = JSON.parse(text); } catch (_) { data = text; }
        if (!res.ok) {
          sendResponse({ ok: false, error: data?.detail || `HTTP ${res.status}: ${text.slice(0, 200)}` });
          return;
        }
        sendResponse({ ok: true, data });
      } catch (err) {
        sendResponse({ ok: false, error: err.message });
      }
    })();
    return true;
  }

  if (msg.type === "FETCH_API") {
    let fetchOptions = {};
    try {
      if (msg.options) {
        fetchOptions = JSON.parse(JSON.stringify(msg.options));
      }
    } catch (e) {
      fetchOptions = msg.options || {};
    }

    // İstek gövdesi (body) varsa Content-Type: application/json başlığını garanti et
    // Bu sayede FastAPI sunucusu istek gövdesini doğru okur ve 422 Unprocessable Content hatası vermez.
    if (fetchOptions.body) {
      if (!fetchOptions.headers) {
        fetchOptions.headers = {};
      }
      const hasContentType = Object.keys(fetchOptions.headers).some(k => k.toLowerCase() === "content-type");
      if (!hasContentType) {
        fetchOptions.headers["Content-Type"] = "application/json";
      }
    }

    fetch(msg.url, fetchOptions)
      .then(async (res) => {
        if (!res.ok) {
          let detailText = "";
          try {
            const rawErr = await res.text();
            if (rawErr) {
              try {
                const parsedErr = JSON.parse(rawErr);
                if (Array.isArray(parsedErr?.detail)) {
                  detailText = parsedErr.detail
                    .slice(0, 3)
                    .map((d) => `${Array.isArray(d.loc) ? d.loc.join(".") : "field"}: ${d.msg || JSON.stringify(d)}`)
                    .join(" | ");
                } else if (parsedErr?.detail) {
                  detailText = String(parsedErr.detail);
                } else {
                  detailText = rawErr.slice(0, 240);
                }
              } catch (_) {
                detailText = rawErr.slice(0, 240);
              }
            }
          } catch (_) {}
          throw new Error(detailText ? `HTTP ${res.status} (${detailText})` : `HTTP ${res.status}`);
        }
        
        const contentType = res.headers.get("content-type") || "";
        if (contentType.includes("video/") || msg.asArrayBuffer) {
          const buf = await res.arrayBuffer();
          // Convert ArrayBuffer to Base64
          const bytes = new Uint8Array(buf);
          let binary = '';
          const len = bytes.byteLength;
          const chunkSize = 8192;
          for (let i = 0; i < len; i += chunkSize) {
            binary += String.fromCharCode.apply(null, bytes.subarray(i, Math.min(i + chunkSize, len)));
          }
          const base64 = btoa(binary);
          
          // Store in chrome.storage.local to bypass 64MB messaging limit
          const storageKey = "temp_video_upload_" + Date.now();
          return new Promise((resolve, reject) => {
            chrome.storage.local.set({ [storageKey]: base64 }, () => {
              if (chrome.runtime.lastError) {
                reject(new Error(`Video geçici depoya yazılamadı: ${chrome.runtime.lastError.message}`));
                return;
              }
              resolve({ ok: true, storageKey: storageKey, isBinary: true });
            });
          });
        } else {
          const text = await res.text();
          try {
            const json = JSON.parse(text);
            return { ok: true, data: json, isJson: true };
          } catch (e) {
            return { ok: true, data: text, isJson: false };
          }
        }
      })
      .then(result => sendResponse(result))
      .catch(err => {
        console.error("[YT-OTO] Background fetch error:", err);
        sendResponse({ ok: false, error: err.message });
      });
    return true; // async yanıt için kanalı açık tut
  }

  // Büyük JSON body (base64 görseller) için özel handler
  // body string olarak ayrıca gönderilir, structuredClone sınırını aşmaz
  if (msg.type === "PRODUCE_API") {
    const fetchOptions = {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: msg.bodyStr  // string olarak gönderilir
    };
    fetch(msg.url, fetchOptions)
      .then(async (res) => {
        const text = await res.text();
        if (!res.ok) {
          return { ok: false, error: `HTTP ${res.status}: ${text.slice(0, 200)}` };
        }
        try {
          const json = JSON.parse(text);
          return { ok: true, data: json, isJson: true };
        } catch (e) {
          return { ok: true, data: text, isJson: false };
        }
      })
      .then(result => sendResponse(result))
      .catch(err => {
        console.error("[YT-OTO] Produce fetch error:", err);
        sendResponse({ ok: false, error: err.message });
      });
    return true;
  }

  if (msg.type === "GET_TABS") {
    chrome.tabs.query({ url: "https://studio.youtube.com/*" }, (tabs) => {
      sendResponse({ tabs });
    });
    return true; // async
  }

  if (msg.type === "OPEN_GROUP_TABS") {
    const payloads = msg.payloads;
    if (payloads && payloads.length > 0) {
      chrome.windows.create({
        url: `https://studio.youtube.com/?yt_oto_target=${encodeURIComponent(payloads[0].channel_id)}`,
        state: "maximized"
      }, (win) => {
        if (!win) return;
        const firstTab = win.tabs?.[0];
        if (firstTab) {
          chrome.storage.local.set({ [`yt_tab_target_${firstTab.id}`]: payloads[0].channel_id });
        }
        for (let i = 1; i < payloads.length; i++) {
          chrome.tabs.create({
            windowId: win.id,
            url: `https://studio.youtube.com/?yt_oto_target=${encodeURIComponent(payloads[i].channel_id)}`
          }, (newTab) => {
            if (newTab) {
              chrome.storage.local.set({ [`yt_tab_target_${newTab.id}`]: payloads[i].channel_id });
            }
          });
        }
      });
    }
    sendResponse({ ok: true });
    return true;
  }

  if (msg.type === "GET_TAB_TARGET") {
    const tabId = sender.tab?.id;
    if (tabId) {
      chrome.storage.local.get([`yt_tab_target_${tabId}`], (res) => {
        sendResponse({ targetId: res[`yt_tab_target_${tabId}`] || null });
      });
      return true; // async
    }
    sendResponse({ targetId: null });
    return false;
  }

  if (msg.type === "ENABLE_INSTAGRAM_SCHEDULER") {
    const apiUrl = (msg.apiUrl || "http://127.0.0.1:8000").replace(/\/$/, "");
    chrome.storage.local.set({ apiUrl }, () => {
      chrome.alarms.create("instagram-schedule-poll", { periodInMinutes: 1 });
      pollDueInstagramSchedule();
      sendResponse({ ok: true });
    });
    return true;
  }

  if (msg.type === "INSTAGRAM_SCHEDULE_FINISHED") {
    chrome.storage.local.remove("instagram_active_schedule");
    pollDueInstagramSchedule();
    sendResponse({ ok: true });
    return false;
  }

  // ── Perchance Text-to-Image Plugin API Çağrısı ─────────────────────
  if (msg.type === "GENERATE_PERCHANCE_IMAGE") {
    const prompt = msg.prompt || "";
    const isShorts = !!msg.isShorts;
    const isAvatar = !!msg.isAvatar;
    const resolution = isAvatar ? "512x512" : (isShorts ? "512x768" : "768x512");
    const negativePrompt = msg.negativePrompt || "";
    const seed = (typeof msg.seed === "number") ? msg.seed : -1;

    (async () => {
      try {
        const BASE_URL = "https://image-generation.perchance.org";

        // 1. verifyUser
        const verifyRes = await fetch(`${BASE_URL}/api/verifyUser?thread=0&__cacheBust=${Math.random()}`);
        if (!verifyRes.ok) throw new Error(`verifyUser failed (HTTP ${verifyRes.status})`);
        const verifyJson = await verifyRes.json();
        const userKey = verifyJson.userKey;
        if (!userKey) throw new Error("Perchance userKey doğrulanamadı.");

        // 2. generate
        const genUrl = `${BASE_URL}/api/generate?userKey=${userKey}&requestId=aiImageCompletion${Math.floor(Math.random() * 1e9)}&__cacheBust=${Math.random()}`;
        const genBody = {
          generatorName: "text-to-image-plugin",
          channel: "ai-text-to-image-generator",
          subChannel: "public",
          prompt: prompt,
          negativePrompt: negativePrompt,
          seed: seed,
          resolution: resolution,
          guidanceScale: 7
        };

        const genRes = await fetch(genUrl, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(genBody)
        });

        if (!genRes.ok) throw new Error(`generate failed (HTTP ${genRes.status})`);
        const genData = await genRes.json();

        let downloadPath = genData.imageDownloadUrl;
        if (!downloadPath && genData.imageId) {
          downloadPath = `/api/downloadTemporaryImageViaProxy?imageId=${genData.imageId}`;
        }
        if (!downloadPath) throw new Error("Görsel indirme URL'si alınamadı.");

        const fullImgUrl = downloadPath.startsWith("http") ? downloadPath : (BASE_URL + downloadPath);

        // 3. download image
        const imgRes = await fetch(fullImgUrl);
        if (!imgRes.ok) throw new Error(`Görsel indirme hatası (HTTP ${imgRes.status})`);
        const buf = await imgRes.arrayBuffer();

        // Convert ArrayBuffer to Base64 safely
        const bytes = new Uint8Array(buf);
        const len = bytes.byteLength;
        const chunkSize = 8192;
        let binary = '';
        for (let i = 0; i < len; i += chunkSize) {
          binary += String.fromCharCode.apply(null, bytes.subarray(i, Math.min(i + chunkSize, len)));
        }
        const base64Data = `data:image/jpeg;base64,${btoa(binary)}`;
        sendResponse({ ok: true, base64: base64Data, resolution: resolution });
      } catch (err) {
        console.error("[YT-OTO] Perchance API Hatası:", err);
        sendResponse({ ok: false, error: err.message });
      }
    })();
    return true; // async
  }
});

// Studio sekmesi açıldığında / yenilendiğinde pending payload'u gönder
chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (changeInfo.status !== "complete") return;
  if (tab.url && tab.url.includes("instagram.com")) {
    chrome.storage.local.get(["instagram_active_schedule"], result => {
      if (result.instagram_active_schedule?.id) sendInstagramSchedule(tabId, result.instagram_active_schedule, 0);
    });
    return;
  }
  if (!tab.url || !tab.url.includes("studio.youtube.com")) return;

  chrome.storage.local.get(["yt_studio_pending"], (result) => {
    if (!result.yt_studio_pending) return;
    const payload = result.yt_studio_pending;

    // Timeout: 600 saniye (10 dakika) — hesap geçişi + yükleme süreci için yeterli
    if (Date.now() - (payload.timestamp || 0) > 600_000) {
      console.warn("[YT-OTO] Bekleyen yükleme süresi dolmuş (10dk), temizleniyor.");
      chrome.storage.local.remove(["yt_studio_pending"]);
      return;
    }

    // Content script'e START_AUTO_UPLOAD gönder (startAutoUpload() pipeline'ını tetikler)
    // initStudioAutoUpload zaten storage'dan okumuş olabilir, bu mesaj
    // "Studio sekmesi zaten açıkken yeni yükleme" senaryosunu kapatır.
    function sendStartUpload(retryCount) {
      chrome.tabs.sendMessage(tabId, { type: "START_AUTO_UPLOAD", payload }, (response) => {
        if (chrome.runtime.lastError) {
          if (retryCount < 3) {
            const delay = (retryCount + 1) * 1500;
            console.warn(`[YT-OTO] Content script henüz hazır değil, ${delay}ms sonra tekrar deneniyor (${retryCount + 1}/3)`);
            setTimeout(() => sendStartUpload(retryCount + 1), delay);
          } else {
            console.warn("[YT-OTO] START_AUTO_UPLOAD gönderilemedi (content script yok), initStudioAutoUpload storage'dan okuyacak.");
          }
        } else {
          console.log("[YT-OTO] ✅ START_AUTO_UPLOAD başarıyla gönderildi.");
          // Mesaj başarıyla alındı, storage'dan sil ki döngüye girmesin
          chrome.storage.local.remove(["yt_studio_pending"]);
        }
      });
    }

    // İlk denemeden önce kısa bir gecikme (DOM hazır olsun)
    setTimeout(() => sendStartUpload(0), 1500);
  });
});

chrome.downloads.onChanged.addListener((delta) => {
  if (!delta || !delta.state || delta.state.current !== "complete") return;
  chrome.downloads.search({ id: delta.id }, (items) => {
    const item = items && items[0];
    if (!item || !String(item.filename || "").toLowerCase().endsWith(".zip")) return;
    const payload = {
      id: item.id,
      filename: item.filename,
      url: item.url || "",
      completedAt: Date.now()
    };
    chrome.storage.local.set({ lastGeminiZipDownload: payload });
    chrome.tabs.query({ url: "https://gemini.google.com/*" }, (tabs) => {
      for (const t of tabs || []) {
        chrome.tabs.sendMessage(t.id, { type: "GEMINI_ZIP_DOWNLOADED", ...payload }, () => {
          void chrome.runtime.lastError;
        });
      }
    });
  });
});

console.log("[YT-OTO] Background service worker başlatıldı.");
