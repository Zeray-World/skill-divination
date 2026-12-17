# -*- coding: utf-8 -*-
"""
文档可执行性校验：把 SKILL.md 与 docs/ 里所有 `python main.py ...` 示例真跑一遍。

文档写了什么命令，就必须真能跑通 —— 防止「照着文档敲会报错」这类漂移。
用法：python tools/check_docs.py
占位符模板（含 < > 或 [ ]）会跳过，只校验具体示例。
"""
import glob
import os
import re
import shlex
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

env = dict(os.environ)
env["PYTHONIOENCODING"] = "utf-8"

docs = [os.path.join(HERE, "SKILL.md")] + glob.glob(os.path.join(HERE, "docs", "*.md"))
cmds = []
for path in docs:
    text = open(path, encoding="utf-8").read()
    for block in re.findall(r"```bash\n(.*?)```", text, re.S):
        for line in block.splitlines():
            line = line.split("#")[0].strip()
            if line.startswith("python main.py") and "<" not in line and "[" not in line:
                args = line[len("python main.py"):].strip()
                cmds.append((os.path.basename(path), args))

print("共 %d 条命令示例" % len(cmds))
bad = []
for src, args in cmds:
    try:
        # posix=False：Windows 下反斜杠是路径分隔符，posix 模式会把它当转义符直接抛错
        argv = shlex.split(args, posix=False)
    except ValueError as e:
        # 切分不了就不算文档错误，只提示跳过，避免把工具自身毛病算成文档漂移
        print("  [SKIP] %-12s %s（无法切分：%s）" % (src, args, e))
        continue
    # posix=False 会保留引号，需要手动剥掉成对的引号
    argv = [a[1:-1] if len(a) >= 2 and a[0] == a[-1] and a[0] in "\"'" else a
            for a in argv]
    proc = subprocess.run([sys.executable, os.path.join(HERE, "main.py")] + argv,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=HERE)
    if proc.returncode != 0:
        bad.append((src, args, proc.returncode,
                    proc.stderr.decode("utf-8", "replace").strip().splitlines()[:1]))
        print("  [FAIL %d] %-12s %s" % (proc.returncode, src, args))

print("\n失败 %d 条" % len(bad))
for src, args, code, err in bad:
    print(" -", src, "|", args, "|", code, "|", err)
sys.exit(1 if bad else 0)
