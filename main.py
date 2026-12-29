# -*- coding: utf-8 -*-
"""
命理占卜 · 命令行入口

用法示例：
    python main.py bazi -d 1990-05-20 -t 14:30 -g male
    python main.py gua -n 3,7
    python main.py cha -g 泰
    python main.py selfcheck

退出码：0 成功 / 1 运行失败 / 2 参数错误
"""

import argparse
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True   # 不生成 __pycache__，保证「不写任何文件」

from core import bazi, calendar as cal, gua64, judge, liuyao, meihua, render, ziwei  # noqa: E402

VERSION = "1.1"


# ---------------------------------------------------------------- 解析工具

class ArgError(Exception):
    pass


def parse_date(text):
    """支持 1990-05-20 / 1990/5/20 / 19900520 / today。"""
    text = (text or "").strip().lower()
    if text in ("today", "今天", "now"):
        return datetime.now().date()
    raw = text.replace("/", "-").replace(".", "-")
    if "-" not in raw and len(raw) == 8 and raw.isdigit():
        raw = "%s-%s-%s" % (raw[:4], raw[4:6], raw[6:])
    parts = raw.split("-")
    if len(parts) != 3:
        raise ArgError("日期格式无法识别：%s（应为 1990-05-20）" % text)
    try:
        return datetime(int(parts[0]), int(parts[1]), int(parts[2])).date()
    except ValueError as e:
        raise ArgError("日期非法：%s（%s）" % (text, e))


def parse_lunar_date(text):
    """解析农历日期为 (year, month, day)，不用公历 datetime 校验月份天数。

    农历二月可能有三十（公历日期却未必有该天），实际每月天数、闰月是否存在
    由 lunar_to_solar 查农历表校验并抛 CalendarError。
    """
    text = (text or "").strip().lower()
    if text in ("today", "今天", "now"):
        d = datetime.now().date()
        return d.year, d.month, d.day
    raw = text.replace("/", "-").replace(".", "-")
    if "-" not in raw and len(raw) == 8 and raw.isdigit():
        raw = "%s-%s-%s" % (raw[:4], raw[4:6], raw[6:])
    parts = raw.split("-")
    if len(parts) != 3:
        raise ArgError("日期格式无法识别：%s（应为 1990-05-20）" % text)
    try:
        y, m, day = int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError:
        raise ArgError("日期非法：%s（年月日应为整数）" % text)
    if not (1 <= m <= 12 and 1 <= day <= 30):
        raise ArgError("农历日期非法：%s（农历月份应为 1-12、日期应为 1-30）" % text)
    return y, m, day


def parse_time(text):
    """支持 14:30 / 1430 / 14。"""
    text = (text or "00:00").strip()
    if ":" in text:
        hh, mm = text.split(":", 1)
    elif len(text) == 4 and text.isdigit():
        hh, mm = text[:2], text[2:]
    elif text.isdigit() and len(text) <= 2:
        hh, mm = text, "0"
    else:
        raise ArgError("时间格式无法识别：%s（应为 14:30）" % text)
    try:
        hh, mm = int(hh), int(mm)
    except ValueError:
        raise ArgError("时间非法：%s" % text)
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        raise ArgError("时间越界：%s" % text)
    return hh, mm


def gender_cn(value):
    return {"male": "male", "m": "male", "男": "male",
            "female": "female", "f": "female", "女": "female"}.get(value)


def check_leap(args):
    """--leap 只在农历输入下有意义，公历下给了就是误用，必须报错而不是静默忽略。"""
    if getattr(args, "leap", False) and getattr(args, "calendar", "solar") != "lunar":
        raise ArgError("--leap 是农历闰月标记，需配合 -c lunar；公历输入请去掉它")


# ---------------------------------------------------------------- 子命令

def cmd_bazi(args):
    gender = gender_cn(args.gender)
    if not gender:
        raise ArgError("性别只能是 male/female 或 男/女")
    check_leap(args)

    hh, mm = parse_time(args.time)

    note = None
    if args.calendar == "lunar":
        ly, lm, ld = parse_lunar_date(args.date)
        try:
            d = cal.lunar_to_solar(ly, lm, ld, args.leap)
        except cal.CalendarError as e:
            raise ArgError(str(e))
        note = "农历 %d 年%s%d 月 %d 日 转公历 %s" % (
            ly, "闰" if args.leap else "", lm, ld, d.isoformat())
    else:
        d = parse_date(args.date)

    dt = datetime(d.year, d.month, d.day, hh, mm)
    original = dt

    if args.lng is not None:
        dt, delta = cal.true_solar_time(dt, args.lng)
        dt = dt.replace(microsecond=0)

    data = bazi.analyze(dt, gender=gender, late_zi=args.late_zi, name=args.name)
    data["meta"]["solar"] = original.strftime("%Y-%m-%d %H:%M")
    data["meta"]["input_solar"] = original.strftime("%Y-%m-%d %H:%M")
    if args.lng is not None:
        data["meta"]["true_solar"] = {
            "longitude": args.lng,
            "corrected": dt.strftime("%Y-%m-%d %H:%M"),
            "offset_minutes": round(delta, 1),
        }
    if note:
        data["meta"]["calendar_note"] = note
    data["meta"]["version"] = VERSION
    if args.year:
        data["meta"]["ref_year"] = args.year
        from core import liuyun
        data["liuyue"] = liuyun.liuyue(args.year)

    _emit(render.bazi(data), args, data)


def cmd_gua(args):
    mode = args.mode
    if not mode:
        if args.numbers:
            mode = "number"
        elif args.words or args.strokes:
            mode = "text"
        elif args.seed is not None:
            mode = "random"          # 只给 --seed 就是想复现随机卦，不必再写 --mode
        else:
            mode = "time"

    if args.dong is not None and not (1 <= args.dong <= 6):
        raise ArgError("动爻只能是 1-6")
    if args.dong is not None and mode != "number":
        # 其它方式的动爻由卦象/时间决定，给了也用不上，必须明确报错而不是静默忽略
        raise ArgError("--dong 只能配合 -n 数字起卦使用（当前方式：%s）" % mode)
    if args.seed is not None and mode != "random":
        raise ArgError("--seed 只能配合 --mode random 使用（当前方式：%s）" % mode)

    try:
        if mode == "time":
            if args.date:
                d = parse_date(args.date)
                hh, mm = parse_time(args.time) if args.time else (datetime.now().hour, datetime.now().minute)
                dt = datetime(d.year, d.month, d.day, hh, mm)
            elif args.time:
                hh, mm = parse_time(args.time)
                today = datetime.now().date()
                dt = datetime(today.year, today.month, today.day, hh, mm)
            else:
                dt = datetime.now().replace(second=0, microsecond=0)
            raw = meihua.from_time(dt)

        elif mode == "number":
            if not args.numbers:
                raise ArgError("数字起卦需要 -n，例如 -n 3,7 或 -n 10,6,8")
            nums = [x.strip() for x in str(args.numbers).replace("，", ",").split(",") if x.strip()]
            if not nums:
                raise ArgError("数字列表为空")
            try:
                nums = [int(x) for x in nums]
            except ValueError:
                raise ArgError("数字只能是整数：%s" % args.numbers)
            raw = meihua.from_numbers(nums, args.dong)

        elif mode == "text":
            if not args.words and not args.strokes:
                raise ArgError("文字起卦需要 -w 文本 或 --strokes 笔画数")
            strokes = None
            if args.strokes:
                parts = [x.strip() for x in str(args.strokes).replace("，", ",").split(",") if x.strip()]
                try:
                    strokes = [int(x) for x in parts]
                except ValueError:
                    raise ArgError("笔画数只能是整数：%s" % args.strokes)
            dt = None
            if args.date or args.time:
                d = parse_date(args.date) if args.date else datetime.now().date()
                hh, mm = parse_time(args.time) if args.time else (datetime.now().hour, datetime.now().minute)
                dt = datetime(d.year, d.month, d.day, hh, mm)
            raw = meihua.from_text(args.words, strokes=strokes, dt=dt)

        elif mode == "random":
            raw = meihua.from_random(seed=args.seed)

        else:
            raise ArgError("未知起卦方式：%s" % mode)
    except ArgError:
        raise
    except ValueError as e:
        # 起卦函数的入参校验失败属于参数错误，不是运行失败
        raise ArgError(str(e))

    data = meihua.cast(raw)
    data["version"] = VERSION
    _emit(render.gua(data), args, data)


def cmd_cha(args):
    name = (args.gua or "").strip()
    if not name:
        raise ArgError("需要 -g 指定卦名，例如 -g 泰 或 -g 地天泰")
    item = gua64.by_name(name)
    if not item:
        raise ArgError("卦库里没有「%s」。可用卦名：乾、坤、泰、否、既济…（64 卦名或全名）" % name)
    if args.yao is not None and not (1 <= args.yao <= 6):
        raise ArgError("爻位只能是 1-6")

    data = {
        "id": item["id"], "name": item["name"], "full": item["full"],
        "upper": item["upper"], "lower": item["lower"],
        "upper_wuxing": item["upper_wuxing"], "lower_wuxing": item["lower_wuxing"],
        "palace": item["palace"], "palace_wuxing": item["palace_wuxing"],
        "shi": item["shi"], "ying": item["ying"], "bits": item["bits"],
        "guaci": item["guaci"], "xiang": item["xiang"],
        "yaoci": item["yaoci"], "yong": item["yong"],
        "highlight": args.yao,
        "highlight_text": item["yaoci"][args.yao - 1] if args.yao else None,
        "version": VERSION,
    }
    _emit(render.cha(item, args.yao), args, data)


def cmd_ziwei(args):
    gender = gender_cn(args.gender)
    if not gender:
        raise ArgError("性别只能是 male/female 或 男/女")
    check_leap(args)

    hh, mm = parse_time(args.time)
    note = None
    if args.calendar == "lunar":
        ly, lm, ld = parse_lunar_date(args.date)
        try:
            d = cal.lunar_to_solar(ly, lm, ld, args.leap)
        except cal.CalendarError as e:
            raise ArgError(str(e))
        note = "农历 %d 年%s%d 月 %d 日" % (ly, "闰" if args.leap else "", lm, ld)
    else:
        d = parse_date(args.date)

    dt = datetime(d.year, d.month, d.day, hh, mm)
    if args.lng is not None:
        dt, _ = cal.true_solar_time(dt, args.lng)
        dt = dt.replace(microsecond=0)

    data = ziwei.chart(dt, gender)
    data["meta"]["version"] = VERSION
    if note:
        data["meta"]["calendar_note"] = note
    _emit(render.ziwei(data), args, data)


def cmd_apt(args):
    """
    学科/领域倾向定断：把「本命 + 时间窗 + 领域列表」算成唯一排序。
    与 decide 的区别：decide 是单日单选，apt 是十几年多领域排序。
    """
    from core import subject

    gender = gender_cn(args.gender)
    if not gender:
        raise ArgError("性别只能是 male/female 或 男/女")
    check_leap(args)

    if args.calendar == "lunar":
        ly, lm, ld = parse_lunar_date(args.birth)
        try:
            birth = cal.lunar_to_solar(ly, lm, ld, args.leap)
        except cal.CalendarError as e:
            raise ArgError(str(e))
    else:
        birth = parse_date(args.birth)

    birth_time = None
    hh, mm = 0, 0
    if args.birth_time:
        hh, mm = parse_time(args.birth_time)
        birth_time = datetime(2000, 1, 1, hh, mm).time()

    birth_dt = datetime(birth.year, birth.month, birth.day, hh, mm)
    if args.lng is not None:
        birth_dt, _ = cal.true_solar_time(birth_dt, args.lng)
        birth_dt = birth_dt.replace(microsecond=0)

    domains = [x for x in (args.options or []) if str(x).strip()]
    if not domains:
        raise ArgError("需要 -o 给出领域，可重复：-o 信息 -o 英语 -o 化学")

    if args.span <= 0 or args.span > 60:
        raise ArgError("--span 需在 1-60 之间")

    data = subject.analyze(birth_dt, gender=gender, domains=domains,
                           span=args.span, birth_time=birth_time,
                           step=args.step, late_zi=args.late_zi,
                           stages=not args.no_stages)
    data["version"] = VERSION
    _emit(render.subject(data), args, data)


def cmd_decide(args):
    """
    定断：把「本命 + 目标日 + 选项」算成唯一排序。
    这是给"多模型答案不一致"准备的入口——排序不再由模型决定。
    """
    gender = gender_cn(args.gender)
    if not gender:
        raise ArgError("性别只能是 male/female 或 男/女")

    birth = parse_date(args.birth)
    target = parse_date(args.target)
    bhh, bmm = parse_time(args.birth_time) if args.birth_time else (0, 0)
    thh, tmm = parse_time(args.target_time) if args.target_time else (0, 0)

    options = [x for x in (args.options or []) if str(x).strip()]
    if not options:
        raise ArgError("需要 -o 给出选项，可重复：-o 选项一 -o 选项二")

    birth_dt = datetime(birth.year, birth.month, birth.day, bhh, bmm)
    target_dt = datetime(target.year, target.month, target.day, thh, tmm)

    data = judge.verdict(birth_dt, gender, target_dt, options,
                         ask=args.ask, late_zi=args.late_zi)
    data["version"] = VERSION
    data["meta"]["birth_time_known"] = bool(args.birth_time)
    data["meta"]["target_time_known"] = bool(args.target_time)
    if not args.birth_time:
        data["meta"]["birth_time_note"] = "本命时辰未给，按 00:00 子时计，结论强度已下调"
    if not args.target_time:
        data["meta"]["target_time_note"] = "事发时辰未给，按 00:00 子时计，日柱不受影响"

    _emit(render.decide(data), args, data)


def cmd_scan(args):
    """稳定性扫描：时辰不明时穷举，看结论是否恒定。"""
    gender = gender_cn(args.gender)
    if not gender:
        raise ArgError("性别只能是 male/female 或 男/女")

    birth = parse_date(args.birth)
    target = parse_date(args.target)
    options = [x for x in (args.options or []) if str(x).strip()]
    if not options:
        raise ArgError("需要 -o 给出选项，可重复：-o 选项一 -o 选项二")

    birth_time = None
    if args.birth_time:
        bhh, bmm = parse_time(args.birth_time)
        birth_time = datetime(2000, 1, 1, bhh, bmm).time()
    target_time = None
    if args.target_time:
        thh, tmm = parse_time(args.target_time)
        target_time = datetime(2000, 1, 1, thh, tmm).time()

    data = judge.sweep(birth, gender, target, options, ask=args.ask,
                       late_zi=args.late_zi, birth_time=birth_time,
                       target_time=target_time)

    idx = data.get("stable_index")
    data["stable_text"] = options[idx - 1] if idx and idx <= len(options) else None
    data["options"] = options
    data["version"] = VERSION
    _emit(render.scan(data), args, data)


def cmd_liuyao(args):
    values = None
    if args.yao:
        try:
            values = liuyao.parse_yao(args.yao)
        except ValueError as e:
            raise ArgError(str(e))

    if args.date or args.time:
        d = parse_date(args.date) if args.date else datetime.now().date()
        hh, mm = parse_time(args.time) if args.time else (datetime.now().hour, datetime.now().minute)
        dt = datetime(d.year, d.month, d.day, hh, mm)
    else:
        dt = datetime.now().replace(second=0, microsecond=0)

    data = liuyao.cast(values=values, seed=args.seed, dt=dt)
    data["version"] = VERSION
    _emit(render.liuyao(data), args, data)


def cmd_list(args):
    items = gua64.all_gua()
    lines = ["六十四卦总表（按通行本卦序）", ""]
    for item in items:
        lines.append("%2d  %-6s %-6s %s宫%s  世%d应%d"
                     % (item["id"], item["full"], item["name"],
                        item["palace"], item["palace_wuxing"], item["shi"], item["ying"]))
    payload = [{"id": i["id"], "full": i["full"], "name": i["name"],
                "palace": i["palace"], "shi": i["shi"], "ying": i["ying"]} for i in items]
    _emit("\n".join(lines), args, payload)


def cmd_selfcheck(args):
    from self_test import run_all
    ok, report, items = run_all(verbose=not args.quiet, return_items=True)
    if getattr(args, "json", False):
        passed = sum(1 for x in items if x["ok"])
        _emit("", args, {
            "ok": ok,
            "passed": passed,
            "total": len(items),
            "failed": [x for x in items if not x["ok"]],
            "items": items,
            "version": VERSION,
        })
    else:
        print(report)
    if not ok:
        sys.exit(1)


# ---------------------------------------------------------------- 输出

def _emit(text, args, payload):
    """
    --json 一律以 UTF-8 字节写出，不跟终端代码页走。
    这样无论在 GBK 控制台、PowerShell 还是管道里，拿到的都是同一段 UTF-8，
    既不会因编码转换丢字，也保证同一输入逐字节一致。
    人读版仍走 print()，由终端自己决定编码（个别框线字符可能显示为 ?）。
    """
    if not getattr(args, "json", False):
        print(text)
        return

    body = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    raw = body.encode("utf-8")
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is not None:
        sys.stdout.flush()
        buffer.write(raw)
        buffer.flush()
    else:
        sys.stdout.write(body)


# ---------------------------------------------------------------- 入口

def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="命理占卜：八字排盘、梅花易数起卦、六十四卦查询（面向 Agent 使用）",
        epilog="示例：python main.py bazi -d 1990-05-20 -t 14:30 -g male",
    )
    parser.add_argument("--version", action="version", version="命理占卜 " + VERSION)
    sub = parser.add_subparsers(
        dest="cmd",
        metavar="{bazi,gua,cha,liuyao,ziwei,decide,scan,apt,list,selfcheck}")

    p = sub.add_parser("bazi", help="八字排盘")
    p.add_argument("-d", "--date", required=True, help="生日，公历 1990-05-20；农历配 -c lunar")
    p.add_argument("-t", "--time", default="00:00", help="出生时间 HH:MM，默认 00:00")
    p.add_argument("-g", "--gender", default="male", help="male/female 或 男/女")
    p.add_argument("-c", "--calendar", choices=["solar", "lunar"], default="solar", help="输入历法，默认公历")
    p.add_argument("--leap", action="store_true", help="农历闰月（仅 -c lunar 时有效）")
    p.add_argument("--lng", type=float, help="出生地经度，如 116.4，给了才做真太阳时校正")
    p.add_argument("--late-zi", choices=["next", "keep"], default="next", help="晚子时 23 点后是否算次日")
    p.add_argument("-n", "--name", help="姓名，仅用于输出标注")
    p.add_argument("--year", type=int, help="参考流年（如 2026），用于标注所处大运与流年")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    p.set_defaults(func=cmd_bazi)

    p = sub.add_parser("gua", help="梅花易数起卦")
    p.add_argument("--mode", choices=["time", "number", "text", "random"], help="起卦方式，默认自动判断")
    p.add_argument("-n", "--numbers", help="数字起卦：3,7 或 10,6,8")
    p.add_argument("--dong", type=int, help="指定动爻 1-6，覆盖自动计算；仅 number 模式可用")
    p.add_argument("-w", "--words", help="文字起卦的文本")
    p.add_argument("--strokes", help="文字起卦的笔画数，如 8,12")
    p.add_argument("--seed", type=int, help="随机起卦的种子，同种子必得同一卦；仅 random 模式可用")
    p.add_argument("-d", "--date", help="起卦日期，默认今天")
    p.add_argument("-t", "--time", help="起卦时间 HH:MM，默认此刻")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    p.set_defaults(func=cmd_gua)

    p = sub.add_parser("cha", help="查卦（卦辞、爻辞、宫位、世应）")
    p.add_argument("-g", "--gua", required=True, help="卦名，如 泰 或 地天泰")
    p.add_argument("-y", "--yao", type=int, help="高亮某一爻 1-6")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    p.set_defaults(func=cmd_cha)

    p = sub.add_parser("ziwei", help="紫微斗数排盘")
    p.add_argument("-d", "--date", required=True, help="生日，公历 1990-05-20")
    p.add_argument("-t", "--time", default="00:00", help="出生时间 HH:MM，默认 00:00")
    p.add_argument("-g", "--gender", default="male", help="male/female 或 男/女")
    p.add_argument("-c", "--calendar", choices=["solar", "lunar"], default="solar",
                   help="输入历法，默认公历")
    p.add_argument("--leap", action="store_true", help="农历闰月（仅 -c lunar 时有效）")
    p.add_argument("--lng", type=float, help="出生地经度，给了才做真太阳时校正")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    p.set_defaults(func=cmd_ziwei)

    p = sub.add_parser("apt", help="学科/领域倾向定断：本命+时间窗+领域列表 → 唯一排序")
    p.add_argument("--birth", required=True, help="出生日期，公历 2012-03-29")
    p.add_argument("--birth-time", help="出生时间 HH:MM，不给则扫 12 档时辰取平均")
    p.add_argument("-g", "--gender", default="male", help="male/female 或 男/女")
    p.add_argument("-o", "--options", action="append", required=True,
                   help="领域名，可重复：-o 信息 -o 英语 -o 化学")
    p.add_argument("--span", type=int, default=16, help="时间窗上限（岁），默认 16")
    p.add_argument("--step", type=int, default=7, help="采样间隔（天），默认 7")
    p.add_argument("-c", "--calendar", choices=["solar", "lunar"], default="solar",
                   help="输入历法，默认公历")
    p.add_argument("--leap", action="store_true", help="农历闰月（仅 -c lunar 时有效）")
    p.add_argument("--lng", type=float, help="出生地经度，如 116.4")
    p.add_argument("--no-stages", action="store_true", help="跳过分段统计，跑得更快")
    p.add_argument("--late-zi", choices=["next", "keep"], default="next")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    p.set_defaults(func=cmd_apt)

    p = sub.add_parser("decide", help="定断：本命+目标日+选项 → 唯一排序（多模型一致性）")
    p.add_argument("--birth", required=True, help="出生日期，公历 2012-03-29")
    p.add_argument("--birth-time", help="出生时间 HH:MM，不给按 00:00")
    p.add_argument("--target", required=True, help="事发日期，公历 2026-11-06")
    p.add_argument("--target-time", help="事发时间 HH:MM，不给按 00:00")
    p.add_argument("-g", "--gender", default="male", help="male/female 或 男/女")
    p.add_argument("-o", "--options", action="append", required=True,
                   help="选项，可重复：-o 选项一 -o 选项二")
    p.add_argument("--ask", help="所问之事，作弱先验")
    p.add_argument("--late-zi", choices=["next", "keep"], default="next")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    p.set_defaults(func=cmd_decide)

    p = sub.add_parser("scan", help="稳定性扫描：时辰不明时穷举，看结论是否恒定")
    p.add_argument("--birth", required=True, help="出生日期，公历 2012-03-29")
    p.add_argument("--birth-time", help="已知出生时间 HH:MM，给了就不扫本命时辰")
    p.add_argument("--target", required=True, help="事发日期，公历 2026-11-06")
    p.add_argument("--target-time", help="已知事发时间 HH:MM，给了就不扫事发时辰")
    p.add_argument("-g", "--gender", default="male", help="male/female 或 男/女")
    p.add_argument("-o", "--options", action="append", required=True,
                   help="选项，可重复：-o 选项一 -o 选项二")
    p.add_argument("--ask", help="所问之事，作弱先验")
    p.add_argument("--late-zi", choices=["next", "keep"], default="next")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("liuyao", help="六爻纳甲起卦装卦")
    p.add_argument("-y", "--yao", help="手动六爻值，如 789789（6/7/8/9）")
    p.add_argument("--seed", type=int, help="摇卦种子，同种子同一卦")
    p.add_argument("-d", "--date", help="起卦日期，默认今天")
    p.add_argument("-t", "--time", help="起卦时间 HH:MM，默认此刻")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    p.set_defaults(func=cmd_liuyao)

    p = sub.add_parser("list", help="列出六十四卦")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("selfcheck", help="自检：历法、卦库、确定性")
    p.add_argument("-q", "--quiet", action="store_true", help="只显示失败项")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    p.set_defaults(func=cmd_selfcheck)

    return parser


def main():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(errors="replace")
        except Exception:
            pass

    parser = build_parser()
    args = parser.parse_args()
    if not getattr(args, "func", None):
        parser.print_help(sys.stderr)
        sys.stderr.write(
            "\n参数错误：必须指定子命令 "
            "bazi / gua / cha / liuyao / ziwei / decide / scan / apt / list / selfcheck\n")
        sys.exit(2)

    try:
        args.func(args)
    except ArgError as e:
        sys.stderr.write("参数错误：%s\n" % e)
        sys.stderr.write("用 python main.py %s --help 查看用法\n" % (args.cmd or ""))
        sys.exit(2)
    except cal.CalendarError as e:
        sys.stderr.write("历法错误：%s\n" % e)
        sys.exit(1)
    except ValueError as e:
        sys.stderr.write("运行失败：%s\n" % e)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.stderr.write("已取消\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
