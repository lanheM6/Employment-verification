// ============================================================
// 就业信息审核平台 - 前端脚本（script.js）
// 阶段 6：加入用户认证——登录/注册、令牌管理、数据隔离。
//
// 前端三件套分工：
//   HTML 管结构，CSS 管样式，JS 管行为
// ============================================================

const API_BASE = "http://127.0.0.1:8000";   // 后端地址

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

// ---------- 七、初始化：根据登录状态决定显示哪个界面 ----------
if (getToken()) {
  showMain();
  loadCompanies();
} else {
  showLogin();
}
