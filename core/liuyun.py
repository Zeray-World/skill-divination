# -*- coding: utf-8 -*-
"""
流月、流日、小运

流月：以流年干起五虎遁，寅月为正月，对应十二个"节"
流日：给定公历年月，列出当月每天的日干支
小运：起运之前每年一柱，从时柱起，顺逆同大运

全部为确定计算，无随机。
"""

from datetime import date as _date
import calendar as _pycal

from . import calendar as cal

JIE_OF_MONTH = ["立春", "惊蛰", "清明", "立夏", "芒种", "小暑",
                "立秋", "白露", "寒露", "立冬", "大雪", "小寒"]

MONTH_ZHI = ["寅", "卯", "辰", "巳", "午", "未",
             "申", "酉", "戌", "亥", "子", "丑"]


def liuyue(year):
    """流年十二个月的干支（从寅月/立春起）。"""
    year_gz = cal.year_ganzhi(year)
    ygan = cal.GAN.index(year_gz[0])
    out = []
    for n in range(12):
        gan = (ygan * 2 + 2 + n) % 10
        zhi = MONTH_ZHI[n]
        out.append({
            "month": n + 1,
            "zhi": zhi,
            "ganzhi": cal.GAN[gan] + zhi,
            "jie": JIE_OF_MONTH[n],
        })
    return {"year": year, "year_ganzhi": year_gz, "months": out}


def liuri(year, month):
    """某公历月每天的日干支。"""
    days = _pycal.monthrange(year, month)[1]
    out = []
    for d in range(1, days + 1):
        dt = _date(year, month, d)
        out.append({"date": dt.isoformat(), "ganzhi": cal.ganzhi_day(dt)})
    return {"year": year, "month": month, "days": out}


def xiaoyun(pillars, gender, qiyun_years):
    """
    小运：起运前逐年，从时柱起，阳男阴女顺、阴男阳女逆。
    qiyun_years 为起运岁数（整数年），小运排到起运那一年为止。
    """
    from .bazi import shishen

    yang_year = cal.GAN.index(pillars["year"][0]) % 2 == 0
    forward = (yang_year and gender == "male") or ((not yang_year) and gender == "female")

    out = []
    limit = int(qiyun_years)
    if limit < 1:
        return {"direction": "顺行" if forward else "逆行", "list": [],
                "note": "出生即起运（0 岁），没有小运可排"}
    for i in range(1, limit + 1):
        gz = cal.ganzhi_add(pillars["time"], i if forward else -i)
        out.append({
            "age": i,
            "ganzhi": gz,
            "shishen": shishen(pillars["day"][0], gz[0]),
        })
    return {
        "direction": "顺行" if forward else "逆行",
        "list": out,
        "note": "小运只补起运前的空档，起运后以大运为主",
    }
