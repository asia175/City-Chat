"use strict";

(() => {
  /* ------------------------------------------------------------------ */
  /* Setup                                                                */
  /* ------------------------------------------------------------------ */

  const KEYS = {
    theme: "citycot.theme",
    lang: "citycot.lang",
    session: "citycot.session",
    collapsed: "citycot.sidebarCollapsed",
  };
  const MOBILE_QUERY = window.matchMedia("(max-width: 860px)");
  const DAY_MS = 24 * 60 * 60 * 1000;
  const LOGO_SRC = "/static/images/university-logo.png";


  const $ = (id) => document.getElementById(id);
  const root = document.documentElement;

  const els = {
    loginScreen: $("loginScreen"),
    loginForm: $("loginForm"),
    loginEmail: $("loginEmail"),
    loginPassword: $("loginPassword"),
    loginError: $("loginError"),
    signupForm: $("signupForm"),
    signupName: $("signupName"),
    signupEmail: $("signupEmail"),
    signupPassword: $("signupPassword"),
    signupConfirm: $("signupConfirm"),
    signupError: $("signupError"),
    togglePassword: $("togglePassword"),
    loginThemeToggle: $("loginThemeToggle"),
    appShell: $("appShell"),
    sidebar: $("sidebar"),
    sidebarToggle: $("sidebarToggle"),
    sidebarBackdrop: $("sidebarBackdrop"),
    mobileMenu: $("mobileMenu"),
    newChatBtn: $("newChatBtn"),
    topNewChat: $("topNewChat"),
    historyList: $("historyList"),
    historyState: $("historyState"),
    profileWrap: $("profileWrap"),
    profileBtn: $("profileBtn"),
    profileMenu: $("profileMenu"),
    pageTitle: $("pageTitle"),
    conversationTitle: $("conversationTitle"),
    chatScroll: $("chatScroll"),
    chatContent: $("chatContent"),
    messageForm: $("messageForm"),
    messageInput: $("messageInput"),
    sendButton: $("sendButton"),
    settingsModal: $("settingsModal"),
    confirmModal: $("confirmModal"),
    confirmBody: $("confirmBody"),
    confirmOk: $("confirmOk"),
    confirmCancel: $("confirmCancel"),
    toast: $("toast"),
  };

  const views = {
    home: $("homeView"),
    chat: $("chatView"),
    information: $("informationView"),
    faqs: $("faqsView"),
    contact: $("contactView"),
  };

  const safeStorage = {
    get(key) {
      try { return window.localStorage.getItem(key); } catch (e) { return null; }
    },
    set(key, value) {
      try { window.localStorage.setItem(key, value); } catch (e) { /* storage unavailable */ }
    },
    remove(key) {
      try { window.localStorage.removeItem(key); } catch (e) { /* storage unavailable */ }
    },
  };

  const state = {
    lang: root.getAttribute("lang") === "so" ? "so" : "en",
    theme: root.getAttribute("data-theme") === "dark" ? "dark" : "light",
    user: null,
    view: "home",
    conversations: [],
    historyStatus: "idle", // idle | loading | ready | error
    activeId: null,
    sending: false,
    viewToken: 0, // changes whenever the visible conversation changes
    collapsed: safeStorage.get(KEYS.collapsed) === "1",
  };

  /* ------------------------------------------------------------------ */
  /* Translation                                                          */
  /* ------------------------------------------------------------------ */

  function t(key, vars) {
    const dict = window.I18N[state.lang] || window.I18N.en;
    let text = key in dict ? dict[key] : window.I18N.en[key];
    if (text === undefined) return key;
    if (vars) text = text.replace(/\{(\w+)\}/g, (m, name) => (name in vars ? String(vars[name]) : m));
    return text;
  }

  function applyTranslations() {
    root.setAttribute("lang", state.lang);
    document.title = t("app.title");
    document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => { el.placeholder = t(el.dataset.i18nPlaceholder); });
    document.querySelectorAll("[data-i18n-aria]").forEach((el) => { el.setAttribute("aria-label", t(el.dataset.i18nAria)); });
    document.querySelectorAll("[data-i18n-title]").forEach((el) => { el.title = t(el.dataset.i18nTitle); });

    updateSidebarToggleLabels();
    updatePasswordToggleLabel();
    updatePreferenceIndicators();
    updatePageTitle();
    renderHistory();
    updateSettingsCount();
    if (isChatEmpty()) renderWelcome();
  }

  /* ------------------------------------------------------------------ */
  /* Preferences: theme + language                                        */
  /* ------------------------------------------------------------------ */

  function setTheme(theme, announce) {
    if (theme !== "light" && theme !== "dark") return;
    const changed = theme !== state.theme;
    state.theme = theme;
    root.setAttribute("data-theme", theme);
    safeStorage.set(KEYS.theme, theme);
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "dark" ? "#16181d" : "#ffffff");
    updatePreferenceIndicators();
    if (announce && changed) showToast(t(theme === "dark" ? "toast.themeDark" : "toast.themeLight"));
  }

  function setLanguage(lang, announce) {
    if (lang !== "en" && lang !== "so") return;
    const changed = lang !== state.lang;
    state.lang = lang;
    safeStorage.set(KEYS.lang, lang);
    applyTranslations();
    if (announce && changed) showToast(t("toast.language"));
  }

  function updatePreferenceIndicators() {
    document.querySelectorAll("[data-set-theme]").forEach((el) => {
      const on = el.dataset.setTheme === state.theme;
      el.classList.toggle("selected", on);
      el.setAttribute("aria-checked", String(on));
    });
    document.querySelectorAll("[data-set-lang]").forEach((el) => {
      const on = el.dataset.setLang === state.lang;
      el.classList.toggle("selected", on);
      el.setAttribute("aria-checked", String(on));
    });
    document.querySelectorAll('[data-current="theme"]').forEach((el) => {
      el.textContent = t(state.theme === "dark" ? "theme.darkShort" : "theme.lightShort");
    });
    document.querySelectorAll('[data-current="lang"]').forEach((el) => {
      el.textContent = state.lang === "so" ? "Af-Soomaali" : "English";
    });
  }

  /* ------------------------------------------------------------------ */
  /* Helpers                                                              */
  /* ------------------------------------------------------------------ */

  function getInitials(fullName) {
    return String(fullName || "Student")
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part.charAt(0).toUpperCase())
      .join("");
  }

  function icon(name, extraClass) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "ic" + (extraClass ? " " + extraClass : ""));
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", "#i-" + name);
    svg.appendChild(use);
    return svg;
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function locale() {
    return state.lang === "so" ? "so-SO" : "en-US";
  }

  function formatTime(iso) {
    const date = iso ? new Date(iso) : new Date();
    if (Number.isNaN(date.getTime())) return "";
    const sameDay = new Date().toDateString() === date.toDateString();
    const options = sameDay
      ? { hour: "numeric", minute: "2-digit" }
      : { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" };
    try {
      return new Intl.DateTimeFormat(locale(), options).format(date);
    } catch (e) {
      return new Intl.DateTimeFormat("en-US", options).format(date);
    }
  }

  let toastTimer;
  function showToast(message) {
    els.toast.textContent = message;
    els.toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.toast.classList.remove("show"), 2800);
  }

  function isMobile() {
    return MOBILE_QUERY.matches;
  }

  class ApiError extends Error {
    constructor(message, status) {
      super(message);
      this.status = status;
    }
  }

  async function api(path, options = {}) {
    const headers = { Accept: "application/json", ...(options.headers || {}) };
    if (options.body) headers["Content-Type"] = "application/json";
    const response = await fetch(path, { ...options, headers });
    let data = null;
    try { data = await response.json(); } catch (e) { data = null; }
    if (!response.ok) {
      const error = new ApiError((data && (data.error || data.reply)) || "HTTP " + response.status, response.status);
      error.data = data;
      throw error;
    }
    return data || {};
  }

  /* ------------------------------------------------------------------ */
  /* Login / session                                                      */
  /* ------------------------------------------------------------------ */

  function fillProfile(user) {
    const initials = getInitials(user.name);
    ["profileInitials", "menuInitials", "settingsInitials"].forEach((id) => { $(id).textContent = initials; });
    ["profileName", "menuName", "settingsName"].forEach((id) => { $(id).textContent = user.name; });
    ["profileEmail", "menuEmail", "settingsEmail"].forEach((id) => { $(id).textContent = user.email; });
  }

  function updateAccountVisibility() {
    document.querySelectorAll("[data-account-only]").forEach((node) => {
      node.hidden = !state.user;
    });
    document.querySelectorAll("[data-guest-only]").forEach((node) => {
      node.hidden = !!state.user;
    });
    if (!state.user) {
      const accountTab = els.settingsModal.querySelector('[data-tab="account"]');
      if (accountTab) accountTab.hidden = true;
      const accountPanel = els.settingsModal.querySelector('[data-panel="account"]');
      if (accountPanel) accountPanel.hidden = true;
    } else {
      const accountTab = els.settingsModal.querySelector('[data-tab="account"]');
      if (accountTab) accountTab.hidden = false;
    }
  }

  function startGuest() {
    state.user = null;
    state.conversations = [];
    state.historyStatus = "idle";
    state.activeId = null;
    state.viewToken += 1;
    fillProfile({ name: t("guest.name"), email: t("guest.email") });
    $("profileInitials").textContent = "CC";
    $("menuInitials").textContent = "CC";
    $("settingsInitials").textContent = "CC";
    updateAccountVisibility();
    closeProfileMenu();
    els.loginScreen.classList.add("login-hidden");
    els.appShell.hidden = false;
    newChat(false);
    showView("home");
    renderHistory();
    updatePageTitle();
  }

  function startSession(user) {
    state.user = user;
    fillProfile(user);
    updateAccountVisibility();
    els.loginError.textContent = "";
    els.loginScreen.classList.add("login-hidden");
    els.appShell.hidden = false;
    state.conversations = [];
    newChat(false);
    showView("home");
    loadConversations();
  }

  function openAuth(signupMode) {
    closeProfileMenu();
    showSignup(!!signupMode);
    els.loginScreen.classList.remove("login-hidden");
    if (signupMode) $("signupName").focus();
    else els.loginEmail.focus();
  }

  async function restoreSession() {
    try {
      const data = await api("/api/me");
      if (data.user) { startSession(data.user); return true; }
    } catch (e) { /* continue as guest if session lookup fails */ }
    startGuest();
    return false;
  }

  function logout() {
    closeProfileMenu();
    closeModal(els.settingsModal, false);
    api("/api/logout", { method: "POST" }).catch(() => {});
    els.loginPassword.value = "";
    els.loginEmail.value = "";
    els.loginError.textContent = "";
    document.body.classList.remove("sidebar-mobile-open");
    startGuest();
    showToast(t("toast.loggedOut"));
  }

  els.loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const email = els.loginEmail.value.trim().toLowerCase();
    const password = els.loginPassword.value;
    els.loginError.textContent = "";
    try {
      const data = await api("/api/login", { method: "POST", body: JSON.stringify({ email, password }) });
      startSession(data.user);
    } catch (error) { els.loginError.textContent = error.message || t("login.error"); }
  });

  function showSignup(show) {
    els.loginForm.hidden = show;
    els.signupForm.hidden = !show;
    els.loginError.textContent = "";
    els.signupError.textContent = "";
  }

  $("signUpLink").addEventListener("click", (event) => { event.preventDefault(); showSignup(true); });
  $("signInLink").addEventListener("click", (event) => { event.preventDefault(); showSignup(false); });
  document.querySelectorAll("[data-continue-guest]").forEach((link) => {
    link.addEventListener("click", (event) => {
      event.preventDefault();
      els.loginPassword.value = "";
      els.loginEmail.value = "";
      startGuest();
    });
  });

  els.signupForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const name = els.signupName.value.trim();
    const email = els.signupEmail.value.trim().toLowerCase();
    const password = els.signupPassword.value;
    const confirm = els.signupConfirm.value;
    if (password !== confirm) { els.signupError.textContent = t("signup.passwordMismatch"); return; }
    els.signupError.textContent = "";
    try {
      const data = await api("/api/signup", { method: "POST", body: JSON.stringify({ name, email, password }) });
      els.signupForm.reset();
      startSession(data.user);
    } catch (error) { els.signupError.textContent = error.message; }
  });

  function updatePasswordToggleLabel() {
    const showing = els.loginPassword.type === "text";
    els.togglePassword.setAttribute("aria-label", t(showing ? "login.hidePassword" : "login.showPassword"));
    els.togglePassword.querySelector("use").setAttribute("href", showing ? "#i-eye-off" : "#i-eye");
  }

  els.togglePassword.addEventListener("click", () => {
    els.loginPassword.type = els.loginPassword.type === "text" ? "password" : "text";
    updatePasswordToggleLabel();
  });

  els.loginThemeToggle.addEventListener("click", () => setTheme(state.theme === "dark" ? "light" : "dark", false));


  /* ------------------------------------------------------------------ */
  /* Views                                                                */
  /* ------------------------------------------------------------------ */

  function activeConversation() {
    return state.conversations.find((c) => c.id === state.activeId) || null;
  }

  function updatePageTitle() {
    els.pageTitle.textContent = t("page." + state.view);
    const conv = state.view === "chat" ? activeConversation() : null;
    els.conversationTitle.textContent = conv ? conv.title : "";
    els.conversationTitle.hidden = !conv;
  }

  function showView(name) {
    if (!views[name]) return;
    state.view = name;
    Object.entries(views).forEach(([key, view]) => view.classList.toggle("active", key === name));
    document.querySelectorAll(".nav-item").forEach((button) => {
      const on = button.dataset.view === name;
      button.classList.toggle("active", on);
      if (on) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    });
    updatePageTitle();
    closeMobileSidebar();
    if (name === "chat") {
      scrollToBottom();
      if (!isMobile()) setTimeout(() => els.messageInput.focus(), 60);
    }
  }

  /* ------------------------------------------------------------------ */
  /* Sidebar                                                              */
  /* ------------------------------------------------------------------ */

  function updateSidebarToggleLabels() {
    const closing = isMobile() ? document.body.classList.contains("sidebar-mobile-open") : !state.collapsed;
    const label = t(closing ? "sidebar.close" : "sidebar.open");
    els.sidebarToggle.setAttribute("aria-label", label);
    els.sidebarToggle.title = label;
    els.sidebarToggle.setAttribute("aria-expanded", String(closing));
    els.mobileMenu.setAttribute("aria-expanded", String(document.body.classList.contains("sidebar-mobile-open")));
  }

  function setCollapsed(collapsed) {
    state.collapsed = collapsed;
    document.body.classList.toggle("sidebar-collapsed", collapsed);
    safeStorage.set(KEYS.collapsed, collapsed ? "1" : "0");
    closeProfileMenu();
    updateSidebarToggleLabels();
  }

  function openMobileSidebar() {
    document.body.classList.add("sidebar-mobile-open");
    updateSidebarToggleLabels();
    setTimeout(() => els.sidebarToggle.focus(), 50);
  }

  function closeMobileSidebar() {
    if (!document.body.classList.contains("sidebar-mobile-open")) return;
    document.body.classList.remove("sidebar-mobile-open");
    closeProfileMenu();
    updateSidebarToggleLabels();
  }

  els.sidebarToggle.addEventListener("click", () => {
    if (isMobile()) closeMobileSidebar();
    else setCollapsed(!state.collapsed);
  });
  els.mobileMenu.addEventListener("click", () => {
    if (isMobile()) openMobileSidebar();
    else setCollapsed(false);
  });
  els.sidebarBackdrop.addEventListener("click", closeMobileSidebar);
  MOBILE_QUERY.addEventListener("change", () => {
    document.body.classList.remove("sidebar-mobile-open");
    closeProfileMenu();
    updateSidebarToggleLabels();
  });

  /* ------------------------------------------------------------------ */
  /* Profile menu                                                         */
  /* ------------------------------------------------------------------ */

  function menuItems() {
    return Array.from(els.profileMenu.querySelectorAll(".menu-item")).filter((item) => item.offsetParent !== null);
  }

  function closeSubmenus() {
    els.profileMenu.querySelectorAll(".has-sub").forEach((button) => {
      button.setAttribute("aria-expanded", "false");
      $(button.getAttribute("aria-controls")).hidden = true;
    });
  }

  function openProfileMenu() {
    closeSubmenus();
    els.profileMenu.hidden = false;
    els.profileBtn.setAttribute("aria-expanded", "true");
    els.profileWrap.classList.add("open");
    const first = menuItems()[0];
    if (first) first.focus();
  }

  function closeProfileMenu(returnFocus) {
    if (els.profileMenu.hidden) return;
    els.profileMenu.hidden = true;
    els.profileBtn.setAttribute("aria-expanded", "false");
    els.profileWrap.classList.remove("open");
    if (returnFocus) els.profileBtn.focus();
  }

  els.profileBtn.addEventListener("click", (event) => {
    event.stopPropagation();
    if (els.profileMenu.hidden) openProfileMenu();
    else closeProfileMenu();
  });

  els.profileMenu.addEventListener("keydown", (event) => {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    const items = menuItems();
    const index = items.indexOf(document.activeElement);
    const next = event.key === "ArrowDown" ? index + 1 : index - 1;
    items[(next + items.length) % items.length].focus();
  });

  /* ------------------------------------------------------------------ */
  /* Modals: settings + confirm                                           */
  /* ------------------------------------------------------------------ */

  let lastFocus = null;

  function openModal(modal, focusTarget) {
    lastFocus = document.activeElement;
    modal.hidden = false;
    document.body.classList.add("modal-open");
    requestAnimationFrame(() => {
      modal.classList.add("visible");
      const target = focusTarget || modal.querySelector("button, [tabindex]");
      if (target) target.focus();
    });
  }

  function closeModal(modal, restoreFocus = true) {
    if (modal.hidden) return;
    modal.classList.remove("visible");
    modal.hidden = true;
    if (!document.querySelector(".modal:not([hidden])")) document.body.classList.remove("modal-open");
    if (restoreFocus && lastFocus && document.contains(lastFocus) && lastFocus.offsetParent !== null) lastFocus.focus();
  }

  function selectSettingsTab(tab) {
    els.settingsModal.querySelectorAll(".settings-tab").forEach((button) => {
      const on = button.dataset.tab === tab;
      button.classList.toggle("active", on);
      button.setAttribute("aria-selected", String(on));
    });
    els.settingsModal.querySelectorAll(".settings-panel").forEach((panel) => {
      const on = panel.dataset.panel === tab;
      panel.classList.toggle("active", on);
      panel.hidden = !on;
    });
  }

  function openSettings(tab = "general") {
    closeProfileMenu();
    selectSettingsTab(tab);
    updateSettingsCount();
    openModal(els.settingsModal, els.settingsModal.querySelector(".settings-tab.active"));
  }

  function updateSettingsCount() {
    $("settingsConvCount").textContent = t("settings.convCount", { n: state.conversations.length });
  }

  els.settingsModal.querySelectorAll(".settings-tab").forEach((button) => {
    button.addEventListener("click", () => selectSettingsTab(button.dataset.tab));
  });
  els.settingsModal.querySelectorAll("[data-close-modal]").forEach((button) => {
    button.addEventListener("click", () => closeModal(els.settingsModal));
  });

  let confirmResolver = null;

  function confirmDelete(title) {
    els.confirmBody.textContent = t("confirm.deleteBody", { title });
    openModal(els.confirmModal, els.confirmCancel);
    return new Promise((resolve) => { confirmResolver = resolve; });
  }

  function finishConfirm(result) {
    closeModal(els.confirmModal);
    if (confirmResolver) confirmResolver(result);
    confirmResolver = null;
  }

  els.confirmOk.addEventListener("click", () => finishConfirm(true));
  els.confirmCancel.addEventListener("click", () => finishConfirm(false));
  els.confirmModal.querySelector("[data-cancel-confirm]").addEventListener("click", () => finishConfirm(false));

  // Keep keyboard focus inside an open dialog.
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Tab") return;
    const modal = document.querySelector(".modal:not([hidden])");
    if (!modal) return;
    const focusable = Array.from(modal.querySelectorAll("button, input, [tabindex]:not([tabindex='-1'])"))
      .filter((node) => !node.disabled && node.offsetParent !== null);
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
  });

  /* ------------------------------------------------------------------ */
  /* Conversation history                                                 */
  /* ------------------------------------------------------------------ */

  function startOfDay(date) {
    return new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
  }

  function groupConversations(list, now = new Date()) {
    const groups = { today: [], yesterday: [], week: [], older: [] };
    const today = startOfDay(now);
    list.forEach((conv) => {
      const date = new Date(conv.updated_at || conv.created_at);
      if (Number.isNaN(date.getTime())) { groups.older.push(conv); return; }
      const days = Math.round((today - startOfDay(date)) / DAY_MS);
      if (days <= 0) groups.today.push(conv);
      else if (days === 1) groups.yesterday.push(conv);
      else if (days <= 7) groups.week.push(conv);
      else groups.older.push(conv);
    });
    return groups;
  }

  function sortConversations() {
    state.conversations.sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at)));
  }

  function upsertConversation(conv) {
    state.conversations = state.conversations.filter((c) => c.id !== conv.id);
    state.conversations.push(conv);
    sortConversations();
  }

  function renderHistory() {
    const list = els.historyList;
    list.replaceChildren();
    els.historyState.replaceChildren();

    if (state.historyStatus === "loading" && !state.conversations.length) {
      els.historyState.appendChild(el("p", "history-note", t("history.loading")));
      return;
    }
    if (state.historyStatus === "error") {
      els.historyState.appendChild(el("p", "history-note", t("history.loadError")));
      const retry = el("button", "history-retry", t("history.retry"));
      retry.type = "button";
      retry.addEventListener("click", loadConversations);
      els.historyState.appendChild(retry);
      return;
    }
    if (!state.conversations.length) {
      els.historyState.appendChild(el("p", "history-note", t("history.empty")));
      return;
    }

    const groups = groupConversations(state.conversations);
    [["today", "history.today"], ["yesterday", "history.yesterday"], ["week", "history.week"], ["older", "history.older"]]
      .forEach(([key, labelKey]) => {
        if (!groups[key].length) return;
        const group = el("div", "history-group");
        group.setAttribute("role", "group");
        const label = el("div", "history-group-label", t(labelKey));
        label.id = "history-group-" + key;
        group.setAttribute("aria-labelledby", label.id);
        group.appendChild(label);
        groups[key].forEach((conv) => group.appendChild(buildHistoryItem(conv)));
        list.appendChild(group);
      });
  }

  function buildHistoryItem(conv) {
    const title = conv.title || t("conv.untitled");
    const item = el("div", "history-item" + (conv.id === state.activeId ? " active" : ""));
    item.setAttribute("role", "listitem");

    const link = el("button", "history-link");
    link.type = "button";
    link.dataset.openId = conv.id;
    link.title = title;
    link.appendChild(el("span", "history-title", title));
    if (conv.id === state.activeId) link.setAttribute("aria-current", "true");

    const del = el("button", "history-delete");
    del.type = "button";
    del.dataset.deleteId = conv.id;
    del.title = t("history.delete");
    del.setAttribute("aria-label", t("history.delete") + ": " + title);
    del.appendChild(icon("trash"));

    item.append(link, del);
    return item;
  }

  els.historyList.addEventListener("click", (event) => {
    const del = event.target.closest("[data-delete-id]");
    if (del) { deleteConversation(del.dataset.deleteId); return; }
    const open = event.target.closest("[data-open-id]");
    if (open) openConversation(open.dataset.openId);
  });

  async function loadConversations() {
    if (!state.user) return;
    state.historyStatus = "loading";
    renderHistory();
    try {
      const data = await api("/api/conversations");
      state.conversations = Array.isArray(data.conversations) ? data.conversations : [];
      sortConversations();
      state.historyStatus = "ready";
    } catch (error) {
      console.error(error);
      state.historyStatus = "error";
    }
    renderHistory();
    updateSettingsCount();
    updatePageTitle();
  }

  async function openConversation(id) {
    closeMobileSidebar();
    if (id === state.activeId && state.view === "chat") return;
    state.viewToken += 1;
    const token = state.viewToken;
    state.activeId = id;
    renderHistory();
    showView("chat");
    delete els.chatContent.dataset.empty;
    els.chatContent.replaceChildren(el("p", "chat-loading", t("chat.loading")));

    try {
      const data = await api("/api/conversations/" + encodeURIComponent(id));
      if (token !== state.viewToken) return;
      els.chatContent.replaceChildren();
      (data.messages || []).forEach((m) => appendMessage(m.role, m.content, m.created_at, { scroll: false }));
      if (data.conversation) upsertConversation(data.conversation);
      renderHistory();
      updatePageTitle();
      scrollToBottom();
    } catch (error) {
      if (token !== state.viewToken) return;
      console.error(error);
      if (error.status === 404) state.conversations = state.conversations.filter((c) => c.id !== id);
      showToast(t("chat.loadError"));
      newChat(true);
    }
  }

  function newChat(show) {
    state.viewToken += 1;
    state.activeId = null;
    renderWelcome();
    renderHistory();
    if (show) showView("chat");
    else updatePageTitle();
    els.messageInput.value = "";
    autoResize();
  }

  async function deleteConversation(id) {
    const conv = state.conversations.find((c) => c.id === id);
    if (!conv) return;
    closeProfileMenu();
    const confirmed = await confirmDelete(conv.title || t("conv.untitled"));
    if (!confirmed) return;
    try {
      await api("/api/conversations/" + encodeURIComponent(id), { method: "DELETE" });
    } catch (error) {
      if (error.status !== 404) { // 404 = already gone, which is the goal
        console.error(error);
        showToast(t("toast.deleteFailed"));
        return;
      }
    }
    state.conversations = state.conversations.filter((c) => c.id !== id);
    if (state.activeId === id) newChat(state.view === "chat");
    renderHistory();
    updateSettingsCount();
    showToast(t("toast.deleted"));
  }

  [els.newChatBtn, els.topNewChat].forEach((button) => button.addEventListener("click", () => {
    closeMobileSidebar();
    newChat(true);
  }));

  /* ------------------------------------------------------------------ */
  /* Chat messages                                                        */
  /* ------------------------------------------------------------------ */

  function isChatEmpty() {
    return els.chatContent.dataset.empty === "1";
  }

  function scrollToBottom() {
    requestAnimationFrame(() => { els.chatScroll.scrollTop = els.chatScroll.scrollHeight; });
  }

  function isNearBottom() {
    const s = els.chatScroll;
    return s.scrollHeight - s.scrollTop - s.clientHeight < 120;
  }

  function renderWelcome() {
    const wrap = el("div", "chat-welcome");
    const logo = el("div", "welcome-logo");
    const img = document.createElement("img");
    img.src = LOGO_SRC;
    img.alt = "";
    logo.appendChild(img);
    wrap.appendChild(logo);
    wrap.appendChild(el("h2", "welcome-title", t("chat.greeting", { name: state.user ? state.user.name : "" })));
    

     

    els.chatContent.replaceChildren(wrap);
    els.chatContent.dataset.empty = "1";
  }

  function botAvatar() {
    const avatar = el("div", "bot-avatar");
    avatar.setAttribute("aria-hidden", "true");
    const img = document.createElement("img");
    img.src = LOGO_SRC;
    img.alt = "";
    avatar.appendChild(img);
    return avatar;
  }

  function appendMessage(role, text, iso, options = {}) {
    if (isChatEmpty()) {
      els.chatContent.replaceChildren();
      delete els.chatContent.dataset.empty;
    }
    const stick = options.scroll === false ? false : role === "user" || isNearBottom();
    const sender = role === "user" ? "user" : "bot";
    const row = el("div", "msg-row " + sender);
    if (sender === "bot") row.appendChild(botAvatar());

    const body = el("div", "msg-body");
    const label = el("span", "sr-only", t(sender === "user" ? "chat.you" : "chat.bot") + ": ");
    const bubble = el("div", "msg-bubble" + (options.error ? " error" : ""));
    bubble.append(label, document.createTextNode(text));
    body.appendChild(bubble);

    if (Array.isArray(options.suggestions) && options.suggestions.length) {
      const chips = el("div", "msg-suggestions");
      options.suggestions.forEach((question) => {
        const chip = el("button", "suggestion-chip", question);
        chip.type = "button";
        chip.dataset.question = question;
        chips.appendChild(chip);
      });
      body.appendChild(chips);
    }

    const meta = el("div", "msg-meta");
    const time = el("time", "", formatTime(iso));
    if (iso) time.dateTime = iso;
    meta.appendChild(time);
    if (sender === "bot" && !options.error) {
      const copy = el("button", "msg-action");
      copy.type = "button";
      copy.dataset.copy = "1";
      copy.title = t("chat.copy");
      copy.setAttribute("aria-label", t("chat.copy"));
      copy.appendChild(icon("copy"));
      meta.appendChild(copy);
    }
    body.appendChild(meta);
    row.appendChild(body);
    els.chatContent.appendChild(row);
    if (stick) scrollToBottom();
    return row;
  }

  function appendTyping() {
    if (isChatEmpty()) {
      els.chatContent.replaceChildren();
      delete els.chatContent.dataset.empty;
    }
    const row = el("div", "msg-row bot typing-row");
    row.appendChild(botAvatar());
    const bubble = el("div", "msg-bubble typing");
    bubble.setAttribute("aria-label", t("chat.thinking"));
    bubble.append(el("i"), el("i"), el("i"), el("span", "sr-only", t("chat.thinking")));
    const body = el("div", "msg-body");
    body.appendChild(bubble);
    row.appendChild(body);
    els.chatContent.appendChild(row);
    scrollToBottom();
    return row;
  }

  async function copyText(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const area = document.createElement("textarea");
        area.value = text;
        area.setAttribute("readonly", "");
        area.style.position = "fixed";
        area.style.opacity = "0";
        document.body.appendChild(area);
        area.select();
        const ok = document.execCommand("copy");
        area.remove();
        if (!ok) throw new Error("copy failed");
      }
      showToast(t("chat.copied"));
    } catch (error) {
      showToast(t("chat.copyFailed"));
    }
  }

  els.chatContent.addEventListener("click", (event) => {
    const copy = event.target.closest("[data-copy]");
    if (!copy) return;
    const bubble = copy.closest(".msg-body").querySelector(".msg-bubble");
    const clone = bubble.cloneNode(true);
    clone.querySelectorAll(".sr-only").forEach((n) => n.remove());
    copyText(clone.textContent);
  });

  async function sendMessage(rawText) {
    const message = String(rawText || "").trim();
    if (!message) {
      showToast(t("chat.emptyMessage"));
      els.messageInput.focus();
      return;
    }
    if (state.sending) return;

    if (state.view !== "chat") showView("chat");
    state.sending = true;
    updateSendState();
    const token = state.viewToken;
    const conversationId = state.activeId;

    appendMessage("user", message, new Date().toISOString());
    els.messageInput.value = "";
    autoResize();
    const typing = appendTyping();

    try {
      const response = await fetch("/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ message, lang: state.lang, conversation_id: conversationId }),
      });
      let data = null;
      try { data = await response.json(); } catch (e) { data = null; }
      typing.remove();
      if (!data || (!response.ok && !data.reply)) throw new Error("HTTP " + response.status);

      if (data.saved && data.conversation) {
        upsertConversation(data.conversation);
        if (token === state.viewToken) state.activeId = data.conversation.id;
        renderHistory();
        updateSettingsCount();
        updatePageTitle();
      } else if (response.ok && state.user) {
        showToast(t("chat.notSaved"));
      }

      if (token === state.viewToken) {
        const botMessage = Array.isArray(data.messages) ? data.messages.find((m) => m.role === "bot") : null;
        appendMessage("bot", data.reply, botMessage ? botMessage.created_at : new Date().toISOString(), {
          suggestions: data.suggestions,
        });
      }
    } catch (error) {
      console.error(error);
      typing.remove();
      if (token === state.viewToken) {
        appendMessage("bot", t("chat.connectionError"), new Date().toISOString(), { error: true });
      }
    } finally {
      state.sending = false;
      updateSendState();
      if (!isMobile() && state.view === "chat") els.messageInput.focus();
    }
  }

  /* ------------------------------------------------------------------ */
  /* Composer                                                             */
  /* ------------------------------------------------------------------ */

  function autoResize() {
    const input = els.messageInput;
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 200) + "px";
    updateSendState();
  }

  function updateSendState() {
    els.sendButton.disabled = state.sending || !els.messageInput.value.trim();
    els.messageForm.classList.toggle("busy", state.sending);
  }

  els.messageInput.addEventListener("input", autoResize);
  els.messageInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      els.messageForm.requestSubmit();
    }
  });
  els.messageForm.addEventListener("submit", (event) => {
    event.preventDefault();
    sendMessage(els.messageInput.value);
  });

  /* ------------------------------------------------------------------ */
  /* Global click + keyboard handling                                     */
  /* ------------------------------------------------------------------ */

  document.addEventListener("click", (event) => {
    const target = event.target;

    const question = target.closest("[data-q], [data-question]");
    if (question && !els.appShell.hidden) {
      const text = question.dataset.question || t("q." + question.dataset.q);
      sendMessage(text);
      return;
    }

    const themeButton = target.closest("[data-set-theme]");
    if (themeButton) { setTheme(themeButton.dataset.setTheme, !els.appShell.hidden); return; }

    const langButton = target.closest("[data-set-lang]");
    if (langButton) { setLanguage(langButton.dataset.setLang, !els.appShell.hidden); return; }

    const menuAction = target.closest("[data-menu-action]");
    if (menuAction) {
      const action = menuAction.dataset.menuAction;
      if (action === "settings") openSettings("general");
      else if (action === "logout") logout();
      else if (action === "guest-login") openAuth(false);
      else if (action === "guest-signup") openAuth(true);
      else if (action === "toggle-sub") {
        const sub = $(menuAction.getAttribute("aria-controls"));
        const opening = sub.hidden;
        closeSubmenus();
        sub.hidden = !opening;
        menuAction.setAttribute("aria-expanded", String(opening));
      }
      return;
    }

    const viewLink = target.closest("[data-view-link]");
    if (viewLink) { event.preventDefault(); showView(viewLink.dataset.viewLink); return; }

    const navItem = target.closest(".nav-item");
    if (navItem) { showView(navItem.dataset.view); return; }

    if (!target.closest("#profileWrap")) closeProfileMenu();
  });

  $("startChatBtn").addEventListener("click", () => showView("chat"));

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    if (!els.confirmModal.hidden) { finishConfirm(false); return; }
    if (!els.settingsModal.hidden) { closeModal(els.settingsModal); return; }
    if (!els.profileMenu.hidden) { closeProfileMenu(true); return; }
    if (document.body.classList.contains("sidebar-mobile-open")) { closeMobileSidebar(); els.mobileMenu.focus(); }
  });

  /* ------------------------------------------------------------------ */
  /* Start                                                                */
  /* ------------------------------------------------------------------ */

  document.body.classList.toggle("sidebar-collapsed", state.collapsed);
  setTheme(state.theme, false);
  applyTranslations();
  restoreSession();
  autoResize();
  // Enable transitions only after the first paint so the saved theme does not animate in.
  requestAnimationFrame(() => requestAnimationFrame(() => document.body.classList.remove("no-transition")));

  // Exposed for automated tests.
  window.__chatbot = { groupConversations, state };
})();
