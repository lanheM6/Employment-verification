# 工程化与 Git

> **本方面管什么**：让项目"可持续维护"的一切——版本管理、开发环境、目录规范、依赖管理、测试。
> 这是贯穿整个项目的"地基"，你会在第 1 天就用上它，并随项目推进不断补充。
>
> 内容会持续追加：目前已覆盖「阶段 0」的开发环境与 Git、「阶段 9」的自动化测试。

---

## 一、开发环境三件套，各管什么

一个网页应用（前端 + 后端）需要**三种不同语言的运行环境**：

| 工具 | 它是干什么的 | 对应你的角色 |
|---|---|---|
| **Python** | 运行**后端**代码的语言环境 | 后端用 Python 写（FastAPI），复用你的审核逻辑 |
| **Node.js** | 运行**前端**开发工具的语言环境 | 前端用 Vue，而 Vue 的开发工具链是 JavaScript 写的，需要 Node.js 来跑 |
| **Git** | **版本管理**工具，跟"运行代码"无关 | 记录你每一次修改，能随时"回档"，能把代码同步到 GitHub |

> **关键理解**：Python 和 Node.js 是"让代码跑起来"的，Git 是"管代码的版本"的。三者职责完全不同，缺一不可。

**类比**：Python / Node.js = 两种不同的"发动机"；Git = "行车记录仪 + 云端备份"。

---

## 二、什么是 Git？为什么必须学

Git 是目前全球程序员**最主流的版本管理工具**。它能做到：

1. **存档**：每次 `commit` 都是一次"存档点"，随时可以回退到任意历史版本。
2. **协作**：多人同时改一个项目，互不覆盖，Git 帮你合并。
3. **安全**：代码存在本地 + 云端（GitHub）两份，不怕电脑坏了。

> 你的旧工具为什么需要升级？很大一个原因就是——**没有版本管理**。改了代码出 bug，改不回去，只能凭记忆。有了 Git，这问题彻底消失。

### Git 的三个"区"（最重要的心智模型）

Git 不是"直接保存文件"这么简单，它有三个区域：

```
工作目录（你正在编辑的文件）
      │  git add（暂存）
      ↓
暂存区（准备提交的文件）
      │  git commit（提交）
      ↓
本地仓库（历史存档）
      │  git push（推送）
      ↓
远程仓库（GitHub 云端）
```

**类比**：像"拍照"流程。
- 工作目录 = 你在摆姿势（改文件）
- `git add` = 走到拍照位置站好（告诉 Git 哪些文件要拍）
- `git commit` = 按下快门，照片定格（存档）
- `git push` = 把照片上传到云端相册（同步到 GitHub）

### 必须记住的术语

| 术语 | 含义 |
|---|---|
| 仓库（Repository） | 一个用 Git 管理的项目文件夹 |
| 提交（Commit） | 一次存档，附带一条说明"这次改了什么" |
| 远程（Remote） | 云端仓库，通常是 GitHub |
| 分支（Branch） | 代码的"平行世界"，默认叫 `main`（主线） |
| `.gitignore` | 一个清单文件，告诉 Git"这些文件**不要**管" |

---

## 三、本次用到的 Git 命令（逐条解析）

```bash
# 1. 把当前文件夹变成一个 Git 仓库（生成了隐藏的 .git 目录）
git init -b main

# 2. 告诉 Git：云端仓库在哪里（origin 是它的"别名"）
git remote add origin https://github.com/lanheM6/Employment-verification.git

# 3. 把所有文件加入"暂存区"（-A 表示全部）
git add -A

# 4. 提交（存档），引号里写"这次改了什么"
git commit -m "初始化项目：..."

# 5. 推送到云端，并建立"追踪"（以后只需 git push）
git push -u origin main
```

> 最后一行 `set up to track` 的意思是：以后你只需输入 `git push`，Git 就知道推到哪里，不用再写完整地址。

### 日常最常用的两个命令

```bash
git status   # 查看当前状态：哪些文件改了、哪些已暂存
git log      # 查看提交历史：每次存档的说明
```

> 建议你没事就敲一下这两个命令，熟悉它们，这是日常使用频率最高的 Git 命令。

---

## 四、实战踩坑：SSL 证书问题（最有价值的实战）

### 发生了什么

第一次 `git push` 时，报了这个错：

```
fatal: unable to access '...': schannel: next InitializeSecurityContext failed:
CRYPT_E_NO_REVOCATION_CHECK (0x80092012) - 吊销功能无法检查证书是否吊销
```

### 这个错误到底在说什么

- Git 通过 **HTTPS**（加密通道）访问 GitHub。
- 建立加密连接前，Git 要**验证 GitHub 的"安全证书"**，就像进门要核对对方身份证。
- `schannel` 是 Windows 用来做这个验证的"验票员"。
- 验票时，它还想确认"证书有没有被**吊销**"（作废），于是联网查询吊销列表——**但在当前运行环境下，这个查询被挡住了**，于是整个验证失败，连接中断。

### 排查过程（通用方法论）

```
发现问题（push 失败）
   │
   ├─ ① 先尝试最常见解法：关闭吊销检查
   │     git config --global http.schannelCheckRevoke false  → 无效
   │
   ├─ ② 换一个"验票员"：从 schannel 换成 openssl 后端
   │     git config --global http.sslBackend openssl  → 报新错（找不到本地 CA 证书）
   │
   ├─ ③ 给 openssl 指定证书路径 → 仍无效
   │
   ├─ ④ 换独立工具验证根因：用 curl 测试，报一模一样的错
   │     → 证明问题不在 Git，而在"运行环境的网络层"
   │
   └─ ⑤ 在沙箱外重试 → 网络恢复，push 成功
```

### 你能学到什么

1. **报错信息是"线索"不是"天书"**。`CRYPT_E_NO_REVOCATION_CHECK` 里每个词都有含义，学会拆解报错是工程师的核心能力。
2. **不要盲目试**。每一步排查都有依据：先排除配置 → 再换组件 → 再用独立工具定位根因。
3. **"定位根因"比"碰运气修好"重要得多**。

### 第二个障碍：远程仓库已有文件

```
! [rejected]  main -> main (fetch first)
```

**原因**：创建 GitHub 仓库时，GitHub 自动生成了一个 `README.md`（初始提交）。而本地也有一个 `README.md`，两边"打架"了。

**解决**：用 `git rebase` 把远程的初始提交先拉下来，再把我们的提交叠上去：

```bash
git fetch origin                    # 拉取远程最新信息
git rebase origin/main              # 把本地提交"叠"到远程提交之上
git checkout --theirs README.md     # 冲突时保留本地版本
git rebase --continue               # 继续变基
git push -u origin main             # 最终推送成功
```

> **一句话记住 rebase**：把"我的提交"搬到"远程提交"的上面，让历史变成一条直线，而不是分叉。

---

## 五、项目目录规范

我们为项目定下的目录结构，核心原则是**"各归其位"**：

```
Employment_verification/
├── README.md       # 项目门面：别人（和未来的你）打开仓库第一眼看到的介绍
├── .gitignore      # 黑名单：列出"不要进 Git"的文件
├── docs/           # 学习文档（教材）
├── src/            # 源代码（前端 + 后端）
└── legacy/         # 旧工具源码（只读参考）
```

### `.gitignore` 为什么重要

里面有这样几条：

```
*.xlsx    # 所有 Excel 文件不进仓库
*.txt     # 所有文本文件不进仓库
.workbuddy/  # 本地工作笔记不进仓库
```

**原因**：你的就业数据（学生姓名、企业信息）是**隐私数据**，绝不能上传到公开的 GitHub 仓库。`.gitignore` 就是一道"防火墙"，从机制上保证这类文件永远不会被提交。

> 这是**数据安全意识**的第一步：涉及他人隐私的数据，永远不要进公开仓库。

---

## 六、自动化测试（阶段 9）

### 6.1 为什么"会跑"还不够？

项目做到阶段 8，功能已经齐全、也能部署上线了。但有一个隐患：**你每改一次代码，都可能在某个角落改出 bug，而自己浑然不知。**

比如：
- 你改了审核规则里的 `MAX_PEOPLE_PER_UNIT`，但没意识到它还影响了另一处判断。
- 你重构了 `parse_capital`，结果把"1.5亿"解析成了 1.5 而不是 15000。

**手工测试的困境**：每次改完都要手动点一遍页面、上传一遍表格、肉眼核对结果。既慢、又容易漏、还无法长期坚持。项目越大，越不可行。

**自动化测试**就是把这个"点一遍、核一遍"的过程，写成**代码**，让机器替你去跑、去核对。它的价值：

1. **回归保护**：改完代码跑一遍测试，几分钟就知道"有没有改坏老功能"。
2. **活的文档**：测试用例本身就在说明"这个函数应该怎么用、边界在哪"。
3. **敢于重构**：有测试兜底，才敢放心地整理代码。

> 一句话：测试不是"额外工作"，而是给未来的自己买的一份"改代码不心慌"的保险。

### 6.2 两种测试：单元测试 vs 集成测试

| | 单元测试（Unit Test） | 集成测试（Integration Test） |
|---|---|---|
| 测什么 | **一个函数**的输入输出 | **一条完整链路**（接口 → 路由 → 数据库 → 返回） |
| 例子 | `parse_capital("1.5亿") == 15000` | 注册 → 登录 → 上传表格 → 得到审核结果 |
| 特点 | 快、准、不碰数据库和网络 | 慢一点，但能发现"拼起来"才暴露的问题 |
| 本项目的文件 | `tests/test_audit.py` | `tests/test_api.py` |

**为什么两种都要？** 单元测试能快速定位"哪个函数错了"，集成测试能保证"各个部件合起来是通的"。两者互补。

### 6.3 pytest 是什么，怎么用

pytest 是 Python 最主流的测试框架。核心用法极简：**写一个函数，用 `assert` 断言结果，函数名以 `test_` 开头即可。**

```python
# test_audit.py 里的一个真实用例
def test_yi_convert(self):
    """'1.5亿' → 15000.0 万元（1 亿 = 10000 万）"""
    assert parse_capital("1.5亿") == 15000.0
```

`assert` 就是"断言"：如果后面那行条件为假，pytest 就报"这个测试失败"，并告诉你**期望值**和**实际值**各是多少。

运行测试：

```bash
cd src/backend
.venv/Scripts/python.exe -m pytest tests/ -v      # -v 显示每个用例的名字和结果
```

- 绿色 `PASSED` = 通过；红色 `FAILED` = 失败，会附上详细对比。
- 用 `-m pytest tests/test_audit.py` 只跑某一个文件。

### 6.4 三个关键机制（理解它们才算入门）

**① fixture：测试的"准备工作"**

每个测试都需要一个"干净的环境"。比如接口测试需要一个"空数据库"，否则上一个测试注册的用户会串到下一个测试里。

pytest 用 **fixture**（夹具）来统一准备这些环境。我们在 `tests/conftest.py` 里定义了一个 `client` fixture：

```python
@pytest.fixture
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test.db"          # 每个测试一个独立的临时数据库
    monkeypatch.setattr(main, "DB_PATH", str(db_file))
    main.init_db()                          # 建空表
    with TestClient(main.app) as c:         # 模拟浏览器的客户端
        yield c                             # 把 c 交给测试函数
```

任何测试函数只要在参数里写 `client`，pytest 就会自动把准备好的客户端传进去。**核心价值：测试之间完全隔离，互不污染。**

**② TestClient：不真开服务器也能发请求**

后端接口平时要靠 uvicorn 开一个 8000 端口才能访问。测试时总不能真的起一个服务器（慢、还占端口）。

FastAPI 提供了 **TestClient**：它不占端口、不起进程，直接"模拟浏览器"把请求发进应用内部，拿到响应。速度极快，约 3 秒跑完全部 51 个测试。

```python
resp = client.post("/api/register", json={"username": "alice", "password": "pass1234"})
assert resp.status_code == 200
```

**③ 环境变量要在 import 之前设**

这是本阶段最隐蔽的一个坑：`main.py` 在"被导入的那一刻"就执行 `init_db()` 建表，而表建在哪个文件，取决于导入时读到的 `DB_PATH` 环境变量。

所以 `conftest.py` 里必须**先把环境变量指向临时文件，再 `import main`**：

```python
os.environ.setdefault("DB_PATH", _scratch.name)   # 先设
import main                                        # 后导入，才能生效
```

> 这背后是一个通用道理：**模块加载时就会执行的"副作用"（建表、读配置），测试必须抢先一步控制它。**

### 6.5 实战：测试暴露出的三个真实问题

写测试的过程，本身就是一次"体检"。我们这次就靠测试揪出了三处问题：

| 问题 | 暴露方式 | 修复 |
|---|---|---|
| `datetime.utcnow()` 已弃用 | 运行时的 `DeprecationWarning` | 改用 `datetime.now(timezone.utc)` |
| `datetime.timezone` 访问不到 | 改完直接报 `AttributeError` | 补 `from datetime import timezone` |
| 测试密钥太短（15 字节） | PyJWT 的 `InsecureKeyLengthWarning` | 换 ≥32 字节的测试密钥 |

第三行尤其值得记：第一次改 `utcnow` 时我写成了 `datetime.timezone.utc`，结果报 `datetime.datetime has no attribute 'timezone'`。**原因是 `from datetime import datetime` 只导入了"类"，而 `timezone` 是另一个独立的类，得单独 `import timezone`。** 这类"导入方式的坑"，正是测试的价值——它把隐患变成了一眼能看到的报错。

### 6.6 一个诚实的提醒：还没到"完美"

- 目前测试只覆盖了**审核逻辑**和**主要接口**，前端交互（浏览器里点按钮）还没有自动化测试。
- 没有引入"覆盖率"指标（衡量"代码有多少行被测试跑到"）。等以后引入 CI（持续集成）再补。
- 有一条第三方库的弃用警告（Starlette 建议把测试客户端从 `httpx` 迁移到 `httpx2`），属上游库的版本演进，暂不影响使用，先记录在案。

---

## 自测清单（阶段 0）

- [ ] 我能说出 Python、Node.js、Git 各自的作用
- [ ] 我能画出 Git 的三个区（工作目录 → 暂存区 → 本地仓库 → 远程仓库）
- [ ] 我能解释 `git add`、`git commit`、`git push` 三者的区别
- [ ] 我能解释 `.gitignore` 的作用，以及为什么要屏蔽 Excel/文本文件
- [ ] 我理解"SSL 证书报错"大概是什么问题，以及排查的通用思路
- [ ] 我理解 `rebase` 是"把提交叠上去"、`conflict` 是"两边打架"

## 自测清单（阶段 9：测试）

- [ ] 我能说出单元测试和集成测试的区别，以及各自测什么
- [ ] 我能用 `assert` 写一个最简单的测试函数
- [ ] 我能解释 fixture 是干什么的，为什么测试要"隔离"
- [ ] 我能解释 TestClient 为什么不需要真的开端口
- [ ] 我能解释"环境变量要在 import 之前设"这个坑
- [ ] 我能说出测试帮我们发现的那三个问题是什么
