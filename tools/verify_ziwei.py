# -*- coding: utf-8 -*-
"""
紫微主盘对拍（开发期工具）
用 iztro-py 作为基准，逐例比较命宫、身宫、五行局、十四主星落宫。

用法：python tools/verify_ziwei.py [样本数]
"""

import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import ziwei  # noqa: E402

try:
    from iztro_py import astro
except ImportError:
    sys.stderr.write("需要 iztro-py：python -m pip install iztro-py\n")
    sys.exit(1)

PINYIN = {
    "ziEarthly": "子", "chouEarthly": "丑", "yinEarthly": "寅", "maoEarthly": "卯",
    "chenEarthly": "辰", "siEarthly": "巳", "wuEarthly": "午", "weiEarthly": "未",
    "shenEarthly": "申", "youEarthly": "酉", "xuEarthly": "戌", "haiEarthly": "亥",
}


def ref_chart(d, hour, gender):
    tidx = 0 if hour == 0 else (12 if hour >= 23 else (hour + 1) // 2)
    c = astro.by_solar("%d-%d-%d" % (d.year, d.month, d.day), tidx,
                       "男" if gender == "male" else "女")
    palaces = {}
    minors = {}
    for p in c.palaces:
        zhi = PINYIN.get(str(p.earthly_branch))
        palaces[zhi] = sorted(s.translate_name() for s in p.major_stars)
        minors[zhi] = sorted(s.translate_name() for s in getattr(p, "minor_stars", []))
    return {
        "soul": PINYIN.get(str(c.earthly_branch_of_soul_palace)),
        "body": PINYIN.get(str(c.earthly_branch_of_body_palace)),
        "ju": str(c.five_elements_class),
        "palaces": palaces,
        "minors": minors,
    }


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    MINE = {"文昌", "文曲", "左辅", "右弼", "天魁", "天钺", "禄存", "天马",
            "擎羊", "陀罗", "火星", "铃星", "地空", "地劫"}
    bad = {"soul": [], "body": [], "ju": [], "stars": [], "minor": []}
    start = datetime(1985, 1, 1)
    checked = 0

    for i in range(n):
        dt = start + timedelta(days=i * 37)
        dt = dt.replace(hour=(i * 3) % 24, minute=30)
        gender = "male" if i % 2 == 0 else "female"
        try:
            mine = ziwei.chart(dt, gender)
            ref = ref_chart(dt, dt.hour, gender)
        except Exception as e:
            print("跳过", dt, e)
            continue
        checked += 1

        if mine["soul"] != ref["soul"]:
            bad["soul"].append((dt.strftime("%Y-%m-%d %H:%M"), mine["soul"], ref["soul"]))
        if mine["body"] != ref["body"]:
            bad["body"].append((dt.strftime("%Y-%m-%d %H:%M"), mine["body"], ref["body"]))
        if mine["ju"] != ref["ju"]:
            bad["ju"].append((dt.strftime("%Y-%m-%d %H:%M"), mine["ju"], ref["ju"]))

        for p in mine["palaces"]:
            rm = set(ref["minors"].get(p["zhi"], [])) & MINE
            if set(p["minor"]) != rm:
                bad["minor"].append((dt.strftime("%Y-%m-%d %H:%M"), p["name"], p["zhi"],
                                     sorted(p["minor"]), sorted(rm)))
                break

        for p in mine["palaces"]:
            r = ref["palaces"].get(p["zhi"], [])
            if sorted(p["stars"]) != r:
                bad["stars"].append((dt.strftime("%Y-%m-%d"), p["name"], p["zhi"],
                                     p["stars"], r))
                break

    print("对拍样本：%d" % checked)
    for key, label in (("soul", "命宫"), ("body", "身宫"), ("ju", "五行局"),
                       ("stars", "十四主星"), ("minor", "辅星")):
        items = bad[key]
        print("%s：不一致 %d 例" % (label, len(items)))
        for it in items[:3]:
            print("   ", it)

    ok = all(not v for v in bad.values())
    print("\n结论：", "全部一致" if ok else "存在差异，需修正")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
