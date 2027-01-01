# -*- coding: utf-8 -*-
"""
学科/领域倾向定断引擎（apt = aptitude）

为什么需要这个模块
------------------
`judge.decide` 解决的是「某一天干了哪件事」：单日、单事件、选项互斥。
但「16 岁前对哪些领域有兴趣或天赋」是完全不同的题型：
    · 时间窗是十几年，不是一天
    · 多个领域同时存在，要的是排序不是二选一
    · 选项是学科名（信息、英语、化学…），judge 的 OPTION_PATTERNS 一个都不覆盖

没有这个模块时，同一段提示词换一个模型就会得到两套分析——
因为「学科 → 标签」的映射全部由调用方临时手写，模型一换，表就换，结论必换。

本模块把三件事全部收进代码，调用方只许读 verdict / ranking：
    1. DOMAIN_PROFILE  —— 领域 → 标签权重（直接声明，逐条带审计理由，冻结）
    2. 计分            —— 复用 judge 的原公式，不另立系数
    3. 可分辨性检验    —— 如果候选领域的画像太像，直接拒绝排名并说明原因

设计上的一条硬规矩
------------------
**不通过十神/神煞表间接推导学科画像。**

第一版试过「学科 → 十神/五行/神煞 → 标签」这条路，结果是：
    偏印 主映射到「玄学8」→ 任何含偏印的领域都被「玄学」标签主导
    华盖 主映射到「玄学6」→ 美术被拖到第 10
    劫财 主映射到「破财7」→ 体育被自己的负面符号拉低
而且为了修这些，只能不断调「去公共底座」的系数——那等于把权重表又交回给调参的人，
和 v1.0 的老毛病是同一个。

所以改成：每个领域直接声明 {标签: 权重}，只用「在学科语境里真的承载信息」的标签，
逐条写上为什么这么给。表是冻死的，审计成本一次性付清。
"""

from collections import Counter
from datetime import datetime, date, time as dtime, timedelta

from . import bazi
from . import judge

# ---------------------------------------------------------------- 可用标签

# 学科画像只许用这些标签。理由：它们是「能力/倾向」，能对应到某门课到底吃什么。
# 明令排除的两类：
#   · 凶象（破财/虚耗/阻滞/孤独/压力）：描述事件吉凶，不是学科能力
#   · 语义不适用（玄学/享受/健康/婚恋/喜庆）：没有哪门课是玄学，混进来只是噪声
SCHOOL_TAGS = frozenset([
    "技能", "创作", "表达", "规则", "决断", "智慧",
    "文书", "考试", "竞争", "突破", "变动", "远行",
    "积累", "流动", "生长", "朋友", "冲动", "名声",
    "财运", "人缘", "开窍", "变革", "职权", "稳定",
])

# 「学习」不在白名单里，是被刻意排除的：
# 语文/数学/信息/化学……每门课都要「学习」，它不区分任何两门课。
# 留着它，所有理科的主标签都会变成「学习」，分数挤在一起，排名不成立。

# ---------------------------------------------------------------- 冻结表
#
# 权重 1.0 = 该领域的核心能力；0.6 = 重要支撑；0.3 = 次要相关。
# 每条都写了审计理由，改表必须先改理由。比重由人审计一次，之后不再调。
DOMAIN_PROFILE = {
    "信息": {
        "技能": 1.0,   # 编程是纯技能兑现：会不会写，一跑就知道
        "规则": 0.6,   # 语法、类型、协议——硬规则，错一个字符就崩
        "智慧": 0.9,   # 抽象建模、算法思路，是信息学真正的内核
        "文书": 0.3,   # 文档、注释、技术写作
    },
    "英语": {
        "远行": 1.0,   # 语言的第一属性是「通向另一个世界」，命理上就是驿马/远行
        "表达": 0.8,   # 说与写
        "流动": 0.6,   # 语感、连贯、脱口而出
        "文书": 0.4,   # 阅读与书面
    },
    "化学": {
        "规则": 1.0,   # 方程式配平、反应条件——规则性极强
        "技能": 0.8,   # 实验操作、滴定、装置搭建
        "突破": 0.5,   # 反应现象、置换、爆燃——「变出新东西」的瞬间
        "积累": 0.3,   # 元素性质、反应类型靠积累
    },
    "美术": {
        "创作": 1.0,   # 从无到有产出画面
        "表达": 0.8,   # 非语言的表达通道
        "技能": 0.6,   # 线条、透视、色彩控制
        "生长": 0.3,   # 审美随时间生长
    },
    "数学": {
        "规则": 1.0,   # 定义、定理、推导链
        "决断": 0.7,   # 卡住时选哪条路，是决断
        "智慧": 0.8,   # 洞察结构
        "文书": 0.3,   # 书写过程、证明格式
    },
    "地理": {
        "远行": 1.0,   # 空间、方位、区域
        "积累": 0.7,   # 大量事实性记忆（气候、物产、洋流）
        "流动": 0.5,   # 大气环流、水循环
        "智慧": 0.3,   # 成因分析
    },
    "道法": {
        "规则": 1.0,   # 规范、制度、法条
        "职权": 0.6,   # 权力结构、国家机构
        "稳定": 0.5,   # 秩序与守成
        "文书": 0.3,   # 条文表述
    },
    "语文": {
        "文书": 1.0,   # 读写是第一载体
        "表达": 0.9,   # 说、写、抒情、论证
        "考试": 0.5,   # 应试作文与阅读题是独立技能
        "创作": 0.6,   # 作文本质是创作
    },
    "体育": {
        "朋友": 0.7,   # 团队项目、配合、同辈
        "竞争": 1.0,   # 体育的内核就是分胜负
        "冲动": 0.6,   # 爆发、起跑、抢断
        "生长": 0.5,   # 身体素质随年龄生长
    },
    "生物": {
        "生长": 1.0,   # 生命、发育、生态
        "积累": 0.7,   # 结构与名词量大
        "智慧": 0.6,   # 机制理解（遗传、代谢）
        "流动": 0.3,   # 循环、扩散
    },
    "电竞": {
        "竞争": 1.0,   # 排位、对局，赢就是唯一标准
        "技能": 0.9,   # 手速、连招、肌肉记忆
        "冲动": 0.6,   # 反应、抓时机
        "突破": 0.5,   # 打段位、破瓶颈
    },
    "穿搭": {
        "人缘": 0.8,   # 穿衣是社会信号
        "名声": 0.7,   # 形象、被看见
        "财运": 0.6,   # 品味与价值判断
        "开窍": 0.4,   # 忽然「懂了好在哪」
    },
    # —— 常见扩展 ——
    "物理": {"规则": 1.0, "智慧": 0.8, "决断": 0.5, "突破": 0.4},
    "历史": {"文书": 0.8, "积累": 1.0, "智慧": 0.6, "稳定": 0.3},
    "音乐": {"创作": 0.8, "表达": 1.0, "技能": 0.7, "生长": 0.3},
    "政治": {"职权": 1.0, "规则": 0.8, "表达": 0.6, "竞争": 0.4},
    "手工": {"技能": 1.0, "创作": 0.8, "稳定": 0.4, "积累": 0.3},
    "写作": {"文书": 1.0, "创作": 0.9, "表达": 0.7, "积累": 0.4},
    "演讲": {"表达": 1.0, "名声": 0.7, "朋友": 0.5, "冲动": 0.4},
}

# 同义词 / 常见写法 → 标准键。子串匹配，命中即用标准键。
DOMAIN_ALIASES = [
    (("信息技术", "编程", "计算机", "电脑", "代码", "程序", "软件", "it"), "信息"),
    (("信息",), "信息"),
    (("英文", "外语", "外文", "英语"), "英语"),
    (("化工", "化学"), "化学"),
    (("绘画", "画画", "画图", "艺术", "设计", "视觉", "美术"), "美术"),
    (("算术", "奥数", "数学"), "数学"),
    (("地理学", "地理"), "地理"),
    (("道德", "法治", "思政", "政治课", "品德", "道法"), "道法"),
    (("国文", "中文", "汉语", "文学", "阅读", "作文", "语文"), "语文"),
    (("体锻", "田径", "球类", "体能", "运动", "体育"), "体育"),
    (("生命科学", "生物学", "生物"), "生物"),
    (("电子竞技", "网游", "手游", "游戏", "电竞"), "电竞"),
    (("服装", "打扮", "时尚", "搭配", "衣品", "造型", "穿搭"), "穿搭"),
    (("物理",), "物理"),
    (("历史",), "历史"),
    (("唱歌", "乐器", "声乐", "音乐"), "音乐"),
    (("时政", "政治"), "政治"),
    (("建模", "制作", "手工"), "手工"),
    (("写文章", "码字", "写作"), "写作"),
    (("口才", "辩论", "演讲"), "演讲"),
]

# 年龄段：左闭右开（岁）。0 表示出生。
STAGE_DEFS = [
    (0, 3, "0-3岁"),
    (3, 6, "3-6岁"),
    (6, 12, "6-12岁"),
    (12, 16, "12-16岁"),
]

# 可分辨性门槛：任意两个候选领域的画像余弦相似度超过这个值，
# 就认定「这套方法区分不了它们」，拒绝排名而不是硬排。
#
# 0.92 这条线是从实测定的：当前 12 个学科的成对相似度最高为 0.66（信息≈化学），
# 说明画像是彼此可分的；若用户自己 -o 传进来两个同义领域（比如 信息/编程），
# resolve_domain 会归到同一个键，不会触发碰撞。
# 真正会触发的是未来新增的、画像写法重复的领域——那时应当先改画像，不是调这个数。
SIMILARITY_LIMIT = 0.92

SCALE = judge.SCORE_SCALE
SEC_FACTOR = judge.SECONDARY_FACTOR
CONF_HIGH = judge.CONF_HIGH
CONF_MID = judge.CONF_MID


# ---------------------------------------------------------------- 解析

def resolve_domain(text):
    """用户写的领域名 → (标准键, 是否已覆盖)。"""
    low = (text or "").strip().lower()
    if not low:
        return text, False
    # 精确键优先，避免「信息」被「信息技术」抢先
    if low in DOMAIN_PROFILE:
        return low, True
    for aliases, key in DOMAIN_ALIASES:
        for a in aliases:
            if a in low:
                return key, True
    return text, False


def profile_of(key):
    """取领域画像，并强制把它裁剪到 SCHOOL_TAGS 白名单内。"""
    raw = DOMAIN_PROFILE.get(key, {})
    out = {t: float(w) for t, w in raw.items() if t in SCHOOL_TAGS}
    if not out:
        return {}
    mx = max(out.values())
    return {t: round(w / mx, 4) for t, w in out.items()}


def _cosine(a, b):
    keys = set(a) | set(b)
    if not keys:
        return 0.0
    dot = sum(a.get(k, 0.0) * b.get(k, 0.0) for k in keys)
    na = sum(v * v for v in a.values()) ** 0.5
    nb = sum(v * v for v in b.values()) ** 0.5
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def check_discriminative(keys):
    """
    候选领域画像的成对相似度。返回 [(k1, k2, sim)]，按相似度降序。
    全部低于 SIMILARITY_LIMIT 才算「这套方法能区分它们」。
    """
    pairs = []
    ks = [k for k in keys if k in DOMAIN_PROFILE]
    for i in range(len(ks)):
        for j in range(i + 1, len(ks)):
            a, b = profile_of(ks[i]), profile_of(ks[j])
            pairs.append((ks[i], ks[j], round(_cosine(a, b), 3)))
    pairs.sort(key=lambda x: -x[2])
    return pairs


# ---------------------------------------------------------------- 盘面累加

class MeanSurface(object):
    """多次 Surface 求平均，接口对齐 judge.Surface 的 score 字典。"""

    def __init__(self):
        self.sum = {t: 0.0 for t in judge.TAGS}
        self.n = 0

    def merge(self, sf):
        for t in judge.TAGS:
            self.sum[t] += sf.score.get(t, 0.0)
        self.n += 1

    def mean(self):
        d = float(self.n or 1)
        return {t: self.sum[t] / d for t in judge.TAGS}


def natal_surface(natal):
    """
    先天底色：只用本命符号（四柱十神、藏干、本命神煞、五行占比），不含任何流年。
    这是「天赋的底子」，与时间窗无关。
    """
    sf = judge.Surface()
    dg = natal["pillars"]["day"][0]
    for key in ("year", "month", "day", "time"):
        gz = natal["pillars"][key]
        god = bazi.shishen(dg, gz[0])
        sf.add(judge.TAG_OF_SHISHEN.get(god, {}), 1.0, "本命" + key + "干", gz + "·" + god)
        for hid in natal["canggan"].get(key, []):
            g2 = bazi.shishen(dg, hid)
            sf.add(judge.TAG_OF_SHISHEN.get(g2, {}), 0.5,
                   "本命" + key + "藏干", gz[1] + "藏" + hid + "·" + g2)
    for it in natal["shensha"]:
        sf.add(judge.TAG_OF_SHENSHA.get(it["name"], {}), 0.9,
               "本命神煞·" + it["name"], it["zhi"] + "柱")
    for w, pct in natal["wuxing_percent"].items():
        sf.add(judge.TAG_OF_WUXING.get(w, {}), pct / 10.0, "五行力量", "%s %.1f%%" % (w, pct))
    return sf


def _scan_hours(birth, birth_time):
    """时辰不明时扫 12 档（0/2/4…22），给了时辰就只算那一档。"""
    if birth_time is not None:
        return [birth_time.hour]
    return list(range(0, 24, 2))


def _daterange(birth, lo, hi, step):
    """按年龄区间生成采样日（左闭右开）。"""
    start = date(birth.year + lo, birth.month, 1)
    end = date(birth.year + hi, birth.month, 1)
    out = []
    d = start
    while d < end:
        out.append(d)
        d += timedelta(days=step)
    return out


# ---------------------------------------------------------------- 计分

def score_domain(surface, profile):
    """
    与 judge.score_options 完全同构：
        主标签拿满盘面分，次标签 ×0.35 加成，最后 ×2.2
    次标签取前三，避免长尾把分数抬起来。
    """
    if not profile:
        return 0.0, None, []
    ordered = sorted(profile.items(), key=lambda kv: (-kv[1], judge.TAGS.index(kv[0])))
    main_tag, main_w = ordered[0]
    secs = ordered[1:4]
    base = surface.get(main_tag, 0.0)
    sec = sum(surface.get(t, 0.0) * w * SEC_FACTOR for t, w in secs)
    return round((base + sec) * SCALE, 1), main_tag, [t for t, _ in secs]


def _confidence(top, second):
    if top <= 0:
        return "low", 0.0
    rel = (top - second) / float(top)
    if rel >= CONF_HIGH:
        return "high", round(rel, 3)
    if rel >= CONF_MID:
        return "medium", round(rel, 3)
    return "low", round(rel, 3)


def _rank_table(surface, names):
    rows = []
    for i, name in enumerate(names):
        prof = profile_of(name["key"]) if name["covered"] else {}
        sc, main_tag, secs = score_domain(surface, prof)
        rows.append({
            "index": i + 1,
            "text": name["text"],
            "key": name["key"],
            "covered": name["covered"],
            "score": sc if name["covered"] else None,
            "main_tag": main_tag,
            "sec_tags": secs,
            "profile": prof,
        })
    rows.sort(key=lambda r: (-(r["score"] if r["score"] is not None else -1e9), r["index"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return rows


# ---------------------------------------------------------------- 鲁棒性

def _leave_one_out(surface, name):
    """
    画像留一法：依次去掉该领域画像里的每个标签重算分。

    意义：如果去掉一个标签名次就崩，说明这个结论是靠单一标签撑起来的，
    不能当作「这个领域强」，只能当作「这个领域命中了某一个强标签」。

    spread_ratio = 留一区间跨度 / 基准分。越小越稳。
    """
    key = name["key"]
    prof = profile_of(key)
    if len(prof) <= 1:
        return {"samples": 0, "note": "画像标签过少，跳过留一检验"}

    base = score_domain(surface, prof)[0]
    loo = []
    for drop in sorted(prof):
        red = {t: w for t, w in prof.items() if t != drop}
        mx = max(red.values())
        red = {t: w / mx for t, w in red.items()}
        sc, main_tag, _ = score_domain(surface, red)
        loo.append({"dropped": drop, "score": sc, "main_tag": main_tag})
    scores = [x["score"] for x in loo]
    spread = round(max(scores) - min(scores), 1)
    return {
        "samples": len(loo),
        "base": base,
        "min": min(scores),
        "max": max(scores),
        "spread": spread,
        "spread_ratio": round(spread / base, 3) if base else None,
        "detail": loo,
    }


# ---------------------------------------------------------------- 总装

def analyze(birth_dt, gender="male", domains=None, span=16,
            birth_time=None, step=7, late_zi="next", stages=True):
    """
    学科/领域倾向定断。

    birth_dt : 出生日期（datetime）
    domains  : 领域名列表；None 用 DOMAIN_PROFILE 的全部
    span     : 时间窗上限（岁），默认 16
    step     : 采样间隔（天），默认 7
    """
    if domains is None:
        domains = list(DOMAIN_PROFILE.keys())
    if not domains:
        raise ValueError("至少需要一个领域")

    names = []
    for text in domains:
        key, covered = resolve_domain(text)
        names.append({"text": str(text).strip(), "key": key, "covered": covered})

    covered_keys = [n["key"] for n in names if n["covered"]]

    hours = _scan_hours(birth_dt, birth_time)
    # birth_time 非空仅表示“时辰已知”；birth_dt 已含最终（含真太阳时校正）的时分，
    # 不能再用旧 hour 配 0 分重建，否则校正后的时辰和分钟都会丢失。
    birth_moments = ([birth_dt] if birth_time is not None else
                     [datetime.combine(birth_dt.date(), dtime(h, 0)) for h in hours])
    window_days = _daterange(birth_dt, 0, span, step)
    stage_days = {}
    if stages:
        for lo, hi, label in STAGE_DEFS:
            if hi > span:
                continue
            stage_days[label] = _daterange(birth_dt, lo, min(hi, span), step)

    overall = MeanSurface()
    natal_agg = MeanSurface()
    stage_agg = {k: MeanSurface() for k in stage_days}
    hour_means = []

    natal_first = None
    for moment in birth_moments:
        natal = bazi.analyze(moment, gender=gender, late_zi=late_zi)
        if natal_first is None:
            natal_first = natal
        natal_agg.merge(natal_surface(natal))
        one = MeanSurface()
        for d in window_days:
            sf, _ = judge.build_surface(natal, datetime.combine(d, dtime(12, 0)),
                                        gender, late_zi=late_zi)
            overall.merge(sf)
            one.merge(sf)
        hour_means.append(one.mean())
        for label, days in stage_days.items():
            for d in days:
                sf, _ = judge.build_surface(natal, datetime.combine(d, dtime(12, 0)),
                                            gender, late_zi=late_zi)
                stage_agg[label].merge(sf)

    overall_mean = overall.mean()
    natal_mean = natal_agg.mean()

    rows = _rank_table(overall_mean, names)
    ranked = [r for r in rows if r["covered"]]
    uncovered = [r for r in rows if not r["covered"]]

    # —— 时辰一致性 ——
    agreement = 1.0
    distribution = {}
    if len(hour_means) > 1 and ranked:
        tops = []
        for ms in hour_means:
            sub = _rank_table(ms, names)
            cov = [r for r in sub if r["covered"]]
            if cov:
                tops.append(cov[0]["key"])
        if tops:
            cnt = Counter(tops)
            _, n = cnt.most_common(1)[0]
            agreement = round(n / float(len(tops)), 3)
            distribution = {str(k): v for k, v in sorted(cnt.items())}

    # —— 领域画像的可分辨性 ——
    pairs = check_discriminative(covered_keys)
    collisions = [{"a": a, "b": b, "similarity": s} for a, b, s in pairs
                  if s >= SIMILARITY_LIMIT]
    discriminative = not collisions

    conf, rel = ("low", 0.0)
    if len(ranked) >= 2:
        conf, rel = _confidence(ranked[0]["score"], ranked[1]["score"])

    stage_rows = {label: _rank_table(agg.mean(), names) for label, agg in stage_agg.items()}
    natal_rows = _rank_table(natal_mean, names)

    robustness = _leave_one_out(overall_mean, ranked[0]) if ranked else None

    # —— 断语 ——
    if not ranked:
        verdict = "全部领域都未命中画像表，无法排序（需补 DOMAIN_PROFILE）"
    elif len(ranked) == 1:
        verdict = "%s（仅一个可用领域，无排名意义）" % ranked[0]["text"]
    elif not discriminative:
        worst = collisions[0]
        verdict = ("不可排名：%s 与 %s 的画像相似度 %.2f，本方法区分不了这两个领域"
                   % (worst["a"], worst["b"], worst["similarity"]))
    elif conf == "low":
        verdict = "%s（与「%s」接近，仅高 %.1f 分，只能当倾向）" % (
            ranked[0]["text"], ranked[1]["text"],
            ranked[0]["score"] - ranked[1]["score"])
    else:
        top3 = "、".join(r["text"] for r in ranked[:3])
        verdict = "%s（前三：%s）" % (ranked[0]["text"], top3)

    notes = []
    if birth_time is None:
        notes.append("出生时辰未给，按 00:00 排盘，并用 %d 档时辰（0/2/4…22 点）穷举验证一致性"
                     % len(hours))
    if uncovered:
        notes.append("以下领域未命中画像表，分数不可信、不参与排名：%s"
                     % "、".join(r["text"] for r in uncovered))
    if agreement < 0.75 and len(hours) > 1:
        notes.append("时辰严重影响结论（一致率 %.1f%%），应先补出生时间" % (agreement * 100))
    if collisions:
        notes.append("画像撞车的领域对：%s——这些领域之间的名次不可信，只能整体看"
                     % "；".join("%s≈%s(%.2f)" % (c["a"], c["b"], c["similarity"])
                                for c in collisions[:3]))
    if robustness and robustness.get("spread_ratio") is not None:
        notes.append("留一检验：去掉 top1 任一标签重算，分数区间 %.1f~%.1f（跨度比 %.2f）"
                     % (robustness["min"], robustness["max"], robustness["spread_ratio"]))

    return {
        "version": judge.VERSION,
        "meta": {
            "birth": birth_dt.strftime("%Y-%m-%d %H:%M"),
            "gender": gender,
            "span": span,
            "step_days": step,
            "birth_time_known": birth_time is not None,
            "hours_scanned": len(hours),
            "samples_per_hour": len(window_days),
            "domains": [n["text"] for n in names],
            "late_zi": late_zi,
        },
        "facts": {
            "pillars": natal_first["pillars"],
            "wuxing": natal_first["wuxing_percent"],
            "wangshuai": {"score": natal_first["wangshuai"]["score"],
                          "level": natal_first["wangshuai"]["level"]},
            "geju": natal_first["geju"]["main"]["name"],
            "shensha": [{"name": s["name"], "zhi": s["zhi"], "where": s["where"]}
                        for s in natal_first["shensha"]],
            "dayun_in_span": [
                {"ganzhi": s["ganzhi"], "start_year": s["start_year"],
                 "end_year": s["end_year"]}
                for s in natal_first["dayun"]["list"]
                if s["end_year"] >= birth_dt.year and s["start_year"] <= birth_dt.year + span
            ],
        },
        "ranking": rows,
        "overall": ranked[0]["text"] if ranked else None,
        "verdict": verdict,
        "confidence": conf,
        "confidence_value": rel,
        "agreement": agreement,
        "agreement_distribution": distribution,
        "discriminative": discriminative,
        "collisions": collisions,
        "stages": stage_rows,
        "natal": natal_rows,
        "robustness": robustness,
        "notes": notes,
    }


def summary(data):
    """给 Agent 的紧凑摘要：一行一个领域。"""
    lines = []
    for r in data["ranking"]:
        if not r["covered"]:
            lines.append("%-8s 未覆盖（不参与排名）" % r["text"])
            continue
        lines.append("%-8s %6.1f  第%d  %s"
                     % (r["text"], r["score"], r["rank"], r["main_tag"]))
    return lines
