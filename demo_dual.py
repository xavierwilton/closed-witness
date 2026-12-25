# -*- coding: utf-8 -*-
"""demo_dual —— 双机制对比：规则造法 + 例外记忆，到底比纯词表强在哪

三条臂，同一批词，同一道题：

    臂1 纯规则      0 条事实，33 条规则          — 会造，但记不住例外
    臂2 纯词表      41 条配对，0 条规则          — 记得住，但没见过就不会
    臂3 规则+例外   8 条配对 + 33 条规则         — 该记的记，该造的造

已知词 41 个（A+B 组），虚构词 6 个（C 组，任何词表里都没有）。
"""

import sys

import engine
import morph

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROWS = morph.load_words()
KNOWN = [(w, g) for w, g, grp in ROWS if grp in ("A", "B")]
WUGS = [(w, g) for w, g, grp in ROWS if grp == "C"]

ARMS = {}
ARMS["纯规则"] = morph.build(irregular_path=None)

# 纯词表：把 41 个已知词全部写死成事实，一条规则都不给
_pairs = [(morph.enc(w), morph.enc(g)) for w, g in KNOWN]
ARMS["纯词表"] = engine.Engine({("复数", 2): _pairs}, [])

ARMS["规则+例外"] = morph.build()

n_facts = {
    "纯规则": 0,
    "纯词表": len(KNOWN),
    "规则+例外": len(morph.load_irregular()),
}
n_rules = {}
for name in ARMS:
    n_rules[name] = len(ARMS[name].rules)

ORDER = ["纯规则", "纯词表", "规则+例外"]


def hit(arm, word, gold):
    res, status, nodes, nsol = morph.ask(ARMS[arm], "复数", word)
    return (res == gold), res, nodes


print("=" * 74)
print("%-10s %-22s %s" % ("臂", "知识形态", "已知词 41      虚构词 6"))
print("-" * 74)

SUMMARY = {}
for name in ORDER:
    ok_k = [hit(name, w, g) for w, g in KNOWN]
    ok_w = [hit(name, w, g) for w, g in WUGS]
    a = sum(1 for r in ok_k if r[0])
    b = sum(1 for r in ok_w if r[0])
    SUMMARY[name] = (a, b, ok_k, ok_w)
    shape = "%d 条事实 + %d 条规则" % (n_facts[name], n_rules[name])
    print("%-10s %-22s %2d/41 (%.0f%%)   %d/6" % (name, shape, a, 100.0 * a / 41, b))

print("=" * 74)
print()
print("纯规则在已知词上错的那几个：")
for w, g in KNOWN:
    ok, res, _n = hit("纯规则", w, g)
    if not ok:
        print("  %-9s -> %-12s (应为 %s)" % (w, res if res else "UNKNOWN", g))
print()
print("纯词表在虚构词上的表现（这才是它的死穴）：")
for w, g in WUGS:
    ok, res, _n = hit("纯词表", w, g)
    print("  %-9s -> %-12s (应为 %s)" % (w, res if res else "UNKNOWN", g))
print()
print("规则+例外在虚构词上：")
for w, g in WUGS:
    ok, res, _n = hit("规则+例外", w, g)
    print("  %-9s -> %-12s %s" % (w, res if res else "UNKNOWN", "✓" if ok else "✗"))
print()
print("=" * 74)
cost_k = [hit("规则+例外", w, g)[2] for w, g in KNOWN]
print("规则+例外 已知词平均 nodes %.1f" % (sum(cost_k) / len(cost_k)))
print()
print("一句话：纯词表 %d 条配对买下 %d 个词，第 %d 个词就归零；"
      % (n_facts["纯词表"], len(KNOWN), len(KNOWN) + 1))
print("        %d 条配对 + %d 条规则，买下同样 %d 个词，且第 %d 个词照样会造。"
      % (n_facts["规则+例外"], n_rules["规则+例外"], len(KNOWN), len(KNOWN) + 1))