"""
就业信息审核平台 - 后端服务（入口文件）
==========================================
用 FastAPI 把「企业信息识别」等逻辑包装成网页可调用的接口。

本文件是后端的启动入口，负责：
1. 创建 FastAPI 应用实例
2. 复用旧工具的核心算法（正则提取企业信息）
3. 定义接口（API 端点）

运行方式：
    uvicorn main:app --reload

运行后可以：
    - 打开 http://127.0.0.1:8000        查看健康检查
    - 打开 http://127.0.0.1:8000/docs   查看自动生成的接口文档
"""

import re

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# ============================================================
# 一、创建 FastAPI 应用实例
# ============================================================
# FastAPI(...) 就是"创建一个后端应用"。后面的接口都挂在这个 app 上。
app = FastAPI(
    title="就业信息审核平台",
    description="企业信息采集与就业数据审核的后端服务",
    version="0.1.0",
)

# ============================================================
# 跨域支持（CORS）
# ============================================================
# 浏览器出于安全，默认禁止网页跨域请求（不同端口也算跨域）。
# 前端页面（如 127.0.0.1:5500）请求后端（127.0.0.1:8000）就是跨域，
# 必须在这里"放行"，否则前端 fetch 会被浏览器拦截。
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],      # 允许所有来源（开发阶段简单处理，上线再收紧）
    allow_methods=["*"],      # 允许所有 HTTP 方法
    allow_headers=["*"],      # 允许所有请求头
)


# ============================================================
# 二、复用旧工具的核心算法
# ============================================================
# 以下三个函数来自旧工具 legacy/clipboard_monitor/clipboard_monitor.py，
# 原样迁移过来（只是去掉了 self，改成普通函数）。
# 这就是"整合"的意义：算法不用重写，换一层"外壳"就能被网页调用。

# 公司类型后缀（用于从文本中识别公司名），长的放前面优先匹配
COMPANY_SUFFIXES = [
    "有限责任公司",
    "有限公司",
    "股份有限公司",
    "股份公司",
    "集团有限公司",
    "集团公司",
    "合伙企业",
    "有限合伙",
    "无限公司",
]
COMPANY_SUFFIXES.sort(key=len, reverse=True)


def extract_company_name(content: str) -> str:
    """从文本中提取企业名称（多策略，按优先级）"""
    # 策略1：匹配 "企业名称：XXX"
    m = re.search(r"企业名称[：:]\s*(.+)", content)
    if m and m.group(1).strip():
        return m.group(1).strip()

    # 策略2：匹配 "公司名称：XXX"
    m = re.search(r"公司名称[：:]\s*(.+)", content)
    if m and m.group(1).strip():
        return m.group(1).strip()

    # 策略3：匹配 "名称：XXX公司"
    m = re.search(r"名\s*称[：:]\s*(.+?公司)", content)
    if m and m.group(1).strip():
        return m.group(1).strip()

    # 策略4：匹配包含公司类型后缀的行
    for line in content.split("\n"):
        line = line.strip()
        for suffix in COMPANY_SUFFIXES:
            if suffix in line:
                name_pattern = r"[\u4e00-\u9fa5A-Za-z0-9（）()\-\s]+" + re.escape(suffix)
                nm = re.search(name_pattern, line)
                if nm:
                    name = re.sub(r"^[：:，,\s]+", "", nm.group(0).strip())
                    if len(name) > 2:
                        return name

    return "未知企业"


def extract_credit_code(content: str) -> str:
    """提取统一社会信用代码（18 位字母数字组合）"""
    m = re.search(r"统一社会信用代码[：:]\s*([A-Za-z0-9]+)", content)
    if m:
        return m.group(1).strip()
    m = re.search(r"社会信用代码[：:]\s*([A-Za-z0-9]+)", content)
    if m:
        return m.group(1).strip()
    return "未获取"


def extract_registered_capital(content: str) -> str:
    """提取注册资本"""
    m = re.search(r"注册资本[：:]\s*(.+)", content)
    if m:
        return m.group(1).strip()
    return "未获取"


# ============================================================
# 三、定义数据模型（请求体和响应体的"格式约定"）
# ============================================================
# Pydantic 是 FastAPI 自带的库，用来定义"数据长什么样"。
# 它就像一份"合同"：前端必须按这个格式传数据，后端按这个格式返回。


class IdentifyRequest(BaseModel):
    """企业信息识别接口的请求体：前端要传什么进来"""
    content: str  # 用户粘贴的企业信息文本


class IdentifyResult(BaseModel):
    """企业信息识别接口的响应体：后端会返回什么"""
    company_name: str         # 企业名称
    credit_code: str          # 社会信用代码
    registered_capital: str   # 注册资本


# ============================================================
# 四、定义接口（API 端点）
# ============================================================
# 一个接口 = 一条路径 + 一种 HTTP 方法 + 一个处理函数。
# @app.get(...)  表示"用 GET 方法访问这条路径"
# @app.post(...) 表示"用 POST 方法访问这条路径"


@app.get("/")
def read_root():
    """健康检查接口：确认服务正在运行"""
    return {"message": "就业信息审核平台后端运行中", "status": "ok"}


@app.post("/api/identify", response_model=IdentifyResult)
def identify_company(req: IdentifyRequest):
    """
    企业信息识别接口：
    前端把用户粘贴的文本发过来，后端识别出企业名称、信用代码、注册资本。

    输入（请求体）：
        { "content": "企业名称：某某科技\n统一社会信用代码：91110000MA01XXXXXX\n注册资本：500万" }
    输出（响应体）：
        { "company_name": "某某科技", "credit_code": "91110000MA01XXXXXX", "registered_capital": "500万" }
    """
    content = req.content
    return IdentifyResult(
        company_name=extract_company_name(content),
        credit_code=extract_credit_code(content),
        registered_capital=extract_registered_capital(content),
    )


@app.options("/{path:path}")
def preflight_handler(path: str):
    """
    兜底处理所有 OPTIONS 预检请求。
    正常情况下 CORSMiddleware 会拦截带完整预检头的 OPTIONS；
    但某些浏览器/预览环境的预检头不完整，会漏到这里，导致 405。
    用这个路由兜底，让所有 OPTIONS 都返回 200，前端 fetch 才能成功。
    """
    return {"status": "ok"}
