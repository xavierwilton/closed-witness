# -*- coding: utf-8 -*-
"""demo_kb —— 端到端验证：证据 → 准入 → 事实库 → 推理

先后关系：
    kb/admit.py  把 evidence.tsv 按等级筛成 facts.tsv
    demo_kb.py   只用 facts.tsv + rules.pl 推理，完全不知道来源

跑法：
    py -3.12 kb/admit.py
    py -3.12 demo_kb.py
"""

import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import engine  # noqa: E402

E = engine.build(os.path.join(HERE, "facts.tsv"), os.path.join(HERE, "rules.pl"))


def show(label, pred, *args):
    r = E.query(pred, *args)
    if r["status"] == "FOUND":
        sols = r["solutions"]
        if sols == [{}]:
            print("  %-30s -> FOUND（存在）" % label)
        else:
            print("  %-30s -> FOUND %s" % (label, sols))
    else:
        print("  %-30s -> UNKNOWN（推不出，不等于假）" % label)
    return r


def main():
    print("事实条数：%d 组" % len(E.facts))
    print("规则条数：%d 条" % len(E.rules))
    print()

    print("【1】直接上级（查事实）")
    show("上级(昆山市, ?X)", "上级", "昆山市", "?X")
    show("上级(昆山市, 江苏省)", "上级", "昆山市", "江苏省")

    print()
    print("【2】传递闭包（规则 + 递归）")
    show("上级链(昆山市, ?X)", "上级链", "昆山市", "?X")
    show("上级链(鼓楼区, ?X)", "上级链", "鼓楼区", "?X")

    print()
    print("【3】两条规则串起来")
    show("省会归属(昆山市, ?X)", "省会归属", "昆山市", "?X")
    show("省会归属(南山区, ?X)", "省会归属", "南山区", "?X")

    print()
    print("【4】边界：系统说不出「不是」")
    show("上级链(昆山市, 上海市)", "上级链", "昆山市", "上海市")
    show("省会归属(上海, ?X)", "省会归属", "上海", "?X")
    print()
    print("说明：上面两条都是 UNKNOWN。第一条事实上的确不成立，第二条是「上海」这个")
    print("      名字根本没进库。引擎无法区分这两者——这正是缺口机制要补的位置。")


if __name__ == "__main__":
    main()