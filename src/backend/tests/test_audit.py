"""
审核逻辑单元测试（test_audit.py）
==================================
针对 audit.py 里的"纯逻辑"函数逐个验证。单元测试的特点：
只测一个函数，不碰数据库、不碰网络，跑得快、定位问题准。

运行方式（在 src/backend 目录下）：
    ./.venv/Scripts/python.exe -m pytest tests/test_audit.py -v
"""

import pandas as pd
import pytest

from audit import (
    MAX_PEOPLE_PER_UNIT,
    SIMILARITY_THRESHOLD,
    _normalize,
    _similarity,
    audit_dataframe,
    build_index,
    match_enterprise,
    parse_capital,
    summarize,
)


# ============================================================
# parse_capital：注册资本解析
# ============================================================
class TestParseCapital:
    def test_plain_wan(self):
        """'100万人民币' → 100.0 万元"""
        assert parse_capital("100万人民币") == 100.0

    def test_wan_with_suffix(self):
        """'3000万元' → 3000.0"""
        assert parse_capital("3000万元") == 3000.0

    def test_yi_convert(self):
        """'1.5亿' → 15000.0 万元（1 亿 = 10000 万）"""
        assert parse_capital("1.5亿") == 15000.0

    def test_comma_removed(self):
        """千分位逗号要被去掉：'1,000万' → 1000.0"""
        assert parse_capital("1,000万") == 1000.0

    def test_fractional(self):
        """'0.5万' → 0.5（用于「少于1万」规则）"""
        assert parse_capital("0.5万") == 0.5

    def test_none(self):
        """None → 0.0"""
        assert parse_capital(None) == 0.0

    def test_no_number(self):
        """没有数字的文本 → 0.0"""
        assert parse_capital("未公开") == 0.0

    def test_plain_number_without_unit(self):
        """'500' 不带单位 → 500.0（当作万元）"""
        assert parse_capital("500") == 500.0


# ============================================================
# _normalize / _similarity：名称归一化与相似度
# ============================================================
class TestNormalizeAndSimilarity:
    def test_normalize_removes_spaces(self):
        assert _normalize("杭州 恒众 物联") == "杭州恒众物联"

    def test_normalize_unifies_brackets(self):
        assert _normalize("杭州恒众(科技)有限公司") == "杭州恒众（科技）有限公司"

    def test_similarity_identical(self):
        """两个完全相同的名称，相似度应为 1.0"""
        assert _similarity("杭州恒众物联科技有限公司", "杭州恒众物联科技有限公司") == 1.0

    def test_similarity_different(self):
        """两个毫无关系的名称，相似度应很低"""
        assert _similarity("杭州恒众物联科技有限公司", "北京某某餐饮管理有限公司") < 0.3


# ============================================================
# match_enterprise：企业名称三级匹配
# ============================================================
ENTERPRISES = {
    "杭州恒众物联科技有限公司": {
        "credit_code": "91330106MA28YQ1Q0W",
        "registered_capital": "100万人民币",
    },
    "阿里巴巴（中国）有限公司": {
        "credit_code": "91330000MA27U0XXXX",
        "registered_capital": "100000万人民币",
    },
}


def _match(unit):
    """小工具：对 ENTERPRISES 做一次匹配，返回三元组"""
    index = build_index(ENTERPRISES)
    return match_enterprise(unit, ENTERPRISES, index)


class TestMatchEnterprise:
    def test_exact_match(self):
        ent, match_type, matched = _match("杭州恒众物联科技有限公司")
        assert match_type == "精确"
        assert ent["credit_code"] == "91330106MA28YQ1Q0W"

    def test_normalized_match(self):
        """名称与库里只差空格/括号，应命中「归一」"""
        ent, match_type, matched = _match("阿里巴巴(中国)有限公司")
        assert match_type == "归一"
        assert ent["registered_capital"] == "100000万人民币"

    def test_fuzzy_match(self):
        """长名称里出现一个错别字（技术→技木），相似度应≥阈值，命中「模糊」"""
        enterprises = {
            "浙江恒众物联信息技术服务有限公司": {
                "credit_code": "91330000MA28YYYYYY",
                "registered_capital": "500万人民币",
            }
        }
        index = build_index(enterprises)
        ent, match_type, matched = match_enterprise(
            "浙江恒众物联信息技木服务有限公司", enterprises, index
        )
        assert match_type.startswith("模糊")
        assert ent is not None
        assert ent["credit_code"] == "91330000MA28YYYYYY"

    def test_not_found(self):
        """完全对不上的名称，应返回 None"""
        ent, match_type, matched = _match("某家完全不存在的小公司")
        assert ent is None
        assert match_type == ""


# ============================================================
# audit_dataframe：审核主逻辑
# ============================================================
def _book(units, counts):
    """构造书院表格 DataFrame"""
    return pd.DataFrame({"单位": units, "本次上报人数": counts})


def _total(units, counts):
    """构造全校总表 DataFrame"""
    return pd.DataFrame({"单位": units, "人数": counts})


class TestAuditDataframe:
    def test_missing_unit_column(self):
        """表里没有「单位」列，应返回一条「错误」结果"""
        df = pd.DataFrame({"别的列": [1, 2, 3]})
        results = audit_dataframe(df, None, ENTERPRISES)
        assert len(results) == 1
        assert results[0]["status"] == "错误"
        assert "单位" in results[0]["reason"]

    def test_enterprise_not_found(self):
        """单位不在企业库里，应判「不通过」"""
        results = audit_dataframe(_book(["某家不存在的小公司"], [1]), None, ENTERPRISES)
        assert results[0]["status"] == "不通过"
        assert "企业未找到" in results[0]["reason"]

    def test_individual_business_rejected(self):
        """个体工商户（信用代码 92 开头）→ 待确认"""
        enterprises = {"某某百货商店": {"credit_code": "92330106MA2B0XXXXX", "registered_capital": "10万"}}
        results = audit_dataframe(_book(["某某百货商店"], [1]), None, enterprises)
        assert results[0]["status"] == "待确认"
        assert "个体工商户" in results[0]["reason"]

    def test_capital_below_one_wan(self):
        """注册资本 <1 万 → 提示需老师确认"""
        enterprises = {"小本经营部": {"credit_code": "91330106MA28YQ1AAA", "registered_capital": "0.5万"}}
        results = audit_dataframe(_book(["小本经营部"], [1]), None, enterprises)
        assert "注册资本少于1万" in results[0]["reason"]

    def test_capital_tier_10wan_max1(self):
        """注册资本 ≤10 万且报 2 人 → 提示最多报 1 人"""
        enterprises = {"小公司A": {"credit_code": "91330106MA28YQ1BBB", "registered_capital": "10万"}}
        results = audit_dataframe(_book(["小公司A"], [2]), None, enterprises)
        assert "最多报1人" in results[0]["reason"]

    def test_capital_tier_20wan_max2(self):
        """10 < 注册资本 ≤20 万且报 3 人 → 提示最多报 2 人"""
        enterprises = {"小公司B": {"credit_code": "91330106MA28YQ1CCC", "registered_capital": "20万"}}
        results = audit_dataframe(_book(["小公司B"], [3]), None, enterprises)
        assert "最多报2人" in results[0]["reason"]

    def test_large_capital_passes(self):
        """注册资本很大、人数合规 → 通过，无任何原因"""
        results = audit_dataframe(_book(["杭州恒众物联科技有限公司"], [1]), None, ENTERPRISES)
        assert results[0]["status"] == "通过"
        assert results[0]["reason"] == ""

    def test_people_quota_exceeded(self):
        """全校已有 2 人 + 本次 2 人 = 4 人 > 上限 3 → 提示超额"""
        enterprises = {"杭州恒众物联科技有限公司": ENTERPRISES["杭州恒众物联科技有限公司"]}
        book = _book(["杭州恒众物联科技有限公司"], [2])
        total = _total(["杭州恒众物联科技有限公司"], [2])
        results = audit_dataframe(book, total, enterprises)
        assert "人数超额" in results[0]["reason"]
        assert f"超过{MAX_PEOPLE_PER_UNIT}人上限" in results[0]["reason"]

    def test_reasons_accumulate(self):
        """多个规则同时触发时，原因要累加在一起，而不是只留一条"""
        enterprises = {
            "某某百货商店": {"credit_code": "92330106MA2B0XXXXX", "registered_capital": "0.5万"}
        }
        book = _book(["某某百货商店"], [4])
        total = _total(["某某百货商店"], [0])
        results = audit_dataframe(book, total, enterprises)
        assert results[0]["status"] == "待确认"
        # 个体工商户 + 注册资本<1万 + 人数超额，三个原因都在
        assert "个体工商户" in results[0]["reason"]
        assert "注册资本少于1万" in results[0]["reason"]
        assert "人数超额" in results[0]["reason"]


# ============================================================
# summarize：结果汇总
# ============================================================
class TestSummarize:
    def test_summary_counts(self):
        results = [
            {"status": "通过", "match_type": "精确"},
            {"status": "通过", "match_type": "归一"},
            {"status": "待确认", "match_type": "模糊(0.80)"},
            {"status": "待确认", "match_type": "精确"},
            {"status": "不通过", "match_type": ""},
        ]
        s = summarize(results)
        assert s["total"] == 5
        assert s["passed"] == 2
        assert s["warn"] == 2
        assert s["failed"] == 1
        assert s["fuzzy"] == 1
