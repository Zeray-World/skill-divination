# -*- coding: utf-8 -*-
"""
历法核心：公历/农历互转、节气、干支、真太阳时、旬空、纳音

设计原则：
    1. 运行期零第三方依赖，只读 data/jieqi.json 与 data/lunar.json（由 tools/build_data.py 生成）
    2. 所有函数输入输出都用标准 datetime.date / datetime.datetime，不做自定义容器
    3. 任何超出 1900-2100 的日期直接报 CalendarError，绝不静默给近似值
    4. 同一输入必得同一输出，无随机、无当前时间参与（除显式调用 now() 的场景）
"""

import json
import os
from datetime import date, datetime, timedelta

# ---------------------------------------------------------------- 基础常量

GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"
GAN_WUXING = ["木", "木", "火", "火", "土", "土", "金", "金", "水", "水"]
ZHI_WUXING = ["水", "土", "木", "木", "土", "火", "火", "土", "金", "金", "土", "水"]
SHENGXIAO = ["鼠", "牛", "虎", "兔", "龙", "蛇", "马", "羊", "猴", "鸡", "狗", "猪"]

# 地支藏干，按 本气、中气、余气 顺序
ZHI_CANGGAN = {
    "子": ["癸"],
    "丑": ["己", "癸", "辛"],
    "寅": ["甲", "丙", "戊"],
    "卯": ["乙"],
    "辰": ["戊", "乙", "癸"],
    "巳": ["丙", "庚", "戊"],
    "午": ["丁", "己"],
    "未": ["己", "丁", "乙"],
    "申": ["庚", "壬", "戊"],
    "酉": ["辛"],
    "戌": ["戊", "辛", "丁"],
    "亥": ["壬", "甲"],
}

# 24 节气（公历年内顺序，与 data/jieqi.json 的存储顺序一致）
JIEQI_ORDER = [
    "小寒", "大寒", "立春", "雨水", "惊蛰", "春分",
    "清明", "谷雨", "立夏", "小满", "芒种", "夏至",
    "小暑", "大暑", "立秋", "处暑", "白露", "秋分",
    "寒露", "霜降", "立冬", "小雪", "大雪", "冬至",
]

# 12 个"节"（换月分界）与对应月支：节气名 -> 月支
JIE_TO_ZHI = {
    "立春": "寅", "惊蛰": "卯", "清明": "辰", "立夏": "巳",
    "芒种": "午", "小暑": "未", "立秋": "申", "白露": "酉",
    "寒露": "戌", "立冬": "亥", "大雪": "子", "小寒": "丑",
}

# 纳音，六十甲子顺序
NAYIN = [
    "海中金", "炉中火", "大林木", "路旁土", "剑锋金", "山头火",
    "涧下水", "城头土", "白蜡金", "杨柳木", "泉中水", "屋上土",
    "霹雳火", "松柏木", "长流水", "沙中金", "山下火", "平地木",
    "壁上土", "金箔金", "覆灯火", "天河水", "大驿土", "钗钏金",
    "桑柘木", "大溪水", "沙中土", "天上火", "石榴木", "大海水",
]

MIN_YEAR, MAX_YEAR = 1900, 2100
_DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


class CalendarError(ValueError):
    """日期越界或数据缺失"""


# ---------------------------------------------------------------- 数据加载

_cache = {}


def _load(name):
    if name in _cache:
        return _cache[name]
    path = os.path.join(_DATA_DIR, name)
    if not os.path.isfile(path):
        raise CalendarError("缺少数据文件 %s，请先运行：python tools/build_data.py" % path)
    with open(path, "r", encoding="utf-8") as f:
        _cache[name] = json.load(f)
    return _cache[name]


def data_range():
    meta = _load("jieqi.json")["meta"]
    return meta["range"][0], meta["range"][1]


def _check_year(year):
    if not (MIN_YEAR <= year <= MAX_YEAR):
        raise CalendarError("仅支持 %d-%d 年，收到 %d" % (MIN_YEAR, MAX_YEAR, year))


# ---------------------------------------------------------------- 节气

def jieqi_of_year(year):
    """返回 [(节气名, datetime), ...] 共 24 条。"""
    _check_year(year)
    raw = _load("jieqi.json")["years"][str(year)]
    out = []
    for name, text in zip(JIEQI_ORDER, raw):
        month, rest = text.split("-")
        day, hm = rest.split(" ")
        hour, minute = hm.split(":")
        out.append((name, datetime(year, int(month), int(day), int(hour), int(minute))))
    return out


def jieqi_table(year):
    return dict(jieqi_of_year(year))


def surrounding_jie(dt, direction):
    """
    找 dt 之前(-1) 或之后(+1) 最近的"节"（换月分界，非中气）。
    返回 (节气名, datetime)。跨年时自动查相邻年份。
    """
    _check_year(dt.year)
    pool = []
    for y in {dt.year - 1, dt.year, dt.year + 1}:
        if MIN_YEAR <= y <= MAX_YEAR:
            pool.extend(jieqi_of_year(y))
    pool = [(n, t) for n, t in pool if n in JIE_TO_ZHI]
    pool.sort(key=lambda x: x[1])

    if direction > 0:
        for name, t in pool:
            if t > dt:
                return name, t
    else:
        for name, t in reversed(pool):
            if t <= dt:
                return name, t
    raise CalendarError("找不到 %s 前后的节气" % dt)


def month_zhi_of(dt):
    """以节为界取月支。"""
    name, _ = surrounding_jie(dt, -1)
    return JIE_TO_ZHI[name]


# ---------------------------------------------------------------- 干支

def year_ganzhi(year):
    """
    年干支（不含立春判定，纯年份换算）。
    只做六十甲子循环，不需要节气数据，因此允许超出 1900-2100
    （大运、流年外推时会用到 2100 年以后）。
    """
    return GAN[(year - 4) % 10] + ZHI[(year - 4) % 12]


def ganzhi_year_of(dt):
    """八字用年柱：以立春为界，立春前算上一年。"""
    _check_year(dt.year)
    lichun = jieqi_table(dt.year)["立春"]
    return year_ganzhi(dt.year if dt >= lichun else dt.year - 1)


def ganzhi_month_of(dt):
    """月柱：月支由节定，月干用五虎遁（以年干起）。"""
    zhi = month_zhi_of(dt)
    year_gan = GAN.index(ganzhi_year_of(dt)[0])
    offset = (ZHI.index(zhi) - ZHI.index("寅")) % 12  # 寅月为 0
    gan_idx = (year_gan * 2 + 2 + offset) % 10
    return GAN[gan_idx] + zhi


def ganzhi_day(d):
    """日柱：以 2024-01-01 为甲子日锚点，纯日期算术，无歧义。"""
    if isinstance(d, datetime):
        d = d.date()
    _check_year(d.year)
    anchor = date(2024, 1, 1)  # 甲子日
    idx = (d.toordinal() - anchor.toordinal()) % 60
    return GAN[idx % 10] + ZHI[idx % 12]


def ganzhi_hour(dt, day_gan=None, late_zi="next"):
    """
    时柱：五鼠遁。
    late_zi="next" 时，23:00-24:00 的日柱已按次日算，调用方需传入次日的日干。
    """
    zhi_idx = ((dt.hour + 1) // 2) % 12  # 23,0 -> 子(0); 1,2 -> 丑(1) ...
    if day_gan is None:
        day_gan = ganzhi_day(dt)[0]
    gan_idx = (GAN.index(day_gan) * 2 + zhi_idx) % 10
    return GAN[gan_idx] + ZHI[zhi_idx]


def day_ganzhi_for_bazi(dt, late_zi="next"):
    """
    八字日柱：处理晚子时。
    late_zi="next"  23:00 起算次日（主流排盘软件默认）
    late_zi="keep"  23:00 仍算当天（部分流派）
    """
    d = dt.date()
    if late_zi == "next" and dt.hour >= 23:
        d = d + timedelta(days=1)
    return ganzhi_day(d)


def xun_kong(day_ganzhi):
    """旬空（空亡）两支。"""
    gan_idx = GAN.index(day_ganzhi[0])
    zhi_idx = ZHI.index(day_ganzhi[1])
    a = (zhi_idx - gan_idx + 10) % 12
    return ZHI[a] + ZHI[(a + 1) % 12]


def nayin(ganzhi):
    idx = _ganzhi_index(ganzhi)
    return NAYIN[idx // 2]


def _ganzhi_index(ganzhi):
    g, z = GAN.index(ganzhi[0]), ZHI.index(ganzhi[1])
    for i in range(60):
        if i % 10 == g and i % 12 == z:
            return i
    raise CalendarError("非法干支：%s" % ganzhi)


def ganzhi_add(ganzhi, n):
    return _from_index((_ganzhi_index(ganzhi) + n) % 60)


def _from_index(i):
    return GAN[i % 10] + ZHI[i % 12]


# ---------------------------------------------------------------- 公历 / 农历

def solar_to_lunar(d):
    """公历 -> (农历年, 月, 日, 是否闰月)。"""
    if isinstance(d, datetime):
        d = d.date()
    _check_year(d.year)
    lunar_years = _load("lunar.json")["years"]

    year = d.year
    if date.fromisoformat(lunar_years[str(year)]["zheng"]) > d:
        year -= 1
    if str(year) not in lunar_years:
        raise CalendarError("农历数据不含 %d 年" % year)

    start = date.fromisoformat(lunar_years[str(year)]["zheng"])
    offset = (d - start).days
    if offset < 0:
        raise CalendarError("%s 早于农历 %d 年正月初一" % (d, year))

    for month, is_leap, days in lunar_years[str(year)]["months"]:
        if offset < days:
            return year, month, offset + 1, bool(is_leap)
        offset -= days
    raise CalendarError("%s 超出农历 %d 年范围" % (d, year))


def lunar_to_solar(year, month, day, is_leap=False):
    """农历 -> 公历 date。闰月需显式 is_leap=True。"""
    _check_year(year)
    years = _load("lunar.json")["years"]
    if str(year) not in years:
        raise CalendarError("农历数据不含 %d 年" % year)

    info = years[str(year)]
    offset = 0
    found = False
    for m, leap, days in info["months"]:
        if m == month and bool(leap) == is_leap:
            found = True
            if day < 1 or day > days:
                raise CalendarError("农历 %d 年%s%d 月只有 %d 天，收到 %d"
                                    % (year, "闰" if is_leap else "", month, days, day))
            offset += day - 1
            break
        offset += days
    if not found:
        raise CalendarError("农历 %d 年没有%s %d 月" % (year, "闰" if is_leap else "", month))

    return date.fromisoformat(info["zheng"]) + timedelta(days=offset)


def lunar_text(year, month, day, is_leap=False):
    """农历中文表述，如 二〇二四年 闰二月初三。"""
    digits = "〇一二三四五六七八九"
    nian = "".join(digits[int(c)] for c in str(year))
    months = ["正", "二", "三", "四", "五", "六", "七", "八", "九", "十", "冬", "腊"]
    mtext = ("闰" if is_leap else "") + months[month - 1] + "月"
    if day <= 10:
        dtext = "初" + digits[day] if day < 10 else "初十"
    elif day < 20:
        dtext = "十" + digits[day - 10]
    elif day == 20:
        dtext = "二十"
    elif day < 30:
        dtext = "廿" + digits[day - 20]
    else:
        dtext = "三十"
    return "%s年%s%s" % (nian, mtext, dtext)


# ---------------------------------------------------------------- 真太阳时

def equation_of_time(d):
    """
    均时差（分钟），近似公式，误差 < 30 秒，足够命理用。
    """
    n = d.timetuple().tm_yday
    b = 2 * 3.141592653589793 * (n - 81) / 364.0
    return 9.87 * _sin(2 * b) - 7.53 * _cos(b) - 1.5 * _sin(b)


def _sin(x):
    import math
    return math.sin(x)


def _cos(x):
    import math
    return math.cos(x)


def true_solar_time(dt, longitude):
    """
    北京时间 -> 真太阳时。
    longitude: 出生地经度（东经为正），如北京 116.4
    """
    delta = (longitude - 120.0) * 4.0 + equation_of_time(dt.date())
    return dt + timedelta(minutes=delta), delta


# ---------------------------------------------------------------- 小工具

def wuxing_of(ganzhi):
    """干支 -> (天干五行, 地支五行)"""
    return GAN_WUXING[GAN.index(ganzhi[0])], ZHI_WUXING[ZHI.index(ganzhi[1])]


def now():
    return datetime.now().replace(microsecond=0)
