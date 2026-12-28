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
| 前端 | HTML + CSS + 原生 JavaScript（后续重构成 Vue 3 + Vite） |
| 后端 | Python + FastAPI |
| 数据库 | SQLite（开发）→ PostgreSQL（生产） |
| 数据处理 | pandas + openpyxl |
| 认证 | JWT（PyJWT） |
| 部署 | Docker + Linux + Nginx |

---

## 目录结构

```
Employment_verification/
├── docs/          # 学习文档（含总体规划、术语速查、各方面学习笔记）
├── src/           # 项目源代码
│   ├── frontend/  # 前端（HTML/CSS/JS）
│   └── backend/   # 后端（FastAPI）
├── deploy/        # 部署文件（Dockerfile / docker-compose / Nginx 配置）
├── tests/         # 测试样例数据生成脚本（不含任何真实数据）
└── legacy/        # 旧工具源码（只读参考）
```

---

## 快速开始

```bash
# 1. 安装后端依赖（用阿里云镜像加速）
cd src/backend
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/

# 2. 启动后端（Windows）
.venv/Scripts/python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000

# 3. 启动前端（另开一个终端，在项目根目录）
python -m http.server 5500 --directory src/frontend
# 浏览器打开 http://127.0.0.1:5500
```

生成测试用的假数据表格（不含任何真实信息）：

```bash
python tests/make_sample_data.py
```

运行自动化测试（单元测试 + 集成测试，共 51 例）：

```bash
cd src/backend
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt -i https://mirrors.aliyun.com/pypi/simple/   # 首次需装测试依赖
.venv/Scripts/python.exe -m pytest tests/ -v
```

---

## 部署上线

使用 Docker Compose 一键部署（前端 Nginx + 后端 FastAPI，SQLite 数据落在命名卷）：

```bash
cd deploy
cp .env.example .env          # ① 复制环境变量模板，把 SECRET_KEY 改成强随机值
docker compose up -d --build  # ② 构建并启动
# 浏览器打开 http://localhost
```

- 生成强随机密钥：`python -c "import secrets; print(secrets.token_hex(32))"`
- 更完整的部署讲解（Docker 原理、Nginx 反代、域名与 HTTPS、云服务器路线）见 [`docs/学习笔记/部署与运维.md`](docs/学习笔记/部署与运维.md)

---

## 学习路线

本项目同时也是作者从零开始学习**全栈 Web 开发**的实践项目。完整学习路线见 [`docs/00-总体规划/学习路线与总体规划.md`](docs/00-总体规划/学习路线与总体规划.md)。

学习笔记按**知识方面**组织（同一方面的知识放同一个文件），位于 `docs/学习笔记/`：

| 文件 | 覆盖内容 |
|---|---|
| 工程化与Git.md | 开发环境、Git 三个区、目录规范、.gitignore、自动化测试 |
| 网络原理.md | 请求响应、HTTP、状态码、JSON |
| 前端开发.md | HTML/CSS/JS、DOM、fetch、跨域、文件上传下载、统一请求封装、Toast |
| 后端开发.md | FastAPI、接口设计、上传下载、分层架构、规则引擎、统一错误处理与输入校验 |
| 数据库.md | SQL、SQLite、CRUD、防注入 |
| 用户认证与安全.md | 哈希、盐、JWT、数据隔离、XSS 防护 |
| 部署与运维.md | 环境变量、Docker、docker-compose、Nginx 反向代理、域名与 HTTPS |

---

## 当前状态

| 阶段 | 内容 | 状态 |
|---|---|---|
| 0 | 环境搭建 + Git | ✅ |
| 1 | Web 基础与网络原理 | ✅ |
| 2 | 前端：HTML + CSS 静态页面 | ✅ |
| 3 | 后端：FastAPI 第一个接口 | ✅ |
| 4 | 前后端联调（fetch + CORS） | ✅ |
| 5 | 数据库：SQLite 持久化 | ✅ |
| 6 | 用户认证与数据隔离（JWT） | ✅ |
| 7 | 核心功能整合（Excel 审核 + 导出） | ✅ |
| 8 | 部署上线（Docker/Nginx/环境变量） | ✅ 本机 Docker 实测通过 |
| 9 | 优化与测试 | ✅ |

---

## 功能现状

- ✅ 用户注册 / 登录（密码哈希 + JWT，数据按用户隔离）
- ✅ 企业信息采集（粘贴文本 → 正则提取 → 入库去重）
- ✅ 企业信息库（查看已采集企业）
- ✅ Excel 批量审核（书院表格 + 全校总表 → 逐行判定）
  - 企业是否已采集
  - 个体工商户（信用代码 92 开头）拦截
  - 注册资本分档人数限制（<1万 / ≤10万 / ≤20万）
  - 单位人数上限（全校已有 + 本次 ≤ 3）
- ✅ 企业名称三级匹配（精确 / 归一化 / 模糊相似度）
- ✅ 导出带审核结论的 Excel
- ✅ 配置环境变量化（`SECRET_KEY` / `DB_PATH` / `CORS_ORIGINS`）
- ✅ Docker 部署文件（Dockerfile / docker-compose / Nginx 反向代理）
- ✅ 本机 Docker Desktop 实测部署通过（`docker compose up`，浏览器访问 http://localhost 全链路可用）
- ✅ 自动化测试（pytest：审核逻辑单元测试 + 接口集成测试，共 51 例）
- ✅ 统一错误响应格式与输入校验（中文可读提示、错误码、文件类型/大小校验）
- ✅ 前端交互加固（统一请求封装、Toast 提示、XSS 转义、剪贴板读取、企业库搜索）

---

## 隐私说明

本仓库**不包含任何真实学生或企业数据**。所有测试用表格均由 `tests/make_sample_data.py` 生成的假数据构造。`.gitignore` 已排除 `*.xlsx / *.xls / *.txt / *.db` 等数据文件。

## License

MIT
