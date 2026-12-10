# 就业信息审核平台（Employment Verification）

> 面向高校就业服务中心的**企业信息采集与就业数据审核**网页应用。
>
> 把两个命令行工具（剪贴板监听器 + 就业数据处理器）整合为一个多人协作的 Web 平台。

---

## 项目背景

在学校就业创业服务中心，审核毕业生三方协议上的企业信息时，需要反复在天眼查/企查查查询公司，并核对名称、统一社会信用代码、注册资本等是否符合要求。此前由两个 Python 命令行工具辅助完成：

1. **剪贴板监听器**（[clipboard-monitor](https://github.com/lanheM6/clipboard-monitor)）—— 监听剪贴板，自动识别并结构化保存企业工商信息。
2. **就业数据处理器**（[employment-verification-tool](https://github.com/lanheM6/employment-verification-tool)）—— 按业务规则自动审核 Excel 表格并标注结果。

本项目将二者整合为**一个网页应用**，目标是：浏览器打开即用、多人登录协作、数据持久化、可部署上线。

---

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Vue 3 + Vite |
| 后端 | Python + FastAPI |
| 数据库 | SQLite（开发）→ PostgreSQL（生产） |
| 数据处理 | pandas + openpyxl |
| 认证 | JWT |
| 部署 | Docker + Linux + Nginx |

---

## 目录结构

```
Employment_verification/
├── docs/          # 学习文档（含总体规划、术语速查、各阶段教材）
├── src/           # 项目源代码
│   ├── frontend/  # 前端（Vue）
│   └── backend/   # 后端（FastAPI）
└── legacy/        # 旧工具源码（只读参考）
```

---

## 学习路线

本项目同时也是作者从零开始学习**全栈 Web 开发**的实践项目。完整学习路线见 [`docs/00-总体规划/学习路线与总体规划.md`](docs/00-总体规划/学习路线与总体规划.md)。

---

## 状态

🚧 **开发中** —— 当前处于阶段 0（环境搭建）。

## License

MIT
