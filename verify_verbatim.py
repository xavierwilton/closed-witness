"""verify_verbatim.py — 逐字回归：拿改前快照跑一遍，和当前引擎逐字比。

为什么要有这个脚本
------------------
每轮改引擎后都要跑「8 个旧 demo，新旧逐字比对」。以前是手敲 20 行 PowerShell，
那是全套纪律里唯一一个"每轮必做、却没落成文件"的步骤。敲漏一条 Copy-Item，
就会变成新引擎自己比自己 —— 照样全 SAME，但一个字都没验。
这是 M001（静默失效）的一个变体，而且是元层的那种：检查器本身失效。

四条纪律写进代码
----------------
1. 锁基线 sha256。基线文件被换成别的版本 → 立刻失败退出，绝不拿错基准去比。
2. 当前引擎必须和基线不同。两者哈希相同说明"改完忘了保存"，此时全 SAME 是假的，
   打一行醒目告警（不算失败 —— 可能真的还没改）。
3. 工作区零改动。两个引擎各自复制一份到临时目录里跑，绝不覆盖
   logic0\\engine.py。手工 Copy-Item 覆盖最大的风险是中途报错或 Ctrl+C 之后，
   工作区里躺着的是旧引擎，而你以为它是新的。
4. 用 .py 不用 .ps1。除了和 regress.py 保持同一种语言，更重要的是绕开
   PowerShell 重定向的 UTF-16 / BOM 与换行符差异 —— 逐字比对要干净。

用法
----
    py -3.12 verify_verbatim.py

退出码
------
    0 = 8 个 demo 全部 SAME、基线哈希正确、没有报错
    1 = 任何一条 DIFF / 基线哈希不符 / demo 非零退出

要换基线，改下面的 BASELINE_NAME 和 BASELINE_SHA16 两个常量。
"""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

# 基线：L-027 改前快照
BASELINE_NAME = "engine.py.bak_20261225c"
BASELINE_SHA16 = "6CA929FDCAAEAE83"

# 这 7 个是历史最久、覆盖面最广的 demo。它们只用引擎的稳定接口，
# 不含新特性，所以"逐字不变"才是真证据。
#
# 为什么没有 demo_retrieve.py：它只 import retrieve，不 import engine。
# 引擎改到崩溃它也照样 SAME —— 那是个恒真的填充项，不是证据。
# 把它留在列表里会让"8/8 SAME"虚胖，属于 M002（定义值进数字列）。
# 检索功能回归归 regress.py 管，不归这里。
DEMOS = [
    "demo_morph.py",
    "demo_dual.py",
    "demo_refs.py",
    "demo_kb.py",
    "demo_identity.py",
    "demo_peano.py",
    "probe_morph.py",
]

# 复制目录时跳过的东西：快照本身、字节码缓存
SKIP_DIRS = {"__pycache__", "parity", "kb"}
SKIP_SUFFIX = {".pyc", ".bak", ".log"}


def sha16(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16].upper()


def skip(src, names):
    out = []
    for n in names:
        p = Path(src) / n
        if p.is_dir() and n in SKIP_DIRS:
            out.append(n)
        elif p.is_file() and (p.suffix in SKIP_SUFFIX or n.startswith("engine.py.bak")):
            out.append(n)
    return out


def run_demo(demo, rundir, env):
    """在 rundir 里跑一个 demo，返回 (stdout, stderr, returncode)。"""
    r = subprocess.run(
        [sys.executable, demo],
        cwd=str(rundir),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    return r.stdout, r.stderr, r.returncode


def main():
    baseline = HERE / BASELINE_NAME
    current = HERE / "engine.py"

    print("=" * 74)
    print("逐字回归：改前快照 vs 当前引擎")
    print("=" * 74)

    # —— 纪律 1：基线必须存在且没被换过 ——
    if not baseline.exists():
        print("[失败] 找不到基线文件 %s" % BASELINE_NAME)
        print("       逐字比对没有基准，不能跑。")
        return 1

    base_sha = sha16(baseline)
    if base_sha != BASELINE_SHA16:
        print("[失败] 基线哈希不符 —— 基准漂移了")
        print("       期望 %s" % BASELINE_SHA16)
        print("       实际 %s" % base_sha)
        print("       基线文件: %s" % baseline.name)
        print("       要么基线被换掉了，要么 BASELINE_SHA16 没跟着更新。")
        print("       不管哪种，现在比出来的 SAME/DIFF 都不能当证据。")
        return 1
    print("  基线  %-28s  %s  ✅ 锁定值" % (baseline.name, base_sha))

    # —— 纪律 2：当前引擎不能和基线相同 ——
    cur_sha = sha16(current)
    same_engine = (cur_sha == base_sha)
    if same_engine:
        print("  当前  %-28s  %s  ⚠️  与基线相同" % ("engine.py", cur_sha))
        print()
        print("  !! 当前引擎和改前快照逐字节相同 !!")
        print("     要么这一轮还没改引擎（正常），要么改完忘了保存。")
        print("     此时下面的 SAME 不能当作「改动没有副作用」的证据。")
    else:
        print("  当前  %-28s  %s  ✅ 与基线不同" % ("engine.py", cur_sha))

    # —— 纪律 3：工作区零改动，各自复制到临时目录 ——
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"  # 连 __pycache__ 都不落
    env["PYTHONIOENCODING"] = "utf-8"     # 两边同一个编码，比对才公平

    results = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        td = Path(td)
        old_dir = td / "old"
        new_dir = td / "new"
        shutil.copytree(HERE, old_dir, ignore=skip)
        shutil.copytree(HERE, new_dir, ignore=skip)
        shutil.copy2(baseline, old_dir / "engine.py")
        shutil.copy2(current, new_dir / "engine.py")

        # 复制过去的 engine.py 必须真的是那两个版本，防复制出错
        if sha16(old_dir / "engine.py") != base_sha:
            print("[失败] 临时目录里的基线 engine.py 哈希不对，复制出错了")
            return 1
        if sha16(new_dir / "engine.py") != cur_sha:
            print("[失败] 临时目录里的当前 engine.py 哈希不对，复制出错了")
            return 1

        print()
        print("  跑旧版（engine.py = %s）…" % BASELINE_NAME)
        print("  跑新版（engine.py = 当前工作区）…")
        print()

        for demo in DEMOS:
            if not (HERE / demo).exists():
                results.append((demo, "MISSING", "", "", 0, 0))
                continue
            o_out, o_err, o_rc = run_demo(demo, old_dir, env)
            n_out, n_err, n_rc = run_demo(demo, new_dir, env)

            if o_rc != 0 or n_rc != 0:
                status = "ERROR"
            elif (o_out, o_err) == (n_out, n_err):
                status = "SAME"
            else:
                status = "DIFF"
            results.append((demo, status, o_out, n_out, o_rc, n_rc))

    # —— 报表 ——
    print("-" * 74)
    n_same = 0
    bad = []
    for demo, status, o_out, n_out, o_rc, n_rc in results:
        mark = {"SAME": "✅", "DIFF": "❌", "ERROR": "❌", "MISSING": "❌"}[status]
        extra = ""
        if status == "ERROR":
            extra = "  (旧 rc=%d / 新 rc=%d)" % (o_rc, n_rc)
        elif status == "MISSING":
            extra = "  (文件不存在)"
        print("  %s %-6s %s%s" % (mark, status, demo, extra))
        if status == "SAME":
            n_same += 1
        else:
            bad.append((demo, status, o_out, n_out))

    print("-" * 74)
    print("  %d/%d SAME" % (n_same, len(results)))

    # —— 差异明细：只打第一处，够定位了 ——
    for demo, status, o_out, n_out in bad:
        if status != "DIFF":
            continue
        print()
        print("  第一处差异  %s" % demo)
        ol = o_out.splitlines()
        nl = n_out.splitlines()
        shown = 0
        for i in range(max(len(ol), len(nl))):
            a = ol[i] if i < len(ol) else "<没有这一行>"
            b = nl[i] if i < len(nl) else "<没有这一行>"
            if a != b:
                print("    第 %d 行" % (i + 1))
                print("      旧: %s" % a)
                print("      新: %s" % b)
                shown += 1
                if shown >= 3:
                    print("      …（只显示前 3 处）")
                    break
        if shown == 0:
            print("    行内容一致但整体不等，可能是行尾或末尾换行差异")

    print()
    if bad:
        print("结论：不通过（%d 条异常）" % len(bad))
        return 1
    if same_engine:
        print("结论：%d/%d SAME，但当前引擎未改动 —— 这次比对不构成证据"
              % (len(DEMOS), len(DEMOS)))
        return 0
    print("结论：通过。%d/%d 逐字 SAME，基线 %s 未漂移。"
          % (len(DEMOS), len(DEMOS), base_sha))
    return 0


if __name__ == "__main__":
    sys.exit(main())