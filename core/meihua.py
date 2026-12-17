# -*- coding: utf-8 -*-
"""
梅花易数：时间起卦、数字起卦、随机起卦、文字起卦，以及体用互变的断卦要素

确定性约定：
    - 时间起卦、数字起卦、文字起卦：纯函数，同一输入必得同一卦，永不使用随机数
    - 随机起卦：唯一允许使用随机的方式，但必须返回 seed，同 seed 可完整复现
"""

import random
import secrets
from datetime import datetime

from . import calendar as cal
from . import gua64
from .bazi import relation

# 先天八卦数 -> 卦
NUM_GUA = {1: "乾", 2: "兑", 3: "离", 4: "震", 5: "巽", 6: "坎", 7: "艮", 8: "坤"}

GUA_JUDGE = {
    "sheng_me": ("用生体", "大吉", "所问之事来生我，主得助、有收获、有贵人"),
    "ke_me": ("用克体", "凶", "所问之事来克我，主受阻、受制、耗损"),
    "me_sheng": ("体生用", "泄", "我往外耗，主付出多、回报慢，事能成但费劲"),
    "me_ke": ("体克用", "小吉", "我能制事，主可掌控，但要自己动手去拿"),
    "same": ("体用比和", "平顺", "两卦同气，力量相当，事情顺但少助力，成败看自己动否"),
}

WANG_SHUAI = {
    "旺": "体卦得令，抗压强，遇克也能扛",
    "相": "月令生体，底气足",
    "休": "体生月令，气往外泄",
    "囚": "体克月令，力有牵制",
    "死": "月令克体，最弱，遇克则凶象明显",
}


def _mod8(n):
    r = n % 8
    return 8 if r == 0 else r


def _mod6(n):
    r = n % 6
    return 6 if r == 0 else r


def _gua_of_num(n):
    return NUM_GUA[_mod8(n)]


def _bits_lower_upper(lower_name, upper_name):
    return gua64.BA_GUA[lower_name]["binary"] + gua64.BA_GUA[upper_name]["binary"]


# ---------------------------------------------------------------- 起卦方式

def from_time(dt):
    """
    年月日时起卦（邵雍原法）：
      上卦 = (年支数 + 农历月 + 农历日) % 8
      下卦 = (年支数 + 农历月 + 农历日 + 时支数) % 8
      动爻 = 同前四项之和 % 6
    """
    lunar_year, lunar_month, lunar_day, leap = cal.solar_to_lunar(dt.date())
    year_zhi_idx = cal.ZHI.index(cal.ganzhi_year_of(dt)[1])
    year_num = year_zhi_idx + 1                      # 子1 ... 亥12
    hour_zhi = cal.ganzhi_hour(dt, cal.ganzhi_day(dt)[0])[1]
    hour_num = cal.ZHI.index(hour_zhi) + 1

    s1 = year_num + lunar_month + lunar_day
    s2 = s1 + hour_num
    upper = _gua_of_num(s1)
    lower = _gua_of_num(s2)
    dong = _mod6(s2)

    return {
        "method": "时间起卦",
        "input": {
            "时间": dt.strftime("%Y-%m-%d %H:%M"),
            "农历": cal.lunar_text(lunar_year, lunar_month, lunar_day, leap),
            "年支数": year_num, "农历月": lunar_month, "农历日": lunar_day,
            "时支数": hour_num, "时辰": hour_zhi + "时",
            "算式": "(%d+%d+%d)=%d 上卦；%d+%d=%d 下卦；%d%%6 动爻"
                    % (year_num, lunar_month, lunar_day, s1, s1, hour_num, s2, s2),
        },
        "bits": _bits_lower_upper(lower, upper),
        "dong": dong,
        "dt": dt,
    }


def from_numbers(numbers, dong_number=None):
    """
    数字起卦：
      两个数 -> 上卦、下卦，两数之和取动爻
      三个数 -> 第三数取动爻
      一个数 -> 按位数对半拆（奇数位时少者为上卦），总和取动爻
    """
    nums = [int(n) for n in numbers]
    if not nums:
        raise ValueError("至少给一个数字")

    if len(nums) == 1:
        text = str(abs(nums[0]))
        half = len(text) // 2
        if half == 0:
            raise ValueError("单个数字起卦至少需要两位，例如 37；或直接给两个数")
        upper_n = int(text[:len(text) - half - (len(text) % 2)])
        lower_n = int(text[len(text) - half - (len(text) % 2):])
        dong = _mod6(sum(nums) if dong_number is None else dong_number)
        desc = "单数拆位 %s -> 上 %d / 下 %d" % (text, upper_n, lower_n)
    elif len(nums) == 2:
        upper_n, lower_n = nums
        dong = _mod6(upper_n + lower_n if dong_number is None else dong_number)
        desc = "两数 %d / %d" % (upper_n, lower_n)
    else:
        upper_n, lower_n = nums[0], nums[1]
        dong = _mod6(nums[2] if dong_number is None else dong_number)
        raw_dong = nums[2] if dong_number is None else dong_number
        desc = "三数 上 %d / 下 %d / 动爻数 %d（%%6 取第 %d 爻）" % (nums[0], nums[1], raw_dong, dong)

    if dong_number is not None:
        desc += "，动爻手动指定 %d" % dong_number

    upper = _gua_of_num(upper_n)
    lower = _gua_of_num(lower_n)
    return {
        "method": "数字起卦",
        "input": {"数字": nums, "说明": desc},
        "bits": _bits_lower_upper(lower, upper),
        "dong": dong,
        "dt": None,
    }


def from_random(seed=None, dt=None):
    """
    随机起卦：唯一带随机的方式。
    seed 不给则现场生成并返回，给了则完全复现同一卦。
    """
    if seed is None:
        seed = secrets.randbits(32)
    rng = random.Random(seed)
    a, b, c = rng.randint(1, 8), rng.randint(1, 8), rng.randint(1, 6)
    upper, lower = NUM_GUA[a], NUM_GUA[b]
    return {
        "method": "随机起卦",
        "input": {"seed": seed, "抽得": [a, b, c],
                  "复现": "加 --seed %d 可得到完全相同的卦" % seed},
        "bits": _bits_lower_upper(lower, upper),
        "dong": c,
        "dt": dt,
    }


def from_text(text, strokes=None, dt=None):
    """
    文字起卦：
      给笔画数 -> 按笔画分（前一半为上卦，后一半为下卦），此时文本可省略
      不给笔画 -> 按字数分（字数不匀时，少一字为上卦，多一字为下卦）
      动爻 = (上数 + 下数 + 时辰数) % 6，无时间则不含时辰
    """
    text = (text or "").strip()

    if strokes:
        # 笔画分支不依赖文本，必须先判这里，否则 --strokes 不带 -w 会被误判为缺文本
        parts = [int(x) for x in strokes]
        if len(parts) < 2:
            raise ValueError("笔画数至少给两个，例如 8,12")
        upper_n = sum(parts[:len(parts) // 2]) if len(parts) > 2 else parts[0]
        lower_n = sum(parts[len(parts) // 2:]) if len(parts) > 2 else parts[1]
        desc = "笔画 %s -> 上 %d / 下 %d" % (parts, upper_n, lower_n)
    else:
        if not text:
            raise ValueError("文字起卦需要 -w 文本 或 --strokes 笔画数")
        chars = [c for c in text if not c.isspace()]
        n = len(chars)
        if n < 2:
            raise ValueError("按字数起卦至少两个字；单字请用 --strokes 给笔画数")
        half = n // 2
        upper_n = half
        lower_n = n - half
        if n % 2 == 1:
            upper_n, lower_n = half, half + 1
        desc = "共 %d 字 -> 上 %d 字 / 下 %d 字" % (n, upper_n, lower_n)

    hour_num = 0
    if dt is not None:
        hour_zhi = cal.ganzhi_hour(dt, cal.ganzhi_day(dt)[0])[1]
        hour_num = cal.ZHI.index(hour_zhi) + 1
        desc += " + 时辰数 %d" % hour_num

    dong = _mod6(upper_n + lower_n + hour_num)
    upper = _gua_of_num(upper_n)
    lower = _gua_of_num(lower_n)
    payload = {}
    if text:
        payload["文本"] = text
    payload["说明"] = desc
    payload["时辰数"] = hour_num
    return {
        "method": "文字起卦",
        "input": payload,
        "bits": _bits_lower_upper(lower, upper),
        "dong": dong,
        "dt": dt,
    }


# ---------------------------------------------------------------- 装卦与断卦要素

def _brief(item):
    return {
        "name": item["name"], "full": item["full"], "bits": item["bits"],
        "upper": item["upper"], "lower": item["lower"],
        "guaci": item["guaci"], "xiang": item["xiang"],
        "upper_wuxing": item["upper_wuxing"], "lower_wuxing": item["lower_wuxing"],
    }


def month_wuxing(dt):
    """起卦当月月令五行（以节气月为准）。"""
    if dt is None:
        return None
    zhi = cal.month_zhi_of(dt)
    return cal.ZHI_WUXING[cal.ZHI.index(zhi)], zhi


def _wangshuai_of(ti_wx, month_wx):
    if month_wx is None:
        return None
    if month_wx == ti_wx:
        return "旺"
    from .bazi import _sheng, _ke
    if _sheng(month_wx, ti_wx):
        return "相"
    if _sheng(ti_wx, month_wx):
        return "休"
    if _ke(ti_wx, month_wx):
        return "囚"
    return "死"


def cast(raw):
    """
    把起卦结果装成完整卦盘：本卦、互卦、变卦、错卦、综卦、体用、生克、旺衰。
    """
    bits = list(raw["bits"])
    dong = raw["dong"]
    dt = raw.get("dt")

    ben = gua64.by_binary(bits)
    hu_bits = [bits[1], bits[2], bits[3], bits[2], bits[3], bits[4]]
    hu = gua64.by_binary(hu_bits)
    bian_bits = list(bits)
    bian_bits[dong - 1] ^= 1
    bian = gua64.by_binary(bian_bits)
    cuo = gua64.by_binary([1 - b for b in bits])
    zong = gua64.by_binary(list(reversed(bits)))

    dong_in_lower = dong <= 3
    yong_gua = ben["lower"] if dong_in_lower else ben["upper"]
    ti_gua = ben["upper"] if dong_in_lower else ben["lower"]
    ti_wx = gua64.GUA_TO_WUXING[ti_gua]
    yong_wx = gua64.GUA_TO_WUXING[yong_gua]

    rel = relation(ti_wx, yong_wx)
    rel_name, judge, rel_note = GUA_JUDGE[rel]

    mw = month_wuxing(dt)
    ws = _wangshuai_of(ti_wx, mw[0]) if mw else None

    # 变卦与体卦的关系：最终落点
    bian_lower_wx = gua64.GUA_TO_WUXING[bian["lower"]]
    bian_upper_wx = gua64.GUA_TO_WUXING[bian["upper"]]
    if dong_in_lower:
        final_wx = bian_lower_wx
        final_is_ti = bian["lower"] == ti_gua
    else:
        final_wx = bian_upper_wx
        final_is_ti = bian["upper"] == ti_gua

    final_rel = relation(ti_wx, final_wx)
    final_name, final_judge, final_note = GUA_JUDGE[final_rel]

    hu_rel = relation(ti_wx, gua64.GUA_TO_WUXING[hu["upper"]])
    hu_name, hu_judge, hu_note = GUA_JUDGE[hu_rel]

    return {
        "method": raw["method"],
        "input": raw["input"],
        "dong": dong,
        "dong_text": ben["yaoci"][dong - 1],
        "ben": _brief(ben),
        "hu": _brief(hu),
        "bian": _brief(bian),
        "cuo": _brief(cuo),
        "zong": _brief(zong),
        "ti": {"gua": ti_gua, "wuxing": ti_wx, "position": "下卦" if dong_in_lower else "上卦",
               "reason": "动爻在%s，%s为用卦，另一卦为体卦"
                         % ("下卦" if dong_in_lower else "上卦", "下卦" if dong_in_lower else "上卦")},
        "yong": {"gua": yong_gua, "wuxing": yong_wx},
        "relation": {"key": rel, "name": rel_name, "judge": judge, "note": rel_note},
        "hu_relation": {"name": hu_name, "judge": hu_judge, "note": hu_note},
        "bian_relation": {"name": final_name, "judge": final_judge, "note": final_note,
                          "wuxing": final_wx},
        "month": {"zhi": mw[1], "wuxing": mw[0]} if mw else None,
        "wangshuai": {"level": ws, "note": WANG_SHUAI.get(ws, "")} if ws else None,
        "yingqi": _yingqi(final_wx),
    }


def _yingqi(wx):
    m = {"木": "寅卯月（农历正、二月）", "火": "巳午月（农历四、五月）",
         "土": "辰戌丑未月（三、六、九、腊月）", "金": "申酉月（农历七、八月）",
         "水": "亥子月（农历十、十一月）"}
    return {"wuxing": wx, "month_hint": m.get(wx, ""),
            "note": "应期一般取变卦五行当令之时，或按卦数取日；此处只给区间，不断死日期"}
