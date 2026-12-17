# -*- coding: utf-8 -*-
"""
格局判定：月令透干法

方法：
    1. 月支为日主禄位 -> 建禄格；月支为羊刃 -> 羊刃格（月刃格）
    2. 否则依次取月支藏干（本气、中气、余气），看哪一位透出年/月/时干，取其十神为格
    3. 都不透 -> 以本气十神论格，并标注"格不真"
    4. 极旺/极弱另给从格提示，但只提示不敲定

说明：
    格局判定是命理里派别最多的一环（月令透干法、子平真诠法、盲派法等），
    本模块只采用最通行的月令透干法，输出一律标注"参考"。
"""

ZHU_CN = {"year": "年", "month": "月", "day": "日", "time": "时"}

# 月支藏干在"格"上的优先名：比肩见禄位叫建禄，劫财见刃位叫羊刃
SPECIAL = {"比肩": "建禄格", "劫财": "羊刃格"}


def analyze(pillars, wang):
    from . import calendar as cal
    from .bazi import LUSHEN, YANGREN, shishen

    day_gan = pillars["day"][0]
    month_zhi = pillars["month"][1]
    hides = cal.ZHI_CANGGAN.get(month_zhi, [])
    exposed = {k: pillars[k][0] for k in ("year", "month", "time")}

    flags = []
    sub = []
    main = None

    # 1) 建禄 / 羊刃
    if LUSHEN.get(day_gan) == month_zhi:
        main = {"name": "建禄格", "ten_god": "比肩",
                "basis": "日主%s的禄在%s，月支正坐禄位" % (day_gan, month_zhi)}
    elif YANGREN.get(day_gan) == month_zhi:
        main = {"name": "羊刃格", "ten_god": "劫财",
                "basis": "日主%s的刃在%s，月支正坐刃位" % (day_gan, month_zhi)}

    # 2) 月令透干
    if main is None:
        for idx, h in enumerate(hides):
            for pos, g in exposed.items():
                if g == h:
                    god = shishen(day_gan, h)
                    name = SPECIAL.get(god, god + "格")
                    level = ["本气", "中气", "余气"][idx] if idx < 3 else "藏干"
                    basis = "月支%s的%s%s透于%s干%s" % (month_zhi, level, h, ZHU_CN[pos], g)
                    if main is None:
                        main = {"name": name, "ten_god": god, "basis": basis}
                    else:
                        sub.append({"name": name, "ten_god": god, "basis": basis})

    # 3) 全不透
    if main is None and hides:
        god = shishen(day_gan, hides[0])
        main = {"name": SPECIAL.get(god, god + "格"), "ten_god": god,
                "basis": "月支%s本气%s未透干，以本气论格" % (month_zhi, hides[0])}
        flags.append("月令藏干全不透，格不真，实际以何神成事需看大运透出")

    if main is None:
        main = {"name": "未定格", "ten_god": "—", "basis": "月支无藏干数据"}

    # 4) 从格提示
    score = wang["score"]
    if score >= 85:
        flags.append("日主 %.1f 分极旺，可能构成专旺/从强，需核对是否异党全无根" % score)
    elif score <= 15:
        flags.append("日主 %.1f 分极弱，可能构成从弱/从财杀，需核对是否印比全无根" % score)

    return {
        "main": main,
        "sub": sub,
        "flags": flags,
        "note": "按月令透干法判定，格局流派分歧大，此处只作参考，不可当作定论",
    }
