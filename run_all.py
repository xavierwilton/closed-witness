# -*- coding: utf-8 -*-
"""一键总验收：全部验收脚本 + 冻结闸门。

为什么要有这个文件
------------------
以前每轮改完引擎，验收是手敲五条命令：verify_verbatim、uvbench、全量 demo、
checkup、再加上肉眼核对指纹。手敲的东西有两个通病：

  1. 会漏。少跑一条不会有任何提示，而漏掉的那条往往正是会失败的那条。
  2. 会混。跑完一堆输出，最后靠"看起来都绿的"下结论 —— 这正是 M001。

现在变成一条命令，退出码是唯一的判据。任何一条不绿，整轮不许出结论。

顺序有意排过：先引擎级（逐字回归、基准），再功能级（各 demo），最后闸门。
闸门放最后，是因为它检查的是「前面跑出来的数字属于哪一版代码」。
"""
import subprocess
import sys

# 顺序 = 检查的层次：引擎语义 -> 能力 -> 数据 -> 闸门
SCRIPTS = [
    # 引擎语义零漂移（最硬的约束，必须最先）
    "verify_verbatim.py",
    # 正向标尺与知识库体检
    "uvbench.py",
    "checkup.py",
    # 各能力 demo
    "probe_morph.py",
    "demo_morph.py",
    "demo_dual.py",
    "demo_refs.py",
    "demo_refine.py",
    "demo_proof.py",
    "demo_kb.py",
    "demo_identity.py",
    "demo_peano.py",
    "demo_retrieve.py",
    "demo_syntax.py",
    "demo_negate.py",
    "demo_closed.py",
    "demo_soundness.py",     # 预算 soundness 与诊断区分度：性质，不是覆盖率
    "demo_budget_hard.py",   # 引擎级预算：软刹车焊成硬熔断 + 零侵入
    "demo_closed_boundary.py",  # 恰好 CLOSED_LIMIT 条 vs 超一条：穷尽与截断的分界
    "demo_var_ambiguity.py", # 大写取值与变量写法撞车：从静默到 ILL_TYPED
    "demo_layers.py",
    "demo_fill.py",
    "demo_undefined.py",
    "demo_tree.py",
    "demo_multiind.py",
    "demo_typed.py",
    "demo_admit.py",
    "demo_zj.py",
    "demo_index.py",
    "demo_org.py",
    "demo_why.py",
    "demo_code.py",
    # 成本警戒
    "regress.py",
]


def run(args):
    p = subprocess.run([sys.executable] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main():
    fails = []
    print("=" * 66)
    print("总验收　%d 个脚本 + 冻结闸门" % len(SCRIPTS))
    print("=" * 66)
    for s in SCRIPTS:
        code, out = run([s])
        mark = "✅" if code == 0 else "❌"
        print("  %s %-22s exit=%d" % (mark, s, code))
        if code != 0:
            fails.append((s, code, out))

    code, out = run(["freeze.py", "--check"])
    print("  %s %-22s exit=%d" % ("✅" if code == 0 else "❌", "freeze.py --check", code))
    if code != 0:
        fails.append(("freeze.py --check", code, out))

    print("=" * 66)
    total = len(SCRIPTS) + 1
    if not fails:
        print("全部通过：%d/%d" % (total, total))
        print("结论可以出 —— 代码、数据、闸门三者一致。")
        return 0

    print("失败 %d 项 / 共 %d 项" % (len(fails), total))
    for name, c, out in fails:
        print()
        print("-" * 66)
        print("▼ %s  exit=%d" % (name, c))
        print("-" * 66)
        lines = out.rstrip().splitlines()
        for line in lines[-14:]:
            print("  " + line)
    print()
    print("结论不许出。上面每一条都要修到绿，或登记进 docs/EXCEPTIONS.tsv。")
    return 1


if __name__ == "__main__":
    sys.exit(main())