"""
生成"假数据"测试表
==================
用途：不碰真实学生数据也能验证审核功能是否正常。

运行（在项目根目录）：
    src/backend/.venv/Scripts/python.exe tests/make_sample_data.py

会在 tests/sample/ 下生成两个文件：
    书院表格.xlsx   —— 模拟某个书院提交上来的待审数据（含故意做错的样本）
    全校总表.xlsx   —— 模拟别处已经上报过的人数

为什么要用假数据？
真实的学生姓名、学号、身份证号属于个人隐私，绝不能进 Git 仓库。
测试用的假数据可以放心提交，团队里任何人拉下来都能跑通。
"""

import os

import pandas as pd

OUT_DIR = os.path.join(os.path.dirname(__file__), "sample")


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)

    # ---- 书院表格：每一行都对应一条"要审核的记录" ----
    # 故意设计成 5 种不同的情况，覆盖全部规则分支
    book = pd.DataFrame([
        # 1. 名称精确匹配，但全校已有 2 人 + 本次 2 人 > 3 人上限
        {"学号": "2022001", "姓名": "张三", "单位": "河南恒众物联网有限公司", "本次上报人数": 2},
        # 2. 名称多了空格，靠"归一化"匹配上，人数不超限 → 通过
        {"学号": "2022002", "姓名": "李四", "单位": "河南恒众物联网 有限公司", "本次上报人数": 1},
        # 3. 信用代码 92 开头（个体工商户）→ 不能上报
        {"学号": "2022003", "姓名": "王五", "单位": "郑州某某商贸中心", "本次上报人数": 1},
        # 4. 注册资本只有 5 万，却报了 2 人 → 超过"10 万以内最多 1 人"
        {"学号": "2022004", "姓名": "赵六", "单位": "洛阳某小微科技有限公司", "本次上报人数": 2},
        # 5. 名称少了"公司"两个字，靠"模糊匹配"找回，需要人工复核
        {"学号": "2022005", "姓名": "孙七", "单位": "河南恒众物联网有限", "本次上报人数": 1},
    ])
    book_path = os.path.join(OUT_DIR, "书院表格.xlsx")
    book.to_excel(book_path, index=False)

    # ---- 全校总表：只关心"单位"和"人数"两列 ----
    total = pd.DataFrame([
        {"单位": "河南恒众物联网有限公司", "人数": 2},
    ])
    total_path = os.path.join(OUT_DIR, "全校总表.xlsx")
    total.to_excel(total_path, index=False)

    print("已生成：")
    print(" ", book_path)
    print(" ", total_path)


if __name__ == "__main__":
    main()
