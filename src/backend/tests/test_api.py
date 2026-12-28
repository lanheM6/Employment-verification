"""
接口集成测试（test_api.py）
============================
和单元测试的区别：集成测试走「整条链路」——模拟浏览器发 HTTP 请求，
经过路由 → 认证 → 数据库 → 返回，验证各部件"拼起来"是否正常。

TestClient 不会真的开端口，而是直接调用 FastAPI 应用，速度快、可重复。

运行方式（在 src/backend 目录下）：
    ./.venv/Scripts/python.exe -m pytest tests/test_api.py -v
"""

import io

import pandas as pd

# 注意：conftest.py 里的 client fixture 会自动提供"独立临时数据库"。
# 所以这里测试注册的用户、存的企业，都不会落到真实开发数据库里。


# ============================================================
# 小工具函数
# ============================================================
def register(client, username="alice", password="pass1234"):
    """注册一个用户，返回带令牌的请求头（Authorization: Bearer <token>）"""
    resp = client.post("/api/register", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["token"]
    return {"Authorization": f"Bearer {token}"}


def make_xlsx(df: pd.DataFrame) -> io.BytesIO:
    """把一个 DataFrame 转成内存里的 .xlsx 文件对象（供上传用）"""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False)
    buf.seek(0)
    return buf


XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ============================================================
# 健康检查 & 认证
# ============================================================
class TestHealthAndAuth:
    def test_health_check(self, client):
        """根路径应返回服务正常"""
        resp = client.get("/")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    def test_register_returns_token(self, client):
        """注册成功应返回 JWT 令牌和用户名"""
        resp = client.post("/api/register", json={"username": "alice", "password": "pass1234"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["username"] == "alice"
        assert data["token"]  # 令牌非空

    def test_register_duplicate_rejected(self, client):
        """重复注册同名用户，应返回 400"""
        client.post("/api/register", json={"username": "bob", "password": "pass1234"})
        resp = client.post("/api/register", json={"username": "bob", "password": "pass1234"})
        assert resp.status_code == 400
        assert "已存在" in resp.json()["detail"]

    def test_login_success_and_wrong_password(self, client):
        """登录：密码对则 200，密码错则 401"""
        register(client, "carol", "right-pass")
        ok = client.post("/api/login", json={"username": "carol", "password": "right-pass"})
        assert ok.status_code == 200
        bad = client.post("/api/login", json={"username": "carol", "password": "wrong-pass"})
        assert bad.status_code == 401

    def test_login_unknown_user(self, client):
        """登录不存在的用户，应返回 401"""
        resp = client.post("/api/login", json={"username": "ghost", "password": "x"})
        assert resp.status_code == 401


# ============================================================
# 受保护接口的鉴权
# ============================================================
class TestAuthRequired:
    def test_identify_without_token_rejected(self, client):
        """不带令牌调用 /api/identify，应返回 401"""
        resp = client.post("/api/identify", json={"content": "企业名称：某公司"})
        assert resp.status_code == 401

    def test_companies_without_token_rejected(self, client):
        """不带令牌查询企业库，应返回 401"""
        resp = client.get("/api/companies")
        assert resp.status_code == 401

    def test_invalid_token_rejected(self, client):
        """伪造/无效令牌，应返回 401"""
        resp = client.get("/api/companies", headers={"Authorization": "Bearer not-a-real-token"})
        assert resp.status_code == 401


# ============================================================
# 企业识别 + 企业库 + 数据隔离
# ============================================================
IDENTIFY_TEXT = (
    "企业名称：杭州恒众物联科技有限公司\n"
    "统一社会信用代码：91330106MA28YQ1Q0W\n"
    "注册资本：1000万人民币\n"
)


class TestIdentifyAndIsolation:
    def test_identify_extracts_fields(self, client):
        """识别接口应抽出企业名、信用代码、注册资本，并入库"""
        headers = register(client, "alice")
        resp = client.post("/api/identify", json={"content": IDENTIFY_TEXT}, headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["company_name"] == "杭州恒众物联科技有限公司"
        assert data["credit_code"] == "91330106MA28YQ1Q0W"
        assert data["registered_capital"] == "1000万人民币"
        assert data["saved"] is True  # 第一次识别，新入库

    def test_identify_duplicate_not_saved(self, client):
        """同一信用代码重复识别，saved 应为 False（不重复入库）"""
        headers = register(client, "alice")
        client.post("/api/identify", json={"content": IDENTIFY_TEXT}, headers=headers)
        resp = client.post("/api/identify", json={"content": IDENTIFY_TEXT}, headers=headers)
        assert resp.json()["saved"] is False

    def test_companies_list_only_own(self, client):
        """企业库接口只返回当前用户自己的数据"""
        headers = register(client, "alice")
        client.post("/api/identify", json={"content": IDENTIFY_TEXT}, headers=headers)
        resp = client.get("/api/companies", headers=headers)
        assert resp.status_code == 200
        companies = resp.json()
        assert len(companies) == 1
        assert companies[0]["company_name"] == "杭州恒众物联科技有限公司"

    def test_data_isolation_between_users(self, client):
        """用户 A 的企业，用户 B 看不到（数据隔离）"""
        headers_a = register(client, "alice")
        client.post("/api/identify", json={"content": IDENTIFY_TEXT}, headers=headers_a)

        headers_b = register(client, "bob")
        resp_b = client.get("/api/companies", headers=headers_b)
        assert resp_b.status_code == 200
        assert resp_b.json() == []  # B 的企业库是空的


# ============================================================
# Excel 审核接口
# ============================================================
class TestAuditEndpoint:
    def _seed_company(self, client, headers):
        """先录入一家企业，让企业库非空"""
        client.post("/api/identify", json={"content": IDENTIFY_TEXT}, headers=headers)

    def test_audit_empty_library_rejected(self, client):
        """企业库为空时审核，应返回 400 并给出明确提示"""
        headers = register(client, "alice")
        book = make_xlsx(pd.DataFrame({"单位": ["杭州恒众物联科技有限公司"], "本次上报人数": [1]}))
        resp = client.post(
            "/api/audit",
            files={"book_file": ("book.xlsx", book, XLSX_MIME)},
            headers=headers,
        )
        assert resp.status_code == 400
        assert "企业库" in resp.json()["detail"]

    def test_audit_full_flow(self, client):
        """完整审核：录入企业 → 上传表格 → 得到汇总和逐行结果"""
        headers = register(client, "alice")
        self._seed_company(client, headers)

        book = make_xlsx(
            pd.DataFrame(
                {
                    "单位": ["杭州恒众物联科技有限公司", "某家不存在的小公司"],
                    "本次上报人数": [1, 2],
                }
            )
        )
        resp = client.post(
            "/api/audit",
            files={"book_file": ("book.xlsx", book, XLSX_MIME)},
            headers=headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["summary"]["total"] == 2
        assert data["summary"]["passed"] == 1
        assert data["summary"]["failed"] == 1
        # 第一行应「通过」，第二行应「不通过」
        assert data["rows"][0]["status"] == "通过"
        assert data["rows"][1]["status"] == "不通过"

    def test_export_returns_excel(self, client):
        """导出接口应返回一个可下载的 .xlsx 文件"""
        headers = register(client, "alice")
        self._seed_company(client, headers)

        book = make_xlsx(pd.DataFrame({"单位": ["杭州恒众物联科技有限公司"], "本次上报人数": [1]}))
        resp = client.post(
            "/api/audit/export",
            files={"book_file": ("book.xlsx", book, XLSX_MIME)},
            headers=headers,
        )
        assert resp.status_code == 200
        # 响应类型应是 Excel 文件
        assert "spreadsheetml" in resp.headers["content-type"]
        # 下载到的内容应是合法的 xlsx（能用 pandas 读回来）
        content = resp.content
        assert content.startswith(b"PK")  # xlsx 本质是 zip，以 "PK" 开头
        df = pd.read_excel(io.BytesIO(content), engine="openpyxl")
        assert "审核状态" in df.columns
        assert len(df) == 1


# ============================================================
# 输入校验 & 统一错误响应格式（阶段 9）
# ============================================================
class TestValidationAndErrorFormat:
    def test_register_rejects_short_username(self, client):
        """用户名少于 2 字符 → 400，且返回统一错误格式"""
        resp = client.post("/api/register", json={"username": "a", "password": "pass1234"})
        assert resp.status_code == 400
        body = resp.json()
        assert "2~30" in body["detail"]
        assert body["code"] == "BAD_REQUEST"

    def test_register_rejects_short_password(self, client):
        """密码少于 6 位 → 400"""
        resp = client.post("/api/register", json={"username": "alice", "password": "123"})
        assert resp.status_code == 400
        assert "6" in resp.json()["detail"]

    def test_login_rejects_empty_fields(self, client):
        """空用户名/空密码 → 400"""
        resp = client.post("/api/login", json={"username": " ", "password": ""})
        assert resp.status_code == 400
        assert resp.json()["code"] == "BAD_REQUEST"

    def test_identify_rejects_blank_content(self, client):
        """粘贴空白内容 → 400"""
        headers = register(client, "alice")
        resp = client.post("/api/identify", json={"content": "   "}, headers=headers)
        assert resp.status_code == 400
        assert "内容为空" in resp.json()["detail"]

    def test_validation_error_is_readable_chinese(self, client):
        """缺少必填字段时，detail 应是中文字符串而非英文数组"""
        headers = register(client, "alice")
        resp = client.post("/api/identify", json={}, headers=headers)
        assert resp.status_code == 422
        body = resp.json()
        assert isinstance(body["detail"], str)
        assert "缺少必填项" in body["detail"]
        assert body["code"] == "VALIDATION_ERROR"

    def test_404_unified_format(self, client):
        """访问不存在的接口，也使用统一错误格式"""
        resp = client.get("/api/not-exists")
        assert resp.status_code == 404
        assert resp.json()["detail"] == "请求的接口不存在"
        assert resp.json()["code"] == "HTTP_ERROR"

    def test_excel_wrong_extension_rejected(self, client):
        """上传非 .xlsx 文件 → 400，并提示另存为 .xlsx"""
        headers = register(client, "alice")
        resp = client.post(
            "/api/audit",
            files={"book_file": ("data.txt", io.BytesIO(b"hello"), "text/plain")},
            headers=headers,
        )
        assert resp.status_code == 400
        assert ".xlsx" in resp.json()["detail"]

    def test_excel_empty_file_rejected(self, client):
        """上传空文件 → 400"""
        headers = register(client, "alice")
        resp = client.post(
            "/api/audit",
            files={"book_file": ("empty.xlsx", io.BytesIO(b""), XLSX_MIME)},
            headers=headers,
        )
        assert resp.status_code == 400
        assert "是空的" in resp.json()["detail"]


class TestCorsPreflight:
    def test_standard_preflight_has_cors_headers(self, client):
        """标准 OPTIONS 预检由 CORSMiddleware 处理，带 CORS 响应头"""
        resp = client.options(
            "/api/identify",
            headers={
                "Origin": "http://127.0.0.1:5500",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == "*"

    def test_incomplete_preflight_fallback(self, client):
        """预检头不完整时由中间件兜底返回 200（且不影响 404 语义）"""
        resp = client.options("/api/identify")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
