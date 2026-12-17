# -*- coding: utf-8 -*-
"""
定断引擎：把「一个问题 + 若干选项 + 一个日期」变成唯一排序的结论

为什么需要它：
    原来 skill 只输出「盘面事实 + 四路用神候选」，排序权在模型手里。
    同一个提示词换一个模型，权重就换一套，答案自然不同。
    本模块把「符号 → 语义标签 → 得分 → 排序 → 结论」全部用代码算死，
    模型只负责把 verdict 写成人话，不再参与判断。

三层结构：
    1. 符号层：从本命盘与目标日盘里取出所有可判定的符号（十神、五行、刑冲合害、神煞、卦）
    2. 标签层：每个符号按固定权重表折算到 37 个语义标签（TAG_SPACE）
    3. 选项层：把选项文本映射到标签权重，向标签层查分，求加权平均得到选项分

确定性：
    无随机、无当前时间、无字典序依赖（排序键含 index 兜底）。
    同一 (本命, 目标日, 选项, 所问之事) 必得同一份排序与同一个 verdict。
"""

import re
from collections import Counter
from datetime import date, datetime, time as dtime

from . import bazi
from . import calendar as cal
from . import gua64
from . import meihua
from . import relations

VERSION = "1.1"

# 得分放大系数：让选项分落在 0-100 的直觉区间
SCORE_SCALE = 2.2

# 次要标签的贡献系数。
# 不用加权平均：平均会把主标签稀释掉（主标签分高、旁支分低时反而吃亏）。
# 改为「主标签定分 + 次标签按 0.35 加成」，主次分明，也压住了凑标签抬分。
SECONDARY_FACTOR = 0.35

# 置信门槛（相对差 margin / top1）
CONF_HIGH = 0.25
CONF_MID = 0.10

# ---------------------------------------------------------------- 标签空间

TAGS = [
    "学习", "开窍", "技能", "文书", "考试", "名声", "表达",
    "创作", "玄学", "智慧",
    "财运", "得财", "破财", "积累",
    "工作", "职权", "竞争", "压力", "突破", "变革", "决断",
    "远行", "变动", "流动",
    "婚恋", "人缘", "贵人", "朋友", "喜庆",
    "健康", "化解", "稳定", "阻滞", "虚耗", "孤独", "享受",
    "冲动", "生长", "规则",
]
_TAG_SET = set(TAGS)

# 十神 → 标签权重
TAG_OF_SHISHEN = {
    "正印": {"学习": 10, "文书": 8, "名声": 5, "贵人": 5, "稳定": 4, "化解": 3},
    "偏印": {"玄学": 8, "学习": 7, "智慧": 6, "孤独": 4},
    "食神": {"创作": 7, "享受": 6, "健康": 4, "表达": 5},
    "伤官": {"创作": 8, "技能": 8, "表达": 7, "变革": 5, "名声": 4, "冲动": 2},
    "正财": {"财运": 10, "得财": 8, "稳定": 4, "积累": 4},
    "偏财": {"财运": 9, "得财": 7, "变动": 3},
    "正官": {"工作": 8, "规则": 7, "名声": 5, "职权": 5},
    "七杀": {"竞争": 8, "压力": 6, "突破": 7, "决断": 5},
    "比肩": {"朋友": 6, "竞争": 5, "稳定": 3},
    "劫财": {"破财": 7, "朋友": 5, "竞争": 6, "冲动": 3},
}

# 五行 → 标签权重
TAG_OF_WUXING = {
    "木": {"生长": 5, "创作": 4, "学习": 3},
    "火": {"名声": 6, "表达": 5, "开窍": 5, "学习": 3},
    "土": {"稳定": 5, "积累": 5, "财运": 2},
    "金": {"规则": 5, "决断": 4, "财运": 2},
    "水": {"智慧": 5, "流动": 4, "远行": 3, "财运": 2},
}

# 地支关系类型 → 标签权重（合化/成局的五行另加）
TAG_OF_RELATION = {
    "六合": {"贵人": 4, "朋友": 4, "稳定": 3},
    "六冲": {"变动": 6, "冲动": 4, "阻滞": 2},
    "三合局": {"突破": 5, "积累": 3},
    "三会方": {"突破": 5, "变革": 4},
    "相刑": {"压力": 4, "阻滞": 3},
    "六害": {"阻滞": 3, "虚耗": 2},
    "六破": {"阻滞": 4, "破财": 3},
    "天干五合": {"贵人": 3, "稳定": 2},
    "天干相冲": {"变动": 4, "冲动": 3},
}

# 神煞 → 标签权重（可为负）
TAG_OF_SHENSHA = {
    "天乙贵人": {"贵人": 8, "化解": 5},
    "文昌贵人": {"学习": 8, "文书": 7, "考试": 6},
    "太极贵人": {"学习": 5, "玄学": 7},
    "华盖": {"创作": 6, "玄学": 6, "孤独": 3},
    "将星": {"竞争": 6, "职权": 5},
    "驿马": {"远行": 10, "变动": 6},
    "桃花": {"婚恋": 8, "人缘": 5},
    "红鸾": {"婚恋": 7},
    "天喜": {"婚恋": 6, "喜庆": 5},
    "禄神": {"财运": 6, "稳定": 5},
    "羊刃": {"竞争": 6, "冲动": 5},
    "金舆": {"财运": 5, "名声": 4},
    "国印贵人": {"工作": 6, "职权": 5},
    "空亡": {"虚耗": 5, "阻滞": 4, "得财": -3},
    "十恶大败": {"破财": 6, "得财": -5},
    "天罗": {"阻滞": 4, "孤独": 2},
    "地网": {"阻滞": 4},
    "孤辰": {"孤独": 4},
    "寡宿": {"孤独": 4},
    "童子煞": {"玄学": 3},
    "天医": {"健康": 5},
    "月德贵人": {"化解": 5},
    "天德贵人": {"化解": 6},
    "魁罡": {"决断": 6, "竞争": 5},
    "阴差阳错": {"婚恋": -5},
    "天赦": {"化解": 7},
}

# 梅花体用判词 → 标签权重
TAG_OF_JUDGE = {
    "大吉": {"贵人": 6, "得财": 4, "突破": 4},
    "小吉": {"突破": 3, "得财": 2},
    "平顺": {"稳定": 3},
    "泄": {"虚耗": 4, "压力": 2},
    "凶": {"阻滞": 6, "破财": 4},
}

# ---------------------------------------------------------------- 选项映射

# (关键词元组, {标签: 权重})
OPTION_PATTERNS = [
    (("原创", "oc", "人设", "设定", "构思", "角色", "画", "写作", "小说",
      "作品", "同人", "剧本", "世界观", "文案", "设计", "创作"),
     {"创作": 1.0, "表达": 0.7, "玄学": 0.2}),
    (("语法", "学会", "学习", "掌握", "技能", "编程", "代码", "考试",
      "读书", "看懂", "理解", "开窍", "入门", "教程", "知识", "背", "研究"),
     {"学习": 1.0, "开窍": 0.8, "技能": 0.7, "文书": 0.5}),
    (("赚", "钱", "财", "收入", "暴富", "中奖", "奖金", "工资", "发财",
      "一大笔", "分红", "回款", "生意", "投资", "盈利", "到账"),
     {"财运": 1.0, "得财": 1.0, "积累": 0.4}),
    (("大陆", "发现", "远行", "出国", "旅行", "探索", "新地方", "搬迁",
      "移民", "登陆", "新世界", "未知", "开拓", "出发"),
     {"远行": 1.0, "变动": 0.7, "智慧": 0.5}),
    (("结婚", "恋爱", "表白", "分手", "复合", "定亲", "相亲"),
     {"婚恋": 1.0, "喜庆": 0.6, "人缘": 0.5}),
    (("升职", "面试", "入职", "跳槽", "加薪", "offer", "录用", "转正"),
     {"工作": 1.0, "职权": 0.7, "名声": 0.5}),
    (("生病", "住院", "受伤", "手术", "康复", "体检"),
     {"健康": 1.0, "阻滞": 0.5}),
    (("吵架", "争执", "冲突", "打官司", "诉讼", "举报", "矛盾"),
     {"竞争": 1.0, "冲动": 0.7, "压力": 0.6}),
    (("搬家", "换工作", "离职", "辞职", "转学", "变动", "调动"),
     {"变动": 1.0, "流动": 0.6, "阻滞": 0.3}),
    (("贵人", "帮助", "搭手", "结识", "认识", "朋友", "聚会"),
     {"贵人": 1.0, "人缘": 0.7, "朋友": 0.6}),
    (("玄学", "占卜", "算命", "塔罗", "星盘", "风水", "梦"),
     {"玄学": 1.0, "智慧": 0.5}),
    (("休息", "放松", "玩", "躺平", "睡觉", "游戏", "躺"),
     {"享受": 1.0, "稳定": 0.4}),
]

# 中文/阿拉伯序号前缀
# 三种形态都要吃掉：一、选项 / (2) 选项 / 3. 选项
_RE_PREFIX_SEP = re.compile(r"^\s*[（(]?\s*(?:[一二三四五六七八九十]+|\d+)\s*[）)]\s*[、.．:：]?\s*")
_RE_PREFIX_DOT = re.compile(r"^\s*(?:[一二三四五六七八九十]+|\d+)\s*[、.．:：]\s*")
_RE_PREFIX_ONE = re.compile(r"^\s*[一二三四五六七八九十]\s*(?=\S)")


def strip_prefix(text):
    """去掉选项前的「一、」「(2)」「3.」这类序号，保留原文备用。"""
    text = (text or "").strip()
    for rx in (_RE_PREFIX_SEP, _RE_PREFIX_DOT):
        out = rx.sub("", text)
        if out != text and out:
            return out.strip()
    # 没有分隔符时，仅当原串够长才敢吃掉第一个序号字（避免把「一起旅行」吃成「起旅行」）
    if len(text) >= 6:
        out = _RE_PREFIX_ONE.sub("", text, count=1)
        if out and out != text:
            return out.strip()
    return text


def option_tags(text):
    """
    选项文本 → {标签: 权重}。纯子串匹配，命中即加权，最长不回溯。
    一个标签都命中不了时返回空 dict，由调用方标记 unmapped。
    """
    low = (text or "").lower()
    weights = {}
    for patterns, tags in OPTION_PATTERNS:
        for p in patterns:
            if p.lower() in low:
                for t, w in tags.items():
                    weights[t] = max(weights.get(t, 0.0), w)
    return weights


def ask_tags(text):
    """所问之事 → {标签: 权重}，作为先验弱加权（0.15）。"""
    low = (text or "").lower()
    weights = {}
    for patterns, tags in OPTION_PATTERNS:
        for p in patterns:
            if p.lower() in low:
                for t, w in tags.items():
                    weights[t] = max(weights.get(t, 0.0), w * 0.15)
    return weights


# ---------------------------------------------------------------- 符号层

def _pair_zhi(a, b):
    """两支之间的所有关系，返回 [(类型, 合化五行或 None)]。"""
    out = []
    for table, label, hua_idx in (
        (relations.LIU_CHONG, "六冲", None),
        (relations.LIU_HE, "六合", 2),
        (relations.LIU_HAI, "六害", None),
        (relations.LIU_PO, "六破", None),
        (relations.XING2, "相刑", None),
    ):
        for item in table:
            if set(item[:2]) == {a, b}:
                out.append((label, item[hua_idx] if hua_idx is not None else None))
                break
    return out


def _pair_gan(a, b):
    out = []
    for item in relations.GAN_HE:
        if set(item[:2]) == {a, b}:
            out.append(("天干五合", item[2]))
            break
    for item in relations.GAN_CHONG:
        if set(item[:2]) == {a, b}:
            out.append(("天干相冲", None))
            break
    return out


class Surface(object):
    """标签得分表 + 每个标签的贡献明细。"""

    def __init__(self):
        self.score = {t: 0.0 for t in TAGS}
        self.contrib = {t: [] for t in TAGS}

    def add(self, tags, factor, label, code=""):
        for t, w in tags.items():
            if t not in _TAG_SET:
                continue
            v = w * factor
            if v == 0:
                continue
            self.score[t] += v
            self.contrib[t].append({"label": label, "code": code,
                                    "w": round(v, 2)})

    def as_dict(self):
        return {t: round(v, 2) for t, v in self.score.items()}


def build_surface(natal, target_dt, gender, late_zi="next", use_gua=True):
    """
    收集符号并折算到标签层。
    natal: bazi.analyze 的返回；target_dt: 事发时刻。
    """
    sf = Surface()
    day_gan = natal["pillars"]["day"][0]

    tp = {
        "year": cal.ganzhi_year_of(target_dt),
        "month": cal.ganzhi_month_of(target_dt),
        "day": cal.day_ganzhi_for_bazi(target_dt, late_zi=late_zi),
        "time": cal.ganzhi_hour(
            target_dt,
            cal.day_ganzhi_for_bazi(target_dt, late_zi=late_zi)[0]),
    }

    # 1) 流年 / 流月 / 流日 / 流时 天干十神
    for key, label, factor in (
        ("year", "流年干", 1.0),
        ("month", "流月干", 0.8),
        ("day", "流日干", 0.9),
        ("time", "流时干", 0.5),
    ):
        gz = tp[key]
        god = bazi.shishen(day_gan, gz[0])
        sf.add(TAG_OF_SHISHEN.get(god, {}), factor, label, gz + "·" + god)

    # 2) 目标日地支藏干十神（本气为主）
    for key, label, factor in (("day", "流日支藏干", 0.5), ("month", "流月支藏干", 0.4)):
        zhi = tp[key][1]
        hides = cal.ZHI_CANGGAN.get(zhi, [])
        if hides:
            god = bazi.shishen(day_gan, hides[0])
            sf.add(TAG_OF_SHISHEN.get(god, {}), factor, label,
                   zhi + "藏" + hides[0] + "·" + god)

    # 3) 所行大运
    year_sel = None
    for step in natal["dayun"]["list"]:
        if step["start_year"] <= target_dt.year <= step["end_year"]:
            year_sel = step
            break
    if year_sel:
        god = bazi.shishen(day_gan, year_sel["ganzhi"][0])
        sf.add(TAG_OF_SHISHEN.get(god, {}), 0.7, "大运干",
               year_sel["ganzhi"] + "·" + god)

    # 4) 本命四柱 × 目标日四柱 的干支关系
    keys = ("year", "month", "day", "time")
    zhu_cn = {"year": "年", "month": "月", "day": "日", "time": "时"}
    for ka in keys:
        for kb in keys:
            na, nt = natal["pillars"][ka], tp[kb]
            for label, hua in _pair_gan(na[0], nt[0]):
                sf.add(TAG_OF_RELATION.get(label, {}), 1.0, label,
                       na + "×" + nt + "（本命%s↔流%s）" % (zhu_cn[ka], zhu_cn[kb]))
                if hua:
                    sf.add(TAG_OF_WUXING.get(hua, {}), 0.6, label + "化" + hua, hua)
            for label, hua in _pair_zhi(na[1], nt[1]):
                factor = {"六合": 1.0, "六冲": 0.9, "相刑": 0.6,
                          "六害": 0.5, "六破": 0.7}.get(label, 0.6)
                sf.add(TAG_OF_RELATION.get(label, {}), factor, label,
                       na[1] + nt[1] + "（本命%s支↔流%s支）" % (zhu_cn[ka], zhu_cn[kb]))
                if hua:
                    sf.add(TAG_OF_WUXING.get(hua, {}), 0.8, label + "化" + hua, hua)

    # 5) 目标日四柱内部的合冲（同柱内成局）
    tz = [tp[k][1] for k in keys]
    for table, label in ((relations.SAN_HE, "三合局"), (relations.SAN_HUI, "三会方")):
        for item in table:
            if set(item[:3]) <= set(tz):
                sf.add(TAG_OF_RELATION.get(label, {}), 0.8, "流日" + label,
                       "".join(item[:3]) + "成" + item[3])
                sf.add(TAG_OF_WUXING.get(item[3], {}), 0.8, "流日成局五行", item[3])
                break

    # 6) 五行缺口：本命几乎为零的五行，在目标日被补上
    nwx = natal["wuxing_percent"]
    day_wx = bazi.wuxing_strength(tp)
    for w in ("木", "火", "土", "金", "水"):
        if nwx.get(w, 0.0) < 3.0 and day_wx.get(w, 0.0) >= 8.0:
            sf.add(TAG_OF_WUXING.get(w, {}), 0.8, "补缺" + w,
                   "本命%.1f%%→当日%.1f%%" % (nwx.get(w, 0), day_wx.get(w, 0)))

    # 7) 神煞：流日四柱踩中「本命神煞位」才算数
    #    这是命理上的正确口径：贵人位由本命定，流日来踩才叫到位，
    #    而不是把流日当成一个人的八字去排神煞（那是别人的命盘，无意义）。
    hit_shensha = bazi.shensha_hit(natal["pillars"], tp, gender)
    for item in hit_shensha:
        sf.add(TAG_OF_SHENSHA.get(item["name"], {}), 0.9,
               "踩位·" + item["name"], item["hit_desc"])

    # 8) 本命神煞底色（低权重，只做倾向）
    for item in natal["shensha"]:
        sf.add(TAG_OF_SHENSHA.get(item["name"], {}), 0.3,
               "本命神煞·" + item["name"], item["zhi"] + "柱")

    # 9) 梅花易数参事（低权重，只作旁证）
    gua_info = None
    if use_gua:
        try:
            casted = meihua.cast(meihua.from_time(target_dt))
        except Exception:
            casted = None
        if casted:
            gua_info = {
                "ben": casted["ben"]["full"], "dong": casted["dong"],
                "bian": casted["bian"]["full"],
                "relation": casted["relation"]["name"],
                "judge": casted["relation"]["judge"],
                "hu_judge": casted["hu_relation"]["judge"],
                "bian_judge": casted["bian_relation"]["judge"],
                "dong_text": casted["dong_text"],
            }
            sf.add(TAG_OF_JUDGE.get(casted["relation"]["judge"], {}), 0.6,
                   "卦·体用" + casted["relation"]["name"], casted["ben"]["full"])
            sf.add(TAG_OF_JUDGE.get(casted["bian_relation"]["judge"], {}), 0.4,
                   "卦·变卦" + casted["bian_relation"]["name"], casted["bian"]["full"])
            bwx = casted["bian_relation"].get("wuxing")
            if bwx:
                sf.add(TAG_OF_WUXING.get(bwx, {}), 0.4, "卦·变卦五行", bwx)

    facts = {
        "natal_pillars": natal["pillars"],
        "target_pillars": tp,
        "dayun": year_sel["ganzhi"] if year_sel else None,
        "dayun_range": [year_sel["start_year"], year_sel["end_year"]] if year_sel else None,
        "liunian": tp["year"],
        "liunian_shishen": bazi.shishen(day_gan, tp["year"][0]),
        "liuyue": tp["month"],
        "liuyue_shishen": bazi.shishen(day_gan, tp["month"][0]),
        "liuri": tp["day"],
        "liuri_shishen": bazi.shishen(day_gan, tp["day"][0]),
        "shensha_hit": [{"name": s["name"], "zhi": s["hit_zhi"],
                         "where": s["hit_where"], "desc": s["hit_desc"]}
                        for s in hit_shensha],
        "shensha_natal": [{"name": s["name"], "zhi": s["zhi"], "where": s["where"]}
                          for s in natal["shensha"]],
        "wuxing_natal": nwx,
        "wuxing_day": day_wx,
        "gua": gua_info,
    }
    return sf, facts


# ---------------------------------------------------------------- 选项层

def score_options(sf, options, ask=None):
    """
    返回候选列表（已按分数降序、同分按原序）。

    计分模型（主副分档，非加权平均）：
        主标签 = 选项权重最高的那个，拿满盘面分
        次标签 = 其余，按 SECONDARY_FACTOR 加成
        分 = (主分 + Σ次分×0.35) × (1 + 先验加成) × SCORE_SCALE

    为什么不用加权平均：平均会被低权重旁支拖平，主标签再强也压不住，
    结果就是所有选项挤在一起、排序飘——这正是多模型不一致的根源之一。
    """
    prior = ask_tags(ask) if ask else {}
    cands = []
    for i, raw in enumerate(options, start=1):
        clean = strip_prefix(raw)
        weights = option_tags(clean)
        unmapped = not weights
        if unmapped:
            weights = {"变动": 0.5}          # 兜底，标记出来供上层降权说明

        # 按权重降序挑主标签，同权重按 TAGS 固定序（保证确定性）
        ordered = sorted(weights.items(),
                         key=lambda kv: (-kv[1], TAGS.index(kv[0])))
        main_tag, main_w = ordered[0]
        main_surface = sf.score.get(main_tag, 0.0)

        secondary = []
        for t, w in ordered[1:]:
            s = sf.score.get(t, 0.0)
            secondary.append({"tag": t, "w": round(w, 2), "surface": round(s, 2)})

        sec_sum = sum(x["surface"] * x["w"] * SECONDARY_FACTOR for x in secondary)
        base = main_surface + sec_sum

        # 所问之事的先验：交集最多 +15%
        inter = set(weights) & set(prior)
        boost = min(0.15, 0.05 * len(inter))
        score = base * (1.0 + boost) * SCORE_SCALE

        per_tag = [{"tag": main_tag, "w": round(main_w, 2),
                    "surface": round(main_surface, 2), "role": "main"}]
        for x in secondary:
            per_tag.append(dict(x, role="sub"))

        hits = []
        for t in weights:
            for wt in sf.contrib.get(t, []):
                hits.append({"tag": t, "w": wt["w"], "label": wt["label"],
                             "code": wt["code"]})
        hits.sort(key=lambda h: -abs(h["w"] * weights.get(h["tag"], 0)))

        cands.append({
            "index": i,
            "text": raw.strip(),
            "clean": clean,
            "tags": {k: round(v, 2) for k, v in weights.items()},
            "main_tag": main_tag,
            "unmapped": unmapped,
            "score": round(score, 1),
            "per_tag": per_tag,
            "hits": hits[:6],
        })

    cands.sort(key=lambda c: (-c["score"], c["index"]))
    for r, c in enumerate(cands, start=1):
        c["rank"] = r
    return cands


def _confidence(top, second):
    if top <= 0:
        return "low", 0.0
    margin = top - second
    rel = margin / top
    if rel >= CONF_HIGH:
        return "high", round(rel, 3)
    if rel >= CONF_MID:
        return "medium", round(rel, 3)
    return "low", round(rel, 3)


# ---------------------------------------------------------------- 总装

def verdict(birth_dt, gender, target_dt, options, ask=None, late_zi="next"):
    """一次完整定断，返回可直接 json 的 dict。"""
    natal = bazi.analyze(birth_dt, gender=gender, late_zi=late_zi)
    sf, facts = build_surface(natal, target_dt, gender, late_zi=late_zi)
    cands = score_options(sf, options, ask=ask)

    top = cands[0] if cands else None
    second = cands[1] if len(cands) > 1 else None
    conf, rel = _confidence(top["score"] if top else 0.0,
                            second["score"] if second else 0.0)

    if top is None:
        verdict_text = "无候选"
    elif conf == "low" and second is not None:
        verdict_text = "%s（与「%s」接近，仅高 %.1f 分，不可作为定论）" % (
            top["text"], second["text"], top["score"] - second["score"])
    else:
        verdict_text = top["text"]

    return {
        "version": VERSION,
        "meta": {
            "birth": birth_dt.strftime("%Y-%m-%d %H:%M"),
            "gender": gender,
            "target": target_dt.strftime("%Y-%m-%d %H:%M"),
            "late_zi": late_zi,
            "ask": ask,
        },
        "facts": facts,
        "surface": sf.as_dict(),
        "candidates": cands,
        "rank": [c["index"] for c in cands],
        "top": {"index": top["index"], "text": top["text"],
                "score": top["score"]} if top else None,
        "margin": round((top["score"] - second["score"]), 1) if top and second else None,
        "confidence": conf,
        "confidence_value": rel,
        "verdict": verdict_text,
    }


def sweep(birth_date, gender, target_date, options, ask=None,
          late_zi="next", birth_time=None, target_time=None):
    """
    时辰不明时的稳定性扫描：把未知的时辰逐档穷举，看结论是否恒定。
    birth_time 给定则不扫本命时辰；target_time 给定则不扫事发时辰。
    返回 agreement（top1 一致率）与分布。
    """
    birth_hours = [birth_time.hour] if birth_time else list(range(0, 24, 2))
    target_hours = [target_time.hour] if target_time else list(range(0, 24, 2))

    tops = []
    for bh in birth_hours:
        for th in target_hours:
            b = datetime.combine(birth_date, dtime(bh, 0))
            t = datetime.combine(target_date, dtime(th, 0))
            try:
                r = verdict(b, gender, t, options, ask=ask, late_zi=late_zi)
            except Exception:
                continue
            if r["top"]:
                tops.append(r["top"]["index"])

    if not tops:
        return {"agreement": 0.0, "distribution": {}, "samples": 0}

    cnt = Counter(tops)
    main, n = cnt.most_common(1)[0]
    return {
        "agreement": round(n / float(len(tops)), 3),
        "stable_index": main,
        "distribution": {str(k): v for k, v in sorted(cnt.items())},
        "samples": len(tops),
        "birth_hours": len(birth_hours),
        "target_hours": len(target_hours),
    }
