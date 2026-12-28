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

import io
import logging
import os
import re
import sqlite3
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import jwt
import pandas as pd
from fastapi import FastAPI, Header, HTTPException, Depends, UploadFile, File
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from audit import audit_dataframe, summarize

# ============================================================
# 一、配置：从"环境变量"读取，而不是写死在代码里
# ============================================================
# 为什么这里要改成读环境变量？因为"开发环境"和"生产环境"的配置不一样：
#   - 开发：密钥随便写，数据库放本目录，CORS 放开
#   - 生产：密钥必须强随机且保密，数据库挂载到数据卷，CORS 收紧到真实域名
# 把配置交给环境变量，代码就能"一套代码跑所有环境"，只改环境变量不改代码。
# 这叫 12-Factor 应用里的第三原则："配置与代码分离"。

def _env(name: str, default: str) -> str:
    """读取环境变量，没有就返回默认值。集中写成一个函数，方便统一处理。"""
    value = os.environ.get(name)
    return value if value else default


# 令牌签名密钥：生产环境必须通过 SECRET_KEY 环境变量注入一个强随机值。
# 这里的默认值只是"开发用"，如果带着它上线，任何人都能伪造登录令牌。
SECRET_KEY = _env("SECRET_KEY", "dev-secret-key-please-change-in-production")

# 数据库文件路径：生产环境（Docker）里会把它指到挂载的数据卷，如 /data/employment.db，
# 这样容器重启数据也不会丢。
DB_PATH = _env("DB_PATH", "employment.db")

# 允许跨域的前端来源。开发时是 127.0.0.1:5500；生产时前端和后端同源（经 Nginx 反代），
# 其实不涉及跨域，但保留这个配置以便将来接入独立前端域名。
CORS_ORIGINS = _env("CORS_ORIGINS", "*")   # 多个来源用英文逗号分隔


# ============================================================
# 二、创建 FastAPI 应用实例
# ============================================================
# FastAPI(...) 就是"创建一个后端应用"。后面的接口都挂在这个 app 上。
app = FastAPI(
    title="就业信息审核平台",
    description="企业信息采集与就业数据审核的后端服务",
    version="0.1.0",
)

# ============================================================
# OPTIONS 预检兜底（用中间件，而不是通配路由）
# ============================================================
# 某些浏览器/预览环境发出的预检请求头不完整，CORSMiddleware 不会接管，
# 需要一个兜底返回 200。早先我们用 @app.options("/{path:path}") 做这件事，
# 但通配路由会匹配"所有路径"：访问不存在的 GET /api/xxx 时，路由表找到了
# 这个 OPTIONS 路由却不允许 GET，于是错误地返回 405 而不是 404。
# 改用"中间件"在路由匹配之前拦截，就不会污染正常路由的 404 语义。
@app.middleware("http")
async def options_fallback(request, call_next):
    is_proper_preflight = (
        "origin" in request.headers
        and "access-control-request-method" in request.headers
    )
    if request.method == "OPTIONS" and not is_proper_preflight:
        return JSONResponse({"status": "ok"})
    return await call_next(request)


# ============================================================
# 跨域支持（CORS）
# ============================================================
# 浏览器出于安全，默认禁止网页跨域请求（不同端口也算跨域）。
# 前端页面（如 127.0.0.1:5500）请求后端（127.0.0.1:8000）就是跨域，
# 必须在这里"放行"，否则前端 fetch 会被浏览器拦截。
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in CORS_ORIGINS.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 上传限制：与 Nginx 的 client_max_body_size 20m 保持一致。
# openpyxl 只能读 .xlsx（老式 .xls 需要另一个库），所以明确只接受 .xlsx。
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_EXCEL_EXT = ".xlsx"

logger = logging.getLogger("employment_verification")


# ============================================================
# 二·补、统一错误响应格式
# ============================================================
# 默认情况下，FastAPI 的错误返回格式五花八门：
#   - 手写 HTTPException → {"detail": "用户名已存在"}（中文字符串）
#   - 参数校验失败      → {"detail": [{"type":"missing","loc":[...],...}]}（英文数组）
#   - 未捕获异常        → 纯文本 "Internal Server Error"
# 前端要分别处理三种格式，很脆弱。统一成：
#   {"detail": "给用户看的中文提示", "code": "错误码"}
# 这样前端只需读 err.detail 即可，错误码方便将来排障或做多语言。

def _error_response(status_code: int, detail: str, code: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": detail, "code": code})


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc: RequestValidationError):
    """把 Pydantic 的英文技术报错，翻译成人能看懂的中文提示。"""
    errors = exc.errors()
    first = errors[0] if errors else {}
    # loc 形如 ("body", "content")，去掉 "body" 后就是字段名
    field = ".".join(str(p) for p in first.get("loc", ()) if p != "body") or "请求体"
    err_type = first.get("type")
    if err_type == "missing":
        msg = f"缺少必填项「{field}」"
    elif "type" in str(err_type):
        msg = f"「{field}」的数据类型不正确"
    else:
        msg = f"「{field}」格式不正确"
    return _error_response(422, f"请求参数有误：{msg}", "VALIDATION_ERROR")


@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc: HTTPException):
    """业务异常（我们主动 raise 的）：保留状态码和中文提示，补上错误码。"""
    code = {400: "BAD_REQUEST", 401: "UNAUTHORIZED", 403: "FORBIDDEN"}.get(
        exc.status_code, "HTTP_ERROR"
    )
    return _error_response(exc.status_code, str(exc.detail), code)


@app.exception_handler(StarletteHTTPException)
async def starlette_http_exception_handler(request, exc: StarletteHTTPException):
    """框架级异常（如 404 接口不存在、405 方法不允许）。"""
    detail = {404: "请求的接口不存在", 405: "不支持的请求方式"}.get(
        exc.status_code, str(exc.detail)
    )
    return _error_response(exc.status_code, detail, "HTTP_ERROR")


@app.exception_handler(Exception)
async def unhandled_exception_handler(request, exc: Exception):
    """兜底：未预料到的异常写进服务端日志，但只给用户看通用提示，避免泄露内部细节。"""
    logger.exception("未处理的异常 %s %s", request.method, request.url.path)
    return _error_response(500, "服务器内部错误，请稍后重试", "INTERNAL_ERROR")


# ============================================================
# 三、复用旧工具的核心算法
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
# 数据库操作（SQLite）
# ============================================================
# 数据库 = "持久化仓库"：数据存进去，程序重启也不会丢。
# SQLite 是"零配置"的数据库——不用装服务器，数据就存在一个文件里。
# 我们用手写 SQL 操作它，能最直观地理解"数据库到底在做什么"。

# 数据库文件路径的定义见文件开头"一、配置"里的 DB_PATH（从环境变量读取）。


def init_db() -> None:
    """初始化数据库：创建用户表和企业信息表（如果不存在）"""
    conn = sqlite3.connect(DB_PATH)   # 连接数据库（文件不存在会自动创建）
    cursor = conn.cursor()            # 拿到"游标"，用它执行 SQL
    # 用户表：存账号和密码哈希（绝不明文存密码）
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,                 -- 用户名（唯一）
            password_hash TEXT NOT NULL,                   -- 密码哈希（不是明文！）
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
        """
    )
    # 企业信息表：加 user_id，用于"每个用户只看自己的数据"
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS companies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,          -- 主键：自动递增的唯一编号
            user_id INTEGER,                               -- 归属哪个用户
            company_name TEXT NOT NULL,                    -- 企业名称
            credit_code TEXT,                              -- 信用代码
            registered_capital TEXT,                       -- 注册资本
            created_at TEXT DEFAULT (datetime('now', 'localtime'))  -- 创建时间
        )
        """
    )
    conn.commit()   # 提交（保存）更改
    conn.close()    # 关闭连接


def save_company(user_id: int, name: str, credit_code: str, capital: str) -> bool:
    """保存一条企业信息；同一用户下信用代码已存在则跳过，返回 False"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # 先查：这个用户名下，这个信用代码是否已存在？
    cursor.execute(
        "SELECT id FROM companies WHERE user_id = ? AND credit_code = ?",
        (user_id, credit_code),
    )
    if cursor.fetchone():
        conn.close()
        return False   # 已存在，跳过
    # 插入新记录（? 是占位符，能防止 SQL 注入攻击）
    cursor.execute(
        "INSERT INTO companies (user_id, company_name, credit_code, registered_capital) VALUES (?, ?, ?, ?)",
        (user_id, name, credit_code, capital),
    )
    conn.commit()
    conn.close()
    return True


def list_companies(user_id: int) -> list:
    """查询某用户的所有企业信息，按编号倒序（最新入库的在前）"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, company_name, credit_code, registered_capital FROM companies WHERE user_id = ? ORDER BY id DESC",
        (user_id,),
    )
    rows = cursor.fetchall()   # 取回所有行
    conn.close()
    # 把每行转成字典，方便直接返回成 JSON
    return [
        {"id": r[0], "company_name": r[1], "credit_code": r[2], "registered_capital": r[3]}
        for r in rows
    ]


# 应用启动时先建表（模块加载时执行一次）
init_db()


def get_enterprise_dict(user_id: int) -> dict:
    """
    把某用户企业库里的数据，组装成审核逻辑需要的样子：
        {"企业名称": {"credit_code": "...", "registered_capital": "..."}}
    审核时拿书院表格的"单位"来这里查，查不到就说明这家企业没采集过。
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT company_name, credit_code, registered_capital FROM companies WHERE user_id = ?",
        (user_id,),
    )
    rows = cursor.fetchall()
    conn.close()
    return {
        r[0]: {"credit_code": r[1], "registered_capital": r[2]}
        for r in rows
    }


# ============================================================
# 用户认证（密码哈希 + JWT 令牌）
# ============================================================
# 核心安全原则：绝不明文存密码。用"哈希"把密码变成不可逆的乱码。
# SECRET_KEY（令牌签名密钥）的定义见文件开头"一、配置"，从环境变量读取。


def hash_password(password: str) -> str:
    """把明文密码哈希成"盐:哈希值"（不可逆）"""
    salt = secrets.token_hex(16)   # 每个用户随机生成一把"盐"
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000)
    return salt + ":" + dk.hex()   # 存成 "盐:哈希值"


def verify_password(password: str, stored: str) -> bool:
    """校验密码是否正确：用同样的盐哈希后比对"""
    salt, expected = stored.split(":")
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000)
    return dk.hex() == expected


def create_token(user_id: int, username: str) -> str:
    """登录成功后签发 JWT 令牌（有效期 24 小时）"""
    payload = {
        "user_id": user_id,
        "username": username,
        # 用带时区的时间（utcnow() 已弃用），避免"本地时间 vs UTC"的歧义
        "exp": datetime.now(timezone.utc) + timedelta(hours=24),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm="HS256")


def decode_token(token: str):
    """解析并校验 JWT 令牌；无效或过期则返回 None"""
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def get_current_user(authorization: str = Header(None)) -> dict:
    """从请求头的 Authorization 里取出令牌并解析出当前用户。
    这是"受保护接口"的守门人：没令牌或令牌无效就拒绝（401）。"""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="未登录")
    token = authorization[7:]   # 去掉 "Bearer " 前缀
    payload = decode_token(token)
    if payload is None:
        raise HTTPException(status_code=401, detail="令牌无效或已过期")
    return payload


# ============================================================
# 四、定义数据模型（请求体和响应体的"格式约定"）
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
    saved: bool               # 是否新入库（False 表示已存在或未保存）


class RegisterRequest(BaseModel):
    """注册接口的请求体"""
    username: str
    password: str


class LoginRequest(BaseModel):
    """登录接口的请求体"""
    username: str
    password: str


class AuthResult(BaseModel):
    """注册/登录接口的响应体"""
    token: str       # JWT 令牌
    username: str    # 用户名


# ============================================================
# 五、定义接口（API 端点）
# ============================================================
# 一个接口 = 一条路径 + 一种 HTTP 方法 + 一个处理函数。
# @app.get(...)  表示"用 GET 方法访问这条路径"
# @app.post(...) 表示"用 POST 方法访问这条路径"


@app.get("/")
def read_root():
    """健康检查接口：确认服务正在运行"""
    return {"message": "就业信息审核平台后端运行中", "status": "ok"}


@app.post("/api/register", response_model=AuthResult)
def register(req: RegisterRequest):
    """注册接口：创建新账号，返回令牌（注册即登录）"""
    # 输入校验：在碰数据库之前先挡掉非法输入，避免脏数据入库
    username = req.username.strip()
    if not (2 <= len(username) <= 30):
        raise HTTPException(status_code=400, detail="用户名需为 2~30 个字符")
    if len(req.password) < 6:
        raise HTTPException(status_code=400, detail="密码至少需要 6 位")

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # 用户名是否已存在？
    cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
    if cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=400, detail="用户名已存在")
    # 哈希密码后存库（绝不明文存）
    cursor.execute(
        "INSERT INTO users (username, password_hash) VALUES (?, ?)",
        (username, hash_password(req.password)),
    )
    conn.commit()
    user_id = cursor.lastrowid   # 刚插入的记录 id
    conn.close()
    return AuthResult(token=create_token(user_id, username), username=username)


@app.post("/api/login", response_model=AuthResult)
def login(req: LoginRequest):
    """登录接口：校验用户名密码，返回令牌"""
    username = req.username.strip()
    if not username or not req.password:
        raise HTTPException(status_code=400, detail="请输入用户名和密码")

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id, password_hash FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    if row is None or not verify_password(req.password, row[1]):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    return AuthResult(token=create_token(row[0], username), username=username)


@app.post("/api/identify", response_model=IdentifyResult)
def identify_company(req: IdentifyRequest, user: dict = Depends(get_current_user)):
    """
    企业信息识别接口（需登录）：
    前端把用户粘贴的文本发过来，后端识别出企业名称、信用代码、注册资本，
    识别成功则存入"当前用户"的企业库（同一用户下信用代码已存在则跳过）。
    """
    content = req.content.strip()
    if not content:
        raise HTTPException(status_code=400, detail="内容为空，请先复制企业信息")
    name = extract_company_name(content)
    code = extract_credit_code(content)
    capital = extract_registered_capital(content)

    # 识别成功才入库（名称未知或信用代码缺失则不存）
    saved = False
    if name != "未知企业" and code != "未获取":
        saved = save_company(user["user_id"], name, code, capital)

    return IdentifyResult(
        company_name=name,
        credit_code=code,
        registered_capital=capital,
        saved=saved,
    )


@app.get("/api/companies")
def get_companies(user: dict = Depends(get_current_user)):
    """企业信息库接口（需登录）：只返回当前用户的企业"""
    return list_companies(user["user_id"])


# ============================================================
# 六、Excel 审核接口（阶段 7 核心）
# ============================================================
# 与前几个接口的区别：前面收发的是 JSON，这里收发的是"文件"。
# 文件不能用 JSON 传，要用 multipart/form-data（表单上传）。
# FastAPI 用 UploadFile 类型接收，前端用 FormData 发送。


async def read_excel(upload: UploadFile):
    """把一个上传的 Excel 文件读成 pandas 的 DataFrame"""
    filename = upload.filename or "未命名文件"
    raw = await upload.read()          # 读取文件的原始字节
    if not raw:
        raise HTTPException(status_code=400, detail=f"文件「{filename}」是空的")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail=f"文件「{filename}」超过 20MB 限制")
    if not filename.lower().endswith(ALLOWED_EXCEL_EXT):
        raise HTTPException(
            status_code=400,
            detail=f"文件「{filename}」不是 .xlsx 格式，请另存为 .xlsx 后重试",
        )
    try:
        # io.BytesIO 把"内存里的字节"伪装成"文件对象"，pandas 才能读
        return pd.read_excel(io.BytesIO(raw), engine="openpyxl")
    except Exception:
        # 不要把 pandas 的英文技术细节直接抛给用户，给一条可执行的提示即可
        raise HTTPException(
            status_code=400,
            detail=f"无法解析「{filename}」，请确认文件未损坏且包含有效工作表",
        )


@app.post("/api/audit")
async def audit_excel(
    book_file: UploadFile = File(...),          # 书院表格（必传）
    total_file: UploadFile = File(None),        # 全校总表（选传）
    user: dict = Depends(get_current_user),
):
    """
    审核接口（需登录）：
    接收书院表格 +（可选）全校总表，用当前用户的企业库做比对，
    逐行判定"通过 / 待确认 / 不通过"，并返回原因。
    """
    book_df = await read_excel(book_file)
    total_df = await read_excel(total_file) if total_file is not None else None

    # 没有企业库就没法比对，提前拦下并给出明确提示
    enterprise_dict = get_enterprise_dict(user["user_id"])
    if not enterprise_dict:
        raise HTTPException(
            status_code=400,
            detail="你的企业库还是空的，请先到「企业采集」页录入企业信息",
        )

    rows = audit_dataframe(book_df, total_df, enterprise_dict)
    return {"summary": summarize(rows), "rows": rows}


@app.post("/api/audit/export")
async def export_audit(
    book_file: UploadFile = File(...),
    total_file: UploadFile = File(None),
    user: dict = Depends(get_current_user),
):
    """
    导出接口（需登录）：重跑一遍审核，把结果写成 Excel 文件返回给浏览器下载。
    为什么"重跑一遍"而不是把结果存在服务器上？
    因为这样后端不需要保存任何状态（无状态），多用户并发时不会互相串数据。
    """
    book_df = await read_excel(book_file)
    total_df = await read_excel(total_file) if total_file is not None else None
    enterprise_dict = get_enterprise_dict(user["user_id"])
    rows = audit_dataframe(book_df, total_df, enterprise_dict)

    # 组装成一张新表：中文列名，方便直接交给老师看
    out_df = pd.DataFrame([
        {
            "审核状态": r["status"],
            "单位名称": r["unit"],
            "本次上报人数": r["report_count"],
            "注册资本": r["capital"],
            "统一社会信用代码": r["credit_code"],
            "匹配方式": r["match_type"],
            "匹配到的库中名称": r["matched"],
            "原因": r["reason"] or "—",     # 空字符串在 Excel 里会显示成 NaN，用破折号更易读
        }
        for r in rows
    ])

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        out_df.to_excel(writer, index=False, sheet_name="审核结果")
    buffer.seek(0)   # 写完后把"读指针"拨回开头，否则下载到的是空文件

    # 中文文件名要经过 URL 百分号编码才能放进 HTTP 头。
    # 原因：HTTP 响应头只能用 latin-1 字符集，直接写中文会抛 UnicodeEncodeError。
    # 这也是 RFC 5987 规定的写法：filename*=UTF-8''<百分号编码后的名字>
    filename_ascii = "audit-result.xlsx"
    filename_utf8 = quote("审核结果.xlsx")

    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"{filename_ascii}\"; "
                f"filename*=UTF-8''{filename_utf8}"
            ),
            # 跨域时前端 JS 需要读到这个头才能拿到文件名
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


# 注：OPTIONS 预检兜底已移到文件上方的 options_fallback 中间件，
# 避免通配路由把不存在的 GET 接口变成 405（详见该中间件注释）。
