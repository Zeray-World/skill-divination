# -*- coding: utf-8 -*-
"""一键修复并隔离自检 skill-divination 的两个问题：

37【中】bazi / ziwei / apt 传农历 `-c lunar -d 2024-02-30` 时，先用公历 datetime 校验，
        农历合法的二月三十因公历无 2 月 30 日而被拒（退出码 2）。
50【一般】ziwei 农历输入时 calendar_note 在 `d = lunar_to_solar(...)` 覆盖后才拼接，
        把公历日期标成“农历 2024 年2 月 10 日”，与 meta.lunar 矛盾。

修复：新增 parse_lunar_date() 只解析年月元组与基本范围（月 1-12、日 1-30），
实际天数/闰月交给 lunar_to_solar 的农历表校验；ziwei 备注用原始农历 ly/lm/ld。

用法：python 一键修复.py
幂等：已修复则跳过修改直接自检。自检通过子进程 CLI 运行，不写 __pycache__。
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
PY_REL = "main.py"

REPLACEMENTS = [
    (
        '''def parse_time(text):''',
        '''def parse_lunar_date(text):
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


def parse_time(text):''',
    ),
    (
        '''    d = parse_date(args.date)
    hh, mm = parse_time(args.time)

    note = None
    if args.calendar == "lunar":
        ly, lm, ld = d.year, d.month, d.day
        try:
            d = cal.lunar_to_solar(ly, lm, ld, args.leap)
        except cal.CalendarError as e:
            raise ArgError(str(e))
        note = "农历 %d 年%s%d 月 %d 日 转公历 %s" % (
            ly, "闰" if args.leap else "", lm, ld, d.isoformat())''',
        '''    hh, mm = parse_time(args.time)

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
        d = parse_date(args.date)''',
    ),
    (
        '''    d = parse_date(args.date)
    hh, mm = parse_time(args.time)
    note = None
    if args.calendar == "lunar":
        try:
            d = cal.lunar_to_solar(d.year, d.month, d.day, args.leap)
        except cal.CalendarError as e:
            raise ArgError(str(e))
        note = "农历 %d 年%s%d 月 %d 日" % (d.year, "闰" if args.leap else "", d.month, d.day)''',
        '''    hh, mm = parse_time(args.time)
    note = None
    if args.calendar == "lunar":
        ly, lm, ld = parse_lunar_date(args.date)
        try:
            d = cal.lunar_to_solar(ly, lm, ld, args.leap)
        except cal.CalendarError as e:
            raise ArgError(str(e))
        note = "农历 %d 年%s%d 月 %d 日" % (ly, "闰" if args.leap else "", lm, ld)
    else:
        d = parse_date(args.date)''',
    ),
    (
        '''    birth = parse_date(args.birth)
    if args.calendar == "lunar":
        try:
            birth = cal.lunar_to_solar(birth.year, birth.month, birth.day, args.leap)
        except cal.CalendarError as e:
            raise ArgError(str(e))''',
        '''    if args.calendar == "lunar":
        ly, lm, ld = parse_lunar_date(args.birth)
        try:
            birth = cal.lunar_to_solar(ly, lm, ld, args.leap)
        except cal.CalendarError as e:
            raise ArgError(str(e))
    else:
        birth = parse_date(args.birth)''',
    ),
]


def apply_patches():
    path = os.path.join(BASE, PY_REL)
    raw = open(path, "rb").read()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8").replace("\r\n", "\n")
    for old, new in REPLACEMENTS:
        if new in text:
            continue
        if text.count(old) != 1:
            raise RuntimeError("main.py 片段匹配数不是 1（实际 %d）：\n%s" % (text.count(old), old[:90]))
        text = text.replace(old, new)
    assert "def parse_lunar_date(text):" in text
    out = text.replace("\n", "\r\n") if crlf else text
    data = out.encode("utf-8")
    if data != raw:
        with open(path, "wb") as f:
            f.write(data)
        print("[已修补] main.py")
    else:
        print("[跳过] main.py 已包含修复")


def selftest():
    main_py = os.path.join(BASE, PY_REL)
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    with tempfile.TemporaryDirectory(prefix="divination_cli_") as td:
        def run(*args):
            return subprocess.run(
                [sys.executable, "-B", main_py] + list(args),
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                cwd=td, env=env, timeout=60,
            )

        # 37：农历二月三十在三个命令下全部成功且公历为 2024-04-08
        r1 = run("bazi", "-c", "lunar", "-d", "2024-02-30", "--json")
        assert r1.returncode == 0, "bazi 农历二月三十失败: %s" % r1.stderr
        m1 = json.loads(r1.stdout)["meta"]
        assert m1["solar"].startswith("2024-04-08") and "2 月 30 日" in m1["calendar_note"], m1

        r2 = run("ziwei", "-c", "lunar", "-d", "2024-02-30", "--json")
        assert r2.returncode == 0, "ziwei 农历二月三十失败: %s" % r2.stderr
        m2 = json.loads(r2.stdout)["meta"]
        assert m2["solar"].startswith("2024-04-08"), m2

        r3 = run("apt", "-c", "lunar", "--birth", "2024-02-30", "-o", "数学", "--json")
        assert r3.returncode == 0, "apt 农历二月三十失败: %s\n%s" % (r3.stderr, r3.stdout)
        print("[自检通过] 37 bazi / ziwei / apt 均接受农历 2024-02-30 并转为公历 2024-04-08")

        # 50：ziwei calendar_note 用原始农历而非换算后的公历
        r4 = run("ziwei", "-c", "lunar", "-d", "2024-01-01", "--json")
        assert r4.returncode == 0
        m4 = json.loads(r4.stdout)["meta"]
        assert m4["solar"].startswith("2024-02-10"), m4
        assert m4["lunar"] == "二〇二四年正月初一", m4
        assert "1 月 1 日" in m4["calendar_note"] and "2 月 10 日" not in m4["calendar_note"], m4["calendar_note"]
        print("[自检通过] 50 ziwei calendar_note 与 meta.lunar 一致：%s" % m4["calendar_note"])

        # 回归：非法农历日/闰月仍报错 2，公历 2024-02-30 在默认公历模式下仍报错 2
        assert run("bazi", "-c", "lunar", "-d", "2024-02-31").returncode == 2
        assert run("bazi", "-c", "lunar", "-d", "2024-02-30", "--leap").returncode == 2
        assert run("bazi", "-d", "2024-02-30").returncode == 2
        assert not os.path.isdir(os.path.join(BASE, "__pycache__")), "测试产生了 __pycache__"
        print("[自检通过] 非法农历日期与公历非法日期仍返回退出码 2，且不产生 __pycache__")


def main():
    apply_patches()
    selftest()
    print("\n全部修复与隔离自检已完成。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        print("\n修复或自检失败: %s" % e)
        sys.exit(1)
