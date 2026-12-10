# 企业信息自动收集器 (Clipboard Monitor)

> 通过监听 Windows 剪贴板，自动识别并结构化保存企业工商信息，免去手工整理。
>
> A clipboard-monitoring tool that automatically detects and saves enterprise registration info copied from business-information websites.

---

## 项目背景

在整理企业名单时需要反复打开天眼查 / 企查查等网站，逐个查看并手工摘抄「企业名称 / 统一社会信用代码 / 注册资本」。这份工作机械且容易出错。

本工具把这一步自动化：**你只管复制，程序负责识别、提取、去重、落盘。** 启动程序后，在网页上 `Ctrl+A` → `Ctrl+C`，符合特征的企业信息就会被自动追加到输出文件中。

---

## 功能特性

| 特性 | 说明 |
| --- | --- |
| 剪贴板实时监听 | 轮询检测剪贴板变化，可配置间隔（默认 0.5 秒） |
| 智能内容识别 | 基于关键词命中数 + 内容长度双重判断，过滤掉零散复制操作 |
| 字段自动提取 | 从杂乱文本中正则提取企业名称、统一社会信用代码、注册资本 |
| 持久化去重 | 以统一社会信用代码为唯一键去重，程序重启后仍能识别历史记录 |
| 格式化输出 | 统一写入带编号的记录块，可直接用于后续处理 |
| 优雅退出 | `Ctrl+C` 停止并打印本次运行统计 |
| 零第三方服务 | 纯本地运行，不联网、不上传任何数据 |

---

## 环境要求

- **Python** 3.7 或更高版本
- **操作系统**：Windows / macOS / Linux 均可运行（提示音功能仅 Windows 有效）

---

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

依赖仅有一个：[pyperclip](https://pypi.org/project/pyperclip/)，用于跨平台读写剪贴板。

### 2. 启动程序

```bash
python main.py
```

### 3. 使用流程

1. 保持程序在后台运行
2. 打开天眼查 / 企查查等网站的企业详情页
3. 按 `Ctrl+A` 全选页面内容，再按 `Ctrl+C` 复制
4. 程序自动检测 → 识别 → 去重 → 保存
5. 目标企业全部收集完毕后，按 `Ctrl+C` 终止程序

---

## 输出格式

默认输出到 `output/所有企业信息.txt`（目录不存在时自动创建），每次保存追加一个记录块：

```
==================================================
企业 #001
企业名称: 某某科技有限公司
社会信用代码: 91110000MA01XXXXXX
注册资本: 500万人民币
==================================================
```

文件头部会在首次创建时写入生成时间，记录编号（`#001`、`#002` …）跨程序重启连续递增。

---

## 命令行参数

```bash
python main.py [选项]
```

| 参数 | 简写 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `--output` | `-o` | `output/所有企业信息.txt` | 指定输出文件路径 |
| `--interval` | `-i` | `0.5` | 剪贴板检查间隔（秒），必须 > 0 |
| `--verbose` | `-v` | 关闭 | 输出 DEBUG 级别日志 |

### 示例

```bash
python main.py                          # 使用默认配置启动
python main.py -o my_data.txt           # 指定输出文件名
python main.py -i 1.0                   # 检查间隔设为 1 秒（降低 CPU 占用）
python main.py -v                       # 打印详细日志，便于排查漏识别问题
```

命令行参数的优先级高于 `config.py` 中的配置。

---

## 配置说明

所有可调参数集中在 [config.py](config.py)，修改后重启程序生效。

### 输出配置

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `OUTPUT_FILENAME` | `所有企业信息.txt` | 输出文件名 |
| `OUTPUT_DIR` | `output` | 输出目录，相对路径基于运行时工作目录 |

### 监听配置

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `CLIPBOARD_CHECK_INTERVAL` | `0.5` | 轮询间隔（秒）。越小响应越快，CPU 占用越高；推荐 `0.3 ~ 1.0` |

### 内容过滤配置

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `MIN_CONTENT_LENGTH` | `100` | 内容最小字符数，低于此值直接忽略 |
| `MIN_KEYWORD_MATCHES` | `2` | 最少命中的关键词数，越大过滤越严格 |
| `ENTERPRISE_KEYWORDS` | 27 个 | 企业特征关键词表，可自由增删 |

内置关键词覆盖企业类型（`公司` `集团` `合作社`…）、工商登记字段（`法定代表人` `注册资本` `经营范围`…）、地址字段（`注册地址` `住所`…）等。

> **漏识别怎么办？** 把目标网站的字段名加进 `ENTERPRISE_KEYWORDS`，或用 `-v` 查看 DEBUG 日志中实际命中的关键词数。

### 去重配置

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `ENABLE_DEDUPLICATION` | `True` | 是否开启去重 |
| `HASH_ALGORITHM` | `md5` | 哈希算法，可选 `md5` / `sha256` |

去重键的选取优先级：**统一社会信用代码** → 提取失败时退回**企业名称**。启动时会扫描输出文件重建哈希集合，因此重启程序不会导致重复写入。

### 其他配置

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `ENABLE_CONTENT_CLEANUP` | `True` | 是否清理多余空行与行首尾空白 |
| `LOG_LEVEL` | `INFO` | 日志级别：`DEBUG` / `INFO` / `WARNING` / `ERROR` |
| `SHOW_WELCOME_BANNER` | `True` | 启动时是否显示横幅 |
| `PLAY_SOUND_ON_SAVE` | `False` | 每次保存播放提示音（仅 Windows） |

---

## 项目结构

```
clipboard_monitor/
├── main.py               # 程序入口：参数解析、横幅打印、异常处理
├── clipboard_monitor.py  # 核心类 ClipboardMonitor：监听、过滤、提取、保存
├── config.py             # 全部可配置常量
├── requirements.txt      # 依赖列表
└── output/               # 运行时自动创建，存放收集结果（已 gitignore）
```

### 核心处理流程

```
剪贴板变化
   │
   ├─ 内容长度 >= MIN_CONTENT_LENGTH ?          否 → 丢弃
   ├─ 关键词命中数 >= MIN_KEYWORD_MATCHES ?     否 → 丢弃
   ├─ 统一社会信用代码 / 企业名称 已存在 ?      是 → 丢弃
   │
   └─ 提取三个字段 → 追加写入输出文件
```

`ClipboardMonitor` 也可以作为模块单独调用：

```python
from clipboard_monitor import ClipboardMonitor

monitor = ClipboardMonitor(output_filepath="output/result.txt")
monitor.run()          # 阻塞式监听，Ctrl+C 退出
monitor.print_statistics()
```

---

## 常见问题

**Q：程序完全不保存内容？**
先用 `python main.py -v` 运行，查看 DEBUG 日志里的「关键词匹配不足」提示。若确实命中了目标网站字段却仍被丢弃，说明该网站字段名不在关键词表中，请补充 `ENTERPRISE_KEYWORDS`。

**Q：企业名称显示为「未知企业」？**
表示三个提取策略都未命中（页面结构特殊）。此时**信用代码与注册资本通常仍能正确提取**，去重也依然按信用代码生效。可按需扩展 `clipboard_monitor.py` 中的 `extract_company_name()`。

**Q：重复复制同一家企业会写入两次吗？**
不会。去重以统一社会信用代码为键，且重启后仍生效。

**Q：运行时 CPU 占用偏高？**
调大 `CLIPBOARD_CHECK_INTERVAL`（如设为 `1.0`）。

**Q：输出文件被 Excel/WPS 占用导致写入失败？**
程序会打印权限错误并继续运行。请关闭占用该文件的程序，或换个输出路径。

---

## 使用须知

本工具仅用于**提升自身数据整理效率**。抓取、存储和使用第三方网站数据时，请遵守目标网站的服务条款、`robots.txt` 约定以及《个人信息保护法》《数据安全法》等相关法律法规，不得用于批量爬取、商业转售或其他侵权用途。

仓库中的 `.gitignore` 已屏蔽 `output/` 与 `*.txt`，**收集到的真实企业数据不会被提交到版本库**，请在分享或开源本项目时确认这一点。

---

## License

MIT
