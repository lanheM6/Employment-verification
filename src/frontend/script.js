// ============================================================
// 就业信息审核平台 - 前端脚本（script.js）
// 阶段 6：加入用户认证——登录/注册、令牌管理、数据隔离。
//
// 前端三件套分工：
//   HTML 管结构，CSS 管样式，JS 管行为
// ============================================================

// 后端地址：
//   开发环境 —— 前端跑在 5500 端口（python -m http.server），后端跑在 8000 端口，
//              两者"不同源"，必须写绝对地址 http://127.0.0.1:8000。
//   生产环境 —— Nginx 把前端页面和 /api 接口放在"同一个域名"下（同源），
//              前端只需用相对路径 /api/...，Nginx 会自动把 /api 转发给后端。
// 判断依据很简单：看当前页面的端口。5500 说明是开发环境，否则是同源生产环境。
const API_BASE = (location.port === "5500") ? "http://127.0.0.1:8000" : "";

// ---------- 一、找到页面元素 ----------
const inputBox = document.getElementById("paste-input");     // 识别输入框
const identifyBtn = document.getElementById("identify-btn"); // 识别按钮
const previewBody = document.getElementById("preview-body"); // 识别结果表格
const libraryBody = document.getElementById("library-body"); // 企业库表格

const loginPage = document.getElementById("login-page");     // 登录页
const loginUsername = document.getElementById("login-username");
const loginPassword = document.getElementById("login-password");
const loginBtn = document.getElementById("login-btn");
const registerBtn = document.getElementById("register-btn");
const currentUserSpan = document.getElementById("current-user"); // 顶栏用户名
const logoutBtn = document.getElementById("logout-btn");
const mainLayout = document.getElementById("main-layout");   // 主界面

// ---------- 二、令牌管理（localStorage）----------
// localStorage 是浏览器自带的"本地小仓库"，存进去刷新页面也不会丢。
// 我们把登录令牌存在这里，之后每次请求都带上它。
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

// ---------- 三、登录 / 注册 ----------
// 登录和注册几乎一样，只是请求的路径不同，所以抽成一个函数。
async function doAuth(path, username, password) {
  const response = await fetch(API_BASE + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!response.ok) {
    const err = await response.json();
    throw new Error(err.detail || "请求失败");
  }
  return await response.json();
}

loginBtn.addEventListener("click", async () => {
  const username = loginUsername.value.trim();
  const password = loginPassword.value;
  if (!username || !password) {
    alert("请输入用户名和密码");
    return;
  }
  try {
    const data = await doAuth("/api/login", username, password);
    setToken(data.token);
    localStorage.setItem("username", data.username);
    showMain();
    loadCompanies();
  } catch (e) {
    alert("登录失败：" + e.message);
  }
});

registerBtn.addEventListener("click", async () => {
  const username = loginUsername.value.trim();
  const password = loginPassword.value;
  if (!username || !password) {
    alert("请输入用户名和密码");
    return;
  }
  try {
    const data = await doAuth("/api/register", username, password);
    setToken(data.token);
    localStorage.setItem("username", data.username);
    showMain();
    loadCompanies();
  } catch (e) {
    alert("注册失败：" + e.message);
  }
});

logoutBtn.addEventListener("click", () => {
  clearToken();
  showLogin();
});

// ---------- 四、登录状态切换 ----------
function showLogin() {
  loginPage.style.display = "block";
  mainLayout.style.display = "none";
}
function showMain() {
  loginPage.style.display = "none";
  mainLayout.style.display = "flex";
  currentUserSpan.textContent = localStorage.getItem("username") || "";
}

// ---------- 五、识别企业（带令牌）----------
identifyBtn.addEventListener("click", async () => {
  const content = inputBox.value.trim();
  if (!content) {
    alert("请先粘贴企业信息");
    return;
  }
  try {
    const response = await fetch(API_BASE + "/api/identify", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + getToken(),   // 带令牌，证明"我是谁"
      },
      body: JSON.stringify({ content }),
    });
    if (response.status === 401) {
      alert("请先登录");
      showLogin();
      return;
    }
    const data = await response.json();

    previewBody.innerHTML = `
      <tr>
        <td>${data.company_name}</td>
        <td>${data.credit_code}</td>
        <td>${data.registered_capital}</td>
      </tr>
    `;

    if (data.saved) {
      alert("识别成功，已入库");
    } else {
      alert("识别成功，该企业已在库中（未重复保存）");
    }

    loadCompanies();
  } catch (error) {
    alert("请求失败：" + error.message + "（请确认后端服务已启动）");
  }
});

// ---------- 六、加载企业库（带令牌）----------
async function loadCompanies() {
  try {
    const response = await fetch(API_BASE + "/api/companies", {
      headers: { "Authorization": "Bearer " + getToken() },
    });
    if (response.status === 401) {
      showLogin();
      return;
    }
    const companies = await response.json();

    if (companies.length === 0) {
      libraryBody.innerHTML = '<tr><td colspan="4" class="empty-hint">暂无数据，先去"企业采集"添加</td></tr>';
      return;
    }

    libraryBody.innerHTML = companies.map((c, i) => `
      <tr>
        <td>${i + 1}</td>
        <td>${c.company_name}</td>
        <td>${c.credit_code}</td>
        <td>${c.registered_capital}</td>
      </tr>
    `).join("");
  } catch (error) {
    console.error("加载企业库失败：", error);
  }
}

// ---------- 七、数据审核（上传 Excel → 审核 → 导出）----------
// 这是阶段 7 的重点：前六个阶段收发的是 JSON，这里收发的是"文件"。
// 文件不能用 JSON 传，要用 FormData（浏览器专门为表单上传准备的容器）。

const bookFileInput = document.getElementById("book-file");       // 真正的文件控件（隐藏）
const bookFileBtn = document.getElementById("book-file-btn");     // 用户看到的按钮
const bookFileName = document.getElementById("book-file-name");   // 显示文件名
const totalFileInput = document.getElementById("total-file");
const totalFileBtn = document.getElementById("total-file-btn");
const totalFileName = document.getElementById("total-file-name");
const auditBtn = document.getElementById("audit-btn");
const exportBtn = document.getElementById("export-btn");
const auditSummary = document.getElementById("audit-summary");
const auditBody = document.getElementById("audit-body");

// 用普通按钮去"点"隐藏的文件控件。
// 因为 <input type="file"> 的默认外观无法用 CSS 完全改掉，
// 业界通用做法就是把它藏起来，用自己的按钮代理点击。
bookFileBtn.addEventListener("click", () => bookFileInput.click());
totalFileBtn.addEventListener("click", () => totalFileInput.click());

// change 事件：用户选完文件时触发。files[0] 就是选中的第一个文件对象。
bookFileInput.addEventListener("change", () => {
  const file = bookFileInput.files[0];
  showPickedFile(bookFileName, file);
});
totalFileInput.addEventListener("change", () => {
  const file = totalFileInput.files[0];
  showPickedFile(totalFileName, file);
});

function showPickedFile(label, file) {
  if (!file) {
    label.textContent = "未选择文件";
    label.classList.remove("picked");
    return;
  }
  // (file.size / 1024) 把字节换算成 KB，toFixed(1) 保留一位小数
  label.textContent = `${file.name}（${(file.size / 1024).toFixed(1)} KB）`;
  label.classList.add("picked");
}

// 把两个文件装进 FormData。
// 注意：字段名 book_file / total_file 必须和后端 File(...) 的参数名完全一致。
function buildAuditForm() {
  const form = new FormData();
  form.append("book_file", bookFileInput.files[0]);
  const total = totalFileInput.files[0];
  if (total) {
    form.append("total_file", total);
  }
  return form;
}

// 状态 → 圆点颜色的映射表，用对象代替一长串 if-else
const STATUS_DOT = {
  "通过": "dot-ok",
  "待确认": "dot-warn",
  "不通过": "dot-danger",
  "错误": "dot-danger",
};

auditBtn.addEventListener("click", async () => {
  if (!bookFileInput.files[0]) {
    alert("请先选择书院表格");
    return;
  }

  // 按钮进入"禁用"状态，防止用户连点导致重复请求
  auditBtn.disabled = true;
  auditBtn.textContent = "审核中...";

  try {
    const response = await fetch(API_BASE + "/api/audit", {
      method: "POST",
      headers: {
        // 千万不能手写 Content-Type！
        // 上传文件时浏览器会自动设置 multipart/form-data 和一段随机分隔符，
        // 手写会覆盖掉它，后端就解析不出文件了。
        "Authorization": "Bearer " + getToken(),
      },
      body: buildAuditForm(),
    });

    if (response.status === 401) {
      alert("登录已过期，请重新登录");
      showLogin();
      return;
    }
    if (!response.ok) {
      const err = await response.json();
      throw new Error(err.detail || "审核失败");
    }

    const data = await response.json();
    renderSummary(data.summary);
    renderAuditRows(data.rows);
    exportBtn.disabled = false;   // 审核成功后才允许下载
  } catch (error) {
    alert("审核失败：" + error.message);
  } finally {
    // finally 里的代码无论如何都会执行，用来恢复按钮状态最合适
    auditBtn.disabled = false;
    auditBtn.textContent = "开始审核";
  }
});

// 渲染汇总条
function renderSummary(s) {
  auditSummary.innerHTML = `
    <div class="summary-item">共<strong>${s.total}</strong>条</div>
    <div class="summary-item ok">通过<strong>${s.passed}</strong></div>
    <div class="summary-item warn">待确认<strong>${s.warn}</strong></div>
    <div class="summary-item danger">不通过<strong>${s.failed}</strong></div>
    ${s.fuzzy > 0 ? `<div class="summary-item warn">名称靠模糊匹配<strong>${s.fuzzy}</strong></div>` : ""}
  `;
}

// 渲染审核结果表格
function renderAuditRows(rows) {
  if (rows.length === 0) {
    auditBody.innerHTML =
      '<tr><td colspan="6" class="empty-hint">没读到数据，请检查表格里是否有"单位"列</td></tr>';
    return;
  }

  auditBody.innerHTML = rows.map((r) => {
    const dotClass = STATUS_DOT[r.status] || "dot-warn";
    // 精确匹配不用提示；归一/模糊匹配要把"实际匹配到哪家企业"亮出来，
    // 否则模糊匹配错了也没人发现
    const matchCell = r.matched
      ? `<span class="cell-muted">${r.match_type} → ${r.matched}</span>`
      : `<span class="cell-muted">${r.match_type || "—"}</span>`;

    return `
      <tr>
        <td><span class="dot ${dotClass}"></span>${r.status}</td>
        <td>${r.unit}</td>
        <td>${r.report_count}</td>
        <td>${r.capital || "—"}</td>
        <td>${matchCell}</td>
        <td>${r.reason || "—"}</td>
      </tr>
    `;
  }).join("");
}

// ---------- 八、下载审核结果 Excel ----------
// 关键思路：浏览器不能直接把后端返回的二进制存成文件，
// 要走"响应 → blob → 临时链接 → 模拟点击 <a download>"这条路。
exportBtn.addEventListener("click", async () => {
  exportBtn.disabled = true;
  exportBtn.textContent = "生成中...";

  try {
    const response = await fetch(API_BASE + "/api/audit/export", {
      method: "POST",
      headers: { "Authorization": "Bearer " + getToken() },
      body: buildAuditForm(),     // 复用同一套文件，重新上传一次
    });

    if (!response.ok) {
      const err = await response.json().catch(() => ({ detail: "导出失败" }));
      throw new Error(err.detail || "导出失败");
    }

    const blob = await response.blob();        // 二进制大对象（就是那个 xlsx 文件）
    const url = URL.createObjectURL(blob);     // 造一个只在本机有效的临时地址
    const a = document.createElement("a");
    a.href = url;
    a.download = "审核结果.xlsx";
    document.body.appendChild(a);              // 必须挂到页面上，click 才生效
    a.click();                                 // 模拟用户点击 → 浏览器弹出下载
    a.remove();
    URL.revokeObjectURL(url);                  // 释放内存，避免越用越多
  } catch (error) {
    alert("导出失败：" + error.message);
  } finally {
    exportBtn.disabled = false;
    exportBtn.textContent = "下载审核结果 Excel";
  }
});

// ---------- 九、初始化：根据登录状态决定显示哪个界面 ----------
if (getToken()) {
  showMain();
  loadCompanies();
} else {
  showLogin();
}
