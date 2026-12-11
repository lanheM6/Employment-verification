// ============================================================
// 就业信息审核平台 - 前端脚本（script.js）
// 本文件让页面"动起来"：点击按钮 → 发请求到后端 → 展示结果。
//
// 前端三件套的分工到这里就齐了：
//   HTML 管结构（有什么元素）
//   CSS  管样式（长什么样）
//   JS   管行为（点一下会发生什么）
// ============================================================

// ---------- 一、找到页面上的元素 ----------
// getElementById("xxx") 通过 id 找到对应的 HTML 元素，
// 找到后存进变量，后面就能操作它们。
const inputBox = document.getElementById("paste-input");     // 输入框
const identifyBtn = document.getElementById("identify-btn"); // 识别按钮
const previewBody = document.getElementById("preview-body"); // 结果表格的 body
const libraryBody = document.getElementById("library-body"); // 企业库表格的 body

// ---------- 二、监听点击事件 ----------
// addEventListener("click", ...) 的意思是：
// "当这个按钮被点击时，执行下面的函数"。
identifyBtn.addEventListener("click", async () => {
  // 1. 拿到输入框里的文字，trim() 去掉首尾空白
  const content = inputBox.value.trim();

  // 2. 没输入内容就提示，并提前结束（return）
  if (!content) {
    alert("请先粘贴企业信息");
    return;
  }

  try {
    // 3. 用 fetch 向后端发 HTTP 请求
    //    fetch 是浏览器内置的"发请求"功能，返回一个"承诺"（Promise），
    //    前面加 await 表示"等它完成再继续"。
    const response = await fetch("http://127.0.0.1:8000/api/identify", {
      method: "POST",                              // HTTP 方法
      headers: { "Content-Type": "application/json" }, // 声明"我发的是 JSON"
      body: JSON.stringify({ content: content }),  // 把内容包装成 JSON 发出去
    });

    // 4. 把后端返回的 JSON 转成 JS 对象
    const data = await response.json();

    // 5. 把识别结果填进表格
    //    ${...} 是"模板字符串"：反引号里可以嵌入变量。
    //    innerHTML 会把这个字符串解析成 HTML 并显示出来。
    previewBody.innerHTML = `
      <tr>
        <td>${data.company_name}</td>
        <td>${data.credit_code}</td>
        <td>${data.registered_capital}</td>
      </tr>
    `;

    // 6. 根据 saved 字段提示入库状态
    if (data.saved) {
      alert("识别成功，已入库");
    } else {
      alert("识别成功，该企业已在库中（未重复保存）");
    }

    // 7. 刷新企业库
    loadCompanies();
  } catch (error) {
    // 8. 如果请求失败（后端没启动、网络不通等），弹出提示
    alert("请求失败：" + error.message + "（请确认后端服务已启动）");
  }
});

// ---------- 三、加载企业库 ----------
// 从后端拉取所有企业信息，渲染到"企业库"页面的表格里。
async function loadCompanies() {
  try {
    const response = await fetch("http://127.0.0.1:8000/api/companies");
    const companies = await response.json();

    // 没有数据时显示提示
    if (companies.length === 0) {
      libraryBody.innerHTML = '<tr><td colspan="4" class="empty-hint">暂无数据，先去"企业采集"添加</td></tr>';
      return;
    }

    // map 把每条企业信息"映射"成一行 HTML，再用 join 拼成一大段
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

// 页面一打开，就加载企业库
loadCompanies();
