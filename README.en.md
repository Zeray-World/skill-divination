[简体中文](README.md) | **English**

![Python](https://img.shields.io/badge/Python-3.8%2B-blue?logo=python&logoColor=white)
![Deps](https://img.shields.io/badge/Dependencies-None-brightgreen)
![Offline](https://img.shields.io/badge/Network-Not%20required-success)
![Determinism](https://img.shields.io/badge/Output-Byte%20deterministic-informational)
![License](https://img.shields.io/badge/License-MIT-green)

# 命理占卜 · Divination Skill

>  **Turns a domain famous for being unreproducible into a reproducible computational problem** — BaZi (Four Pillars of Destiny) casting, Plum Blossom I Ching divination, Six-Line Na Jia, Zi Wei Dou Shu (Purple Star Astrology), a full 64-hexagram reference, plus a deterministic **verdict engine** that ranks multiple-choice answers instead of leaving it to the model. Zero dependencies, pure Python standard library, fully offline.

---

## 1. What this is

This is a **command-line skill for AI agents**. Every chart, ranking and confidence level is computed in code; the model's only job is to turn the result into plain language. It never emits fortune-telling conclusions of its own — it outputs *chart facts + rule hits + multi-route candidates*.

The problem it solves is not "is the fortune accurate" but **"will the same question asked twice produce the same answer?"** The old approach handed a pile of chart facts to the model and let it weigh them:

- Model A latches onto "Fire is the useful god, top up Fire today" → concludes "new insight"
- Model B latches onto "Traveling Horse + clash" → concludes "distant travel"
- Model C latches onto "Hurting Officer" → concludes "creativity"

All three weightings are defensible, so the answers inevitably diverge. The fix is not a longer prompt telling the model to behave — it is **taking the ranking away from the model**: sign → tag → weight table → score → rank, all computed dead in `core/judge.py`.

| Capability | Subcommand | Reads time / randomness? |
| --- | --- | --- |
| BaZi chart casting | `bazi` | No |
| Multiple-choice verdict | `decide` | No |
| Domain-affinity ranking | `apt` | No |
| Hour-stability scan | `scan` | No |
| Plum Blossom hexagram | `gua` | Time mode reads clock; random mode randomises |
| Six-Line Na Jia | `liuyao` | Tosses lines when `-y` / `--seed` omitted |
| Zi Wei Dou Shu | `ziwei` | No |
| Hexagram lookup | `cha` | No |
| 64-hexagram table | `list` | No |
| Environment self-check | `selfcheck` | No |

---

## 2. Quick start

No dependencies at all — copy the folder to any machine and run:

```bash
git clone https://github.com/Zeray-World/skill-divination.git
cd skill-divination

# Self-check first. The last line reads "<passed> / <total> checks passed";
# equal numbers means everything is fine.
python self_test.py

# Cast a BaZi chart
python main.py bazi -d 1990-05-20 -t 14:30 -g male

# Cast a hexagram
python main.py gua -n 3,7
```

Run with no arguments and it prints help and exits with code `2` — it **never blocks waiting for input**.

---

## 3. The core idea: take the ranking away from the model

### 3.1 Question-type routing (wrong entry point = inconsistent answers)

**Picking the wrong subcommand is the number one cause of inconsistent answers.** Classify the question first:

| What the user asks | Correct entry | Wrong approach |
| --- | --- | --- |
| "Which of these happened on that day?" — options are **events** | `decide` | — |
| "Which **subjects/fields** did they have interest or talent for before 16?" | `apt` | Force it through `decide` → 12-way tie → model invents its own algorithm |
| "How is my **fortune** in this period?" | `bazi` + `gua` | Invent options and feed them to `decide` |
| "When is a good time to do X?" | `gua` | Use `apt` to rank fields |

**Rule of thumb**: options are *events* → `decide`; options are *fields / subjects / directions* → `apt`.

> Feeding 12 school subjects into `decide` is wrong. Its `OPTION_PATTERNS` only cover 12 classes of *events*, not subject names, so everything falls into the "change" fallback bucket, all 12 tie, `confidence=low`, and at that point any model will invent its own scoring scheme.

### 3.2 Scoring model (already fixed — do not re-derive)

```
score = (primary_tag_chart_score + Σ secondary_tag_chart_score × 0.35) × (1 + prior) × 2.2
```

- Primary tag = the option's highest-weight tag, and it takes the full chart score
- **No weighted averaging**: averaging flattens the result because low-weight side branches drag it down, so even a strong primary tag cannot dominate and the ranking drifts
- Confidence tiers: relative gap ≥ 25% → `high`, ≥ 10% → `medium`, otherwise `low`

### 3.3 How to use each confidence tier (hard constraint)

| Confidence | What you may write |
| --- | --- |
| `high` | State the verdict directly, list the `hits` evidence sorted by contribution |
| `medium` | State "verdict + runner-up" and explain the gap |
| `low` | **Never state a firm conclusion**; write only "leaning X, close to Y, more information needed" |

Two more: when `discriminative=false` you **must not rank at all** (output only "cannot be ranked" and name the colliding pairs); when `robustness.spread_ratio > 0.5` you must flag that "this conclusion rests on a single tag, so confidence is discounted".

---

## 4. Subcommands

### 4.1 `decide` — verdict for multiple choice

The user gives **one date + a set of mutually exclusive options** and asks which one happened.

```bash
python main.py decide \
  --birth 2012-03-29 --target 2026-11-06 -g male \
  -o "Designed an original character" -o "Learned new syntax" \
  -o "Earned a large sum" -o "Discovered a new land"
```

Output includes `facts` (natal and event-day pillars, year/month/day markers, active luck cycle, shensha hits, corroborating hexagram), `surface` (chart scores for 37 semantic tags — **the sole source of ranking**), `candidates[]`, `rank`, `margin`, `confidence`, and `verdict` (use it verbatim).

Human-readable output looks like this (excerpt):

```
[Ranking] Scores are computed from a fixed weight table, not model judgement
  <1  Learned new syntax        65.0   learning 1.0, insight 0.8, skill 0.7, documents 0.5
   2  Earned a large sum         39.0   wealth 1.0, gain 1.0, accumulation 0.4
   3  Designed an original OC    26.8   creation 1.0, expression 0.7, metaphysics 0.2
   4  Discovered a new land      11.4   travel 1.0, change 0.7, wisdom 0.5

[Verdict] Learned new syntax
  Confidence: high (relative gap 40.0%)
  Lead over second place: 26.0 points
```

> **Correct shensha semantics**: the "noble person" position is defined by the **natal chart**, and it counts as activated only when an *event-day* branch lands on it (`shensha_hit`). Do not treat the event date as if it were a person's birth chart to derive shensha — that chart belongs to someone else and has nothing to do with the querent.

### 4.2 `apt` — domain / subject affinity

The user gives **a time window + a set of fields or subjects** and asks which ones the person had interest or talent for.

```bash
python main.py apt --birth 2012-03-29 -g male \
  -o 信息 -o 英语 -o 化学 -o 美术 -o 数学 -o 地理 \
  -o 道法 -o 语文 -o 体育 -o 生物 -o 电竞 -o 穿搭
```

Output includes `ranking[]` (`score` / `rank` / `main_tag` / `covered` / `profile` per field), `stages` (rankings per 0-3 / 3-6 / 6-12 / 12-16 age band), `natal` (innate baseline), `robustness` (leave-one-out check on the profile), and `notes` (limitations that must be relayed to the user).

**The profile table is frozen**: each field in `DOMAIN_PROFILE` (`core/subject.py`) declares its `{tag: weight}` map directly, every entry carrying an audit rationale. An early version tried deriving tags indirectly through the Ten Gods / Five Elements / shensha table and it failed outright — the Indirect Resource primary mapping to "metaphysics 8" let metaphysics dominate both IT and art, the Elegant Seal star dragged art down to 10th place, and the Rob Wealth "loss 7" tag pulled sport down. Walking that road only leads to endless coefficient tuning, which hands the weight table right back to whoever is tuning.

### 4.3 `scan` — hour stability scan

When the birth hour is unknown, enumerate every birth-hour slot against every event-hour slot (one slot per hour) and check whether the verdict is invariant.

```bash
python main.py scan --birth 2012-03-29 --target 2026-11-06 -g male \
  -o "Designed an original OC" -o "Learned new syntax" \
  -o "Earned a large sum" -o "Discovered a new land"
```

| `agreement` | Verdict |
| --- | --- |
| ≥ 0.95 | Hour does not affect the conclusion; verdict as normal |
| ≥ 0.75 | Limited effect; usable, but state that the hour is an assumption |
| < 0.75 | Must obtain the birth hour first, or switch to a question that does not depend on it |

### 4.4 `bazi` — Four Pillars chart

```bash
python main.py bazi -d 1990-05-20 -t 14:30 -g male -c solar \
  --lng 116.4 --late-zi next --year 2026 -n "Zhang San" --json
```

Output covers `meta` / `pillars` / `canggan` (hidden stems) / `shishen` (Ten Gods) / `wuxing_percent` / `wangshuai` (strength score) / `yongshen` (four candidate routes: support-suppress, climate adjustment, bridging, disease-remedy) / `shensha` / `dayun` (ten luck cycles, each with ten yearly markers) / `relations` (clash, combination, harm) / `geju` (chart pattern) / `xiaoyun` / `liuyue` / `xunkong` / `taiyuan` / `nayin` / `shengxiao`.

```
        Year      Month         Day       Hour
Stem    Geng      Xin           Yi        Gui
Branch  Wu        Si            You       Wei
God     Direct    Seven         Day       Indirect
        Officer   Killings      Master    Resource
```

### 4.5 `gua` — Plum Blossom numerology

Four ways to cast:

```bash
# 1) By time (default): right now
python main.py gua -d 2026-11-13 -t 1430

# 2) By number: two numbers / three numbers / one number split by digits
python main.py gua -n 3,7
python main.py gua -n 10,6,8
python main.py gua -n 37

# 3) By text or stroke count (names, queried characters, keywords all work)
python main.py gua -w 求财 --strokes 7,10
python main.py gua --strokes 8,12

# 4) Random (the only randomised mode in gua; always echoes the seed)
python main.py gua --mode random --seed 20261113
```

Output: primary hexagram, nuclear hexagram, changed hexagram, opposite and inverse hexagrams, moving line with its line text, body/use Five-Element interaction, lunar-month strength correction, and timing range.

> Phone numbers, the last few digits of an ID card, or licence-plate numbers can all be cast by number. Take only the last few digits and state the extraction rule in your answer.

### 4.6 `liuyao` — Six-Line Na Jia

```bash
python main.py liuyao                       # toss (echoes the seed)
python main.py liuyao --seed 20261113       # reproduce the same hexagram
python main.py liuyao -y 978768 -d 2026-11-13 -t 11:30
```

Line values: `6` old yin (moving), `7` young yang, `8` young yin, `9` old yang (moving). Conventions: Na Jia follows the Jing Fang method, the Six Relatives take the palace element of the primary hexagram as "self", and the Six Spirits start from the day stem (Jia/Yi → Azure Dragon, Bing/Ding → Vermilion Bird, Wu → Hooked Chen, Ji → Flying Serpent, Geng/Xin → White Tiger, Ren/Gui → Black Tortoise).

### 4.7 `ziwei` — Purple Star Astrology

```bash
python main.py ziwei -d 1990-05-20 -t 07:30 -g male
```

Output: life palace, body palace, Five-Element bureau, positions of Zi Wei and Tian Fu, birth-year four transformations, and the twelve palaces (stem-branch, major stars, transformations, auxiliary stars, decadal limits).

**Different conventions from BaZi**: Zi Wei rolls the year over at the **lunar new year** (first day of the first lunar month) while BaZi rolls at **Start of Spring**; a Zi Wei leap month is **counted as the next month after the 15th**. Zi Wei star positions are looked up from a complete table, never derived.

### 4.8 `cha` / `list` / `selfcheck`

```bash
python main.py cha -g 地天泰 -y 3     # look up a hexagram, highlight line 3
python main.py list                   # full 64-hexagram table
python main.py selfcheck --json       # self-check, structured output
python self_test.py --full            # full day-by-day cross-check, 1-3 min
```

---

## 5. Determinism contract (follow strictly for caching and reproduction)

- **Identical arguments produce byte-identical output**, usable directly as a cache key and for regression comparison
- **Only two things introduce randomness**: `gua --mode random`, and `liuyao` when neither `-y` nor `--seed` is given. Both echo the `seed` in their output, and supplying the same seed reproduces the result exactly
- **Four things read the current time**: `gua` without `-d`/`-t`, `gua -d X` with a date but no `-t`, `liuyao` without `-d`/`-t`, and `-d today` on any subcommand. These change across minutes and days, so **the cache key must include date, time and seed together**
- Neither random nor time-dependent: `bazi`, `ziwei`, `cha`, `list`, `decide`, `scan` — identical arguments always give identical results

## 6. Exit codes and output format

| Code | Meaning | Examples |
| --- | --- | --- |
| `0` | Success | — |
| `1` | Runtime failure | Date out of range (outside 1900–2100), corrupted data file, internal error |
| `2` | Argument error | Missing required argument, invalid argument, no subcommand, no such leap month |

The dividing line: **bad input from the user → 2**; **the program or its data is broken → 1**.

With `--json`, stdout holds exactly one valid JSON document (always UTF-8 bytes regardless of terminal code page, so redirecting to a file never garbles), parseable by `json.loads`; errors always go to stderr and never pollute stdout.

| Symptom | Code | Fix |
| --- | --- | --- |
| `历法错误：仅支持 1900-2100 年` | 1 | Check the year (e.g. 2026 typed as 2062) |
| `参数错误：必须指定子命令` | 2 | Forgot `bazi` / `decide` / `gua` etc. |
| `参数错误：卦库里没有「XX」` | 2 | Wrong hexagram name; use `list` for the exact 64 names |
| `参数错误：日期格式无法识别` | 2 | Use `1990-05-20`, not a Chinese-formatted date |
| `参数错误：时间格式无法识别` | 2 | Only `14:30` / `1430` / `14`; not `2:30 PM` |
| `参数错误：--leap 是农历闰月标记` | 2 | `--leap` given with `-c solar` (the default); pick one |
| `参数错误：--dong 只能配合 -n` | 2 | In time/text/random mode the moving line is determined by the hexagram, not settable |
| `参数错误：--seed 只能配合 --mode random` | 2 | For a fixed result use `-n` / `-w` / `-d -t`, not a seed |
| Stray `?` in human-readable output | 0 | Terminal code page lacks box-drawing characters; cosmetic only. Use `--json` for stable parsing |

> Error messages are Chinese-only in the current release.

---

## 7. Convention statement

| Item | Convention |
| --- | --- |
| BaZi year/month rollover | Year pillar rolls at **Start of Spring**, month pillar at the **solar term**, late zi hour (from 23:00) counts as **the next day** by default |
| Zi Wei year rollover | Rolls at the **lunar new year**; leap month **counts as the next month after the 15th** |
| Strength | 40 for seasonal command + 30 for rootedness + 30 for support, mapped to five tiers |
| Useful god | Four candidate routes are returned and never merged — support-suppress, climate adjustment, bridging and disease-remedy are genuine schools of disagreement |
| Luck-cycle start | Classical conversion of 3 days = 1 year, 1 day = 4 months, 1 double-hour = 10 days, so it may differ by a few days from some software |
| Data boundary | Only 1900–2100; out of range errors out with **no approximation**. Solar terms are judged to the exact minute |
| Interpretation split | The script outputs chart facts, rule hits and multi-route candidates only — **never fortune conclusions**. Conclusions are generated by the caller and must cite which pillar, which luck cycle and which generating/controlling relation the reasoning rests on |

**Exception**: the ranking and `verdict` of `decide` and `apt` are computed by code and the caller **must not re-weight them** — that is the only guarantee of multi-model consistency.

Full parameter manual: [`SKILL.md`](./SKILL.md). Extended docs (Chinese): [`docs/`](./docs/).

---

## 8. Layout

```
skill-divination/
├─ main.py                 ← single entry point, 10 subcommands
├─ self_test.py            ← self-check + day-by-day cross-check
├─ SKILL.md                ← full tutorial (the file agents read)
├─ core/
│  ├─ calendar.py          ← solar terms / lunar calendar / stems-branches / true solar time
│  ├─ bazi.py              ← pillars, hidden stems, Ten Gods, elements, strength, luck cycles
│  ├─ geju.py              ← chart pattern (month-command transparency method)
│  ├─ relations.py         ← clash / combination / harm, transformations
│  ├─ gua64.py             ← full 64-hexagram table (judgement, image, line texts)
│  ├─ meihua.py            ← Plum Blossom casting
│  ├─ liuyao.py            ← Six-Line Na Jia
│  ├─ ziwei.py             ← Purple Star Astrology
│  ├─ judge.py             ← verdict engine (tags → weights → scores → ranking)
│  ├─ liuyun.py            ← year / month / day markers
│  ├─ subject.py           ← subject profiles DOMAIN_PROFILE (frozen table)
│  └─ render.py            ← human-readable rendering (CJK display-width aligned)
├─ data/
│  ├─ jieqi.json           ← solar terms 1900–2100, to the minute
│  ├─ lunar.json           ← lunar month table (including leap months)
│  └─ ziwei_pos.json       ← complete Zi Wei star position table
├─ docs/                   ← extended documentation (Chinese)
└─ tools/                  ← data builders and doc validators
```

---

## 9. Requirements

- **Python 3.8+**, no third-party dependencies, standard library only
- Copy the folder to any machine and it runs; no network, no environment variables, no files written (`main.py` disables bytecode caching on start)
- Optional: `pip install lunar-python` is used only by `self_test.py --full` for **external cross-checking**; without it everything still works (internal consistency checks only)
- If you bypass `main.py` and `import core.*` in your own script, Python will create `__pycache__`; set `PYTHONDONTWRITEBYTECODE=1` in read-only or sandboxed environments

---

## 10. Disclaimer

This project is for **traditional-culture research and entertainment reference**. Every output is an inference derived from published calendrical and divination rules, not a prediction of fact. It must not be used as the basis for medical, financial, relationship or legal decisions.

---

## License

[MIT](./LICENSE) © 2026 Zeray
