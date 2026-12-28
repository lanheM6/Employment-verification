"""
pytest 公共配置（conftest.py）
================================
pytest 会自动加载本目录下的这个文件，里面定义的东西（fixture、公共设置）
会被所有测试文件共享。

这里做两件关键的事：
1. 把 src/backend 目录加进 Python 的模块搜索路径，测试才能 `import audit` / `import main`。
2. 在导入 main 之前设置好环境变量，避免测试污染真实的开发数据库。
"""

import atexit
import os
import sys
import tempfile

import pytest

# ------------------------------------------------------------
# 1. 让测试能 import 到后端的两个模块（audit、main）
# ------------------------------------------------------------
# 测试文件放在 src/backend/tests/ 下，而模块在上一级 src/backend/ 下。
# 把上一级目录插到 sys.path 最前面，`import audit` 才能找到文件。
BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

# ------------------------------------------------------------
# 2. 在 import main 之前，先把环境变量指向临时文件
# ------------------------------------------------------------
# 关键点：main.py 在"被导入的那一刻"就会执行 init_db() 建表，
# 而 DB_PATH 是模块加载时从环境变量读出来的。所以必须"先设环境变量、再 import"。
# 这里指向一个一次性临时文件，真正的测试数据库由下面的 client fixture 另行指定。
# 测试用密钥要 ≥32 字节，否则 PyJWT 会报 InsecureKeyLengthWarning。
# 长度无所谓保密性（测试环境），但要满足库的最低建议。
os.environ.setdefault("SECRET_KEY", "test-secret-key-0123456789-0123456789-abcdef")

_scratch = tempfile.NamedTemporaryFile(prefix="employment_test_scratch_", suffix=".db", delete=False)
_scratch.close()
os.environ.setdefault("DB_PATH", _scratch.name)

# 测试全部结束后，删掉这个"一次性"临时文件，不留垃圾。
def _cleanup_scratch():
    try:
        os.remove(_scratch.name)
    except OSError:
        pass


atexit.register(_cleanup_scratch)


# ------------------------------------------------------------
# 3. client fixture：每个测试一个独立、干净的空数据库
# ------------------------------------------------------------
# 好处：测试之间互不干扰。A 测试注册的用户，不会出现在 B 测试里。
from fastapi.testclient import TestClient  # noqa: E402  (必须在上面设置完环境变量后再导入)

import main  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    """返回一个指向「独立临时数据库」的 TestClient。

    TestClient 是 FastAPI 提供的测试客户端：不真的启动服务器、不开端口，
    直接模拟浏览器发 HTTP 请求，速度快、可重复。
    """
    db_file = tmp_path / "test.db"
    # 把 main 模块里的 DB_PATH 指到临时文件，再重新建表。
    # monkeypatch 会在测试结束后自动还原，不影响其他测试。
    monkeypatch.setattr(main, "DB_PATH", str(db_file))
    main.init_db()

    with TestClient(main.app) as c:
        yield c
