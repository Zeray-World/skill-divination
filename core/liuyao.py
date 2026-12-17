# -*- coding: utf-8 -*-
"""
六爻纳甲：起卦、装卦、世应、六亲、六神、旬空、动变

纳甲依京房纳甲法，六亲以卦宫五行为我，六神按日干起。
起卦用铜钱法：三枚铜钱，老阳/少阴/少阳/老阴概率为 1/8、3/8、3/8、1/8。

确定性：给了 --yao 或 seed 就完全可复现；不给我会生成 seed 并回显。
"""

import random
import secrets
from datetime import datetime

from . import calendar as cal
from . import gua64
from .bazi import relation

# 京房纳甲：内卦（初二三）、外卦（四五上）
NAJIA = {
    "乾": (["甲子", "甲寅", "甲辰"], ["壬午", "壬申", "壬戌"]),
    "震": (["庚子", "庚寅", "庚辰"], ["庚午", "庚申", "庚戌"]),
    "坎": (["戊寅", "戊辰", "戊午"], ["戊申", "戊戌", "戊子"]),
    "艮": (["丙辰", "丙午", "丙申"], ["丙戌", "丙子", "丙寅"]),
    "巽": (["辛丑", "辛亥", "辛酉"], ["辛未", "辛巳", "辛卯"]),
    "离": (["己卯", "己丑", "己亥"], ["己酉", "己未", "己巳"]),
    "坤": (["乙未", "乙巳", "乙卯"], ["癸丑", "癸亥", "癸酉"]),
    "兑": (["丁巳", "丁卯", "丁丑"], ["丁亥", "丁酉", "丁未"]),
}

LIUQIN = {"same": "兄弟", "sheng_me": "父母", "me_sheng": "子孙",
          "me_ke": "妻财", "ke_me": "官鬼"}

LIUSHEN = ["青龙", "朱雀", "勾陈", "腾蛇", "白虎", "玄武"]
LIUSHEN_START = {"甲": 0, "乙": 0, "丙": 1, "丁": 1, "戊": 2,
                 "己": 3, "庚": 4, "辛": 4, "壬": 5, "癸": 5}

YAO_NAME = ["初", "二", "三", "四", "五", "上"]
ZHU_CN = {"year": "年", "month": "月", "day": "日", "time": "时"}

# 铜钱法概率：6 老阴 1/8，7 少阳 3/8，8 少阴 3/8，9 老阳 1/8
COIN_VALUES = [6, 7, 7, 7, 8, 8, 8, 9]


def toss(seed=None):
    """摇六爻，自初爻至上爻。返回 (爻值列表, seed)。"""
    if seed is None:
        seed = secrets.randbits(32)
    rng = random.Random(seed)
    return [rng.choice(COIN_VALUES) for _ in range(6)], seed


def parse_yao(text):
    """解析手动脉入，如 789789 或 7,8,9,7,8,9。"""
    raw = str(text).replace(",", "").replace("，", "").replace(" ", "")
    if len(raw) != 6 or any(c not in "6789" for c in raw):
        raise ValueError("六爻值须为 6 个数字，每位 6/7/8/9（如 789789）")
    return [int(c) for c in raw]


def _bits(values):
    """6/8 为阴，7/9 为阳；返回初爻在前的 bits。"""
    return [1 if v in (7, 9) else 0 for v in values]


def _liuqin(palace_wx, zhi):
    wx = cal.ZHI_WUXING[cal.ZHI.index(zhi)]
    return LIUQIN[relation(palace_wx, wx)]


def build(values, dt=None):
    """把六爻值装成完整卦盘。"""
    bits = _bits(values)
    ben = gua64.by_binary(bits)
    moving = [i + 1 for i, v in enumerate(values) if v in (6, 9)]

    bian_bits = list(bits)
    for i in moving:
        bian_bits[i - 1] ^= 1
    bian = gua64.by_binary(bian_bits)

    palace_wx = ben["palace_wuxing"]
    inner, outer = NAJIA[ben["lower"]], NAJIA[ben["upper"]]

    day_gz = cal.ganzhi_day(dt.date()) if dt else None
    kong = cal.xun_kong(day_gz) if day_gz else None

    start = LIUSHEN_START.get(day_gz[0], 0) if day_gz else 0
    liushen = [LIUSHEN[(start + i) % 6] for i in range(6)]

    lines = []
    for i in range(6):
        if i < 3:
            ganzhi = inner[0][i]
        else:
            ganzhi = outer[1][i - 3]
        zhi = ganzhi[1]
        yao = {
            "pos": i + 1,
            "name": YAO_NAME[i],
            "value": values[i],
            "yang": bits[i] == 1,
            "moving": (i + 1) in moving,
            "liuqin": _liuqin(palace_wx, zhi),
            "najia": ganzhi,
            "wuxing": cal.ZHI_WUXING[cal.ZHI.index(zhi)],
            "liushen": liushen[i],
            "shi": (i + 1) == ben["shi"],
            "ying": (i + 1) == ben["ying"],
            "kong": (zhi in kong) if kong else False,
        }
        lines.append(yao)

    return {
        "ben": {"name": ben["name"], "full": ben["full"], "bits": bits,
                "upper": ben["upper"], "lower": ben["lower"],
                "palace": ben["palace"], "palace_wuxing": palace_wx,
                "shi": ben["shi"], "ying": ben["ying"],
                "guaci": ben["guaci"]},
        "bian": {"name": bian["name"], "full": bian["full"],
                 "bits": bian_bits, "guaci": bian["guaci"]},
        "moving": moving,
        "lines": lines,
        "day": {"date": dt.strftime("%Y-%m-%d") if dt else None,
                "ganzhi": day_gz, "xunkong": kong,
                "month_zhi": cal.month_zhi_of(dt) if dt else None},
        "note": "六亲以本卦卦宫五行为我；变卦六亲仍按本卦卦宫论，不换宫",
    }


def cast(values=None, seed=None, dt=None):
    if values is not None:
        data = build(values, dt=dt)
        data["seed"] = seed
        data["values"] = values
        data["reproduce"] = "--yao %s" % "".join(str(v) for v in values)
        return data

    picked, used_seed = toss(seed)
    data = build(picked, dt=dt)
    data["seed"] = used_seed
    data["values"] = picked
    data["reproduce"] = "--seed %d" % used_seed
    return data
