# -*- coding: utf-8 -*-
"""kb/admit.py 的常驻检查：库里的每一行，是不是都有出处。

跑法：py -3.12 demo_admit.py

为什么要有这个文件而不是直接跑 kb/admit.py：
    admit.py 能核对，但它不会证明「核对失败时真的会红」。
    一个永远返回 0 的检查器比没有检查器更糟 —— 它让人以为门口有人。

本文件做两件事：
    一、对真库跑一次核对，不一致就 exit 1
    二、在临时目录造两个坏库，证明它真的会红
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "kb"))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import admit  # noqa: E402

UP = HERE
LINE = "=" * 74


def check(ok, msg):
    print(("   ✅ " if ok else "   ❌ ") + msg)
    if not ok:
        raise SystemExit(1)


def run_case(tmp, facts_rows, evidence_rows, sources_rows, label):
    """在临时目录里跑一次 compute+check，返回 (orphan, ghost, 输出行)。"""
    d = tempfile.mkdtemp(dir=tmp)
    sp = os.path.join(d, "sources.tsv")
    ep = os.path.join(d, "evidence.tsv")
    fp = os.path.join(d, "facts.tsv")
    with open(sp, "w", encoding="utf-8") as f:
        f.write("# 来源ID\t等级\t覆盖谓词\t说明\n")
        for r in sources_rows:
            f.write("\t".join(r) + "\n")
    with open(ep, "w", encoding="utf-8") as f:
        f.write("# 谓词\t参数...\t来源ID\n")
        for r in evidence_rows:
            f.write("\t".join(r) + "\n")
    with open(fp, "w", encoding="utf-8") as f:
        for r in facts_rows:
            f.write("\t".join(r) + "\n")
    fact, cand, reject, src = admit.compute(sp, ep)
    orphan, ghost, n_lib, n_made = admit.check(fp, fact)
    return orphan, ghost, n_lib, n_made


def main():
    print(LINE)
    print("入库闸门自检：库里的每一行，是不是都有出处")
    print(LINE)

    # ---------- 一、真库 ----------
    print()
    print("【一】真库核对")
    print("-" * 74)
    sp = os.path.join(HERE, "kb", "sources.tsv")
    ep = os.path.join(HERE, "kb", "evidence.tsv")
    fp = os.path.join(HERE, "facts.tsv")

    fact, cand, reject, src = admit.compute(sp, ep)
    orphan, ghost, n_lib, n_made = admit.check(fp, fact)
    print("   来源 %d 个，准入 %d 条，候选 %d 条，拒绝 %d 条"
          % (len(src), len(fact), len(cand), len(reject)))
    print("   库里 %d 条，evidence 能筛出 %d 条" % (n_lib, n_made))
    if orphan:
        print("   库里有 %d 条没有出处：" % len(orphan))
        for r in orphan:
            print("       %s" % " \t ".join(r))
    if ghost:
        print("   evidence 筛出但库里没有 %d 条：" % len(ghost))
        for r in ghost:
            print("       %s" % " \t ".join(r))
    check(not orphan, "库里没有无出处的事实")
    check(not ghost, "evidence 筛出来的都在库里")
    miss, extra = admit.check_index(os.path.join(HERE, "evidence_index.tsv"), fact)
    print("   来源索引：缺 %d 条，多 %d 条" % (len(miss), len(extra)))
    check(not miss and not extra, "来源索引与事实库一致")

    # ---------- 二、两个坏库 ----------
    print()
    print("【二】对照臂：这道闸门真的会红吗")
    print("-" * 74)
    SRC = [("s1", "L2", "上级/2", "测试源")]
    EV = [("上级", "甲", "乙", "s1"), ("上级", "丙", "乙", "s1")]
    F_OK = [("上级", "甲", "乙"), ("上级", "丙", "乙")]

    tmp = tempfile.mkdtemp(prefix="admit_selftest_")
    try:
        o, g, nl, nm = run_case(tmp, F_OK, EV, SRC, "干净库")
        print("   干净库：orphan=%d ghost=%d（%d/%d）" % (len(o), len(g), nl, nm))
        check(not o and not g, "干净库必须完全一致")

        # 臂一：facts 里多一行 —— 模拟有人绕过入口直接改了库
        F_ORPHAN = F_OK + [("上级", "戊", "乙")]
        o, g, nl, nm = run_case(tmp, F_ORPHAN, EV, SRC, "多塞")
        print("   多塞一行：orphan=%d -> %s" % (len(o), o))
        check(len(o) == 1 and o[0] == ("上级", "戊", "乙"), "多塞的必须被点名")
        check(not g, "多塞不该产生 ghost")

        # 臂二：evidence 多一行、库里没有 —— 模拟「加了证据没跑 --write」。
        # 方向和臂一相反：臂一是库里多出没出处的，臂二是证据筛出来却没落地。
        # 两个方向都必须查，只查一边的话，「evidence 全空」也会全绿。
        EV_LONG = EV + [("上级", "丁", "乙", "s1")]
        o, g, nl, nm = run_case(tmp, F_OK, EV_LONG, SRC, "多喂")
        print("   多喂一行：ghost=%d -> %s" % (len(g), g))
        check(len(g) == 1 and g[0] == ("上级", "丁", "乙"), "多喂的必须被点名")
        check(not o, "多喂不该产生 orphan")

        # 臂三：来源没登记 —— 必须走 REJECT，不许被静默收下
        d = tempfile.mkdtemp(dir=tmp)
        sp2 = os.path.join(d, "s.tsv"); ep2 = os.path.join(d, "e.tsv")
        with open(sp2, "w", encoding="utf-8") as f:
            f.write("\t".join(SRC[0]) + "\n")
        with open(ep2, "w", encoding="utf-8") as f:
            f.write("\t".join(("上级", "甲", "乙", "s9")) + "\n")
        fact3, _, rej3, _ = admit.compute(sp2, ep2)
        print("   未登记来源：准入 %d 条，拒绝 %d 条" % (len(fact3), len(rej3)))
        check(len(fact3) == 0 and len(rej3) == 1, "未登记来源必须被拒")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # ---------- 结论 ----------
    print()
    print(LINE)
    print("闸门在位：%d 条事实全部有出处，且检查器自己会红。" % n_lib)
    print("以后往库里加事实，只有两条路：补进 kb/evidence.tsv 并登记来源，")
    print("或者从 facts.tsv 删掉 —— 直接改 facts.tsv 会被每日验收拦住。")
    print(LINE)
    return 0


if __name__ == "__main__":
    sys.exit(main())