# -*- coding: utf-8 -*-
"""
自检：把"算得准"和"算得稳"变成可执行的断言

默认快速档（约 2-5 秒）：
    python self_test.py
全量对拍档（日柱 1900-2100 逐日核对，约需 1-3 分钟）：
    python self_test.py --full

装了 lunar-python 时会自动对拍；没装则只做内部一致性检查（不影响通过）。
"""

import argparse
import itertools
import json
import os
import random
import shutil
import subprocess
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True   # 自检也不该在目录里留 __pycache__

from core import bazi, calendar as cal, gua64, liuyao, liuyun, meihua, relations, ziwei  # noqa: E402

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((bool(cond), name, detail))
    return cond


def _has_lunar_python():
    try:
        import lunar_python  # noqa: F401
        return True
    except ImportError:
        return False


# ---------------------------------------------------------------- 各段检查

def test_data():
    lo, hi = cal.data_range()
    check("数据范围覆盖 1900-2100", lo <= 1900 and hi >= 2100, "实际 %d-%d" % (lo, hi))
    for year in (1900, 1950, 2000, 2024, 2100):
        table = cal.jieqi_of_year(year)
        check("%d 年 24 节气齐全" % year, len(table) == 24, "实际 %d" % len(table))
        times = [t for _, t in table]
        check("%d 年节气时间递增" % year, times == sorted(times))


def test_ganzhi(full=False):
    anchor = cal.ganzhi_day(date(2024, 1, 1))
    check("日柱锚点 2024-01-01 = 甲子", anchor == "甲子", anchor)

    if full:
        samples = [date(1900, 1, 1) + timedelta(days=i)
                   for i in range((date(2100, 12, 31) - date(1900, 1, 1)).days + 1)]
    else:
        samples = []
        for y in range(1900, 2101, 7):
            for m in range(1, 13):
                try:
                    samples.append(date(y, m, 15))
                except ValueError:
                    pass

    if _has_lunar_python():
        from lunar_python import Solar
        bad = []
        for d in samples:
            mine = cal.ganzhi_day(d)
            try:
                ref = Solar.fromYmd(d.year, d.month, d.day).getLunar().getDayInGanZhi()
            except Exception:
                continue
            if mine != ref:
                bad.append((d.isoformat(), mine, ref))
        check("日柱对拍 lunar-python（%d 例）" % len(samples), not bad,
              "不一致 %d 例，首例 %s" % (len(bad), bad[:3]))
    else:
        check("日柱内部循环（未装 lunar-python，跳过外部对拍）", True,
              "%d 例" % len(samples))

    # 六十甲子循环
    d0 = date(2024, 1, 1)
    seq = [cal.ganzhi_day(d0 + timedelta(days=i)) for i in range(60)]
    check("日柱 60 日循环无重复", len(set(seq)) == 60)
    check("日柱第 61 日回到甲子", cal.ganzhi_day(d0 + timedelta(days=60)) == "甲子")


def test_lichun_boundary():
    lc = cal.jieqi_table(2024)["立春"]
    before = cal.ganzhi_year_of(lc - timedelta(minutes=1))
    after = cal.ganzhi_year_of(lc)
    check("立春前属癸卯", before == "癸卯", before)
    check("立春后属甲辰", after == "甲辰", after)

    jingzhe = cal.jieqi_table(2024)["惊蛰"]
    m_before = cal.ganzhi_month_of(jingzhe - timedelta(minutes=1))
    m_after = cal.ganzhi_month_of(jingzhe)
    check("惊蛰前后换月", m_before[1] == "寅" and m_after[1] == "卯", "%s -> %s" % (m_before, m_after))


def test_late_zi():
    dt = datetime(2024, 1, 1, 23, 30)
    check("晚子时算次日", cal.day_ganzhi_for_bazi(dt, "next") == "乙丑",
          cal.day_ganzhi_for_bazi(dt, "next"))
    check("晚子时算当日", cal.day_ganzhi_for_bazi(dt, "keep") == "甲子",
          cal.day_ganzhi_for_bazi(dt, "keep"))
    hour = cal.ganzhi_hour(dt, cal.day_ganzhi_for_bazi(dt, "next")[0])
    check("子时时柱由日干五鼠遁", hour == "丙子", hour)


def test_lunar_roundtrip():
    rng = random.Random(20261113)
    bad = []
    for _ in range(300):
        d = date(rng.randint(1901, 2099), rng.randint(1, 12), rng.randint(1, 28))
        try:
            y, m, dd, leap = cal.solar_to_lunar(d)
            back = cal.lunar_to_solar(y, m, dd, leap)
        except cal.CalendarError as e:
            bad.append((d.isoformat(), str(e)))
            continue
        if back != d:
            bad.append((d.isoformat(), back.isoformat()))
    check("公历/农历往返 300 例", not bad, "%s" % bad[:3])

    # 每个农历年正月初一都能转回去
    bad2 = []
    for y in range(1901, 2100, 9):
        try:
            z = cal.lunar_to_solar(y, 1, 1)
            ry, rm, rd, _ = cal.solar_to_lunar(z)
            if (ry, rm, rd) != (y, 1, 1):
                bad2.append((y, z.isoformat(), ry, rm, rd))
        except cal.CalendarError as e:
            bad2.append((y, str(e)))
    check("正月初一边界", not bad2, "%s" % bad2[:3])


def test_gua_library():
    items = gua64.all_gua()
    check("卦库 64 条", len(items) == 64, "实际 %d" % len(items))
    bits = [tuple(i["bits"]) for i in items]
    check("六十四卦二进制互不相同", len(set(bits)) == 64)
    all_bits = set(itertools.product([0, 1], repeat=6))
    check("覆盖全部 2^6 组合", set(bits) == all_bits,
          "缺 %d" % len(all_bits - set(bits)))
    check("每卦六条爻辞", all(len(i["yaoci"]) == 6 for i in items))
    check("每卦都有卦辞", all(i["guaci"] for i in items))
    check("八宫各八卦", all(sum(1 for i in items if i["palace"] == p) == 8
                          for p in gua64.PALACES))
    check("乾坤有用九用六", bool(gua64.by_name("乾")["yong"]) and bool(gua64.by_name("坤")["yong"]))

    tai = gua64.by_name("泰")
    check("地天泰 = 111000", tai["bits"] == [1, 1, 1, 0, 0, 0], tai["bits"])
    check("乾宫世爻在上爻", gua64.by_name("乾")["shi"] == 6)
    check("泰为坤宫三世", tai["palace"] == "坤" and tai["shi"] == 3)


def test_meihua_cases():
    r = meihua.cast(meihua.from_time(datetime(2011, 2, 9, 8, 1)))
    check("时间起卦：雷天大壮", r["ben"]["full"] == "雷天大壮", r["ben"]["full"])
    check("时间起卦：五爻动", r["dong"] == 5, r["dong"])
    check("时间起卦：变泽天夬", r["bian"]["full"] == "泽天夬", r["bian"]["full"])

    r2 = meihua.cast(meihua.from_numbers([10, 6, 8]))
    check("数字起卦：泽水困", r2["ben"]["full"] == "泽水困", r2["ben"]["full"])
    check("数字起卦：二爻动", r2["dong"] == 2, r2["dong"])
    check("数字起卦：互风火家人", r2["hu"]["full"] == "风火家人", r2["hu"]["full"])
    check("数字起卦：变泽地萃", r2["bian"]["full"] == "泽地萃", r2["bian"]["full"])


def test_determinism():
    same = set()
    for _ in range(5):
        r = meihua.cast(meihua.from_numbers([37, 52]))
        same.add((tuple(r["ben"]["bits"]), r["dong"]))
    check("数字起卦 5 次结果一致", len(same) == 1)

    a = meihua.from_random(seed=123456)
    b = meihua.from_random(seed=123456)
    check("随机起卦同 seed 可复现", a["bits"] == b["bits"] and a["dong"] == b["dong"])

    c = meihua.from_random(seed=123457)
    check("不同 seed 可产生不同卦", (c["bits"], c["dong"]) != (a["bits"], a["dong"]))

    # 八字同一输入多次分析完全一致
    d1 = bazi.analyze(datetime(1990, 5, 20, 14, 30), gender="male")
    d2 = bazi.analyze(datetime(1990, 5, 20, 14, 30), gender="male")
    check("八字分析可复现", d1 == d2)


def test_bazi_known():
    d = bazi.analyze(datetime(1990, 5, 20, 14, 30), gender="male")
    check("已知命例四柱 庚午辛巳乙酉癸未",
          [d["pillars"][k] for k in ("year", "month", "day", "time")]
          == ["庚午", "辛巳", "乙酉", "癸未"],
          str(d["pillars"]))
    check("大运顺行", d["dayun"]["direction"] == "顺行", d["dayun"]["direction"])
    check("首运壬午", d["dayun"]["list"][0]["ganzhi"] == "壬午",
          d["dayun"]["list"][0]["ganzhi"])
    check("空亡午未", d["xunkong"] == "午未", d["xunkong"])
    check("五行合计 100%", abs(sum(d["wuxing_percent"].values()) - 100) < 0.6,
          sum(d["wuxing_percent"].values()))


def test_relations():
    d = bazi.analyze(datetime(1990, 5, 20, 14, 30), gender="male")
    keys = {(x["type"], x["pair"]) for x in d["relations"]["zhi"]}
    check("刑冲合害：午未六合", ("六合", "午未") in keys, sorted(keys))
    check("刑冲合害：巳午未三会", ("三会方", "巳午未") in keys, sorted(keys))
    gkeys = {(x["type"], x["pair"]) for x in d["relations"]["gan"]}
    check("天干五合：乙庚", ("天干五合", "乙庚") in gkeys, sorted(gkeys))

    d2 = bazi.analyze(datetime(1976, 8, 8, 8, 8), gender="female")
    zi = [x for x in d2["relations"]["zhi"] if x["type"] == "自刑"]
    check("自刑合并为一条", len(zi) == 1, zi)
    check("自刑涉及三柱", zi and "、" in zi[0]["where"], zi)


def test_geju():
    d = bazi.analyze(datetime(1990, 5, 20, 14, 30), gender="male")
    check("格局：正官格", d["geju"]["main"]["name"] == "正官格", d["geju"]["main"])
    check("格局带依据", bool(d["geju"]["main"]["basis"]))


def test_shensha_ext():
    cases = [(1990, 5, 20, 14, 30, "male"), (1976, 8, 8, 8, 8, "female"),
             (1984, 2, 2, 23, 30, "female"), (2000, 1, 1, 0, 10, "male"),
             (2011, 2, 9, 8, 1, "male"), (2023, 4, 5, 9, 20, "female"),
             (1995, 7, 1, 21, 26, "male"), (2026, 11, 13, 11, 40, "male")]
    names = set()
    for c in cases:
        d = bazi.analyze(datetime(*c[:5]), gender=c[5])
        names |= {x["name"] for x in d["shensha"]}
    check("神煞品种合计 >= 20", len(names) >= 20, (len(names), sorted(names)))

    d = bazi.analyze(datetime(1990, 5, 20, 14, 30), gender="male")
    one = {x["name"] for x in d["shensha"]}
    for n in ("红鸾", "金舆", "太极贵人"):
        check("含神煞 %s" % n, n in one, sorted(one))


def test_xiaoyun_liuyue():
    d = bazi.analyze(datetime(1990, 5, 20, 14, 30), gender="male")
    check("小运条数等于起运岁数",
          len(d["xiaoyun"]["list"]) == d["dayun"]["qiyun"]["years"],
          (len(d["xiaoyun"]["list"]), d["dayun"]["qiyun"]["years"]))
    m = liuyun.liuyue(2026)
    check("流月 12 个", len(m["months"]) == 12)
    check("2026 丙年正月庚寅", m["months"][0]["ganzhi"] == "庚寅", m["months"][0])
    r = liuyun.liuri(2026, 11)
    check("流日 30 天", len(r["days"]) == 30)
    check("流日干支连续", r["days"][0]["ganzhi"] == cal.ganzhi_day(date(2026, 11, 1)))


def test_liuyao():
    dt = datetime(2026, 11, 13, 11, 30)
    d = liuyao.cast([9, 7, 8, 7, 6, 8], dt=dt)
    check("六爻本卦雷泽归妹", d["ben"]["full"] == "雷泽归妹", d["ben"]["full"])
    check("六爻世三应六", d["ben"]["shi"] == 3 and d["ben"]["ying"] == 6)
    check("六爻初爻纳甲丁巳", d["lines"][0]["najia"] == "丁巳", d["lines"][0])
    check("六爻初爻官鬼", d["lines"][0]["liuqin"] == "官鬼", d["lines"][0])
    check("六爻动爻 1、5", d["moving"] == [1, 5], d["moving"])
    check("六爻变卦泽水困", d["bian"]["full"] == "泽水困", d["bian"]["full"])
    check("六爻同输入可复现", liuyao.cast([9, 7, 8, 7, 6, 8], dt=dt) == d)

    a = liuyao.cast(seed=2026, dt=dt)
    b = liuyao.cast(seed=2026, dt=dt)
    check("六爻同 seed 同卦", a["values"] == b["values"], (a["values"], b["values"]))


def test_ziwei():
    d = ziwei.chart(datetime(1990, 5, 20, 7, 30), "male")
    check("紫微命宫在丑", d["soul"] == "丑", d["soul"])
    check("紫微身宫在酉", d["body"] == "酉", d["body"])
    check("紫微火六局", d["ju"] == "火六局", d["ju"])
    check("紫微在戌", d["ziwei"] == "戌", d["ziwei"])
    check("紫微十二宫", len(d["palaces"]) == 12)
    check("十四主星齐全", sum(len(p["stars"]) for p in d["palaces"]) == 14,
          sum(len(p["stars"]) for p in d["palaces"]))
    check("庚年四化 太阳禄", d["sihua"]["禄"] == "太阳", d["sihua"])
    check("大限首限从局数起", d["palaces"][0]["daxian"][0] == d["ju_num"],
          d["palaces"][0]["daxian"])
    check("紫微可复现", ziwei.chart(datetime(1990, 5, 20, 7, 30), "male") == d)


def test_judge():
    """定断引擎：多模型一致的根基是「同参数必得同结果 + 排序可复算」。"""
    from core import judge

    OPTIONS = ["一设计了自己的原创OC", "二学会了新的语法",
               "三赚了一大笔钱", "四发现新大陆"]
    birth = datetime(2012, 3, 29, 0, 0)
    target = datetime(2026, 11, 6, 0, 0)

    r1 = judge.verdict(birth, "male", target, OPTIONS)
    r2 = judge.verdict(birth, "male", target, OPTIONS)
    check("定断可复现", r1 == r2)
    check("定断有四项候选", len(r1["candidates"]) == 4, len(r1["candidates"]))
    check("定断排序包含全部项", sorted(r1["rank"]) == [1, 2, 3, 4], r1["rank"])

    # 排序必须是严格降序，不允许并列飘
    scores = [c["score"] for c in r1["candidates"]]
    check("定断分数严格降序", all(scores[i] > scores[i + 1] for i in range(len(scores) - 1)),
          scores)

    # 已知命例的定断：学语法应胜出，且置信不为 low
    check("定断主断为「学会新的语法」", r1["top"]["index"] == 2, r1["top"])
    check("定断置信不为 low", r1["confidence"] != "low",
          (r1["confidence"], r1["confidence_value"]))

    # 选项顺序打乱，结论文本必须不变（排除位置偏置）
    shuffled = list(reversed(OPTIONS))
    r3 = judge.verdict(birth, "male", target, shuffled)
    check("选项顺序不影响主断文本",
          r3["top"]["text"] == r1["top"]["text"], (r3["top"], r1["top"]))

    # 时辰扫描：同一结论应当稳定
    sw = judge.sweep(birth.date(), "male", target.date(), OPTIONS)
    check("时辰扫描 100% 一致", sw["agreement"] == 1.0,
          (sw["agreement"], sw["distribution"]))
    check("时辰扫描稳定项为第 2 项", sw["stable_index"] == 2, sw["stable_index"])

    # 序号前缀剥离
    check("序号前缀剥离 一、", judge.strip_prefix("一、选项") == "选项")
    check("序号前缀剥离 (2)", judge.strip_prefix("(2) 选项") == "选项")
    check("序号前缀剥离 3.", judge.strip_prefix("3. 选项") == "选项")
    check("无前缀文本不被误吃", judge.strip_prefix("一起旅行") == "一起旅行",
          judge.strip_prefix("一起旅行"))

    # 标签映射
    tags = judge.option_tags("学会了新的语法")
    check("「学会语法」映射到 学习/开窍", tags.get("学习") == 1.0 and tags.get("开窍") == 0.8,
          tags)
    tags2 = judge.option_tags("赚了一大笔钱")
    check("「赚一大笔钱」映射到 财运/得财",
          tags2.get("财运") == 1.0 and tags2.get("得财") == 1.0, tags2)

    # 神煞踩位：以本命为基准，不是把流日当八字
    natal = bazi.analyze(birth, gender="male")
    tp = {"year": "丙午", "month": "戊戌", "day": "甲申", "time": "甲子"}
    hit = bazi.shensha_hit(natal["pillars"], tp)
    names = {h["name"] for h in hit}
    check("神煞踩位能命中本命贵人位", bool(hit), sorted(names))
    check("神煞踩位带本命依据", all(h["note"] for h in hit))


def test_subject():
    """
    学科倾向引擎：这是「同一提示词两次答案不同」的根源模块，必须钉死。
    压四件事：可复现、领域覆盖、白名单、可分辨性、置信不撒谎。
    """
    from core import subject

    SUB = ["信息", "英语", "化学", "美术", "数学", "地理",
           "道法", "语文", "体育", "生物", "电竞", "穿搭"]
    birth = datetime(2012, 3, 29, 0, 0)

    r1 = subject.analyze(birth, "male", SUB, span=16, step=14)
    r2 = subject.analyze(birth, "male", SUB, span=16, step=14)
    check("学科定断可复现", r1["ranking"] == r2["ranking"])
    check("学科定断结论可复现", r1["verdict"] == r2["verdict"], r1["verdict"])

    # 12 个学科必须全部被画像表覆盖，不许有 unmapped 混进来
    uncovered = [r["text"] for r in r1["ranking"] if not r["covered"]]
    check("12 个学科全部命中画像表", not uncovered, uncovered)

    # 排序必须严格降序，不允许并列（并列说明画像撞车）
    scores = [r["score"] for r in r1["ranking"]]
    check("学科分数严格降序", all(scores[i] > scores[i + 1] for i in range(len(scores) - 1)),
          scores)

    # 选项顺序打乱，分数必须逐个对应不变（排除位置偏置）
    shuffled = list(reversed(SUB))
    r3 = subject.analyze(birth, "male", shuffled, span=16, step=14)
    by_text_a = {r["text"]: r["score"] for r in r1["ranking"]}
    by_text_b = {r["text"]: r["score"] for r in r3["ranking"]}
    check("学科选项顺序不影响分数", by_text_a == by_text_b,
          {k: (by_text_a.get(k), by_text_b.get(k)) for k in by_text_a
           if by_text_a.get(k) != by_text_b.get(k)})

    # 只给单科时，同名次不因候选集变化而改变分数（分数只依赖盘面+画像）
    solo = subject.analyze(birth, "male", ["美术"], span=16, step=14)
    check("单科分数与多科一致",
          solo["ranking"][0]["score"] == by_text_a["美术"],
          (solo["ranking"][0]["score"], by_text_a["美术"]))

    # 画像白名单：凶象与语义不适用标签不许进画像
    bad = []
    for key in subject.DOMAIN_PROFILE:
        for t in subject.profile_of(key):
            if t not in subject.SCHOOL_TAGS:
                bad.append((key, t))
    check("学科画像只用能力标签", not bad, bad)
    check("「学习」不进入学科画像",
          all("学习" not in subject.DOMAIN_PROFILE[k] for k in subject.DOMAIN_PROFILE))
    check("「玄学」不进入学科画像",
          all("玄学" not in subject.profile_of(k) for k in subject.DOMAIN_PROFILE))

    # 可分辨性：12 学科两两相似度必须低于门槛
    pairs = subject.check_discriminative(SUB)
    check("12 学科画像两两可分", pairs[0][2] < subject.SIMILARITY_LIMIT, pairs[:3])
    check("可分性检查已上报", r1["discriminative"] is True and not r1["collisions"],
          r1["collisions"])

    # 同义写法必须归到同一个键
    for alias, std in (("编程", "信息"), ("信息技术", "信息"), ("画画", "美术"),
                       ("道德与法治", "道法"), ("电子竞技", "电竞")):
        got, ok = subject.resolve_domain(alias)
        check("同义词归键 %s→%s" % (alias, std), ok and got == std, (got, ok))

    # 未覆盖的领域必须标 uncovered 且 score=None，不许给个假分数
    r4 = subject.analyze(birth, "male", ["信息", "量子炼丹术"], span=8, step=30)
    weird = [r for r in r4["ranking"] if not r["covered"]]
    check("未覆盖领域被标记", len(weird) == 1, r4["ranking"])
    check("未覆盖领域不给分", weird and weird[0]["score"] is None, weird)

    # 置信必须自洽：差距小就该是 low，不许硬拗成 high
    if len(r1["ranking"]) >= 2:
        top = r1["ranking"][0]["score"]
        sec = r1["ranking"][1]["score"]
        rel = (top - sec) / top if top else 0
        expect = "high" if rel >= 0.25 else ("medium" if rel >= 0.10 else "low")
        check("学科置信档自洽", r1["confidence"] == expect,
              (r1["confidence"], expect, rel))

    # 时辰一致率必须落在 [0,1]
    check("时辰一致率取值合法", 0.0 <= r1["agreement"] <= 1.0, r1["agreement"])


def test_errors():
    ok = False
    try:
        cal.jieqi_of_year(1899)
    except cal.CalendarError:
        ok = True
    check("超出范围报错", ok)

    ok2 = False
    try:
        meihua.from_text("")
    except ValueError:
        ok2 = True
    check("空文本报错", ok2)


# ---------------------------------------------------------------- 命令行行为（回归）

MAIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")


def _cli(*argv):
    """真跑一次 main.py，返回 (退出码, stdout, stderr)。防止自检自递归。"""
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["MINGLI_NO_CLI_TESTS"] = "1"
    proc = subprocess.run([sys.executable, MAIN] + list(argv),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    return (proc.returncode,
            proc.stdout.decode("utf-8", "replace"),
            proc.stderr.decode("utf-8", "replace"))


def test_cli():
    if os.environ.get("MINGLI_NO_CLI_TESTS"):
        return

    # 1. 时间三种写法都要认（曾经 gua 只认 HH:MM，-t 1430 直接崩）
    for t in ("14:30", "1430", "14"):
        code, _, err = _cli("gua", "-d", "2026-11-13", "-t", t)
        check("CLI gua -t %s 可用" % t, code == 0, (code, err.strip()))

    a = _cli("gua", "-d", "2026-11-13", "-t", "14:30")[1]
    b = _cli("gua", "-d", "2026-11-13", "-t", "1430")[1]
    check("CLI 14:30 与 1430 得同一卦", a == b)

    code, _, err = _cli("gua", "-t", "25:00")
    check("CLI 非法时间退出码 2", code == 2, (code, err.strip()))

    # 2. 只给笔画不给文本
    code, _, err = _cli("gua", "--strokes", "8,12", "-d", "2026-11-13", "-t", "11:00")
    check("CLI 仅 --strokes 可起卦", code == 0, (code, err.strip()))
    code, _, _ = _cli("gua", "--mode", "text")
    check("CLI 文字起卦缺参退出码 2", code == 2, code)

    # 3. --dong / --seed 用在错的模式必须报错，不能静默失效
    code, _, err = _cli("gua", "--mode", "time", "--dong", "3", "-d", "2026-11-13")
    check("CLI time 模式给 --dong 报错 2", code == 2, (code, err.strip()))

    code, out, _ = _cli("gua", "-n", "10,6", "--dong", "3", "--json")
    check("CLI number 模式 --dong 生效",
          code == 0 and json.loads(out)["dong"] == 3, (code, out[:60]))

    code, out, _ = _cli("gua", "--mode", "text", "-w", "求财", "--seed", "1")
    check("CLI text 模式给 --seed 报错 2", code == 2, (code, out[:60]))

    # 4. 只给 --seed 自动走 random，且可复现
    code1, out1, _ = _cli("gua", "--seed", "20261113", "--json")
    d1 = json.loads(out1)
    code2, out2, _ = _cli("gua", "--mode", "random", "--seed", "20261113", "--json")
    d2 = json.loads(out2)
    check("CLI 仅给 --seed 自动走 random",
          code1 == 0 and d1["method"] == "随机起卦", (code1, d1.get("method")))
    check("CLI 同 seed 同卦", code2 == 0 and d1["ben"]["bits"] == d2["ben"]["bits"])

    # 5. selfcheck --json（子进程会跳过本函数，不会递归）
    code, out, err = _cli("selfcheck", "--json", "-q")
    ok_json = False
    try:
        payload = json.loads(out)
        ok_json = payload["ok"] is True and payload["total"] == payload["passed"] > 0
    except Exception:
        payload = {}
    check("CLI selfcheck --json 可用", code == 0, (code, err.strip()[:120]))
    check("CLI selfcheck --json 结构正确", ok_json, out[:120])

    # 6. cha -y 的高亮要进 JSON
    code, out, _ = _cli("cha", "-g", "泰", "-y", "3", "--json")
    d = json.loads(out)
    check("CLI cha --json 含 highlight",
          d.get("highlight") == 3 and bool(d.get("highlight_text")),
          {k: d.get(k) for k in ("highlight", "highlight_text")})

    # 7. --leap 配公历属于误用
    for sub in ("bazi", "ziwei"):
        code, _, err = _cli(sub, "-d", "1990-05-20", "--leap")
        check("CLI %s --leap 配公历报错 2" % sub, code == 2, (code, err.strip()))

    # 8. 退出码分层
    code, _, err = _cli("bazi", "-d", "1899-01-01")
    check("CLI 越界年份退出码 1", code == 1, (code, err.strip()))
    code, _, err = _cli("bazi", "-d", "2024-05-10", "-c", "lunar", "--leap", "-t", "09:20")
    check("CLI 非法闰月退出码 2", code == 2, (code, err.strip()))

    # 9. 无子命令提示要列全
    code, _, err = _cli()
    check("CLI 无子命令退出码 2", code == 2, code)
    check("CLI 无子命令提示含 ziwei 与 liuyao",
          "ziwei" in err and "liuyao" in err, err.strip()[:160])

    # 10. --json 是 UTF-8 且中文不转义
    code, out, _ = _cli("bazi", "-d", "1990-05-20", "-t", "14:30", "-g", "male", "--json")
    check("CLI --json 中文不转义", code == 0 and "\\u" not in out, out[:80])

    # 11. 运行完不该留下 __pycache__（先清掉历史残留，再跑一次验证）
    base = os.path.dirname(MAIN)
    caches = [os.path.join(base, "__pycache__"), os.path.join(base, "core", "__pycache__")]
    for path in caches:
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
    _cli("list")
    check("CLI 不生成 __pycache__", not any(os.path.isdir(p) for p in caches), caches)


    # 12. apt 子命令：JSON 结构、未覆盖领域、--span 越界
    code, out, err = _cli("apt", "--birth", "2012-03-29", "-g", "male",
                          "-o", "信息", "-o", "美术", "--span", "8",
                          "--step", "30", "--no-stages", "--json")
    payload = {}
    try:
        payload = json.loads(out)
    except Exception:
        pass
    check("CLI apt 可用", code == 0, (code, err.strip()[:160]))
    check("CLI apt 输出排名", bool(payload.get("ranking")), out[:80])
    check("CLI apt 输出 verdict", bool(payload.get("verdict")), payload.get("verdict"))
    check("CLI apt 分数不外泄到未覆盖项",
          all(r["score"] is not None for r in payload.get("ranking", []) if r["covered"]))

    code, _, err = _cli("apt", "--birth", "2012-03-29", "-o", "信息", "--span", "0")
    check("CLI apt --span 0 报错 2", code == 2, (code, err.strip()))
    code, _, err = _cli("apt", "--birth", "2012-03-29")
    check("CLI apt 缺 -o 报错 2", code == 2, (code, err.strip()))

    # 同参数两次跑，JSON 必须逐字节一致（这是「两次答案不同」的根治点）
    a = _cli("apt", "--birth", "2012-03-29", "-g", "male", "-o", "信息", "-o", "美术",
             "--span", "8", "--step", "30", "--no-stages", "--json")[1]
    b = _cli("apt", "--birth", "2012-03-29", "-g", "male", "-o", "信息", "-o", "美术",
             "--span", "8", "--step", "30", "--no-stages", "--json")[1]
    check("CLI apt 同参数逐字节一致", a == b)

    # 无子命令提示要含 apt
    code, _, err = _cli()
    check("CLI 无子命令提示含 apt", "apt" in err, err.strip()[-160:])

    # 13. apt 真太阳时：meta 显示与实际排盘时间一致（校正后时辰与分钟都不能退回旧值）
    code, out, err = _cli("apt", "--birth", "2012-03-29", "--birth-time", "14:30", "--lng", "90",
                          "-o", "信息", "-o", "美术", "--span", "4", "--step", "30",
                          "--no-stages", "--json")
    ap = json.loads(out) if code == 0 else {}
    corr_dt, _ = cal.true_solar_time(datetime(2012, 3, 29, 14, 30), 90.0)
    corr_dt = corr_dt.replace(microsecond=0)
    exp_pillars = bazi.analyze(corr_dt, gender="male")["pillars"]
    check("CLI apt 真太阳时 meta.birth 与校正时间一致",
          code == 0 and ap.get("meta", {}).get("birth") == corr_dt.strftime("%Y-%m-%d %H:%M"),
          (code, ap.get("meta"), err.strip()[:120]))
    check("CLI apt 时柱与校正后完整时间的 bazi 排盘一致",
          ap.get("facts", {}).get("pillars") == exp_pillars,
          ap.get("facts", {}).get("pillars"))

    import main as cli_main
    from core import subject as subject_mod
    from unittest import mock
    captured = []
    orig_bazi_analyze = subject_mod.bazi.analyze

    def spy_bazi(dt, *a, **kw):
        captured.append(dt)
        return orig_bazi_analyze(dt, *a, **kw)

    with mock.patch.object(subject_mod.bazi, "analyze", side_effect=spy_bazi):
        subject_mod.analyze(corr_dt, "male", ["信息"], span=2, step=30,
                            birth_time=corr_dt.time(), stages=False)
    check("subject.analyze 给定时间时分钟不归零且用校正后 birth_dt",
          bool(captured) and all(d == corr_dt for d in captured), captured[:2])

    # 14. 农历 today 取今天真实农历，转换回公历就是今天本身（不能把公历月日当农历重转）
    today_d = datetime.now().date()
    today_s = today_d.isoformat()
    ly, lm, ld, is_leap = cal.solar_to_lunar(today_d)
    code_l, out_l, err_l = _cli("bazi", "-c", "lunar", "-d", "today", "-t", "09:20", "--json")
    code_s, out_s, _ = _cli("bazi", "-d", today_s, "-t", "09:20", "--json")
    bl = json.loads(out_l) if code_l == 0 else {}
    bs = json.loads(out_s) if code_s == 0 else {}
    check("CLI bazi -c lunar -d today 排出的公历就是今天",
          code_l == 0 and bl.get("pillars") == bs.get("pillars")
          and bl.get("meta", {}).get("input_solar") == today_s + " 09:20",
          (code_l, bl.get("meta"), err_l.strip()[:120]))
    exp_note = "农历 %d 年%s%d 月 %d 日 转公历 %s" % (
        ly, "闰" if is_leap else "", lm, ld, today_s)
    check("CLI bazi 农历 today 的 calendar_note 是真实农历",
          bl.get("meta", {}).get("calendar_note") == exp_note, bl.get("meta", {}).get("calendar_note"))

    code_at, out_at, _ = _cli("apt", "--birth", "today", "-c", "lunar", "--birth-time", "10:00",
                              "-o", "信息", "--span", "2", "--step", "30", "--no-stages", "--json")
    code_as, out_as, _ = _cli("apt", "--birth", today_s, "--birth-time", "10:00",
                              "-o", "信息", "--span", "2", "--step", "30", "--no-stages", "--json")
    check("CLI apt -c lunar --birth today 与今天公历一致",
          code_at == 0 and json.loads(out_at).get("facts", {}).get("pillars")
          == (json.loads(out_as).get("facts", {}).get("pillars") if code_as == 0 else None),
          code_at)

    class _Fake31(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2027, 1, 31, 12, 0)

    with mock.patch.object(cli_main, "datetime", _Fake31):
        d31, lunar31 = cli_main.resolve_lunar_date("today")
    check("农历 today 在公历 31 日也不会变成非法农历 31 日",
          d31 == date(2027, 1, 31) and cli_main.cal.lunar_to_solar(lunar31[0], lunar31[1], lunar31[2], lunar31[3]) == d31,
          (d31, lunar31))


# ---------------------------------------------------------------- 汇总

def run_all(verbose=True, full=False, return_items=False):
    RESULTS.clear()
    test_data()
    test_ganzhi(full=full)
    test_lichun_boundary()
    test_late_zi()
    test_lunar_roundtrip()
    test_gua_library()
    test_meihua_cases()
    test_determinism()
    test_bazi_known()
    test_relations()
    test_geju()
    test_shensha_ext()
    test_xiaoyun_liuyue()
    test_liuyao()
    test_ziwei()
    test_judge()
    test_subject()
    test_errors()
    test_cli()

    passed = sum(1 for ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    lines = []
    for ok, name, detail in RESULTS:
        if verbose or not ok:
            lines.append("%s %s%s" % ("[通过]" if ok else "[失败]", name,
                                      ("  ← " + str(detail)) if detail and not ok else ""))
    lines.append("")
    lines.append("%d / %d 项通过%s" % (passed, total, "" if passed == total else "，存在失败项"))
    if not _has_lunar_python():
        lines.append("提示：未安装 lunar-python，本次跳过外部对拍（不影响通过）")
    if return_items:
        items = [{"name": n, "ok": ok, "detail": "" if ok else str(d)}
                 for ok, n, d in RESULTS]
        return passed == total, "\n".join(lines), items
    return passed == total, "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="命理占卜自检")
    parser.add_argument("--full", action="store_true", help="逐日全量对拍 1900-2100")
    parser.add_argument("-q", "--quiet", action="store_true", help="只显示失败项")
    args = parser.parse_args()
    ok, report = run_all(verbose=not args.quiet, full=args.full)
    print(report)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
