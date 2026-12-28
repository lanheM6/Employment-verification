// ============================================================
// 就业信息审核平台 - 前端脚本（script.js）
// 阶段 9：错误处理与交互体验优化
//
// 本次相对阶段 7 的关键进化：
//   1. 统一请求封装 api()：一处处理令牌、401 过期、错误解析、网络异常
//   2. Toast 替代 alert()：非阻塞、可分类、自动消失
//   3. esc() 做 HTML 转义：堵住 innerHTML 拼接带来的 XSS 注入漏洞
//   4. 补全「读取剪贴板」与企业库搜索两个原本没有绑定的功能
// ============================================================

// 后端地址：
//   开发环境 —— 前端跑在 5500 端口（python -m http.server），后端跑在 8000 端口，
//              两者"不同源"，必须写绝对地址 http://127.0.0.1:8000。
//   生产环境 —— Nginx 把前端页面和 /api 接口放在"同一个域名"下（同源），
//              前端只需用相对路径 /api/...，Nginx 会自动把 /api 转发给后端。
const API_BASE = (location.port === "5500") ? "http://127.0.0.1:8000" : "";

// ---------- 一、找到页面元素 ----------
const inputBox = document.getElementById("paste-input");
const identifyBtn = document.getElementById("identify-btn");
const clipboardBtn = document.getElementById("clipboard-btn");
const previewBody = document.getElementById("preview-body");
const libraryBody = document.getElementById("library-body");
const librarySearch = document.getElementById("library-search");

const loginPage = document.getElementById("login-page");
const loginUsername = document.getElementById("login-username");
const loginPassword = document.getElementById("login-password");
const loginBtn = document.getElementById("login-btn");
const registerBtn = document.getElementById("register-btn");
const currentUserSpan = document.getElementById("current-user");
const logoutBtn = document.getElementById("logout-btn");
const mainLayout = document.getElementById("main-layout");
const toastContainer = document.getElementById("toast-container");

const bookFileInput = document.getElementById("book-file");
const bookFileBtn = document.getElementById("book-file-btn");
const bookFileName = document.getElementById("book-file-name");
const totalFileInput = document.getElementById("total-file");
const totalFileBtn = document.getElementById("total-file-btn");
const totalFileName = document.getElementById("total-file-name");
const auditBtn = document.getElementById("audit-btn");
const exportBtn = document.getElementById("export-btn");
const auditSummary = document.getElementById("audit-summary");
const auditBody = document.getElementById("audit-body");

// ---------- 二、令牌管理（localStorage）----------
function getToken() {
  return localStorage.getItem("token");
}
function setToken(token) {
  localStorage.setItem("token", token);
}
function clearToken() {
  localStorage.removeItem("token");
  localStorage.removeItem("username");
}

// ============================================================
// 三、四个基础设施（本次优化的核心）
// ============================================================

/**
 * ① HTML 转义：防 XSS（跨站脚本）注入
 *
 * 企业名、审核原因等文字最终来自用户粘贴或 Excel 表格，是不可信数据。
 * 如果直接拼进 innerHTML，一旦内容里含 "<img src=x onerror=alert(1)>"
 * 这样的片段，浏览器会把它当成 HTML/JS 执行 —— 这就是 XSS 攻击。
 * 把 & < > " ' 转成实体后，浏览器只会把它们"当普通文字显示"。
 */
function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[ch]);
}

/**
 * ② Toast：页内轻量提示，替代阻塞式的 alert()
 * 用 textContent 写入内容，天然免疫 HTML 注入，无需再转义。
 */
function toast(message, type = "info", duration = 3500) {
  const el = document.createElement("div");
  el.className = `toast toast-${type}`;
  el.textContent = message;
  toastContainer.appendChild(el);

  // 下一帧再加 show 类，浏览器才会播放"滑入"过渡动画
  requestAnimationFrame(() => el.classList.add("show"));

  const timer = setTimeout(() => {
    el.classList.remove("show");
    setTimeout(() => el.remove(), 250);   // 等淡出动画结束再移除节点
  }, duration);

  el.addEventListener("click", () => {   // 点击可提前关闭
    clearTimeout(timer);
    el.remove();
  });
}

/**
 * ③ 统一请求封装：所有接口都走这一个出口
 *
 * 以前每个 fetch 都要重复写：带令牌、判断 401、解析错误、捕获网络故障。
 * 现在集中在这里，调用方只关心"成功拿到数据"或"catch 到一句人话"。
 */
async function api(path, { skipAuthRedirect = false, ...options } = {}) {
  const token = getToken();
  let response;
  try {
    response = await fetch(API_BASE + path, {
      ...options,
      headers: {
        ...(options.headers || {}),
        // 上传 FormData 时不能手动设置 Content-Type，浏览器会自动加分隔符；
        // 这里只加 Authorization，安全且不干扰文件上传。
        ...(token ? { "Authorization": "Bearer " + token } : {}),
      },
    });
  } catch (networkErr) {
    // fetch 只在"根本连不上"时才抛错（服务没起、断网、跨域被拦）
    throw new Error("无法连接服务器，请确认后端服务已启动");
  }

  // 401 = 令牌无效或过期。统一清令牌、跳回登录页。
  // 例外：/api/login 本身密码错误也返回 401，那不是"过期"，所以跳过跳转。
  if (response.status === 401 && !skipAuthRedirect) {
    clearToken();
    showLogin();
    toast("登录已过期，请重新登录", "warn");
    throw new Error("AUTH_EXPIRED");   // 特殊标记：调用方不用再弹错误提示
  }

  // 统一读取 JSON 错误：后端现在固定返回 {"detail": "中文提示", "code": "..."}
  const isJson = (response.headers.get("content-type") || "").includes("application/json");
  if (isJson) {
    let data = {};
    try {
      data = await response.json();
    } catch (parseErr) {
      data = {};
    }
    if (!response.ok) {
      const detail = typeof data.detail === "string"
        ? data.detail
        : "请求失败，请稍后重试";
      throw new Error(detail);
    }
    return data;
  }

  // 非 JSON 响应（如导出的 .xlsx 二进制）原样交回给调用方处理
  return response;
}

/**
 * ④ runAction：统一按钮 loading 态 + 错误提示
 * 防止连点重复提交，也把"禁用 → 恢复"和"报错弹 Toast"抽到一处。
 */
function runAction(btn, loadingText, task, label = "操作") {
  const original = btn.textContent;
  btn.disabled = true;
  btn.textContent = loadingText;
  return Promise.resolve()
    .then(task)
    .catch((err) => {
      if (err.message !== "AUTH_EXPIRED") {
        toast(`${label}失败：${err.message}`, "error");
      }
    })
    .finally(() => {
      btn.disabled = false;
      btn.textContent = original;
    });
}

// ---------- 四、登录 / 注册 ----------
async function doAuth(path, username, password) {
  return api(path, {
    method: "POST",
    skipAuthRedirect: true,    // 密码错误不是"登录过期"
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
}

function handleAuth(btn, path, label) {
  return runAction(btn, "处理中...", async () => {
    const username = loginUsername.value.trim();
    const password = loginPassword.value;
    if (!username || !password) {
      toast("请输入用户名和密码", "warn");
      return;
    }
    const data = await doAuth(path, username, password);
    setToken(data.token);
    localStorage.setItem("username", data.username);
    showMain();
    toast(`${label}成功，欢迎 ${data.username}`, "success");
    await loadCompanies();
  }, label);
}

loginBtn.addEventListener("click", () => handleAuth(loginBtn, "/api/login", "登录"));
registerBtn.addEventListener("click", () => handleAuth(registerBtn, "/api/register", "注册"));

// 在密码框按回车也能登录，符合常见使用习惯
loginPassword.addEventListener("keydown", (e) => {
  if (e.key === "Enter") handleAuth(loginBtn, "/api/login", "登录");
});

logoutBtn.addEventListener("click", () => {
  clearToken();
  allCompanies = [];
  libraryBody.innerHTML = '<tr><td colspan="4" class="empty-hint">暂无数据，先去"企业采集"添加</td></tr>';
  showLogin();
  toast("已退出登录", "info");
});

// ---------- 五、登录状态切换 & 侧边栏高亮 ----------
function showLogin() {
  loginPage.style.display = "block";
  mainLayout.style.display = "none";
}
function showMain() {
  loginPage.style.display = "none";
  mainLayout.style.display = "flex";
  currentUserSpan.textContent = localStorage.getItem("username") || "";
}

// 点击侧边栏菜单时，把 .active 高亮移到当前项
// （锚点跳转 #collect/#audit/#library 是 HTML 原生行为，无需 JS 处理）
document.querySelectorAll(".menu-item").forEach((link) => {
  link.addEventListener("click", () => {
    document.querySelectorAll(".menu-item").forEach((m) => m.classList.remove("active"));
    link.classList.add("active");
  });
});

// ---------- 六、读取剪贴板 + 识别企业 ----------
clipboardBtn.addEventListener("click", async () => {
  // navigator.clipboard 需要 HTTPS 或 localhost 的安全上下文，且需用户授权。
  // 不支持或被拒绝时"优雅降级"：提示改用 Ctrl+V，而不是直接崩掉。
  if (!navigator.clipboard || !navigator.clipboard.readText) {
    toast("当前浏览器不支持直接读取剪贴板，请按 Ctrl+V 粘贴", "warn");
    inputBox.focus();
    return;
  }
  try {
    const text = await navigator.clipboard.readText();
    if (!text.trim()) {
      toast("剪贴板是空的", "warn");
      return;
    }
    inputBox.value = text;
    toast("已读取剪贴板内容", "success");
  } catch (err) {
    toast("浏览器拒绝了剪贴板访问，请按 Ctrl+V 手动粘贴", "warn");
    inputBox.focus();
  }
});

identifyBtn.addEventListener("click", () => runAction(identifyBtn, "识别中...", async () => {
  const content = inputBox.value.trim();
  if (!content) {
    toast("请先粘贴企业信息", "warn");
    return;
  }
  const data = await api("/api/identify", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content }),
  });

  // 所有动态字段都经过 esc()，避免企业名里的特殊字符被当成 HTML 执行
  previewBody.innerHTML = `
    <tr>
      <td>${esc(data.company_name)}</td>
      <td>${esc(data.credit_code)}</td>
      <td>${esc(data.registered_capital)}</td>
    </tr>
  `;

  toast(
    data.saved ? "识别成功，已入库" : "识别成功，该企业已在库中（未重复保存）",
    "success"
  );
  await loadCompanies();
}, "识别"));

// ---------- 七、企业库：加载 + 前端搜索 ----------
// 把后端返回的全部企业缓存在内存里，搜索时直接本地过滤，无需每次请求后端
let allCompanies = [];

function renderCompanies(list) {
  if (list.length === 0) {
    libraryBody.innerHTML =
      '<tr><td colspan="4" class="empty-hint">没有匹配的企业</td></tr>';
    return;
  }
  libraryBody.innerHTML = list.map((c, i) => `
    <tr>
      <td>${i + 1}</td>
      <td>${esc(c.company_name)}</td>
      <td>${esc(c.credit_code)}</td>
      <td>${esc(c.registered_capital)}</td>
    </tr>
  `).join("");
}

function applyLibraryFilter() {
  const kw = librarySearch.value.trim().toLowerCase();
  const filtered = kw
    ? allCompanies.filter((c) =>
        String(c.company_name || "").toLowerCase().includes(kw) ||
        String(c.credit_code || "").toLowerCase().includes(kw))
    : allCompanies;
  renderCompanies(filtered);
}

librarySearch.addEventListener("input", applyLibraryFilter);

async function loadCompanies() {
  try {
    allCompanies = await api("/api/companies");
    if (allCompanies.length === 0) {
      libraryBody.innerHTML =
        '<tr><td colspan="4" class="empty-hint">暂无数据，先去"企业采集"添加</td></tr>';
      return;
    }
    applyLibraryFilter();
  } catch (err) {
    if (err.message !== "AUTH_EXPIRED") {
      console.error("加载企业库失败：", err);
      toast("企业库加载失败，请刷新页面重试", "error");
    }
  }
}

// ---------- 八、数据审核（上传 Excel → 审核 → 导出）----------
bookFileBtn.addEventListener("click", () => bookFileInput.click());
totalFileBtn.addEventListener("click", () => totalFileInput.click());

function showPickedFile(label, file) {
  if (!file) {
    label.textContent = "未选择文件";
    label.classList.remove("picked");
    return;
  }
  label.textContent = `${file.name}（${(file.size / 1024).toFixed(1)} KB）`;
  label.classList.add("picked");
}

// 选文件时的前置校验：尽早给出提示，并让"下载上次结果"按钮失效
// （文件换了，旧审核结果就不再对应当前选择了）
function handleFilePick(input, label) {
  const file = input.files[0];
  if (!file) {
    showPickedFile(label, null);
    return;
  }
  if (!file.name.toLowerCase().endsWith(".xlsx")) {
    toast("仅支持 .xlsx 格式，请将表格另存为 .xlsx 后重试", "warn");
    input.value = "";
    showPickedFile(label, null);
    return;
  }
  if (file.size > 20 * 1024 * 1024) {
    toast("文件超过 20MB 限制，请拆分后再上传", "warn");
    input.value = "";
    showPickedFile(label, null);
    return;
  }
  showPickedFile(label, file);
  exportBtn.disabled = true;
}

bookFileInput.addEventListener("change", () => handleFilePick(bookFileInput, bookFileName));
totalFileInput.addEventListener("change", () => handleFilePick(totalFileInput, totalFileName));

// 字段名 book_file / total_file 必须和后端 File(...) 的参数名完全一致
function buildAuditForm() {
  const form = new FormData();
  form.append("book_file", bookFileInput.files[0]);
  const total = totalFileInput.files[0];
  if (total) {
    form.append("total_file", total);
  }
  return form;
}

const STATUS_DOT = {
  "通过": "dot-ok",
  "待确认": "dot-warn",
  "不通过": "dot-danger",
  "错误": "dot-danger",
};

auditBtn.addEventListener("click", () => runAction(auditBtn, "审核中...", async () => {
  if (!bookFileInput.files[0]) {
    toast("请先选择书院表格", "warn");
    return;
  }
  const data = await api("/api/audit", {
    method: "POST",
    body: buildAuditForm(),
  });
  renderSummary(data.summary);
  renderAuditRows(data.rows);
  exportBtn.disabled = false;   // 审核成功后才允许下载
  toast("审核完成", "success");
}, "审核"));

function renderSummary(s) {
  auditSummary.innerHTML = `
    <div class="summary-item">共<strong>${esc(s.total)}</strong>条</div>
    <div class="summary-item ok">通过<strong>${esc(s.passed)}</strong></div>
    <div class="summary-item warn">待确认<strong>${esc(s.warn)}</strong></div>
    <div class="summary-item danger">不通过<strong>${esc(s.failed)}</strong></div>
    ${s.fuzzy > 0 ? `<div class="summary-item warn">名称靠模糊匹配<strong>${esc(s.fuzzy)}</strong></div>` : ""}
  `;
}

function renderAuditRows(rows) {
  if (rows.length === 0) {
    auditBody.innerHTML =
      '<tr><td colspan="6" class="empty-hint">没读到数据，请检查表格里是否有"单位"列</td></tr>';
    return;
  }

  auditBody.innerHTML = rows.map((r) => {
    const dotClass = STATUS_DOT[r.status] || "dot-warn";
    const matchCell = r.matched
      ? `<span class="cell-muted">${esc(r.match_type)} → ${esc(r.matched)}</span>`
      : `<span class="cell-muted">${esc(r.match_type) || "—"}</span>`;

    return `
      <tr>
        <td><span class="dot ${dotClass}"></span>${esc(r.status)}</td>
        <td>${esc(r.unit)}</td>
        <td>${esc(r.report_count)}</td>
        <td>${esc(r.capital) || "—"}</td>
        <td>${matchCell}</td>
        <td>${esc(r.reason) || "—"}</td>
      </tr>
    `;
  }).join("");
}

// ---------- 九、下载审核结果 Excel ----------
exportBtn.addEventListener("click", () => runAction(exportBtn, "生成中...", async () => {
  // api() 在返回二进制响应时直接把 Response 交回，这里再取 blob
  const response = await api("/api/audit/export", {
    method: "POST",
    body: buildAuditForm(),
  });
  const blob = await response.blob();        // 二进制大对象（就是那个 xlsx 文件）
  const url = URL.createObjectURL(blob);     // 造一个只在本机有效的临时地址
  const a = document.createElement("a");
  a.href = url;
  a.download = "审核结果.xlsx";
  document.body.appendChild(a);              // 必须挂到页面上，click 才生效
  a.click();                                 // 模拟用户点击 → 浏览器弹出下载
  a.remove();
  URL.revokeObjectURL(url);                  // 释放内存，避免越用越多
  toast("审核结果已开始下载", "success");
}, "导出"));

// ---------- 十、初始化：根据登录状态决定显示哪个界面 ----------
if (getToken()) {
  showMain();
  loadCompanies();
} else {
  showLogin();
}
