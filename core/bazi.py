# -*- coding: utf-8 -*-
"""
八字引擎：四柱、藏干、十神、五行力量、旺衰、用神候选、神煞、大运流年

所有结论都是"可复算的规则输出"，不是断语。断语交给上层 Agent 结合追问去写。
同一输入必得同一输出：本模块不使用随机数，也不读取当前时间。
"""

from datetime import datetime, timedelta

from . import calendar as cal
from . import geju as geju_mod
from . import liuyun
from . import relations

WX = ["木", "火", "土", "金", "水"]

# 十神名
SHISHEN_NAMES = {
    "bijian": ("比肩", "劫财"),
    "yinxing": ("偏印", "正印"),
    "shishang": ("食神", "伤官"),
    "caixing": ("偏财", "正财"),
    "guan sha": ("七杀", "正官"),
}


def _wx_index(w):
    return WX.index(w)


def _sheng(a, b):
    """a 生 b"""
    return WX[(_wx_index(a) + 1) % 5] == b


def _ke(a, b):
    """a 克 b"""
    return WX[(_wx_index(a) + 2) % 5] == b


def relation(me, other):
    """我(me) 与 对方(other) 的五行关系"""
    if me == other:
        return "same"
    if _sheng(other, me):
        return "sheng_me"   # 生我：印
    if _sheng(me, other):
        return "me_sheng"   # 我生：食伤
    if _ke(me, other):
        return "me_ke"      # 我克：财
    return "ke_me"          # 克我：官杀


def shishen(day_gan, target_gan):
    """以日干论目标天干的十神。"""
    me = cal.GAN_WUXING[cal.GAN.index(day_gan)]
    other = cal.GAN_WUXING[cal.GAN.index(target_gan)]
    same_polarity = (cal.GAN.index(day_gan) % 2) == (cal.GAN.index(target_gan) % 2)
    rel = relation(me, other)

    if rel == "same":
        return "比肩" if same_polarity else "劫财"
    if rel == "sheng_me":
        return "偏印" if same_polarity else "正印"
    if rel == "me_sheng":
        return "食神" if same_polarity else "伤官"
    if rel == "me_ke":
        return "偏财" if same_polarity else "正财"
    return "七杀" if same_polarity else "正官"


# ---------------------------------------------------------------- 四柱

def four_pillars(dt, late_zi="next"):
    """
    返回四柱与相关元信息。
    dt 应为"已校正真太阳时"的时间；late_zi 控制 23:00 后是否换日。
    """
    day_gz = cal.day_ganzhi_for_bazi(dt, late_zi=late_zi)
    hour_gz = cal.ganzhi_hour(dt, day_gz[0])
    pillars = {
        "year": cal.ganzhi_year_of(dt),
        "month": cal.ganzhi_month_of(dt),
        "day": day_gz,
        "time": hour_gz,
    }
    return pillars


def canggan_table(pillars):
    out = {}
    for key, gz in pillars.items():
        out[key] = cal.ZHI_CANGGAN.get(gz[1], [])
    return out


def shishen_table(pillars):
    day_gan = pillars["day"][0]
    out = {}
    for key, gz in pillars.items():
        out[key] = {
            "gan": shishen(day_gan, gz[0]),
            "zhi": [shishen(day_gan, g) for g in cal.ZHI_CANGGAN.get(gz[1], [])],
        }
    # 日主本身不做十神，标为"元男/元女"由上层处理
    out["day"]["gan"] = "日主"
    return out


def wuxing_strength(pillars):
    """
    五行力量百分比。
    权重：天干 年8 月12 日12 时8；地支 年12 月24 日16 时12。
    地支内部：单藏 100%；双藏 70/30；三藏 60/25/15。
    """
    score = {w: 0.0 for w in WX}

    gan_w = {"year": 8.0, "month": 12.0, "day": 12.0, "time": 8.0}
    zhi_w = {"year": 12.0, "month": 24.0, "day": 16.0, "time": 12.0}
    split = {1: [1.0], 2: [0.7, 0.3], 3: [0.6, 0.25, 0.15]}

    for key, gz in pillars.items():
        score[cal.GAN_WUXING[cal.GAN.index(gz[0])]] += gan_w[key]
        hides = cal.ZHI_CANGGAN.get(gz[1], [])
        shares = split.get(len(hides), [1.0])
        for g, share in zip(hides, shares):
            score[cal.GAN_WUXING[cal.GAN.index(g)]] += zhi_w[key] * share

    total = sum(score.values()) or 1.0
    return {w: round(v / total * 100, 1) for w, v in score.items()}


# ---------------------------------------------------------------- 旺衰

def wangshuai(pillars, late_zi="next"):
    """
    得令 40 + 得地 30 + 得势 30 = 100。
    返回分数、档位、三项明细、以及"可能从格"的提示。
    """
    day_gan = pillars["day"][0]
    me = cal.GAN_WUXING[cal.GAN.index(day_gan)]
    month_zhi = pillars["month"][1]
    month_wx = cal.ZHI_WUXING[cal.ZHI.index(month_zhi)]

    # 得令
    rel = relation(me, month_wx)
    deling_map = {"same": 40.0, "sheng_me": 35.0, "me_sheng": 15.0, "me_ke": 12.0, "ke_me": 8.0}
    deling = deling_map[rel]
    # 月支藏干若同气/生我，加成
    for g in cal.ZHI_CANGGAN.get(month_zhi, []):
        gw = cal.GAN_WUXING[cal.GAN.index(g)]
        if gw == me:
            deling = min(40.0, deling + 2.0)
        elif _sheng(gw, me):
            deling = min(40.0, deling + 1.0)

    # 得地（通根）
    dedi = 0.0
    root_value = {"day": (12.0, 6.0, 3.0), "year": (9.0, 4.5, 2.0), "time": (9.0, 4.5, 2.0)}
    roots = []
    for key in ("day", "year", "time"):
        zhi = pillars[key][1]
        vals = root_value[key]
        for i, g in enumerate(cal.ZHI_CANGGAN.get(zhi, [])):
            gw = cal.GAN_WUXING[cal.GAN.index(g)]
            if gw == me and i < 3:
                dedi += vals[min(i, 2)]
                roots.append(zhi)
                break
    dedi = min(30.0, dedi)

    # 得势（天干帮扶，比劫/印）
    deshi = 0.0
    helpers = []
    for key in ("year", "month", "time"):
        gan = pillars[key][0]
        gw = cal.GAN_WUXING[cal.GAN.index(gan)]
        if gw == me:
            deshi += 8.0
            helpers.append(gan)
        elif _sheng(gw, me):
            deshi += 7.0
            helpers.append(gan)
    # 地支中比劫/印的余气也算一点势
    for key in ("year", "month", "day", "time"):
        for g in cal.ZHI_CANGGAN.get(pillars[key][1], [])[1:]:
            gw = cal.GAN_WUXING[cal.GAN.index(g)]
            if gw == me:
                deshi += 2.0
            elif _sheng(gw, me):
                deshi += 1.5
    deshi = min(30.0, deshi)

    score = round(deling + dedi + deshi, 1)
    if score < 25:
        level = "极弱"
    elif score < 45:
        level = "偏弱"
    elif score <= 55:
        level = "中和"
    elif score <= 75:
        level = "偏旺"
    else:
        level = "极旺"

    flags = []
    if level in ("极旺", "极弱"):
        flags.append("接近专旺/从格边界，需结合格局人工复核，脚本不自动判从")

    return {
        "score": score,
        "level": level,
        "deling": {"score": round(deling, 1), "month_zhi": month_zhi,
                   "month_wuxing": month_wx, "relation": rel},
        "dedi": {"score": round(dedi, 1), "roots": sorted(set(roots))},
        "deshi": {"score": round(deshi, 1), "helpers": helpers},
        "flags": flags,
    }


# ---------------------------------------------------------------- 用神候选

def yongshen_candidates(pillars, wang, wx_pct):
    """
    给多路候选，每路都带依据。故意不合并成单一答案——这是命理本身的歧义。
    """
    day_gan = pillars["day"][0]
    me = cal.GAN_WUXING[cal.GAN.index(day_gan)]
    month_zhi = pillars["month"][1]
    out = []

    # 1) 扶抑
    weak = wang["score"] < 45
    strong = wang["score"] > 55
    if weak:
        want = "印、比劫"
        wx = sorted({w for w in WX if w == me or _sheng(w, me)},
                    key=lambda w: -wx_pct.get(w, 0))
        out.append({
            "method": "扶抑",
            "direction": "身弱宜扶",
            "wuxing": wx,
            "reason": "日主%.1f分（%s），取同气与生我者补身" % (wang["score"], wang["level"]),
        })
    elif strong:
        wx = sorted({w for w in WX if _sheng(me, w) or _ke(me, w) or _ke(w, me)},
                    key=lambda w: wx_pct.get(w, 0))
        out.append({
            "method": "扶抑",
            "direction": "身旺宜泄耗克",
            "wuxing": wx,
            "reason": "日主%.1f分（%s），取食伤泄、财耗、官杀制" % (wang["score"], wang["level"]),
        })
    else:
        out.append({
            "method": "扶抑",
            "direction": "中和不强制",
            "wuxing": [],
            "reason": "日主%.1f分，接近中和，扶抑法参考价值下降" % wang["score"],
        })

    # 2) 调候
    cold = month_zhi in ("亥", "子", "丑")
    hot = month_zhi in ("巳", "午", "未")
    if cold:
        out.append({
            "method": "调候",
            "direction": "寒月喜暖",
            "wuxing": ["火"],
            "reason": "生于%s月，气候偏寒，先看命局火气有无、是否得地" % month_zhi,
        })
    elif hot:
        out.append({
            "method": "调候",
            "direction": "炎月喜润",
            "wuxing": ["水"],
            "reason": "生于%s月，气候偏燥，先看命局水气有无、是否得地" % month_zhi,
        })
    else:
        out.append({
            "method": "调候",
            "direction": "气候平和",
            "wuxing": [],
            "reason": "生于%s月，寒燥不极端，调候优先级低于扶抑" % month_zhi,
        })

    # 3) 通关：两行占比合计超 60% 且相克
    top = sorted(wx_pct.items(), key=lambda kv: -kv[1])
    if len(top) >= 2:
        a, b = top[0][0], top[1][0]
        if top[0][1] + top[1][1] >= 60 and (_ke(a, b) or _ke(b, a)):
            x, y = (a, b) if _ke(a, b) else (b, a)   # x 克 y
            bridge = WX[(_wx_index(y) - 1) % 5]      # y 的母亲能泄 x 生 y
            out.append({
                "method": "通关",
                "direction": "两行对峙",
                "wuxing": [bridge],
                "reason": "%s %.1f%% 克 %s %.1f%%，取%s通关（%s生%s、%s生%s）"
                          % (x, top[0][1] if x == a else top[1][1],
                             y, top[1][1] if y == b else top[0][1],
                             bridge, x, bridge, bridge, y),
            })
        else:
            out.append({
                "method": "通关",
                "direction": "无强对峙",
                "wuxing": [],
                "reason": "前两行合计未达 60% 或不相克，通关法不适用",
            })

    # 4) 病药：最旺的忌神
    ji = [w for w in WX if relation(me, w) in ("ke_me", "me_sheng")]
    ji.sort(key=lambda w: -wx_pct.get(w, 0))
    if ji and wx_pct.get(ji[0], 0) >= 25:
        target = ji[0]
        # 克它的五行即药
        yao = WX[(_wx_index(target) + 3) % 5]
        out.append({
            "method": "病药",
            "direction": "去病",
            "wuxing": [yao],
            "reason": "%s 占 %.1f%% 偏重成为病神，取%s制之" % (target, wx_pct[target], yao),
        })
    else:
        out.append({
            "method": "病药",
            "direction": "无显著病神",
            "wuxing": [],
            "reason": "克泄耗五行均未超过 25%，病药法不适用",
        })

    return out


# ---------------------------------------------------------------- 神煞

TIANYI = {"甲": "丑未", "戊": "丑未", "庚": "丑未", "乙": "子申", "己": "子申",
          "丙": "亥酉", "丁": "亥酉", "壬": "卯巳", "癸": "卯巳", "辛": "午寅"}
WENCHANG = {"甲": "巳", "乙": "午", "丙": "申", "戊": "申", "丁": "酉", "己": "酉",
            "庚": "亥", "辛": "子", "壬": "寅", "癸": "卯"}
LUSHEN = {"甲": "寅", "乙": "卯", "丙": "巳", "戊": "巳", "丁": "午", "己": "午",
          "庚": "申", "辛": "酉", "壬": "亥", "癸": "子"}
YANGREN = {"甲": "卯", "乙": "寅", "丙": "午", "戊": "午", "丁": "巳", "己": "巳",
           "庚": "酉", "辛": "申", "壬": "子", "癸": "亥"}

# 三合局 -> 各神煞地支
SANHE = {
    "申子辰": {"驿马": "寅", "桃花": "酉", "华盖": "辰", "将星": "子", "劫煞": "巳", "亡神": "亥"},
    "寅午戌": {"驿马": "申", "桃花": "卯", "华盖": "戌", "将星": "午", "劫煞": "亥", "亡神": "巳"},
    "巳酉丑": {"驿马": "亥", "桃花": "午", "华盖": "丑", "将星": "酉", "劫煞": "寅", "亡神": "申"},
    "亥卯未": {"驿马": "巳", "桃花": "子", "华盖": "未", "将星": "卯", "劫煞": "申", "亡神": "寅"},
}

YUEDE = {"寅": "丙", "午": "丙", "戌": "丙", "申": "壬", "子": "壬", "辰": "壬",
         "亥": "甲", "卯": "甲", "未": "甲", "巳": "庚", "酉": "庚", "丑": "庚"}
TIANDE = {"寅": "丁", "卯": "申", "辰": "壬", "巳": "辛", "午": "亥", "未": "甲",
          "申": "癸", "酉": "寅", "戌": "丙", "亥": "乙", "子": "巳", "丑": "庚"}

KUI_GANG = ("庚辰", "庚戌", "壬辰", "戊戌")

# 红鸾：年支查，主婚恋
HONGLUAN = {"子": "卯", "丑": "寅", "寅": "丑", "卯": "子", "辰": "亥", "巳": "戌",
            "午": "酉", "未": "申", "申": "未", "酉": "午", "戌": "巳", "亥": "辰"}
# 金舆：日干查，主车马富贵
JINYU = {"甲": "辰", "乙": "巳", "丙": "未", "戊": "未", "丁": "申",
         "己": "申", "庚": "戌", "辛": "亥", "壬": "丑", "癸": "寅"}
# 太极贵人：日干查
TAIJI = {"甲": "子午", "乙": "子午", "丙": "卯酉", "丁": "卯酉",
         "戊": "辰戌丑未", "己": "辰戌丑未", "庚": "寅亥", "辛": "寅亥",
         "壬": "巳申", "癸": "巳申"}
# 国印贵人：日干查
GUOYIN = {"甲": "戌", "乙": "亥", "丙": "丑", "丁": "寅", "戊": "丑",
          "己": "寅", "庚": "辰", "辛": "巳", "壬": "未", "癸": "申"}
# 阴差阳错日
YINCHA = ("丙子", "丁丑", "戊寅", "辛卯", "壬辰", "癸巳",
          "丙午", "丁未", "戊申", "辛酉", "壬戌", "癸亥")
# 十恶大败日
SHIE = ("甲辰", "乙巳", "丙申", "丁亥", "戊戌", "己丑", "庚辰", "辛巳", "壬申", "癸亥")
# 孤辰寡宿：年支三会局查
GUCHEN = {"亥子丑": ("寅", "戌"), "寅卯辰": ("巳", "丑"),
          "巳午未": ("申", "辰"), "申酉戌": ("亥", "未")}
# 天赦日：按月令季节
TIANSHE = {"寅": "戊寅", "卯": "戊寅", "辰": "戊寅", "巳": "甲午", "午": "甲午", "未": "甲午",
           "申": "戊申", "酉": "戊申", "戌": "戊申", "亥": "甲子", "子": "甲子", "丑": "甲子"}


def _sanhui_key(zhi):
    for key in ("亥子丑", "寅卯辰", "巳午未", "申酉戌"):
        if zhi in key:
            return key
    return None


def _sanhe_key(zhi):
    for key in SANHE:
        if zhi in key:
            return key
    return None


def shensha(pillars, gender=None):
    """返回 [{name, zhi, where, note}]，只列命局中实际出现的神煞。"""
    day_gan = pillars["day"][0]
    zhis = {k: pillars[k][1] for k in pillars}
    out = []

    def add(name, target_zhis, note=""):
        for where, z in zhis.items():
            if z in target_zhis:
                out.append({"name": name, "zhi": z, "where": where, "note": note})

    add("天乙贵人", TIANYI.get(day_gan, ""), "日干查，主逢难有人搭手")
    add("文昌贵人", WENCHANG.get(day_gan, ""), "日干查，主文书学业")
    add("禄神", LUSHEN.get(day_gan, ""), "日干查，主根基衣食")
    add("羊刃", YANGREN.get(day_gan, ""), "日干查，刚烈，身弱可担，身旺易冲动")

    for base in ("year", "day"):
        key = _sanhe_key(zhis[base])
        if not key:
            continue
        for name, tz in SANHE[key].items():
            hit = [w for w, z in zhis.items() if z == tz]
            for w in hit:
                out.append({"name": name, "zhi": tz, "where": w,
                            "note": "以%s支%s三合局查" % ("年" if base == "year" else "日", zhis[base])})

    month_zhi = zhis["month"]
    add("月德贵人", YUEDE.get(month_zhi, ""), "月支查，主慈厚少灾")
    if TIANDE.get(month_zhi) in set("甲乙丙丁戊己庚辛壬癸"):
        add("天德贵人", TIANDE.get(month_zhi, ""), "月支查，主化解")
    if pillars["day"] in KUI_GANG:
        out.append({"name": "魁罡", "zhi": pillars["day"][1], "where": "day",
                    "note": "日柱魁罡，性刚有威，忌见财官刑冲"})

    kong = cal.xun_kong(pillars["day"])
    for where, z in zhis.items():
        if z in kong:
            out.append({"name": "空亡", "zhi": z, "where": where,
                        "note": "日柱旬空，落此柱之事易虚耗或延后"})

    # ---- 以下为扩展神煞 ----
    year_zhi = zhis["year"]
    day_gz = pillars["day"]

    hl = HONGLUAN.get(year_zhi, "")
    if hl:
        add("红鸾", hl, "年支查，主婚恋喜庆")
        add("天喜", cal.ZHI[(cal.ZHI.index(hl) + 6) % 12], "红鸾对冲位，主喜庆")

    add("金舆", JINYU.get(day_gan, ""), "日干查，主车马、体面")
    add("太极贵人", TAIJI.get(day_gan, ""), "日干查，主好学、喜玄思")
    add("国印贵人", GUOYIN.get(day_gan, ""), "日干查，主印信、职权")

    tianyi_zhi = cal.ZHI[(cal.ZHI.index(zhis["month"]) - 1) % 12]
    add("天医", tianyi_zhi, "月支前一位，主医药缘")

    key = _sanhui_key(year_zhi)
    if key:
        gc, gs = GUCHEN[key]
        add("孤辰", gc, "年支三会局查，主性孤")
        add("寡宿", gs, "年支三会局查，主寡合")

    if day_gz in YINCHA:
        out.append({"name": "阴差阳错", "zhi": day_gz[1], "where": "day",
                    "note": "日柱阴差阳错，主婚配多波折"})
    if day_gz in SHIE:
        out.append({"name": "十恶大败", "zhi": day_gz[1], "where": "day",
                    "note": "日柱十恶大败，主财上易散"})
    if TIANSHE.get(zhis["month"]) == day_gz:
        out.append({"name": "天赦", "zhi": day_gz[1], "where": "day",
                    "note": "四季天赦日，主逢难得解"})

    for where in ("year", "day"):
        z = zhis[where]
        if z in ("戌", "亥"):
            out.append({"name": "天罗", "zhi": z, "where": where,
                        "note": "戌亥为天罗，主束缚、迟滞"})
        if z in ("辰", "巳"):
            out.append({"name": "地网", "zhi": z, "where": where,
                        "note": "辰巳为地网，主牵制、受限"})

    season = ("春" if zhis["month"] in "寅卯辰" else
              "夏" if zhis["month"] in "巳午未" else
              "秋" if zhis["month"] in "申酉戌" else "冬")
    ny_wx = cal.nayin(pillars["year"])[-1]
    targets = set()
    if season in ("春", "秋"):
        targets |= {"寅", "子"}
    if season in ("夏", "冬"):
        targets |= {"卯", "未", "辰"}
    if ny_wx in ("金", "木"):
        targets |= {"午", "卯"}
    if ny_wx in ("水", "火"):
        targets |= {"酉", "戌"}
    if ny_wx == "土":
        targets |= {"辰", "巳"}
    for where in ("day", "time"):
        if zhis[where] in targets:
            out.append({"name": "童子煞", "zhi": zhis[where], "where": where,
                        "note": "依《三命通会》系口诀，别派另有说法，仅供参考"})

    # 去重（同名同柱只留一条）
    seen, uniq = set(), []
    for item in out:
        k = (item["name"], item["where"])
        if k not in seen:
            seen.add(k)
            uniq.append(item)
    return uniq


def shensha_positions(pillars, gender=None):
    """
    以本命盘为基准，列出「神煞位」。返回 {神煞名: (地支集合, 说明)}。
    与 shensha() 的区别：shensha() 查四柱里实际出现的，本函数给的是"位置表"，
    供 shensha_hit() 判断某个流日/流年是否踩中。
    """
    day_gan = pillars["day"][0]
    out = {}

    def put(name, zhis, note):
        if not zhis:
            return
        out.setdefault(name, [set(), note])
        out[name][0] |= set(zhis)

    put("天乙贵人", TIANYI.get(day_gan, ""), "主逢难有人搭手")
    put("文昌贵人", WENCHANG.get(day_gan, ""), "主文书学业")
    put("禄神", LUSHEN.get(day_gan, ""), "主根基衣食")
    put("羊刃", YANGREN.get(day_gan, ""), "刚烈，身弱可担")
    put("金舆", JINYU.get(day_gan, ""), "主车马、体面")
    put("太极贵人", TAIJI.get(day_gan, ""), "主好学、喜玄思")
    put("国印贵人", GUOYIN.get(day_gan, ""), "主印信、职权")

    # 神煞位按年支、日支两个三合局各起一套（本命哪一套成立就都算）
    for base in ("year", "day"):
        key = _sanhe_key(pillars[base][1])
        if not key:
            continue
        for name, tz in SANHE[key].items():
            put(name, tz, "以本命%s支%s三合局查" % (
                "年" if base == "year" else "日", pillars[base][1]))

    put("月德贵人", YUEDE.get(pillars["month"][1], ""), "主慈厚少灾")
    td = TIANDE.get(pillars["month"][1], "")
    if td in set("甲乙丙丁戊己庚辛壬癸"):
        put("天德贵人", "", "由天干定，无地支位，不参与踩位判定")

    key = _sanhui_key(pillars["year"][1])
    if key:
        gc, gs = GUCHEN[key]
        put("孤辰", gc, "主性孤")
        put("寡宿", gs, "主寡合")

    hl = HONGLUAN.get(pillars["year"][1], "")
    if hl:
        put("红鸾", hl, "主婚恋喜庆")
        put("天喜", cal.ZHI[(cal.ZHI.index(hl) + 6) % 12], "红鸾对冲位，主喜庆")

    put("天医", cal.ZHI[(cal.ZHI.index(pillars["month"][1]) - 1) % 12], "主医药缘")

    # 去掉空集合
    return {k: v for k, v in out.items() if v[0]}


def shensha_hit(natal_pillars, target_pillars, gender=None):
    """
    流日/流年踩中本命神煞位：命理上这才是"贵人到位"的正确算法。
    以本命为基准取位置表，再事发日四柱的地支去比对。
    返回 [{name, natal_basis, hit_zhi, hit_where, note, polarity}]
    """
    table = shensha_positions(natal_pillars)
    zhu_cn = {"year": "年", "month": "月", "day": "日", "time": "时"}
    out = []
    for name, (zhis, note) in table.items():
        for key in ("year", "month", "day", "time"):
            z = target_pillars[key][1]
            if z in zhis:
                out.append({
                    "name": name,
                    "hit_zhi": z,
                    "hit_where": key,
                    "hit_desc": "流%s支%s" % (zhu_cn[key], z),
                    "note": note,
                    "polarity": -1 if name in ("孤辰", "寡宿") else 1,
                })
    # 同神煞同地支只留一条
    seen, uniq = set(), []
    for item in out:
        k = (item["name"], item["hit_zhi"])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(item)
    return uniq


# ---------------------------------------------------------------- 大运 / 流年

def _jie_gap(dt, forward, late_zi="next"):
    """
    起运时间差：顺行数到下一个节，逆行数到上一个节。
    返回 (timedelta, 目标节气名)。
    """
    name, target = cal.surrounding_jie(dt, 1 if forward else -1)
    if forward:
        gap = target - dt
    else:
        gap = dt - target
    return gap, name


def _add_ym(dt, years, months, days):
    """按年/月/日推进日期，月末自动夹取（1月31日 + 1月 = 2月28/29日）。"""
    import calendar as _cal
    y = dt.year + years
    m = dt.month + months
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    day = min(dt.day, _cal.monthrange(y, m)[1])
    return dt.replace(year=y, month=m, day=day) + timedelta(days=days)


def dayun(pillars, dt, gender, steps=10):
    """
    阳男阴女顺排，阴男阳女逆排。
    古法折算：3 天 = 1 岁，1 天 = 4 个月，1 时辰(2小时) = 10 天
    即 72 小时 = 1 年，6 小时 = 1 个月，1 小时 = 5 天。
    """
    year_gan = pillars["year"][0]
    yang_year = cal.GAN.index(year_gan) % 2 == 0
    forward = (yang_year and gender == "male") or ((not yang_year) and gender == "female")

    gap, jie_name = _jie_gap(dt, forward)

    total_hours = gap.total_seconds() / 3600.0
    years = int(total_hours // 72)
    rest_hours = total_hours - years * 72
    months = int(rest_hours // 6)
    days = int(round((rest_hours - months * 6) * 5))
    if days >= 30:
        days -= 30
        months += 1
    if months >= 12:
        months -= 12
        years += 1

    start_dt = _add_ym(dt, years, months, days)

    month_gz = pillars["month"]
    out = []
    for i in range(1, steps + 1):
        gz = cal.ganzhi_add(month_gz, i if forward else -i)
        start_age = years + (i - 1) * 10
        start_year = dt.year + start_age
        liunian = []
        for j in range(10):
            y = start_year + j
            gz_y = cal.year_ganzhi(y)
            liunian.append({"year": y, "age": start_age + j,
                            "ganzhi": gz_y,
                            "shishen": shishen(pillars["day"][0], gz_y[0])})
        out.append({
            "index": i,
            "ganzhi": gz,
            "start_age": start_age,
            "start_year": start_year,
            "end_year": start_year + 9,
            "shishen": shishen(pillars["day"][0], gz[0]),
            "nayin": cal.nayin(gz),
            "liunian": liunian,
        })

    return {
        "direction": "顺行" if forward else "逆行",
        "rule": "阳男阴女顺行，阴男阳女逆行" if forward else "阴男阳女逆行",
        "jie": jie_name,
        "qiyun": {"years": years, "months": months, "days": days,
                  "text": "%d 年 %d 个月 %d 天后起运" % (years, months, days)},
        "start_date": start_dt.date().isoformat(),
        "list": out,
    }


def taiyuan(pillars):
    """胎元：月干进一位，月支进三位。"""
    g = cal.GAN.index(pillars["month"][0])
    z = cal.ZHI.index(pillars["month"][1])
    return cal.GAN[(g + 1) % 10] + cal.ZHI[(z + 3) % 12]


# ---------------------------------------------------------------- 总装

def analyze(dt, gender="male", late_zi="next", name=None):
    """完整八字分析，返回纯 dict（可 json 序列化）。"""
    if gender not in ("male", "female"):
        raise ValueError("gender 只能是 male 或 female")

    pillars = four_pillars(dt, late_zi=late_zi)
    cang = canggan_table(pillars)
    ss = shishen_table(pillars)
    wx = wuxing_strength(pillars)
    wang = wangshuai(pillars, late_zi=late_zi)
    ys = yongshen_candidates(pillars, wang, wx)
    sh = shensha(pillars, gender)
    dy = dayun(pillars, dt, gender)
    rel = relations.analyze(pillars)
    gj = geju_mod.analyze(pillars, wang)
    xy = liuyun.xiaoyun(pillars, gender, dy["qiyun"]["years"])
    ly, lm, ld, leap = cal.solar_to_lunar(dt.date())

    return {
        "meta": {
            "name": name,
            "gender": gender,
            "solar": dt.strftime("%Y-%m-%d %H:%M"),
            "lunar": cal.lunar_text(ly, lm, ld, leap),
            "late_zi": late_zi,
        },
        "pillars": pillars,
        "canggan": cang,
        "shishen": ss,
        "wuxing_percent": wx,
        "wangshuai": wang,
        "yongshen": ys,
        "shensha": sh,
        "relations": rel,
        "geju": gj,
        "dayun": dy,
        "xiaoyun": xy,
        "xunkong": cal.xun_kong(pillars["day"]),
        "taiyuan": taiyuan(pillars),
        "nayin": {k: cal.nayin(v) for k, v in pillars.items()},
        "shengxiao": cal.SHENGXIAO[cal.ZHI.index(pillars["year"][1])],
    }
