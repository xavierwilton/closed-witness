# -*- coding: utf-8 -*-
"""L-049 让它自己说为什么：诊断从代码搬进规则

问题
----
引擎已经能分出几种「推不出」的原因，但那全写在 Python 分支里。
换句话说，「说出推不出什么」这个能力是工程师写死的，引擎只是照办。

这一节改的东西很小：Python 只负责把一次查询的**原始观测**抄成事实
（状态是什么、有没有跑完、有没有声明约束），
「为什么」和「该怎么修」全交给 data/why_rules.pl 推。

差别在哪
--------
    写在代码里：加一种新原因要改引擎 -> 指纹变 -> 所有基线重跑
    写在规则里：加一种新原因只加两行数据 -> 引擎不动 -> 还能被 checkup 扫

观测事实不含任何判断：

    观测(状态, unknown)      <- 机械抄写
    观测(没跑完, true)        <- 机械抄写
    观测(有约束, false)       <- 机械抄写

跑法：py -3.12 demo_why.py
"""
import sys

import engine

FAIL = []


def check(ok, label, detail=""):
    print("   %s %s%s" % ("✅" if ok else "❌", label, ("  " + detail) if detail else ""))
    if not ok:
        FAIL.append(label)


WHY = engine.load_rules("data/why_rules.pl")

E_reg = engine.build("facts.tsv", "rules.pl", unique_path="data/unique.tsv")
E_sig = engine.Engine(engine.load_facts("data/mi_facts.tsv"),
                      engine.load_rules("data/mi_rules.pl"),
                      sorts=engine.load_sorts("data/sorts.tsv"),
                      sig=engine.load_sig("data/sig.tsv"))
ORG_F = engine.load_facts("data/org_facts.tsv")
ORG_R = engine.load_rules("data/org_rules.pl")
E_org = engine.Engine(ORG_F, ORG_R)
E_org_closed = engine.Engine(ORG_F, ORG_R,
                             closed=engine.load_closed("data/org_closed.tsv"))
E_cycle_closed = engine.Engine(engine.load_facts("data/org_cycle.tsv"), ORG_R,
                               closed={("归口链", 2): 0})


def observe(E, pred, args, result):
    """把一次返回机械地抄成观测事实。这里不许做判断 —— 判断全在规则里。"""
    st = (result.get("status") or "").lower()
    stats = result.get("stats") or {}
    ev = result.get("evidence") or {}
    probe = ev.get("probe") or {}
    key = (pred, len(args))
    not_done = any([stats.get("truncated"), stats.get("budget_hit"),
                    stats.get("depth_hit"), probe.get("truncated"),
                    probe.get("budget_hit"), probe.get("depth_hit")])
    has_rule = key in (E.unique or {}) or key in (E.closed or {})
    unrouted = bool(stats.get("unknown_predicate"))
    no_sort = bool(stats.get("sort_missing") or probe.get("sort_missing"))
    return [("状态", st),
            ("没跑完", "true" if not_done else "false"),
            ("有约束", "true" if has_rule else "false"),
            ("谓词未注册", "true" if unrouted else "false"),
            ("种类未登记", "true" if no_sort else "false")]


def ask_why(E, pred, args, result):
    """造观测 -> 规则推原因 -> 规则推修法。返回 (原因, 修法, 观测)。"""
    obs = observe(E, pred, args, result)
    facts = {("观测", 2): list(obs)}
    W = engine.Engine(facts, WHY)
    rc = W.query("原因", "?R")
    sols = rc.get("solutions") or []
    cause = sols[0]["R"] if sols else None
    rf = W.query("修法", "?F")
    fs = rf.get("solutions") or []
    fix = fs[0]["F"] if fs else None
    return cause, fix, obs


def show(tag, E, pred, args, result):
    cause, fix, obs = ask_why(E, pred, args, result)
    print("   %s" % tag)
    print("      引擎只说了：%s" % (result.get("status") or ""))
    print("      观测：%s" % "  ".join("%s=%s" % (k, v) for k, v in obs))
    print("      自己推出原因：%s" % (cause or "（无）"))
    print("      自己推出修法：%s" % (fix or "（无）"))
    return cause, fix


print("=" * 74)
print("L-049 让它自己说为什么：观测是抄的，判断是推的")
print("=" * 74)
print()
print("规则库：data/why_rules.pl（6 条原因 + 6 条修法，不含任何领域名）")
print()

# ---------------------------------------------------------------- 节一
print("【一】这条关系根本没接线")
print("-" * 74)
r = E_reg.query("根本不存在的关系", "甲", "乙")
c, f = show("query(根本不存在的关系, 甲, 乙)", E_reg, "根本不存在的关系", ("甲", "乙"), r)
check(c == "谓词未注册", "推出「谓词未注册」")
check(f == "先接线", "推出修法「先接线」")

print()
print("【二】问题本身不成句")
print("-" * 74)
r = E_sig.query("汇报", "昆山市", "?X")
c, f = show("query(汇报, 昆山市, ?X)", E_sig, "汇报", ("昆山市", "?X"), r)
check(c == "类型不符", "推出「类型不符」")
check(f == "检查问的对象对不对", "推出修法「检查问的对象对不对」")

print()
print("【三】不知道这个对象是什么")
print("-" * 74)
r = E_sig.query("汇报", "路人甲", "?X")
c, f = show("query(汇报, 路人甲, ?X)", E_sig, "汇报", ("路人甲", "?X"), r)
check(c == "种类未登记", "推出「种类未登记」")
check(f == "补种类登记", "推出修法「补种类登记」")

print()
print("【四】关系能判假，但没人声明它可以判假")
print("-" * 74)
r = E_org.negate("属部门", "张三", "市场部")
c, f = show("negate(属部门, 张三, 市场部)  [无约束]", E_org, "属部门", ("张三", "市场部"), r)
check(c == "没声明约束", "推出「没声明约束」")
check(f == "加约束声明", "推出修法「加约束声明」")

print()
print("【五】声明了约束，但主体本身不在库里")
print("-" * 74)
r = E_org_closed.negate("属部门", "查无此人", "市场部")
c, f = show("negate(属部门, 查无此人, 市场部)  [有约束]",
            E_org_closed, "属部门", ("查无此人", "市场部"), r)
check(c == "缺事实", "推出「缺事实」")
check(f == "补数据", "推出修法「补数据」")

print()
print("【六】枚举没跑完，结论不算数")
print("-" * 74)
r = E_cycle_closed.negate("归口链", "甲部", "丙部")
c, f = show("negate(归口链, 甲部, 丙部)  [环里撞深度]",
            E_cycle_closed, "归口链", ("甲部", "丙部"), r)
check(c == "没跑完", "推出「没跑完」")
check(f == "提高预算或接受不知道", "推出修法「提高预算或接受不知道」")

print()
print("【七】六种失败，六种原因，六种修法")
print("-" * 74)
print("   谓词未注册      -> 先接线")
print("   类型不符        -> 检查问的对象对不对")
print("   种类未登记      -> 补种类登记")
print("   没声明约束      -> 加约束声明")
print("   缺事实          -> 补数据")
print("   没跑完          -> 提高预算或接受不知道")
print()
print("   这六条没有一条写在 engine.py 里。引擎只交出 status / stats / evidence，")
print("   剩下的全在 data/why_rules.pl 里推 —— 加减一条原因不用碰引擎。")

print()
print("=" * 74)
if FAIL:
    print("❌ %d 项未通过：" % len(FAIL))
    for x in FAIL:
        print("   -", x)
    sys.exit(1)
print("✅ 全部通过。")
print("=" * 74)