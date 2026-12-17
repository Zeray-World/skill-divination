# -*- coding: utf-8 -*-
"""
生成紫微星定位表（开发期工具，运行期不需要）

紫微星位置 = f(五行局, 农历日)，共 6 局 × 30 日 = 180 种组合。
坊间公式版本极多、极易记错，因此不用推导，直接用 iztro-py 生成全表后固化。

用法：
    python -m pip install iztro-py
    python tools/build_ziwei.py
"""

import json
import os
import sys
from datetime import date, timedelta

try:
    from iztro_py import astro
except ImportError:
    sys.stderr.write("缺少 iztro-py，请先执行：python -m pip install iztro-py\n")
    sys.exit(1)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import calendar as cal  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.dirname(HERE), "data")

ZHI = "子丑寅卯辰巳午未申酉戌亥"
JU = {"水二局": 2, "木三局": 3, "金四局": 4, "土五局": 5, "火六局": 6}

# iztro 的地支是拼音枚举，映射回中文
PINYIN = {
    "ziEarthly": "子", "chouEarthly": "丑", "yinEarthly": "寅", "maoEarthly": "卯",
    "chenEarthly": "辰", "siEarthly": "巳", "wuEarthly": "午", "weiEarthly": "未",
    "shenEarthly": "申", "youEarthly": "酉", "xuEarthly": "戌", "haiEarthly": "亥",
}


def main():
    table = {}
    start = date(1990, 1, 1)
    # 遍历 8 年，足够覆盖 6 局 × 30 日
    for i in range(8 * 366):
        d = start + timedelta(days=i)
        for tidx in (0, 2, 4, 6, 8, 10):  # 避开晚子时(12)，否则 iztro 内部会跨日
            try:
                c = astro.by_solar("%d-%d-%d" % (d.year, d.month, d.day), tidx, "男")
            except Exception:
                continue
            ju = JU.get(str(c.five_elements_class))
            if not ju:
                continue
            _, _, day, _ = cal.solar_to_lunar(d)
            ziwei = None
            for p in c.palaces:
                for s in p.major_stars:
                    if s.translate_name() == "紫微":
                        ziwei = PINYIN.get(str(p.earthly_branch), None)
            if ziwei:
                table["%d-%d" % (ju, day)] = ziwei

    print("收集到组合数：", len(table), "（应 180）")
    missing = [(j, d) for j in range(2, 7) for d in range(1, 31)
               if "%d-%d" % (j, d) not in table]
    if missing:
        print("缺失：", missing[:20], "共", len(missing))

    out = os.path.join(DATA_DIR, "ziwei_pos.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"meta": {"source": "iztro-py", "note": "key=局数-农历日，value=紫微所在地支"},
                   "table": table}, f, ensure_ascii=False, separators=(",", ":"))
    print("已写入", out, "%.1f KB" % (os.path.getsize(out) / 1024.0))


if __name__ == "__main__":
    main()
