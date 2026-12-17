# -*- coding: utf-8 -*-
"""
历法数据快照生成器（开发期工具，运行期不需要）

用途：
    用 lunar-python 生成 1900-2100 年的 24 节气精确时刻与农历月表，
    固化到 ../data/ 下。生成后，命理占卜 skill 运行期不再依赖任何第三方库。

用法：
    python tools/build_data.py            # 默认 1900-2100
    python tools/build_data.py 1950 2050  # 自定义范围

注意：
    本脚本只写 data/ 下的两个 json，不动其他任何文件。
"""

import json
import os
import sys

try:
    from lunar_python import Solar, Lunar, LunarYear
except ImportError:
    sys.stderr.write("缺少 lunar-python，请先执行：python -m pip install lunar-python\n")
    sys.exit(1)

JIEQI_ORDER = [
    "小寒", "大寒", "立春", "雨水", "惊蛰", "春分",
    "清明", "谷雨", "立夏", "小满", "芒种", "夏至",
    "小暑", "大暑", "立秋", "处暑", "白露", "秋分",
    "寒露", "霜降", "立冬", "小雪", "大雪", "冬至",
]

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.dirname(HERE), "data")


def build_jieqi(start, end):
    """每年 24 个节气，按公历年内时间先后排序，对应 JIEQI_ORDER。"""
    result = {}
    for year in range(start, end + 1):
        lunar = Solar.fromYmd(year, 6, 15).getLunar()
        table = lunar.getJieQiTable()

        points = set()
        for value in table.values():
            if value.getYear() == year:
                points.add((value.getMonth(), value.getDay(),
                            value.getHour(), value.getMinute()))
        points = sorted(points)

        if len(points) != 24:
            sys.stderr.write("年份 %d 节气数量异常：%d\n" % (year, len(points)))
            sys.exit(1)

        result[str(year)] = ["%02d-%02d %02d:%02d" % p for p in points]
    return result


def build_lunar(start, end):
    """每年：正月初一对应公历日期 + 各月天数序列（含闰月，闰月标记 1）。"""
    result = {}
    for year in range(start, end + 1):
        lunar_year = LunarYear.fromYear(year)
        months = [m for m in lunar_year.getMonths() if m.getYear() == year]
        zheng = Lunar.fromYmd(year, 1, 1).getSolar().toYmd()
        result[str(year)] = {
            "zheng": zheng,
            "months": [[abs(m.getMonth()), 1 if m.isLeap() else 0, m.getDayCount()]
                       for m in months],
        }
    return result


def main():
    start, end = 1900, 2100
    if len(sys.argv) == 3:
        start, end = int(sys.argv[1]), int(sys.argv[2])

    if not os.path.isdir(DATA_DIR):
        os.makedirs(DATA_DIR)

    jieqi = build_jieqi(start, end)
    lunar = build_lunar(start, end)

    meta = {
        "source": "lunar-python",
        "timezone": "UTC+8",
        "range": [start, end],
        "jieqi_order": JIEQI_ORDER,
        "note": "节气时刻为北京时间；农历结构用于公历/农历互转",
    }

    with open(os.path.join(DATA_DIR, "jieqi.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "years": jieqi}, f, ensure_ascii=False, separators=(",", ":"))

    with open(os.path.join(DATA_DIR, "lunar.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "years": lunar}, f, ensure_ascii=False, separators=(",", ":"))

    print("完成：%d-%d，节气 %d 年，农历 %d 年" % (start, end, len(jieqi), len(lunar)))
    for name in ("jieqi.json", "lunar.json"):
        path = os.path.join(DATA_DIR, name)
        print("  %s  %.1f KB" % (name, os.path.getsize(path) / 1024.0))


if __name__ == "__main__":
    main()
