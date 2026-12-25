# -*- coding: utf-8 -*-
"""L-050 用现成机制做程序分析：这段代码哪里用了没声明的变量

边界先说清楚
------------
这个引擎不会「理解」自然语言，也不会从代码里自己学出规则。
它只会合一和回溯。所以「教它编程」的现实版本是：

    人把程序结构形式化成事实，它按规则推到结论。

这一节证明的是这条路能走通，而且不用加任何新机制 ——
「变量在 N 处有没有被声明过」正好是 closed（可穷尽枚举）的典型用法。

数据
----
    data/code_facts.tsv   3 条语句 + 3 条先后关系（手写，代表一棵极简 AST）
    data/code_rules.pl    1 条规则：N 之前有人赋过值，就算已声明
    data/code_closed.tsv  先声明/2 固定第 0 位（固定变量，枚举语句号）

为什么这算「它自己推理」
------------------------
    「乙 在第 2 行使用时未声明」这句话，引擎库里没有直接写着。
    它是从「乙 从未被赋值」+「先声明 可以穷尽枚举」+「枚举为空即假」
    三条拼出来的。换个代码，同一条规则不用改。

跑法：py -3.12 demo_code.py
"""
import sys

import engine

FAIL = []


def check(ok, label, detail=""):
    print("   %s %s%s" % ("✅" if ok else "❌", label, ("  " + detail) if detail else ""))
    if not ok:
        FAIL.append(label)


F = engine.load_facts("data/code_facts.tsv")
R = engine.load_rules("data/code_rules.pl")
CLOSED = engine.load_closed("data/code_closed.tsv")
E = engine.Engine(F, R, closed=CLOSED)

print("=" * 74)
print("L-050 程序分析：这段代码哪里用了没声明的变量")
print("=" * 74)
print()
print("被分析的代码（手写成事实，代表一棵极简 AST）：")
print()
print("    1   甲 = ...")
print("    2   ... 乙 ...        <- 乙 从没被赋值过")
print("    3   ... 甲 ...")
print()
print("数据：data/code_facts.tsv 6 条（3 条语句 + 3 条先后关系）")
print("规则：先声明(V, N) :- 语句(M, 赋值, V), 之前(M, N).")
print("声明：先声明/2 固定第 0 位（固定变量，枚举语句号）")
print()
print("   语句 用 3 元而不是 语句(M, 赋值(V)) —— 复合项里的对象引擎认不出来，")
print("   第五节会把这件事单独量一遍。")
print()

# ---------------------------------------------------------------- 节一
print("【一】先问「甲 在第 3 行时声明了吗」")
print("-" * 74)
r = E.negate("先声明", "甲", "3")
print("   negate(先声明, 甲, 3) -> %s" % r["status"])
print("      %s" % r.get("why", "")[:78])
check(r["status"] == "IS_TRUE", "甲 在第 3 行之前确实赋过值")

print()
print("【二】再问「乙 在第 2 行时声明了吗」")
print("-" * 74)
r = E.negate("先声明", "乙", "2")
ev = r.get("evidence") or {}
print("   negate(先声明, 乙, 2) -> %s" % r["status"])
print("      %s" % r.get("why", "")[:78])
print("      证据：枚举到 %s（空集）" % (ev.get("derived") or []))
check(r["status"] == "NO", "乙 在第 2 行之前没有任何赋值 -> 未定义")
check((ev.get("derived") or []) == [], "证据里记着「枚举为空」，不是「没查」")

print()
print("【三】边界：第 1 行之前什么都没有")
print("-" * 74)
r = E.negate("先声明", "甲", "1")
print("   negate(先声明, 甲, 1) -> %s" % r["status"])
print("      %s" % r.get("why", "")[:78])
check(r["status"] == "NO", "第 1 行之前，甲 也还没声明")

print()
print("【四】换一段代码，同一条规则不用改")
print("-" * 74)
F2 = {("语句", 3): [("1", "赋值", "丙"), ("2", "使用", "丙")],
      ("之前", 2): [("1", "2")]}
E2 = engine.Engine(F2, R, closed=CLOSED)
r = E2.negate("先声明", "丙", "2")
print("   代码改成「1 丙=...，2 ...丙...」后：")
print("   negate(先声明, 丙, 2) -> %s" % r["status"])
check(r["status"] == "IS_TRUE", "同一条规则直接适用，不用改")
print()
print("   这就是规则和代码的区别：规则描述的是「什么样的代码算对」，")
print("   代码换了，规则不动。加一条新检查 = 加一条规则。")

print()
print("【五】一个必须记下来的边界：复合项里的对象，引擎认不出来")
print("-" * 74)
print("   把语句写成 语句(M, 赋值(甲))（复合项）而不是 语句(M, 赋值, 甲)（拆开），")
print("   会发生什么：")
F_NEST = {("语句", 2): [("1", "赋值(甲)"), ("2", "使用(乙)")],
          ("之前", 2): [("1", "2")]}
E_NEST = engine.Engine(F_NEST, engine.load_rules("data/code_rules.pl"), closed=CLOSED)
r = E_NEST.negate("先声明", "乙", "2")
print("   negate(先声明, 乙, 2) -> %s" % r["status"])
print("      %s" % r.get("why", "")[:90])
check(r["status"] == "UNKNOWN", "复合项里的对象被判「不在库中」，保守停在 UNKNOWN")
print()
print("   方向是安全的（该说不知道时说了不知道），但理由是错的：")
print("   乙 明明在 使用(乙) 里出现过，只是没作为顶层参数出现。")
print("   引擎判断「这个对象存在吗」时只扫顶层参数，不递归进复合项。")
print()
print("   所以写数据时有一条约定：**要被当成对象追问的，必须放在顶层参数位**。")
print("   把 语句(M, 赋值(V)) 拆成 语句(M, 赋值, V) 就是这个道理。")

print()
print("【六】这条路走不到哪里")
print("-" * 74)
print("   能做的：把程序结构翻译成事实，它按规则推结论 —— 这是静态分析。")
print("   做不到的：从源代码文本自动抽出这些事实，那是解析器 + 语义分析的活；")
print("             从一堆代码里自己归纳出规则，那是一阶逻辑引擎不会的学习。")
print()
print("   所以「教它编程」的正确理解是：")
print("     人会写的形式化规则，它能推得很准、很快、且每一步可追溯；")
print("     人不会写的形式化，它也变不出来。")
print()
print("   自修改同理：它只能改「已经被形式化成事实的那部分自己」。")
print("   想让它改 engine.py，engine.py 的结构得先变成事实。")

print()
print("=" * 74)
if FAIL:
    print("❌ %d 项未通过：" % len(FAIL))
    for x in FAIL:
        print("   -", x)
    sys.exit(1)
print("✅ 全部通过。")
print("=" * 74)