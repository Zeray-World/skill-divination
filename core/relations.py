# -*- coding: utf-8 -*-
"""
地支刑冲合害、天干五合相冲

只做"事实判定"：哪两支相冲、哪三支成局、合化什么五行。
不做"冲得动冲不动""合得住合不住"的强弱判断——那要看旺衰和透干，交给上层。

确定性：纯查表 + 两两比对，无随机、无时间依赖。
"""

from collections import Counter

ZHU_CN = {"year": "年", "month": "月", "day": "日", "time": "时"}

# 六冲
LIU_CHONG = [("子", "午"), ("丑", "未"), ("寅", "申"),
             ("卯", "酉"), ("辰", "戌"), ("巳", "亥")]

# 六合（合化五行）
LIU_HE = [("子", "丑", "土"), ("寅", "亥", "木"), ("卯", "戌", "火"),
          ("辰", "酉", "金"), ("巳", "申", "水"), ("午", "未", "土")]

# 三合局
SAN_HE = [("申", "子", "辰", "水"), ("寅", "午", "戌", "火"),
          ("巳", "酉", "丑", "金"), ("亥", "卯", "未", "木")]

# 三会方局
SAN_HUI = [("寅", "卯", "辰", "木"), ("巳", "午", "未", "火"),
           ("申", "酉", "戌", "金"), ("亥", "子", "丑", "水")]

# 三刑（三支齐全才算）
XING3 = [("寅", "巳", "申"), ("丑", "戌", "未")]
# 二刑
XING2 = [("子", "卯")]
# 自刑
ZI_XING = ["辰", "午", "酉", "亥"]

# 六害
LIU_HAI = [("子", "未"), ("丑", "午"), ("寅", "巳"),
           ("卯", "辰"), ("申", "亥"), ("酉", "戌")]

# 六破
LIU_PO = [("子", "酉"), ("丑", "辰"), ("寅", "亥"),
          ("卯", "午"), ("申", "巳"), ("未", "戌")]

# 天干五合
GAN_HE = [("甲", "己", "土"), ("乙", "庚", "金"), ("丙", "辛", "水"),
          ("丁", "壬", "木"), ("戊", "癸", "火")]

# 天干相冲（戊己居中不冲）
GAN_CHONG = [("甲", "庚"), ("乙", "辛"), ("丙", "壬"), ("丁", "癸")]

NOTE = {
    "六冲": "冲主变动、分离、冲击，看冲的是哪一柱，就动哪个领域",
    "六合": "合主牵连、羁绊、合作，合而能化要看月令是否有气",
    "三合局": "三支成局，力量集中；中神（子午卯酉）最重要",
    "三会方": "三支成方，气势最盛，多主一方之势力",
    "相刑": "刑主摩擦、内耗、是非，也主推动",
    "自刑": "同支叠见，主自我消耗、反复纠结",
    "六害": "害主暗损、隔阂，多不明显但持续",
    "六破": "破主破损、打断，常应在事情将近成时",
    "天干五合": "两干相合，主牵绊或合作，能否化看月令与地支",
    "天干相冲": "两干相冲，主冲突、变动，力量弱于地支冲",
}


def _find_pair(table, a, b):
    for item in table:
        if set(item[:2]) == {a, b}:
            return item
    return None


def _find_trio(table, zhis):
    """三支齐全才返回。zhis 为地支列表（可重复）。"""
    have = set(zhis)
    out = []
    for item in table:
        if set(item[:3]) <= have:
            out.append(item)
    return out


def _merge(items):
    """同类型同组合的条目合并，涉及柱去重后用「、」连接。"""
    merged, order = {}, []
    for it in items:
        key = (it["type"], it["pair"])
        if key not in merged:
            merged[key] = dict(it)
            merged[key]["spots"] = it["where"].split("-")
            order.append(key)
        else:
            for p in it["where"].split("-"):
                if p not in merged[key]["spots"]:
                    merged[key]["spots"].append(p)
    out = []
    for key in order:
        it = merged[key]
        it["where"] = "、".join(it.pop("spots"))
        out.append(it)
    return out


def analyze(pillars):
    """
    pillars: {"year": "庚午", "month": ..., "day": ..., "time": ...}
    返回 {"gan": [...], "zhi": [...], "counts": {...}, "flags": [...]}
    """
    keys = ["year", "month", "day", "time"]
    gans = [(k, pillars[k][0]) for k in keys]
    zhis = [(k, pillars[k][1]) for k in keys]
    zhi_values = [z for _, z in zhis]

    gan_out = []
    zhi_out = []

    for i in range(4):
        for j in range(i + 1, 4):
            ka, ga = gans[i]
            kb, gb = gans[j]
            hit = _find_pair(GAN_HE, ga, gb)
            if hit:
                gan_out.append({
                    "type": "天干五合", "pair": hit[0] + hit[1], "hua": hit[2],
                    "where": "%s-%s" % (ZHU_CN[ka], ZHU_CN[kb]),
                    "note": "%s%s合化%s；%s" % (ga, gb, hit[2], NOTE["天干五合"]),
                })
            hit = _find_pair(GAN_CHONG, ga, gb)
            if hit:
                gan_out.append({
                    "type": "天干相冲", "pair": hit[0] + hit[1], "hua": None,
                    "where": "%s-%s" % (ZHU_CN[ka], ZHU_CN[kb]),
                    "note": NOTE["天干相冲"],
                })

            za, zb = zhis[i][1], zhis[j][1]
            where = "%s-%s" % (ZHU_CN[zhis[i][0]], ZHU_CN[zhis[j][0]])

            hit = _find_pair(LIU_CHONG, za, zb)
            if hit:
                zhi_out.append({"type": "六冲", "pair": hit[0] + hit[1], "hua": None,
                                "where": where, "note": NOTE["六冲"]})

            hit = _find_pair(LIU_HE, za, zb)
            if hit:
                zhi_out.append({"type": "六合", "pair": hit[0] + hit[1], "hua": hit[2],
                                "where": where,
                                "note": "%s%s合化%s；%s" % (za, zb, hit[2], NOTE["六合"])})

            hit = _find_pair(LIU_HAI, za, zb)
            if hit:
                zhi_out.append({"type": "六害", "pair": hit[0] + hit[1], "hua": None,
                                "where": where, "note": NOTE["六害"]})

            hit = _find_pair(LIU_PO, za, zb)
            if hit:
                zhi_out.append({"type": "六破", "pair": hit[0] + hit[1], "hua": None,
                                "where": where, "note": NOTE["六破"]})

            hit = _find_pair(XING2, za, zb)
            if hit:
                zhi_out.append({"type": "相刑", "pair": hit[0] + hit[1], "hua": None,
                                "where": where, "note": "子卯无礼之刑；" + NOTE["相刑"]})

            if za == zb and za in ZI_XING:
                zhi_out.append({"type": "自刑", "pair": za + zb, "hua": None,
                                "where": where, "note": NOTE["自刑"]})

    # 三刑：三支齐全
    for trio in XING3:
        if set(trio) <= set(zhi_values):
            spots = [ZHU_CN[k] for k, z in zhis if z in trio]
            zhi_out.append({
                "type": "相刑", "pair": "".join(trio), "hua": None,
                "where": "-".join(spots),
                "note": "三刑齐全，力量最重；" + NOTE["相刑"],
            })

    # 三合局 / 三会方
    for table, label in ((SAN_HE, "三合局"), (SAN_HUI, "三会方")):
        for item in table:
            if set(item[:3]) <= set(zhi_values):
                zhi_out.append({
                    "type": label, "pair": "".join(item[:3]), "hua": item[3],
                    "where": "-".join(ZHU_CN[k] for k, z in zhis if z in item[:3]),
                    "note": "%s成%s局；%s" % ("".join(item[:3]), item[3], NOTE[label]),
                })
                break

    gan_out = _merge(gan_out)
    zhi_out = _merge(zhi_out)

    counts = Counter(zhi_values)
    flags = []
    for z, n in counts.items():
        if n >= 2:
            flags.append("地支%s重见 %d 次（%s），该支所主之事分量加重"
                         % (z, n, "、".join(ZHU_CN[k] for k, v in zhis if v == z)))

    return {"gan": gan_out, "zhi": zhi_out, "counts": dict(counts), "flags": flags}
