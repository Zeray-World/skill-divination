# -*- coding: utf-8 -*-
"""
紫微斗数主盘：命宫、身宫、十二宫、宫干、五行局、十四主星、大限

规则来源与验证：
    命宫 = 寅起正月顺数至生月，再从该宫起子时逆数至生时
    身宫 = 同上但子时顺数
    五行局 = 命宫干支纳音（水二、木三、金四、土五、火六）
    紫微星 = 查 data/ziwei_pos.json（由 iztro-py 生成的全表，避免公式版本差异）
    十四主星 = 紫微星系逆布、天府星系顺布

以上均由 iztro-py 对拍验证，见 tools/verify_ziwei.py。
运行期零依赖。
"""

import json
import os

from . import calendar as cal

ZHI = cal.ZHI
GAN = cal.GAN

PALACE_NAMES = ["命宫", "兄弟", "夫妻", "子女", "财帛", "疾厄",
                "迁移", "交友", "官禄", "田宅", "福德", "父母"]

# 局数：纳音五行 -> 局
JU_OF_WUXING = {"水": ("水二局", 2), "木": ("木三局", 3), "金": ("金四局", 4),
                "土": ("土五局", 5), "火": ("火六局", 6)}

# 紫微星系（相对紫微，逆布）
ZIWEI_SERIES = [("紫微", 0), ("天机", -1), ("太阳", -3), ("武曲", -4),
                ("天同", -5), ("廉贞", -8)]
# 天府星系（相对天府，顺布）
TIANFU_SERIES = [("天府", 0), ("太阴", 1), ("贪狼", 2), ("巨门", 3), ("天相", 4),
                 ("天梁", 5), ("七杀", 6), ("破军", 10)]

# 天魁天钺（年干查）
TIANKUI = {"甲": ("丑", "未"), "戊": ("丑", "未"), "庚": ("丑", "未"),
           "乙": ("子", "申"), "己": ("子", "申"),
           "丙": ("亥", "酉"), "丁": ("亥", "酉"),
           "辛": ("午", "寅"),
           "壬": ("卯", "巳"), "癸": ("卯", "巳")}
# 禄存（年干查）
LUCUN = {"甲": "寅", "乙": "卯", "丙": "巳", "戊": "巳", "丁": "午",
         "己": "午", "庚": "申", "辛": "酉", "壬": "亥", "癸": "子"}
# 火星、铃星起点（年支三合局查），再按时辰顺数
HUO_LING = {"寅午戌": ("丑", "卯"), "申子辰": ("寅", "戌"),
            "巳酉丑": ("卯", "戌"), "亥卯未": ("酉", "戌")}
# 天马（年支三合局查）
TIANMA = {"寅午戌": "申", "申子辰": "寅", "巳酉丑": "亥", "亥卯未": "巳"}

# 生年四化（年干查），顺序：禄、权、科、忌
SIHUA = {
    "甲": ("廉贞", "破军", "武曲", "太阳"),
    "乙": ("天机", "天梁", "紫微", "太阴"),
    "丙": ("天同", "天机", "文昌", "廉贞"),
    "丁": ("太阴", "天同", "天机", "巨门"),
    "戊": ("贪狼", "太阴", "右弼", "天机"),
    "己": ("武曲", "贪狼", "天梁", "文曲"),
    "庚": ("太阳", "武曲", "太阴", "天同"),
    "辛": ("巨门", "太阳", "文曲", "文昌"),
    "壬": ("天梁", "紫微", "左辅", "武曲"),
    "癸": ("破军", "巨门", "太阴", "贪狼"),
}
HUA_TYPES = ("禄", "权", "科", "忌")

_DATA = None


def _pos_table():
    global _DATA
    if _DATA is None:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "data", "ziwei_pos.json")
        with open(path, "r", encoding="utf-8") as f:
            _DATA = json.load(f)["table"]
    return _DATA


def fan_type(year_gan, gender):
    """阳男阴女为阳盘（顺行），阴男阳女为阴盘（逆行）。"""
    yang = GAN.index(year_gan) % 2 == 0
    return "阳" if ((yang and gender == "male") or ((not yang) and gender == "female")) else "阴"


def chart(dt, gender="male"):
    """排紫微主盘。dt 为出生时间（已校正真太阳时）。"""
    ly, lm, ld, leap = cal.solar_to_lunar(dt.date())
    hour_zhi_idx = ((dt.hour + 1) // 2) % 12

    # 闰月处理：过十五算下月，未过算本月（紫微通行做法）
    month_eff = lm
    if leap and ld > 15:
        month_eff = lm % 12 + 1

    soul = (2 + (month_eff - 1) - hour_zhi_idx) % 12
    body = (2 + (month_eff - 1) + hour_zhi_idx) % 12

    # 紫微斗数按农历年（正月初一换年），与八字的立春换年不同
    year_gz = cal.year_ganzhi(ly)
    year_gan = year_gz[0]
    year_gan_idx = GAN.index(year_gan)

    def gong_gan(zhi_idx):
        return GAN[(year_gan_idx * 2 + 2 + (zhi_idx - 2) % 12) % 10]

    soul_ganzhi = gong_gan(soul) + ZHI[soul]
    ju_name, ju_num = JU_OF_WUXING[cal.nayin(soul_ganzhi)[-1]]

    ziwei_zhi = _pos_table().get("%d-%d" % (ju_num, ld))
    if not ziwei_zhi:
        raise ValueError("紫微定位表缺少 局%d 日%d 的组合，请重跑 tools/build_ziwei.py"
                         % (ju_num, ld))
    zi = ZHI.index(ziwei_zhi)
    fu = (4 - zi) % 12

    stars = {}
    minor = {}
    for name, off in ZIWEI_SERIES:
        stars.setdefault((zi + off) % 12, []).append(name)
    for name, off in TIANFU_SERIES:
        stars.setdefault((fu + off) % 12, []).append(name)

    # ---- 辅星 ----
    def _key3(zhi):
        for k in HUO_LING:
            if zhi in k:
                return k
        return None

    h = hour_zhi_idx
    wenchang = (10 - h) % 12
    wenqu = (4 + h) % 12
    zuofu = (4 + (month_eff - 1)) % 12
    youbi = (10 - (month_eff - 1)) % 12
    dikong = (11 - h) % 12
    dijie = (11 + h) % 12

    kui, yue = TIANKUI[year_gan]
    lucun = ZHI.index(LUCUN[year_gan])
    qingyang = (lucun + 1) % 12
    tuoluo = (lucun - 1) % 12

    key3 = _key3(ZHI[soul]) or _key3(ZHI[body])
    # 火铃按年支查三合局
    yz = cal.ganzhi_year_of(dt)[1] if not cal.data_range() else cal.year_ganzhi(ly)[1]
    key3 = _key3(yz) or "寅午戌"
    huo_start, ling_start = HUO_LING[key3]
    huoxing = (ZHI.index(huo_start) + h) % 12
    lingxing = (ZHI.index(ling_start) + h) % 12
    tianma = ZHI.index(TIANMA[key3])

    for name, idx in (("文昌", wenchang), ("文曲", wenqu), ("左辅", zuofu), ("右弼", youbi),
                      ("天魁", ZHI.index(kui)), ("天钺", ZHI.index(yue)),
                      ("禄存", lucun), ("天马", tianma),
                      ("擎羊", qingyang), ("陀罗", tuoluo),
                      ("火星", huoxing), ("铃星", lingxing),
                      ("地空", dikong), ("地劫", dijie)):
        minor.setdefault(idx, []).append(name)

    yang = fan_type(year_gan, gender)
    forward = yang == "阳"
    qiyun = ju_num

    sihua = dict(zip(HUA_TYPES, SIHUA[year_gan]))
    star_at = {}
    for idx, names in stars.items():
        for n in names:
            star_at[n] = idx
    for idx, names in minor.items():
        for n in names:
            star_at[n] = idx

    palaces = []
    for i in range(12):
        zhi_idx = (soul - i) % 12
        palace = {
            "name": PALACE_NAMES[i],
            "zhi": ZHI[zhi_idx],
            "gan": gong_gan(zhi_idx),
            "ganzhi": gong_gan(zhi_idx) + ZHI[zhi_idx],
            "stars": stars.get(zhi_idx, []),
            "minor": minor.get(zhi_idx, []),
            "is_soul": zhi_idx == soul,
            "is_body": zhi_idx == body,
            "nayin": cal.nayin(gong_gan(zhi_idx) + ZHI[zhi_idx]),
            "sihua": [{"star": s, "type": t} for t, s in sihua.items() if star_at.get(s) == zhi_idx],
        }
        # 大限：命宫起，阳盘沿地支顺行（十二宫数组是逆排，故取 12-i），阴盘逆行
        offset = ((12 - i) % 12) if forward else i
        start = qiyun + offset * 10
        palace["daxian"] = [start, start + 9]
        palaces.append(palace)

    return {
        "meta": {
            "solar": dt.strftime("%Y-%m-%d %H:%M"),
            "lunar": cal.lunar_text(ly, lm, ld, leap),
            "month_used": month_eff,
            "gender": gender,
            "year_ganzhi": year_gz,
            "fan_type": yang + ("男" if gender == "male" else "女"),
            "late_zi": dt.hour >= 23,
        },
        "soul": ZHI[soul],
        "body": ZHI[body],
        "soul_ganzhi": soul_ganzhi,
        "ju": ju_name,
        "ju_num": ju_num,
        "ziwei": ziwei_zhi,
        "sihua": sihua,
        "tianfu": ZHI[fu],
        "palaces": palaces,
        "note": "紫微星定位查全表、主星按星系固定偏移，已与 iztro-py 对拍；"
                "四化与辅星见 docs/紫微斗数.md",
    }


def summary(data):
    """给 Agent 的紧凑摘要：十二宫一行一宫。"""
    lines = []
    for p in data["palaces"]:
        mark = "（命）" if p["is_soul"] else ("（身）" if p["is_body"] else "")
        daxian = "%d-%d岁" % tuple(p["daxian"])
        lines.append("%s%s%s　%s　%s　%s"
                     % (p["name"], mark, p["ganzhi"],
                        "、".join(p["stars"]) or "空宫", daxian, p["nayin"]))
    return lines
