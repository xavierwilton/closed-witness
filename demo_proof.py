# -*- coding: utf-8 -*-
"""demo_proof —— 推导轨迹：从指称到推理，整条链路可审计

引擎开 want_trace=True 时，会记下每一条被用上的事实、穿过的规则、卡住的子目标。
这里验证三件事：
    1. 成功时，一条结论能不能还原成「用了哪几条事实」
    2. 失败时，能不能精确指出「断在哪一跳、缺哪条事实」
    3. 接上指称层，整条链路（词 → 对象 → 事实 → 结论）能不能一步不错地追下来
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


KIND = {"no_fact": "知识库里没有这个关系",
        "no_match": "有这类数据，但没有一条对得上",
        "rule_failed": "有规则，但规则体全失败"}


def dump(r, only_facts=False):
    t = r.get("trace")
    if not t:
        return
    for s in t["steps"]:
        if only_facts and s["ev"] != "fact":
            continue
        ind = "    " * s["d"]
        ev, g = s["ev"], s.get("goal", "")
        if ev == "fact":
            print("%s✓ %s    ← 事实 %s(%s)" % (ind, g, s.get("pred", ""), ", ".join(s["row"])))
        elif ev == "rule":
            print("%s↳ %s    ← 规则 %s" % (ind, g, s["head"]))
        elif ev == "no_fact":
            print("%s✗ %s    ← 知识库里根本没有这个关系" % (ind, g))
        elif ev == "no_match":
            print("%s✗ %s    ← 有这类数据（%d 行），但没有一条对得上这里"
                  % (ind, g, s.get("n_rows", 0)))
        elif ev == "rule_failed":
            print("%s✗ %s    ← 有规则（%d 条），但规则体里的目标全失败"
                  % (ind, g, s.get("n_heads", 0)))
        elif ev == "budget":
            print("%s! %s    ← 节点预算用尽，此处停机" % (ind, g))
        elif ev == "depth_max":
            print("%s! %s    ← 撞到深度上限" % (ind, g))


print("=" * 74)
print("一、成功：昆山市 的上级链，第一条是怎么推出来的")
print("=" * 74)
r = E.query("上级链", "昆山市", "?Y", limit=1, want_trace=True)
print("结论：%s" % (r["solutions"][0]["Y"] if r["status"] == "FOUND" else "查不出"))
print("轨迹：")
dump(r)
print()

print("=" * 74)
print("二、成功：同一条查询的全部答案")
print("=" * 74)
r = E.query("上级链", "昆山市", "?Y", limit=16, want_trace=True)
print("答案：%s" % ("、".join(s["Y"] for s in r["solutions"]) if r["status"] == "FOUND" else "查不出"))
print("用到的事实共 %d 条：" % len({tuple(h["row"]) for h in r["trace"]["fact_hits"]}))
for p, row in sorted({(h.get("pred",""), tuple(h["row"])) for h in r["trace"]["fact_hits"]}):
    print("    %s(%s)" % (p, ", ".join(row)))
print()

print("=" * 74)
print("三、失败：杭州市 的上级链，断在哪一跳")
print("=" * 74)
r = E.query("上级链", "杭州市", "?Y", limit=8, want_trace=True)
print("结论：%s" % r["status"])
print("卡住的子目标：")
for m in r["trace"]["misses"]:
    print("    第 %d 层  %-22s [%s] %s"
          % (m["d"], m["goal"], m["ev"], KIND.get(m["ev"], "")))
print()

print("=" * 74)
print("四、失败：余杭区 归哪个省 —— 缺的东西能被指出来")
print("=" * 74)
r = E.query("省会归属", "余杭区", "?C", limit=8, want_trace=True)
print("结论：%s" % r["status"])
print("用到的事实：")
for p, row in sorted({(h.get("pred",""), tuple(h["row"])) for h in r["trace"]["fact_hits"]}):
    print("    %s(%s)" % (p, ", ".join(row)))
print("卡住的子目标：")
for m in r["trace"]["misses"]:
    print("    第 %d 层  %-22s [%s] %s"
          % (m["d"], m["goal"], m["ev"], KIND.get(m["ev"], "")))
rc = r["trace"]["root_cause"]
if rc:
    print("→ 根因：第 %d 层 %s（%s）" % (rc["d"], rc["goal"], KIND.get(rc["ev"], "")))
print("→ 上游能连到杭州市，但 `上级(杭州市, 浙江省)` 这条事实不存在，链路在这里断。")
print("   补这一条就能通；改词条、改规则都没用。")
print("   注意上面两条 rule_failed 只是把失败往上传递，不是病因 —— 病因是最深那条 no_match。")
print()

print("=" * 74)
print("五、全链路：从「昆山」这个词，到「江苏省」这个结论")
print("=" * 74)
rr = refs.resolve(TABLE, E.facts, "昆山")
print("第1步 指称   「昆山」-> %s（%s）" % (rr["status"], rr["why"]))
obj = rr["live"][0]
print("第2步 落地   对象 = %s" % obj)
q = E.query("上级链", obj, "?Y", limit=16, want_trace=True)
print("第3步 推理   上级链(%s) -> %s" % (obj, "、".join(s["Y"] for s in q["solutions"])))
print("第4步 依据   用到的每条事实：")
for p, row in sorted({(h.get("pred",""), tuple(h["row"])) for h in q["trace"]["fact_hits"]}):
    print("             %s(%s)" % (p, ", ".join(row)))
print()
print("这条链上每一步都能单独否证：")
print("    指称层说「昆山=昆山市」—— 可以被事实库否掉（苏州大学就是这么被筛掉的）")
print("    事实层说「昆山市在苏州市下面」—— 可以被删掉一条事实否掉")
print("    规则层说「上级可传递」—— 可以被一条反例否掉")
print("三层各自可独立检验，出错时不用整锅端。")

