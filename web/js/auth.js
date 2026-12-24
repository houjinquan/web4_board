/** Account session, JWT restore, and auth modal (login / register / forgot / reset). */
import { TOKEN_KEY, appState, hub } from "./state.js";
import { t, authHeaders, tooltipTitle } from "./core.js";

let authMenuOutsideBound = false;

export function userInitial(email) {
  const local = String(email || "?").split("@")[0];
  const ch = [...local].find((c) => /[a-zA-Z0-9\u4e00-\u9fff]/.test(c));
  return (ch || "?").toUpperCase();
}

export function bindAuthMenuOutsideClose() {
  if (authMenuOutsideBound) return;
  authMenuOutsideBound = true;
  document.addEventListener("click", (e) => {
    const root = document.getElementById("auth-account");
    const menu = document.getElementById("auth-menu");
    const btn = document.getElementById("auth-user-btn");
    if (!menu || menu.hidden) return;
    if (root && root.contains(e.target)) return;
    menu.hidden = true;
    if (btn) btn.setAttribute("aria-expanded", "false");
  });
}

export function renderAccount() {
  const el = document.getElementById("auth-account");
  if (!el) return;
  if (!appState.currentUser) {
    el.innerHTML = `<button type="button" class="auth-btn" id="auth-open-login">${t("auth.login")}</button>`;
    document.getElementById("auth-open-login").onclick = () => openAuthModal("login");
    return;
  }
  const email = appState.currentUser.email || "";
  const initial = userInitial(email);
  el.innerHTML = `
    <button type="button" class="auth-avatar-btn" id="auth-user-btn" aria-label="${email}"${tooltipTitle(email)} aria-expanded="false" aria-haspopup="true">
      <span class="auth-avatar" aria-hidden="true">${initial}</span>
    </button>
    <div class="auth-dropdown" id="auth-menu" hidden>
      <div class="auth-dropdown-email">${email}</div>
      <button type="button" id="auth-logout">${t("auth.logout")}</button>
    </div>`;
  const btn = document.getElementById("auth-user-btn");
  const menu = document.getElementById("auth-menu");
  btn.onclick = () => {
    menu.hidden = !menu.hidden;
    btn.setAttribute("aria-expanded", menu.hidden ? "false" : "true");
  };
  document.getElementById("auth-logout").onclick = () => {
    localStorage.removeItem(TOKEN_KEY);
    appState.currentUser = null;
    hub.render();
  };
  bindAuthMenuOutsideClose();
}

export function setAuthError(msg) {
  const el = document.getElementById("auth-error");
  if (!msg) {
    el.hidden = true;
    el.textContent = "";
    return;
  }
  el.hidden = false;
  el.textContent = msg;
}

export function setAuthMsg(msg) {
  const el = document.getElementById("auth-msg");
  if (!msg) {
    el.hidden = true;
    el.textContent = "";
    return;
  }
  el.hidden = false;
  el.textContent = msg;
}

export function openAuthModal(mode) {
  /** 打开登录弹层；mode: login | register | forgot | reset。 */
  appState.authMode = mode;
  const modal = document.getElementById("auth-modal");
  modal.hidden = false;
  setAuthError("");
  setAuthMsg("");
  const titleKey = {
    login: "auth.login",
    register: "auth.register",
    forgot: "auth.forgot",
    reset: "auth.reset",
  }[mode];
  document.getElementById("auth-title").textContent = t(titleKey);
  document.getElementById("auth-email-label").textContent = t("auth.email");
  document.getElementById("auth-password-label").textContent = mode === "reset"
    ? t("auth.newPassword")
    : t("auth.password");
  document.getElementById("auth-token-label").textContent = t("auth.token");
  document.getElementById("auth-submit").textContent = t("auth.submit");
  document.getElementById("auth-to-register").textContent = t("auth.register");
  document.getElementById("auth-to-login").textContent = t("auth.login");
  document.getElementById("auth-to-forgot").textContent = t("auth.forgot");
  document.getElementById("auth-to-register").hidden = mode === "register";
  document.getElementById("auth-to-login").hidden = mode === "login";
  document.getElementById("auth-to-forgot").hidden = mode === "forgot";
  document.getElementById("auth-token-row").hidden = mode !== "reset";
  document.getElementById("auth-password-row").hidden = mode === "forgot";
  document.getElementById("auth-password").required = mode !== "forgot";
  document.getElementById("auth-token").required = mode === "reset";
  if (mode !== "reset") document.getElementById("auth-token").value = "";
  if (mode !== "reset") document.getElementById("auth-password").value = "";
}

export function closeAuthModal() {
  document.getElementById("auth-modal").hidden = true;
}

export async function submitAuth(event) {
  /** 登录 / 注册 / 忘记密码 / 重置密码。 */
  event.preventDefault();
  setAuthError("");
  setAuthMsg("");
  const email = document.getElementById("auth-email").value.trim();
  const password = document.getElementById("auth-password").value;
  const token = document.getElementById("auth-token").value.trim();
  try {
    if (appState.authMode === "forgot") {
      const res = await fetch("/api/auth/forgot", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        setAuthError(body.detail || t("auth.error"));
        return;
      }
      if (body.reset_token) {
        document.getElementById("auth-token").value = body.reset_token;
        openAuthModal("reset");
        setAuthMsg(t("auth.resetTokenHint"));
      } else {
        setAuthMsg(t("auth.forgotNoMail"));
      }
      return;
    }
    if (appState.authMode === "reset") {
      const res = await fetch("/api/auth/reset", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, token, password }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        setAuthError(typeof body.detail === "string" ? body.detail : t("auth.error"));
        return;
      }
      localStorage.removeItem(TOKEN_KEY);
      appState.currentUser = null;
      openAuthModal("login");
      setAuthMsg(t("auth.resetOk"));
      return;
    }
    const path = appState.authMode === "register" ? "/api/auth/register" : "/api/auth/login";
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) {
      const detail = body.detail;
      setAuthError(typeof detail === "string" ? detail : t("auth.error"));
      return;
    }
    localStorage.setItem(TOKEN_KEY, body.token);
    appState.currentUser = body.user;
    closeAuthModal();
    hub.render();
  } catch (err) {
    setAuthError(t("auth.error"));
  }
}

export async function restoreSession() {
  /** 用 localStorage 中的 JWT 调 /api/auth/me。 */
  const token = localStorage.getItem(TOKEN_KEY);
  if (!token) {
    appState.currentUser = null;
    return;
  }
  const res = await fetch("/api/auth/me", { headers: authHeaders(), cache: "no-store" });
  if (!res.ok) {
    localStorage.removeItem(TOKEN_KEY);
    appState.currentUser = null;
    return;
  }
  appState.currentUser = await res.json();
}

export function bindAuthModal() {
  document.getElementById("auth-close").onclick = closeAuthModal;
  document.getElementById("auth-to-register").onclick = () => openAuthModal("register");
  document.getElementById("auth-to-login").onclick = () => openAuthModal("login");
  document.getElementById("auth-to-forgot").onclick = () => openAuthModal("forgot");
  document.getElementById("auth-form").onsubmit = submitAuth;
  document.getElementById("auth-modal").addEventListener("click", (e) => {
    if (e.target.id === "auth-modal") closeAuthModal();
  });
}
