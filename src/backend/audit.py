"""
就业信息审核平台 - 审核逻辑
==============================
从旧工具 data_processor.py 提炼的核心审核规则。
本文件是"纯逻辑"：不碰接口、不碰数据库，只负责"给一张表，判每一行"。
"""

import re


MAX_PEOPLE_PER_UNIT = 3   # 每个单位最多上报人数


def parse_capital(value) -> float:
    """从 '100万人民币' 这样的字符串解析出注册资本数值（单位：万元）"""
    if value is None:
        return 0.0
    s = str(value).replace(",", "").replace("，", "").replace(" ", "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(亿|万)?", s)
    if not m:
        return 0.0
    num = float(m.group(1))
    if m.group(2) == "亿":
        num *= 10000
    return num


def _find_col(df, candidates):
    """在 DataFrame 里找到第一个匹配的列名（容错：列名可能有变体）"""
    for c in candidates:
        if c in df.columns:
            return c
    return None


def _safe_int(value, default=0):
    """安全地转成整数，失败则返回默认值"""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------
# 企业名称匹配（精确 → 归一化 → 模糊）
# ------------------------------------------------------------
# 现实问题：书院表格里写的"单位"，和我们从天眼查复制来的企业名称，
# 往往不完全一致——多了空格、全角半角括号混用、少了"有限"二字。
# 旧工具用 Jaccard 相似度做模糊匹配，这里保留这个思路，但分三级递进：
#   1) 完全相等          → 最可信
#   2) 去掉空格/统一括号后相等 → 基本可信
#   3) 2 字切片求 Jaccard 相似度 ≥ 阈值 → 存疑，仍需人工看一眼

SIMILARITY_THRESHOLD = 0.75   # 模糊匹配的及格线（低于此值视为"企业未找到"）


def _normalize(name) -> str:
    """归一化企业名称：去空格、统一括号、去掉"（个体工商户）"这类后缀噪声"""
    s = str(name or "")
    s = re.sub(r"[\s\u3000]+", "", s)          # 去掉所有空白（含全角空格）
    s = s.replace("(", "（").replace(")", "）")  # 半角括号统一成全角
    return s


def _bigrams(s: str) -> set:
    """把字符串切成"相邻两字"的集合，例如"恒众物联"→{恒众, 众物, 物联}"""
    s = _normalize(s)
    if len(s) < 2:
        return {s} if s else set()
    return {s[i:i + 2] for i in range(len(s) - 1)}


def _similarity(a, b) -> float:
    """Jaccard 相似度 = 交集大小 ÷ 并集大小，取值 0~1，越大越像"""
    A, B = _bigrams(a), _bigrams(b)
    if not A or not B:
        return 0.0
    return len(A & B) / len(A | B)


def build_index(enterprise_dict: dict) -> dict:
    """预先构建"归一化名称 → 企业信息"的索引，避免每一行都重新遍历"""
    return {_normalize(k): v for k, v in enterprise_dict.items()}


def match_enterprise(unit: str, enterprise_dict: dict, index: dict):
    """
    三级匹配，返回 (企业信息 or None, 匹配方式说明, 匹配到的库中名称)。

    匹配方式有三种返回值：
        "精确"   → 表格名称与库里完全一致
        "归一"   → 只差空格/括号
        "模糊"   → 靠相似度猜的，前端会标记出来让人复查
    """
    # 第一级：完全相等
    if unit in enterprise_dict:
        return enterprise_dict[unit], "精确", unit

    # 第二级：归一化后相等
    key = _normalize(unit)
    if key in index:
        return index[key], "归一", key

    # 第三级：模糊匹配，取相似度最高的一个
    best_key, best_score = None, 0.0
    for k in index:
        score = _similarity(key, k)
        if score > best_score:
            best_key, best_score = k, score

    if best_key is not None and best_score >= SIMILARITY_THRESHOLD:
        return index[best_key], f"模糊({best_score:.2f})", best_key

    return None, "", ""


def audit_dataframe(book_df, total_df, enterprise_dict):
    """
    审核书院表格的每一行。

    参数：
        book_df:         书院表格 DataFrame（含"单位"、"本次上报人数"）
        total_df:        全校总表 DataFrame（含"单位"、"人数"），可为 None
        enterprise_dict: {单位名称: {"credit_code":..., "registered_capital":...}}

    返回：[{"unit","report_count","capital","credit_code","matched",
           "match_type","status","reason"}, ...]
    """
    unit_col = _find_col(book_df, ["单位", "单位名称", "企业名称", "用人单位"])
    count_col = _find_col(
        book_df,
        ["本次上报人数", "上报人数", "人数", "招聘人数", "录用人数"],
    )

    if unit_col is None:
        return [{
            "unit": "", "report_count": 0, "capital": "",
            "credit_code": "", "matched": "", "match_type": "",
            "status": "错误", "reason": "表格缺少'单位'列，请检查表头",
        }]

    # 构建"全校已有人数"字典
    total_counts = {}
    if total_df is not None:
        t_unit = _find_col(total_df, ["单位", "单位名称", "企业名称", "用人单位"])
        t_count = _find_col(total_df, ["人数", "全校已有人数", "已有人数", "上报人数"])
        if t_unit and t_count:
            for _, r in total_df.iterrows():
                key = _normalize(r[t_unit])
                if key:
                    total_counts[key] = _safe_int(r[t_count])

    index = build_index(enterprise_dict)
    results = []

    for _, row in book_df.iterrows():
        unit = str(row[unit_col]).strip()
        if not unit or unit.lower() == "nan":
            continue
        report_count = _safe_int(row[count_col], 1) if count_col else 1

        reasons = []
        status = "通过"

        # 规则0：企业是否在"企业库"里（三级匹配）
        ent, match_type, matched_name = match_enterprise(unit, enterprise_dict, index)
        if ent is None:
            results.append({
                "unit": unit, "report_count": report_count, "capital": "",
                "credit_code": "", "matched": "", "match_type": "",
                "status": "不通过", "reason": "企业未找到（未在系统中采集过该企业）",
            })
            continue

        code = str(ent.get("credit_code") or "")
        capital_text = str(ent.get("registered_capital") or "")
        capital = parse_capital(capital_text)

        # 规则1：个体工商户（信用代码 92 开头）→ 不能上报
        if code.startswith("92"):
            reasons.append("个体工商户不能上报")

        # 规则2：注册资本分档
        if capital == 0:
            pass                                  # 为空或 0（如分公司）→ 跳过
        elif capital < 1:
            reasons.append("注册资本少于1万，需老师确认")
        elif capital <= 10 and report_count > 1:
            reasons.append("注册资本不超过10万，最多报1人")
        elif 10 < capital <= 20 and report_count > 2:
            reasons.append("注册资本不超过20万，最多报2人")

        # 规则3：人数配额（全校已有 + 本次 > 3）
        existing = total_counts.get(_normalize(unit), 0)
        if existing + report_count > MAX_PEOPLE_PER_UNIT:
            reasons.append(
                f"人数超额（全校已有{existing}人 + 本次{report_count}人，"
                f"超过{MAX_PEOPLE_PER_UNIT}人上限）"
            )

        if reasons:
            status = "待确认"

        results.append({
            "unit": unit,
            "report_count": report_count,
            "capital": capital_text,
            "credit_code": code,
            "matched": matched_name if match_type != "精确" else "",
            "match_type": match_type,
            "status": status,
            "reason": "；".join(reasons),
        })

    return results


def summarize(results: list) -> dict:
    """把审核结果统计成一份汇总数字，方便前端显示"""
    return {
        "total": len(results),
        "passed": sum(1 for r in results if r["status"] == "通过"),
        "warn": sum(1 for r in results if r["status"] == "待确认"),
        "failed": sum(1 for r in results if r["status"] == "不通过"),
        "fuzzy": sum(1 for r in results if str(r["match_type"]).startswith("模糊")),
    }
