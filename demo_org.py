# -*- coding: utf-8 -*-
"""L-048 换一个结构不同的域：多值 + 有环

为什么换域而不是继续加数据
--------------------------
行政区划是严格树：每个区县一个上级，分支因子恒 1。
L-041 量过 —— 4.59 倍事实换 4.59 倍 tries（严格线性），nodes 停在 11 不动。
同构的数据加多少都压不出新问题：树再宽，深度不变。

这个域只有 18 条，但结构不同，各自逼一个问题：

    多值  张三同时属 研发部/产品部/技术委员会
          -> 单值约束在这里必然误报，「否定」得换依据

    有环  甲部归口乙部、乙部归口甲部
          -> 递归不设界就死循环；兜住之后，
             「找到的解是不是全部」引擎说不清

18 条数据压出 2 个结构问题，102 条树状数据压出 0 个。

跑法：py -3.12 demo_org.py
"""
import sys

import engine

FAIL = []


def check(ok, label, detail=""):
    print("   %s %s%s" % ("✅" if ok else "❌", label, ("  " + detail) if detail else ""))
    if not ok:
        FAIL.append(label)


F = engine.load_facts("data/org_facts.tsv")
R = engine.load_rules("data/org_rules.pl")
CLOSED = engine.load_closed("data/org_closed.tsv")
CYCLE = engine.load_facts("data/org_cycle.tsv")

E_plain = engine.Engine(F, R)
E_unique = engine.Engine(F, R, unique={("属部门", 2): 0})
E_closed = engine.Engine(F, R, closed=CLOSED)
E_cycle = engine.Engine(CYCLE, R)

print("=" * 74)
print("L-048 多值 + 有环：树状域压不出来的两件事")
print("=" * 74)
print()
print("数据：data/org_facts.tsv 18 条 —— 10 条 属部门、8 条 归口")
print("      张三同时属 研发部/产品部/技术委员会（多值合法）")
print("      归口 是正常的树：5 个部门 -> 3 个中心 -> 集团")
print()

# ---------------------------------------------------------------- 节一
print("【一】多值是常态，分支因子第一次不是 1")
print("-" * 74)
r = E_plain.query("属部门", "张三", "?X")
sols = r.get("solutions") or []
print("   query(属部门, 张三, ?X) -> %s，%d 个解" % (r["status"], len(sols)))
for s in sols:
    print("      %s" % s.get("X"))
check(len(sols) == 3, "张三在 3 个部门（多值）")

r2 = E_plain.query("属部门", "赵六", "?X")
n2 = len(r2.get("solutions") or [])
print("   query(属部门, 赵六, ?X) -> %d 个解" % n2)
check(n2 == 2, "赵六在 2 个部门")

print()
print("   对照浙江库：每个区县只有 1 个上级，分支因子恒 1，")
print("   所以 demo_zj 里 22 条和 101 条数据，nodes 都是 11 —— 宽度不影响深度。")

print()
print("【二】单值约束在这个域不是「可选」，是「必然错」")
print("-" * 74)
r = E_unique.negate("属部门", "张三", "市场部")
print("   给 属部门 声明 unique 后：")
print("   negate(属部门, 张三, 市场部) -> %s" % r["status"])
print("      %s" % r.get("why", "")[:86])
check(r["status"] == "VIOLATION", "多值域套单值约束 -> VIOLATION")
print()
print("   不是数据脏了，是声明错了：张三确实在 3 个部门，")
print("   而「属部门 只能有一个值」这句话本身是假的。")
print("   系统如实报矛盾 —— 在这里，矛盾就是正确答案。")

print()
print("【三】closed 是唯一出路，但它要人工签字")
print("-" * 74)
r = E_closed.negate("属部门", "张三", "市场部")
ev = r.get("evidence") or {}
print("   给 属部门 声明 closed 后：")
print("   negate(属部门, 张三, 市场部) -> %s" % r["status"])
print("      %s" % r.get("why", "")[:86])
print("      证据：枚举到 %s" % "、".join(ev.get("derived") or []))
check(r["status"] == "NO", "可穷尽枚举 -> NO")
check(len(ev.get("derived") or []) == 3, "证据里记着穷尽到的 3 个部门")
print()
print("   closed 比 unique 弱：它不说「只能有一个」，只说「能数完」。代价两条：")
print("     1. 必须人工声明（data/org_closed.tsv），程序不许自己猜")
print("     2. 必须真能数完 —— 数不完就只能 UNKNOWN")

print()
print("【四】有环：没有路径环检测，靠深度上限兜底")
print("-" * 74)
print("   数据：甲部 归口 乙部、乙部 归口 甲部（data/org_cycle.tsv，单独一个库）")
print("   规则：归口链 是传递闭包，在环上是无穷的")
print()
r = E_cycle.query("归口链", "甲部", "?X", limit=8)
st = r.get("stats") or {}
print("   query(归口链, 甲部, ?X) -> %s，%d 个解"
      % (r["status"], len(r.get("solutions") or [])))
print("      nodes=%d  depth_hit=%s  上限 %d"
      % (st.get("nodes"), st.get("depth_hit"), st.get("max_depth")))
for s in r.get("solutions") or []:
    print("      %s" % s.get("X"))
check(st.get("depth_hit") is True, "环确实撞上了深度上限")
check(r["status"] == "FOUND", "但结论仍是 FOUND —— 见第五节")
print()
print("   引擎不做路径环检测。它靠 max_depth=64 兜底，跑到第 65 层停手。")
print("   这是有界搜索不是死循环：nodes 有界（131），进程不会挂。")
print("   代价是：明明只有 2 个解，也要烧 131 个节点才敢停。")

print()
print("【五】同一个 depth_hit，FOUND 无所谓，NO 是致命的")
print("-" * 74)
print("   上面那条 status=FOUND 同时 depth_hit=True。看着矛盾，其实不是：")
print()
print("     FOUND 是存在断言 —— 「甲部 归口链 到 乙部」已经被证明了。")
print("     后面还有没有别的解，不影响这句话为真。")
print()
print("     NO 是全称否定 —— 「甲部 归口链 到不了 丙部」要求把所有路径走完。")
print("     撞了深度上限等于没走完，这时说 NO 就是拿残集判假。")
print()
E_cycle_closed = engine.Engine(CYCLE, R, closed={("归口链", 2): 0})
r2 = E_cycle_closed.negate("归口链", "甲部", "丙部")
ev2 = r2.get("evidence") or {}
pr = ev2.get("probe") or {}
print("   给 归口链 也声明 closed 之后：")
print("   negate(归口链, 甲部, 丙部) -> %s" % r2["status"])
print("      %s" % r2.get("why", "")[:70])
print("      探针：depth_hit=%s  truncated=%s" % (pr.get("depth_hit"), pr.get("truncated")))
check(r2["status"] == "UNKNOWN", "环里做否定必须停在 UNKNOWN")
print()
print("   引擎里那条不对称，一条截断标志两边待遇相反：")
print("     query  的 FOUND 不看 truncated / budget_hit / depth_hit")
print("     negate 的 NO    必须三个全假才敢出")
print("   这不是实现疏漏，是两种断言的强度不同。写在这里，防以后有人「统一」掉。")

print()
print("【六】结论：18 条压出 2 个结构问题，102 条压出 0 个")
print("-" * 74)
print("   L-041  浙江 102 条，树状      4.59 倍事实 -> 4.59 倍 tries，nodes 不动")
print("   L-048  组织 18 条，多值+有环  压出「单值约束失效」和「环的兜底边界」")
print()
print("   数据量买的是「能答多少个问题」（宽度），")
print("   结构才买「能不能正确回答难的问题」（强度）。")

print()
print("=" * 74)
if FAIL:
    print("❌ %d 项未通过：" % len(FAIL))
    for f in FAIL:
        print("   -", f)
    sys.exit(1)
print("✅ 全部通过。")
print("=" * 74)