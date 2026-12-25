# -*- coding: utf-8 -*-
"""demo_refs —— 指称接口 V0

三件事：
    1. 六个词，三种状态，靠事实库裁决，不靠人标
    2. 只有 RESOLVED 才允许往下推理；歧义时证明「替它挑」会挑出不同答案
    3. 出错时能分清是「指称错了」还是「事实缺了」
"""

import os
import sys

import engine
import refs

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
E = engine.boot(os.path.join(HERE, "identity.tsv"),
                os.path.join(HERE, "facts.tsv"),
                os.path.join(HERE, "rules.pl"))
TABLE = refs.load_refs()
CASES = ["昆山", "浦东", "苏州", "南京", "西湖", "火星城"]

print("=" * 72)
print("一、词落到对象：三种状态")
print("=" * 72)
REC = {}
for w in CASES:
    r = refs.resolve(TABLE, E.facts, w)
    REC[w] = r
    print(refs.show(r))
    print()

print("=" * 72)
print("二、接推理：只有 RESOLVED 才允许往下走")
print("=" * 72)


def up_chain(obj):
    q = E.query("上级链", obj, "?Y", limit=16)
    if q["status"] != "FOUND":
        return None
    return [s["Y"] for s in q["solutions"]]


for w in CASES:
    r = REC[w]
    if r["status"] == "RESOLVED":
        obj = r["live"][0]
        chain = up_chain(obj)
        print("%-6s -> %-8s 上级链：%s" % (w, obj, " → ".join(chain) if chain else "（查不出）"))
    elif r["status"] == "AMBIGUOUS":
        print("%-6s -> 拒绝推理，%d 个候选各推一次：" % (w, len(r["live"])))
        for c in r["live"]:
            chain = up_chain(c)
            print("        %-8s 上级链：%s" % (c, " → ".join(chain) if chain else "（查不出）"))
        outs = {tuple(up_chain(c) or []) for c in r["live"]}
        print("        → %d 个候选给出 %d 种不同答案。替它挑一个就是编。" % (len(r["live"]), len(outs)))
    else:
        print("%-6s -> 拒绝推理：%s" % (w, r["why"]))
print()

print("=" * 72)
print("三、出错时，错在哪一层")
print("=" * 72)

print("例A：词条登记错了（把苏州只指向苏州大学）")
bad = {"苏州": ["苏州大学"]}
ra = refs.resolve(bad, E.facts, "苏州")
print(refs.show(ra))
print("    诊断：词条给了候选，但候选在事实库里不存在 → 错在指称层")
print()

print("例B：指称对了，但事实缺了（杭州市）")
ok = {"杭州": ["杭州市"]}
rb = refs.resolve(ok, E.facts, "杭州")
print(refs.show(rb))
chain = up_chain("杭州市")
print("    上级链：%s" % (" → ".join(chain) if chain else "查不出"))
q = E.query("省会归属", "杭州市", "?C", limit=4)
print("    省会归属：%s" % (q["solutions"][0]["C"] if q["status"] == "FOUND" else "查不出"))
print("    诊断：指称是 RESOLVED，对象也确实在事实库里，但 `上级(杭州市,浙江省)` 这条事实不存在")
print("          → 错在事实层，不是指称层。补一条事实就能解决，改词条没用。")
print()

print("=" * 72)
n = {s: sum(1 for r in REC.values() if r["status"] == s) for s in ("RESOLVED", "AMBIGUOUS", "UNKNOWN")}
print("六个词：RESOLVED %d / AMBIGUOUS %d / UNKNOWN %d" % (n["RESOLVED"], n["AMBIGUOUS"], n["UNKNOWN"]))
print("全部判定都能追到「词条候选 → 事实库筛选 → 三态」这一条链，没有一步是猜的。")