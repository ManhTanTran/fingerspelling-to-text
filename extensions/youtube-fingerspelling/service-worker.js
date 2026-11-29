const OFFSCREEN_PATH = "offscreen.html";
const SESSION_KEY = "youtubeFingerspellingCaptureTabId";
const INVOKED_TAB_KEY = "youtubeFingerspellingInvokedTabId";

void chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: false });

chrome.runtime.onInstalled.addListener(() => {
  void chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: false });
});

// Open the panel from an explicit action click so tabCapture is invoked for this tab.
chrome.action.onClicked.addListener((tab) => {
  if (!Number.isInteger(tab.id)) return;
  void chrome.storage.session.set({ [INVOKED_TAB_KEY]: tab.id });
  void chrome.sidePanel.open({ tabId: tab.id }).catch(() => undefined);
});

function isSupportedVideoUrl(value) {
  try {
    const url = new URL(value);
    const supportedHost = ["www.youtube.com", "m.youtube.com", "youtube.com"].includes(url.hostname);
    return url.protocol === "https:" && supportedHost &&
      (url.pathname === "/watch" || url.pathname.startsWith("/shorts/"));
  } catch {
    return false;
  }
}

async function ensureOffscreenDocument() {
  const url = chrome.runtime.getURL(OFFSCREEN_PATH);
  const contexts = await chrome.runtime.getContexts({
    contextTypes: ["OFFSCREEN_DOCUMENT"],
    documentUrls: [url],
  });
  if (contexts.length > 0) return;

  await chrome.offscreen.createDocument({
    url: OFFSCREEN_PATH,
    reasons: ["USER_MEDIA"],
    justification: "Giữ luồng video YouTube trong bộ nhớ để tự nhận dạng các cửa sổ fingerspelling liên tiếp.",
  });
}

async function handleStart(message) {
  if (!Number.isInteger(message.tabId) || typeof message.tabUrl !== "string" ||
      typeof message.streamId !== "string" || !message.streamId) {
    throw new Error("Không xác định được tab YouTube hoặc luồng video.");
  }
  if (!isSupportedVideoUrl(message.tabUrl)) {
    throw new Error("Extension chỉ hoạt động trên trang xem video YouTube.");
  }

  const active = await chrome.storage.session.get(SESSION_KEY);
  if (Number.isInteger(active[SESSION_KEY])) {
    throw new Error("Một phiên capture khác đang chạy. Hãy dừng phiên đó trước.");
  }

  await ensureOffscreenDocument();
  const response = await chrome.runtime.sendMessage({
    target: "offscreen",
    type: "CAPTURE_START",
    tabId: message.tabId,
    streamId: message.streamId,
    model: message.model,
  });
  if (!response?.ok) throw new Error(response?.message || "Không thể bắt đầu capture.");

  await chrome.storage.session.set({ [SESSION_KEY]: message.tabId });
  return { ok: true };
}

async function handleStop(tabId = null) {
  const stored = await chrome.storage.session.get(SESSION_KEY);
  const activeTabId = stored[SESSION_KEY];
  if (!Number.isInteger(activeTabId) || (tabId !== null && tabId !== activeTabId)) {
    return { ok: true };
  }

  try {
    await chrome.runtime.sendMessage({
      target: "offscreen",
      type: "CAPTURE_STOP",
      discardPending: true,
    });
  } catch {
    // The offscreen page may already have closed with the tab.
  }
  await chrome.storage.session.remove(SESSION_KEY);

  const offscreenUrl = chrome.runtime.getURL(OFFSCREEN_PATH);
  const contexts = await chrome.runtime.getContexts({
    contextTypes: ["OFFSCREEN_DOCUMENT"],
    documentUrls: [offscreenUrl],
  });
  if (contexts.length > 0) await chrome.offscreen.closeDocument();
  return { ok: true };
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (sender.url === chrome.runtime.getURL(OFFSCREEN_PATH) &&
      message?.target === "sidepanel" && message.type === "CAPTURE_STATE" &&
      ["stopped", "error"].includes(message.state) && Number.isInteger(message.tabId)) {
    void chrome.storage.session.get(SESSION_KEY).then((stored) => {
      if (stored[SESSION_KEY] === message.tabId) {
        return chrome.storage.session.remove(SESSION_KEY);
      }
      return undefined;
    });
  }
  if (message?.target !== "service-worker") return undefined;

  const action = (async () => {
    switch (message.type) {
      case "START_CAPTURE":
        return handleStart(message);
      case "GET_CAPTURE_STATUS": {
        const stored = await chrome.storage.session.get(SESSION_KEY);
        const tabId = stored[SESSION_KEY];
        if (!Number.isInteger(tabId)) return { ok: true, active: false };
        const offscreenUrl = chrome.runtime.getURL(OFFSCREEN_PATH);
        const contexts = await chrome.runtime.getContexts({
          contextTypes: ["OFFSCREEN_DOCUMENT"],
          documentUrls: [offscreenUrl],
        });
        if (contexts.length === 0) {
          await chrome.storage.session.remove(SESSION_KEY);
          return { ok: true, active: false };
        }
        const status = await chrome.runtime.sendMessage({
          target: "offscreen",
          type: "CAPTURE_STATUS",
        });
        if (!status?.active) {
          await chrome.storage.session.remove(SESSION_KEY);
          return { ok: true, active: false };
        }
        return { ok: true, ...status, tabId };
      }
      case "STOP_CAPTURE":
        return handleStop(message.tabId ?? null);
      default:
        throw new Error("Lệnh extension không được hỗ trợ.");
    }
  })();

  action.then(sendResponse).catch((error) => {
    sendResponse({ ok: false, message: error instanceof Error ? error.message : "Có lỗi trong extension." });
  });
  return true;
});

chrome.tabs.onRemoved.addListener((tabId) => {
  void chrome.storage.session.get(INVOKED_TAB_KEY).then((stored) => {
    if (stored[INVOKED_TAB_KEY] === tabId) return chrome.storage.session.remove(INVOKED_TAB_KEY);
    return undefined;
  });
  void handleStop(tabId);
});

chrome.tabs.onActivated.addListener(async ({ tabId }) => {
  const stored = await chrome.storage.session.get(SESSION_KEY);
  if (Number.isInteger(stored[SESSION_KEY]) && stored[SESSION_KEY] !== tabId) {
    await handleStop(stored[SESSION_KEY]);
  }
});

chrome.tabs.onUpdated.addListener((tabId, changeInfo) => {
  if (changeInfo.status !== "loading") return;
  void handleStop(tabId);
});
