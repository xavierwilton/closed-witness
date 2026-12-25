# -*- coding: utf-8 -*-
"""M009：大写取值撞上变量写法，引擎不再静默。

这条坑的来历
------------
引擎沿用 Prolog 的约定：首字母大写 = 变量。中文没有大小写，这条约定在中文
数据上从没出过事。一接真实图谱就出事 —— DBpedia / Wikidata 的实体名习惯大写
开头，`Category:Chess` 会被当成变量，匹配任意值。

2026-12-26 实测（见 docs/REAL_TOPO.md 障碍 #2）：200 条**根本不存在的边**，
全部返回 IS_TRUE，没有一条异常。结果看上去非常正常，只是全错。

为什么修法不是改文法
--------------------
把 is_var 收紧成只认 `?` 前缀，要重写所有规则、所有 demo 里的变量、以及所有
查询调用（统计过：41 个 py 文件、`parse_rule` 5 处、双引号内大写标识符 1852
处）。而真正的问题从来不是「大写能当变量」，是**两种意思撞在一起时没人吭声**。

所以这里只做一件事：一个大写开头的参数，如果**确实在事实库里作为取值出现过**，
它就有歧义，一律报 ILL_TYPED，让调用方自己决定。不改文法，旧库一行不用动。

怎么读这个文件
--------------
每一节先打印实测，再断言。任何一条断言不成立就 exit 1。
"""
import sys
import engine

FAIL = []


def check(ok, label, detail=""):
    print("   %s %s%s" % ("✅" if ok else "❌", label, ("  " + detail) if detail else ""))
    if not ok:
        FAIL.append(label)


print("=" * 74)
print("M009 大写取值与变量写法撞车：从静默到明说")
print("=" * 74)

# ---------------------------------------------------------------- 节一
print()
print("【一】真实形状：DBpedia 风格的实体名")
print("-" * 74)
DB = {("broader", 1): [("Category:Chess",), ("Category:Games",)]}
E = engine.Engine(DB, [])
r = E.query("broader", "Category:Chess")
print("   数据里有 'Category:Chess'，查 broader(Category:Chess)")
print("     ->", r["status"], "| evidence:", r.get("evidence"))
check(r["status"] == "ILL_TYPED", "不再静默当变量，入口直接判 ILL_TYPED")
check(r.get("evidence", {}).get("var_ambiguous") == ["Category:Chess"],
      "evidence 点名是哪几个 token 有歧义")

r_var = E.query("broader", "?X")
print("   查 broader(?X)（明确写 ? 变量）  ->", r_var["status"], "| 解:", r_var.get("solutions"))
check(r_var["status"] == "FOUND" and len(r_var.get("solutions") or []) == 2,
      "变量写法照常工作，拦的是歧义不是大写")

# ---------------------------------------------------------------- 节二
print()
print("【二】退路一：加 _ 前缀当常量")
print("-" * 74)
DB2 = {("broader", 1): [("_Category:Chess",), ("_Category:Games",)]}
E2 = engine.Engine(DB2, [])
r2 = E2.query("broader", "_Category:Chess")
print("   数据与查询都写成 '_Category:Chess'  ->", r2["status"])
check(r2["status"] in ("FOUND", "IS_TRUE"),
      "'_' 前缀让首字符既不是大写也不是 ?，歧义消失，查询正常命中")

# ---------------------------------------------------------------- 节三
print()
print("【三】退路二：全小写")
print("-" * 74)
E3 = engine.Engine({("broader", 1): [("category_chess",)]}, [])
r3 = E3.query("broader", "category_chess")
print("   查 broader(category_chess)  ->", r3["status"])
check(r3["status"] in ("FOUND", "IS_TRUE"), "小写不受影响")

# ---------------------------------------------------------------- 节四
print()
print("【四】negate 走同一个判据，不会绕过去")
print("-" * 74)
r4 = E.negate("broader", "Category:Chess")
print("   negate(broader, Category:Chess)  ->", r4["status"], "| evidence:", r4.get("evidence"))
check(r4["status"] == "ILL_TYPED",
      "否定入口也拦 —— 否则「查得到就报错、查不到就静默判」比不修更糟")

# ---------------------------------------------------------------- 节五
print()
print("【五】零误伤：大写取值在那儿，但我问的是别的")
print("-" * 74)
r5 = E.query("broader", "something_else")
print("   数据里仍有 'Category:Chess'，查 broader(something_else)  ->", r5["status"])
check(r5["status"] != "ILL_TYPED",
      "只有「同名撞上」才拦；大写取值存在本身不构成问题")

# ---------------------------------------------------------------- 节六
print()
print("【六】零误伤：中文库完全不受影响")
print("-" * 74)
ZH = {("上级", 2): [("余杭区", "杭州市"), ("杭州市", "浙江省")]}
E6 = engine.Engine(ZH, engine.load_rules("rules.pl"))
r6 = E6.query("上级", "余杭区", "?X")
print("   查 上级(余杭区, ?X)  ->", r6["status"], "| 解:", r6.get("solutions"))
check(r6["status"] in ("FOUND", "IS_TRUE"), "中文没有大小写，判据根本触发不到")
check(E6.upper_literals == set(), "中文库的 upper_literals 为空集 —— 这项检查不花钱")

# ---------------------------------------------------------------- 节七
print()
print("【七】规则体里的大写变量不受影响")
print("-" * 74)
R7 = [engine.parse_rule("祖(X, Y) :- 父(X, Y)."),
      engine.parse_rule("祖(X, Y) :- 父(X, Z), 祖(Z, Y).")]
E7 = engine.Engine({("父", 2): [("a", "b"), ("b", "c")]}, R7)
r7 = E7.query("祖", "a", "?Y")
print("   规则写 祖(X, Y) :- ...，查 祖(a, ?Y)  ->", r7["status"], "| 解:", r7.get("solutions"))
check(r7["status"] == "FOUND" and len(r7.get("solutions") or []) == 2,
      "规则里的 X/Y 是引擎内部变量，检查只作用于调用方传进来的参数")

print()
print("=" * 74)
if FAIL:
    print("不通过：%d 条断言失败" % len(FAIL))
    for f in FAIL:
        print("   -", f)
    sys.exit(1)
print("全部通过。结论：歧义从「静默算错」变成「入口报错」，")
print("        旧库零改动（默认无大写取值时这项检查一行都不执行）。")
print("=" * 74)