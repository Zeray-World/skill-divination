# -*- coding: utf-8 -*-
"""
人读版排版。JSON 输出不走这里。

排版原则：
    1. 不出现"你将会发财"这类断语，只呈现盘面事实与命中的规则
    2. 中文按显示宽度对齐（全角算 2 格），保证在 cmd / PowerShell 里不歪
"""

import unicodedata

from . import gua64

GAN_WX = "木火土金水"


def _width(text):
    w = 0
    for ch in str(text):
        w += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return w


def _pad(text, width):
    text = str(text)
    gap = width - _width(text)
    return text + " " * max(0, gap)


def _center(text, width):
    text = str(text)
    gap = width - _width(text)
    left = gap // 2
    return " " * max(0, left) + text + " " * max(0, gap - left)


def _line(char="─", n=46):
    return char * n


# ---------------------------------------------------------------- 八字

def bazi(data):
    out = []
    m = data["meta"]
    p = data["pillars"]
    ss = data["shishen"]
    cang = data["canggan"]

    gender = "男" if m["gender"] == "male" else "女"
    out.append(_line("═"))
    out.append(_center("八 字 命 盘", 46))
    out.append(_line("═"))
    out.append("公历  %s（%s）" % (m["solar"], gender))
    ts = m.get("true_solar")
    if ts:
        out.append("真太阳时  %s（经度 %s，偏移 %+.1f 分钟；四柱按此时辰排）"
                   % (ts["corrected"], ts["longitude"], ts["offset_minutes"]))
    out.append("农历  %s　属%s" % (m["lunar"], data["shengxiao"]))
    out.append("空亡  %s　胎元  %s" % (data["xunkong"], data["taiyuan"]))
    out.append("")

    keys = [("year", "年柱"), ("month", "月柱"), ("day", "日柱"), ("time", "时柱")]
    # 列宽由藏干数量决定：每个藏干/十神占 4 个显示宽度（两个汉字）
    counts = [max(2, len(cang[k]), len(ss[k]["zhi"])) for k, _ in keys]
    widths = [c * 4 + 2 for c in counts]

    def one_row(label, values):
        return label + "".join(_pad(values[k], widths[i]) for i, (k, _) in enumerate(keys))

    def multi_row(label, field):
        line = label
        for i, (k, _) in enumerate(keys):
            seg = "".join(_pad(x, 4) for x in field[k])
            line += _pad(seg, widths[i])
        return line

    out.append("　　　" + "".join(_pad(name, widths[i]) for i, (_, name) in enumerate(keys)))
    out.append(one_row("天干　", {k: p[k][0] for k, _ in keys}))
    out.append(one_row("地支　", {k: p[k][1] for k, _ in keys}))
    out.append(one_row("十神　", {k: ss[k]["gan"] for k, _ in keys}))
    out.append(multi_row("藏干　", cang))
    out.append(multi_row("副星　", {k: ss[k]["zhi"] for k, _ in keys}))
    out.append(one_row("纳音　", data["nayin"]))
    out.append("")

    out.append("【五行力量】")
    for wx in GAN_WX:
        pct = data["wuxing_percent"][wx]
        bar = "█" * max(1, int(round(pct / 4))) if pct > 0 else ""
        out.append("  %s  %5.1f%%  %s" % (wx, pct, bar))
    out.append("")

    wang = data["wangshuai"]
    out.append("【旺衰】%s 分 · %s" % (wang["score"], wang["level"]))
    out.append("  得令 %-4s / 40   月支%s（%s）与日主为「%s」"
               % (wang["deling"]["score"], wang["deling"]["month_zhi"],
                  wang["deling"]["month_wuxing"], _rel_cn(wang["deling"]["relation"])))
    out.append("  得地 %-4s / 30   通根 %s"
               % (wang["dedi"]["score"], "、".join(wang["dedi"]["roots"]) or "无根"))
    out.append("  得势 %-4s / 30   帮扶 %s"
               % (wang["deshi"]["score"], "、".join(wang["deshi"]["helpers"]) or "无"))
    for flag in wang["flags"]:
        out.append("  注：%s" % flag)
    out.append("")

    gj = data.get("geju")
    if gj:
        out.append("【格局】%s" % gj["main"]["name"])
        out.append("  依据：%s" % gj["main"]["basis"])
        for item in gj["sub"]:
            out.append("  副格：%s（%s）" % (item["name"], item["basis"]))
        for flag in gj["flags"]:
            out.append("  注：%s" % flag)
        out.append("  %s" % gj["note"])
        out.append("")

    out.append("【用神候选】四路各给一组，不合并成唯一答案")
    for item in data["yongshen"]:
        wx = "、".join(item["wuxing"]) if item["wuxing"] else "—"
        out.append("  %s　%s　用 %s" % (_pad(item["method"], 6), item["direction"], wx))
        out.append("        依据：%s" % item["reason"])
    out.append("")

    rel = data.get("relations")
    if rel is not None:
        out.append("【刑冲合害】")
        if not rel["gan"] and not rel["zhi"]:
            out.append("  四柱之间无合冲刑害，各柱独立作用")
        for item in rel["gan"]:
            hua = ("→化%s" % item["hua"]) if item.get("hua") else ""
            out.append("  %s %s%s（%s）" % (_pad(item["type"], 6), item["pair"], hua, item["where"]))
        for item in rel["zhi"]:
            hua = ("→化%s" % item["hua"]) if item.get("hua") else ""
            out.append("  %s %s%s（%s）" % (_pad(item["type"], 6), item["pair"], hua, item["where"]))
            out.append("         %s" % item["note"])
        for flag in rel["flags"]:
            out.append("  · %s" % flag)
        out.append("")

    out.append("【神煞】")
    if data["shensha"]:
        for s in data["shensha"]:
            out.append("  %s　%s（%s柱）　%s"
                       % (_pad(s["name"], 6), s["zhi"], _zhu_cn(s["where"]), s["note"]))
    else:
        out.append("  命局未见常用神煞")
    out.append("")

    dy = data["dayun"]
    out.append("【大运】%s · %s · %s 交运" % (dy["direction"], dy["qiyun"]["text"], dy["start_date"]))
    for item in dy["list"]:
        out.append("  %s  %2d-%2d岁  %d-%d  %s"
                   % (_pad(item["ganzhi"], 4), item["start_age"], item["start_age"] + 9,
                      item["start_year"], item["end_year"], item["shishen"]))

    xy = data.get("xiaoyun")
    if xy and xy["list"]:
        out.append("")
        out.append("【小运】起运前逐年（%s）" % xy["direction"])
        out.append("  " + "　".join("%d岁%s" % (x["age"], x["ganzhi"]) for x in xy["list"]))

    ref = data["meta"].get("ref_year")
    if ref:
        for item in dy["list"]:
            if item["start_year"] <= ref <= item["end_year"]:
                lny = next((x for x in item["liunian"] if x["year"] == ref), None)
                if lny:
                    out.append("")
                    out.append("【参考流年】%d 年 %s（%s）｜所处大运 %s（%d-%d 岁）"
                               % (ref, lny["ganzhi"], lny["shishen"], item["ganzhi"],
                                  item["start_age"], item["start_age"] + 9))
                break
    out.append("")

    ly_data = data.get("liuyue")
    if ly_data:
        out.append("")
        out.append("【流月 %d 年 %s】" % (ly_data["year"], ly_data["year_ganzhi"]))
        cells = ["%d月%s" % (m["month"], m["ganzhi"]) for m in ly_data["months"]]
        out.append("  " + "　".join(cells[:6]))
        out.append("  " + "　".join(cells[6:]))
        out.append("  注：流月以节为界，干支所属月份非公历月")

    out.append("【解读提示】以下是要点，不是结论；具体吉凶需结合所问之事再断")
    out.append("  · 日主%s（%s），先看%s" % (p["day"][0], wang["level"],
                                       "印比是否有根" if wang["score"] < 45 else
                                       ("食伤财官是否得力" if wang["score"] > 55 else "寒暖燥湿是否失衡")))
    out.append("  · 月令%s为纲，十神格局以月柱为起点" % p["month"])
    out.append("  · 大运看趋势，流年看应期；当前所处大运需与所问之事对照")
    out.append(_line())
    return "\n".join(out)


def _rel_cn(key):
    return {"same": "同气", "sheng_me": "生我", "me_sheng": "我生",
            "me_ke": "我克", "ke_me": "克我"}.get(key, key)


def _zhu_cn(key):
    return {"year": "年", "month": "月", "day": "日", "time": "时"}.get(key, key)


# ---------------------------------------------------------------- 卦

def gua(data):
    out = []
    out.append(_line("═"))
    out.append(_center("梅 花 易 数 · %s" % data["method"], 46))
    out.append(_line("═"))

    out.append("【起卦】")
    for k, v in data["input"].items():
        out.append("  %s：%s" % (k, v))
    out.append("")

    ben = data["ben"]
    out.append("【本卦】%s　上%s下%s" % (ben["full"], ben["upper"], ben["lower"]))
    out.append(_gua_art(ben["bits"], data["dong"]))
    out.append("  卦辞：%s" % ben["guaci"])
    out.append("  象曰：%s" % ben["xiang"])
    out.append("")

    out.append("【动爻】第%s爻　%s" % (_yao_num(data["dong"]), data["dong_text"]))
    out.append("")

    out.append("【体用】动爻在%s → %s为用、%s为体"
               % ("下卦" if data["dong"] <= 3 else "上卦",
                  data["yong"]["gua"], data["ti"]["gua"]))
    out.append("  体 %s（%s）　用 %s（%s）　→ %s · %s"
               % (data["ti"]["gua"], data["ti"]["wuxing"],
                  data["yong"]["gua"], data["yong"]["wuxing"],
                  data["relation"]["name"], data["relation"]["judge"]))
    out.append("  %s" % data["relation"]["note"])
    if data["wangshuai"]:
        out.append("  月令%s（%s）：体卦%s —— %s"
                   % (data["month"]["zhi"], data["month"]["wuxing"],
                      data["wangshuai"]["level"], data["wangshuai"]["note"]))
    out.append("")

    out.append("【互卦·过程】%s（%s）　%s　%s"
               % (data["hu"]["full"], data["hu"]["name"],
                  data["hu_relation"]["name"], data["hu_relation"]["judge"]))
    out.append("  %s" % data["hu_relation"]["note"])
    out.append("")

    out.append("【变卦·结果】%s（%s）　%s　%s"
               % (data["bian"]["full"], data["bian"]["name"],
                  data["bian_relation"]["name"], data["bian_relation"]["judge"]))
    out.append("  %s" % data["bian_relation"]["note"])
    out.append("  卦辞：%s" % data["bian"]["guaci"])
    out.append("")

    out.append("【错综】错卦 %s　综卦 %s　（事之反面与转位，参考用）"
               % (data["cuo"]["full"], data["zong"]["full"]))
    out.append("")

    out.append("【应期】变卦属%s，%s"
               % (data["yingqi"]["wuxing"], data["yingqi"]["month_hint"]))
    out.append("  %s" % data["yingqi"]["note"])
    out.append("")

    out.append("【解读提示】")
    out.append("  · 先看体用生克定大势，再看互卦过程、变卦落点")
    out.append("  · 卦辞爻辞给的是处境，不是判决；同一卦在不同所问之事上读法不同")
    out.append("  · 若要追问，优先问「这件事现在卡在哪」而不是「成不成」")
    out.append(_line())
    return "\n".join(out)


def _cliplan(items, n=3):
    if not items:
        return "—"
    if len(items) <= n:
        return "、".join(items)
    return "、".join(items[:n]) + "等%d" % len(items)


def _palace(_):
    return "六十四卦"


def _yao_num(n):
    return ["初", "二", "三", "四", "五", "上"][n - 1]


def _gua_art(bits, dong=None):
    """自上爻向下画，动爻标记 ◀"""
    lines = []
    for i in range(5, -1, -1):
        mark = " ◀动" if (dong is not None and i == dong - 1) else ""
        bar = "▅▅▅▅▅▅▅" if bits[i] else "▅▅▅　▅▅▅"
        lines.append("    %s  %s%s" % (bar, ["初", "二", "三", "四", "五", "上"][i], mark))
    return "\n".join(lines)


# ---------------------------------------------------------------- 查卦

def cha(item, yao=None):
    out = []
    out.append(_line("═"))
    out.append(_center("第%d卦　%s" % (item["id"], item["full"]), 46))
    out.append(_line("═"))
    out.append("上卦 %s（%s）　下卦 %s（%s）"
               % (item["upper"], item["upper_wuxing"], item["lower"], item["lower_wuxing"]))
    out.append("八宫 %s宫（%s）　世爻第%d爻　应爻第%d爻"
               % (item["palace"], item["palace_wuxing"], item["shi"], item["ying"]))
    out.append("")
    out.append(_gua_art(item["bits"], yao))
    out.append("")
    out.append("卦辞：%s" % item["guaci"])
    out.append("象曰：%s" % item["xiang"])
    out.append("")
    out.append("【六爻】")
    for i, text in enumerate(item["yaoci"], start=1):
        mark = "▶" if yao == i else "　"
        out.append("  %s %s %s" % (mark, _yao_num(i), text))
    if item["yong"]:
        out.append("  ＊ %s" % item["yong"])
    out.append(_line())
    return "\n".join(out)


# ---------------------------------------------------------------- 短摘要（供 Agent 快速取用）

def bazi_brief(data):
    p = data["pillars"]
    return "四柱 %s %s %s %s｜%s %s分｜空亡%s｜%s" % (
        p["year"], p["month"], p["day"], p["time"],
        data["wangshuai"]["level"], data["wangshuai"]["score"],
        data["xunkong"], data["dayun"]["direction"])


def gua_brief(data):
    return "本卦%s 动%s → 变%s｜%s %s" % (
        data["ben"]["full"], _yao_num(data["dong"]), data["bian"]["full"],
        data["relation"]["name"], data["relation"]["judge"])


# ---------------------------------------------------------------- 定断

_CONF_CN = {"high": "高", "medium": "中", "low": "低"}


def decide(data):
    out = []
    m = data["meta"]
    f = data["facts"]

    out.append(_line("═"))
    out.append(_center("命 理 定 断", 46))
    out.append(_line("═"))
    out.append("本命  %s（%s）" % (m["birth"], "男" if m["gender"] == "male" else "女"))
    out.append("事发  %s" % m["target"])
    if m.get("ask"):
        out.append("所问  %s" % m["ask"])
    out.append("")

    out.append("【当日四柱】")
    out.append("  本命 %s %s %s %s"
               % tuple(f["natal_pillars"][k] for k in ("year", "month", "day", "time")))
    out.append("  事发 %s %s %s %s"
               % tuple(f["target_pillars"][k] for k in ("year", "month", "day", "time")))
    out.append("  流年 %s（%s）｜流月 %s（%s）｜流日 %s（%s）"
               % (f["liunian"], f["liunian_shishen"], f["liuyue"], f["liuyue_shishen"],
                  f["liuri"], f["liuri_shishen"]))
    if f["dayun"]:
        out.append("  大运 %s（%d-%d）" % (f["dayun"], f["dayun_range"][0], f["dayun_range"][1]))
    out.append("")

    if f["shensha_hit"]:
        out.append("【踩中神煞】流日支踩本命贵人位，这才是「贵人到位」的正确口径")
        for s in f["shensha_hit"]:
            out.append("  %s　←　%s"
                       % (_pad(s["name"], 8), s["desc"]))
        out.append("")

    if f["gua"]:
        g = f["gua"]
        out.append("【旁证卦】%s 动%s → %s｜体用%s(%s)"
                   % (g["ben"], _yao_num(g["dong"]), g["bian"], g["relation"], g["judge"]))
        out.append("")

    out.append("【选项排序】分数已由固定权重表算出，非模型判断")
    out.append("  " + _pad("排名", 6) + _pad("选项", 24) + _pad("分数", 10) + "标签")
    for c in data["candidates"]:
        tag_txt = "、".join("%s%.1f" % (k, v) for k, v in c["tags"].items())
        mark = "◀" if c["rank"] == 1 else "　"
        out.append("  %s%s%s%s%s"
                   % (mark, _pad("第%d" % c["rank"], 5), _pad(c["text"], 24),
                      _pad("%.1f" % c["score"], 10), tag_txt))
        if c["unmapped"]:
            out.append("        注：该选项未命中任何标签，按「变动」兜底，分数不可信")
    out.append("")

    out.append("【主断】%s" % data["verdict"])
    out.append("  置信 %s（相对差 %.1f%%）%s"
               % (_CONF_CN.get(data["confidence"], data["confidence"]),
                  (data["confidence_value"] or 0) * 100,
                  "" if data["confidence"] != "low" else "　← 差距过小，只能当倾向"))
    if data["margin"] is not None:
        out.append("  领先第二 %.1f 分" % data["margin"])
    out.append("")

    top = data["candidates"][0] if data["candidates"] else None
    if top and top["hits"]:
        out.append("【主断依据】按贡献绝对值排序")
        for h in top["hits"]:
            out.append("  %s  %s  %.2f  → %s"
                       % (_pad(h["code"], 18), _pad(h["label"], 12), h["w"], h["tag"]))
        out.append("")

    out.append("【说明】")
    if m.get("birth_time_note"):
        out.append("  · %s" % m["birth_time_note"])
    if m.get("target_time_note"):
        out.append("  · %s" % m["target_time_note"])
    out.append("  · 排序由 core/judge.py 的固定权重表算出，同参数必得同结果，可缓存")
    out.append("  · 置信为 low 时不要写死结论，按「倾向 + 依据」表述")
    out.append(_line())
    return "\n".join(out)


def scan(data):
    out = []
    out.append(_line("═"))
    out.append(_center("稳 定 性 扫 描", 46))
    out.append(_line("═"))
    out.append("样本 %d 组（本命时辰 %d 档 × 事发时辰 %d 档）"
               % (data["samples"], data["birth_hours"], data["target_hours"]))
    out.append("")
    out.append("【结论一致率】%.1f%%" % (data["agreement"] * 100))
    out.append("【稳定结论】%s" % (data.get("stable_text") or "—"))
    out.append("")
    out.append("【分布】")
    for k, v in sorted(data["distribution"].items(), key=lambda kv: -kv[1]):
        idx = int(k)
        text = data["options"][idx - 1] if idx <= len(data["options"]) else "?"
        out.append("  第%s项 %s  %d 次（%.1f%%）"
                   % (k, _pad(text, 24), v, v * 100.0 / max(1, data["samples"])))
    out.append("")
    out.append("【判定】")
    if data["agreement"] >= 0.95:
        out.append("  时辰不影响结论，可正常定断")
    elif data["agreement"] >= 0.75:
        out.append("  时辰影响有限，结论可用，但要点明时辰为假设")
    else:
        out.append("  时辰严重影响结论，必须先补出生时间或换成不依赖时辰的问题")
    out.append(_line())
    return "\n".join(out)


# ---------------------------------------------------------------- 学科倾向

def subject(data):
    out = []
    m = data["meta"]
    f = data["facts"]

    out.append(_line("═", 64))
    out.append(_center("学 科 倾 向 定 断", 64))
    out.append(_line("═", 64))
    out.append("本命  %s（%s）｜时间窗 0-%d 岁"
               % (m["birth"], "男" if m["gender"] == "male" else "女", m["span"]))
    out.append("四柱  %s %s %s %s"
               % tuple(f["pillars"][k] for k in ("year", "month", "day", "time")))
    out.append("日主  %s · %s %.0f分 · 格局 %s"
               % (f["pillars"]["day"][0], f["wangshuai"]["level"],
                  f["wangshuai"]["score"], f["geju"]))
    out.append("五行  " + " / ".join("%s %.1f%%" % (k, v) for k, v in f["wuxing"].items()))
    if f["dayun_in_span"]:
        out.append("大运  " + " → ".join("%s（%d-%d）" % (d["ganzhi"], d["start_year"],
                                                       d["end_year"])
                                        for d in f["dayun_in_span"]))
    out.append("")

    out.append("【总排名】分数由 core/subject.py 固定表算出，非模型判断")
    out.append("  " + _pad("排名", 6) + _pad("领域", 12) + _pad("分数", 9) + "主标签 ← 次标签")
    for r in data["ranking"]:
        if not r["covered"]:
            out.append("  %s%s%s未命中符号表，不参与排名"
                       % (_pad("—", 6), _pad(r["text"], 12), _pad("—", 9)))
            continue
        mark = "◀" if r["rank"] == 1 else "　"
        secs = "/".join(r["sec_tags"]) or "—"
        out.append("  %s%s%s%s%s ← %s"
                   % (mark, _pad("第%d" % r["rank"], 5), _pad(r["text"], 12),
                      _pad("%.1f" % r["score"], 9), r["main_tag"], secs))
    out.append("")

    out.append("【主断】%s" % data["verdict"])
    out.append("  置信 %s（相对差 %.1f%%）"
               % (_CONF_CN.get(data["confidence"], data["confidence"]),
                  (data["confidence_value"] or 0) * 100))
    out.append("  时辰一致率 %.1f%%（%d 档穷举）"
               % (data["agreement"] * 100, m["hours_scanned"]))
    out.append("")

    if data["stages"]:
        labels = list(data["stages"].keys())
        out.append("【分年龄段】")
        out.append("  " + _pad("领域", 12) + "".join(_pad(x, 12) for x in labels))
        # 按全时间窗排名顺序列出，便于横向看趋势
        order = [r for r in data["ranking"] if r["covered"]]
        for base in order:
            line = "  " + _pad(base["text"], 12)
            for lb in labels:
                hit = [r for r in data["stages"][lb] if r["key"] == base["key"]]
                line += _pad("%.1f" % hit[0]["score"] if hit and hit[0]["score"] is not None
                             else "—", 12)
            out.append(line)
        out.append("")

    if data["natal"]:
        out.append("【先天底色】不含流年，只看本命四柱与神煞")
        cov = [r for r in data["natal"] if r["covered"]]
        out.append("  " + "、".join("%s %.1f" % (r["text"], r["score"]) for r in cov[:6]))
        out.append("")

    rb = data.get("robustness")
    if rb and rb.get("samples"):
        out.append("【鲁棒性·符号留一】逐个去掉第一名领域的符号重算")
        out.append("  基准 %.1f｜区间 %.1f ~ %.1f｜跨度 %.1f"
                   % (rb["base"], rb["min"], rb["max"], rb["spread"]))
        out.append("")

    if data["notes"]:
        out.append("【说明】")
        for n in data["notes"]:
            out.append("  · %s" % n)
        out.append("  · 排序由 core/subject.py 固定表算出，同参数必得同结果，可缓存")
        out.append("  · 置信为 low 时不要写死结论，按「倾向 + 依据」表述")
    out.append(_line("═", 64))
    return "\n".join(out)


# ---------------------------------------------------------------- 六爻

def liuyao(data):
    out = []
    out.append(_line("═"))
    out.append(_center("六 爻 纳 甲", 46))
    out.append(_line("═"))

    day = data["day"]
    out.append("起卦  %s（%s日）　旬空 %s　月建 %s"
               % (day["date"], day["ganzhi"], day["xunkong"], day["month_zhi"]))
    out.append("摇卦  %s　（%s 可复现）"
               % (" ".join(str(v) for v in data["values"]), data["reproduce"]))
    out.append("")

    b = data["ben"]
    out.append("【本卦】%s　%s宫%s　世%d应%d"
               % (b["full"], b["palace"], b["palace_wuxing"], b["shi"], b["ying"]))
    out.append("　　　　" + _pad("六神", 8) + _pad("六亲", 8) + _pad("纳甲", 8) + "爻象")
    for line in reversed(data["lines"]):
        bar = "▅▅▅▅▅▅▅" if line["yang"] else "▅▅▅　▅▅▅"
        mark = ""
        if line["shi"]:
            mark += " 世"
        if line["ying"]:
            mark += " 应"
        if line["moving"]:
            mark += " ◀动"
        if line["kong"]:
            mark += " 空"
        out.append("　%s%s%s%s%s%s"
                   % (_pad(line["name"] + "爻", 6), _pad(line["liushen"], 8),
                      _pad(line["liuqin"], 8), _pad(line["najia"], 8), bar, mark))
    out.append("")
    out.append("  卦辞：%s" % b["guaci"])
    out.append("")

    if data["moving"]:
        out.append("【动爻】%s" % "、".join("%s爻" % ["初", "二", "三", "四", "五", "上"][m - 1]
                                          for m in data["moving"]))
        out.append("【变卦】%s" % data["bian"]["full"])
        out.append("  卦辞：%s" % data["bian"]["guaci"])
    else:
        out.append("【动爻】无，静卦以世应与日月生克论")
    out.append("")

    out.append("【取用提示】")
    out.append("  · 世爻为己，应爻为对方或所问之事")
    out.append("  · 问财取妻财，问事业官运取官鬼，问文书房产取父母")
    out.append("  · 问子女、下属取子孙，问兄弟朋友、争夺取兄弟")
    out.append("  · 先看用神旺衰与是否空破，再看动爻对用神、世爻的生克")
    out.append("  · %s" % data["note"])
    out.append(_line())
    return "\n".join(out)


# ---------------------------------------------------------------- 紫微

def ziwei(data):
    out = []
    out.append(_line("═"))
    out.append(_center("紫 微 斗 数", 46))
    out.append(_line("═"))

    m = data["meta"]
    out.append("公历  %s（%s）" % (m["solar"], "男" if m["gender"] == "male" else "女"))
    out.append("农历  %s　%s年　%s" % (m["lunar"], m["year_ganzhi"], m["fan_type"]))
    if m.get("lunar") and "闰" in str(m.get("lunar")):
        out.append("月令  闰月过十五算下月，本盘取农历 %d 月" % m.get("month_used", 0))
    out.append("命宫  %s　身宫  %s　%s　紫微在%s　天府在%s"
               % (data["soul"], data["body"], data["ju"], data["ziwei"], data["tianfu"]))
    sh = data["sihua"]
    out.append("四化  禄%s　权%s　科%s　忌%s"
               % (sh["禄"], sh["权"], sh["科"], sh["忌"]))
    out.append("")

    out.append("【十二宫】")
    out.append("  " + _pad("宫位", 8) + _pad("干支", 7) + _pad("主星", 16)
               + _pad("四化", 16) + _pad("辅星", 28) + "大限")
    for p in data["palaces"]:
        name = p["name"] + ("·命" if p["is_soul"] else "") + ("·身" if p["is_body"] else "")
        stars = "、".join(p["stars"]) or "空宫"
        hua = "、".join("%s%s" % (x["star"], x["type"]) for x in p["sihua"]) or "—"
        minor = _cliplan(p["minor"], 3)
        out.append("  " + _pad(name, 8) + _pad(p["ganzhi"], 7) + _pad(stars, 16)
                   + _pad(hua, 16) + _pad(minor, 28) + "%d-%d岁" % tuple(p["daxian"]))
    out.append("")

    kong = [p["name"] for p in data["palaces"] if not p["stars"]]
    if kong:
        out.append("  空宫：%s（借对宫星曜看）" % "、".join(kong))
    out.append("")
    out.append("【解读提示】")
    out.append("  · 命宫看本质，身宫看后天着力点；三方四正（命、财、官、迁移）合看")
    out.append("  · 四化落宫是这一盘最直接的着力点：禄主得，权主控，科主名，忌主欠")
    out.append("  · 大限为十年区间，流年需另排；空宫不可当无，要借对宫")
    out.append("  · %s" % data["note"])
    out.append(_line())
    return "\n".join(out)
