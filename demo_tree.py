# -*- coding: utf-8 -*-
"""L-027 证明树：把流水账变成能分叉的尸体解剖图

流水账的问题不是信息少，是信息混在一起。
`上级链(浦东新区, ?Y)` 同时走两条规则：

    规则 1  上级链(X,Y) :- 上级(X,Y)            -> 成功
    规则 2  上级链(X,Y) :- 上级(X,Z), 上级链(Z,Y) -> 上级(上海市) 失败，整条死

trace 里这些记录按深度排在一起，看得出「第 4 层有个 no_match」，
但看不出这个 no_match 属于哪条支路、那条支路的其余部分是不是也死了。

树把人不能混的东西分开：
    rule 节点成功     -> 这条支路走通了
    rule_failed 节点  -> 这条支路头对上了、体全死
    fact_dead 节点    -> 事实对上了、但它后面的目标全死

零侵入：parent=None 时 _solve 一个字典都不分配，执行序列与改动前逐位一致。
"""

import engine

E = engine.boot("identity.tsv", "facts.tsv", "rules.pl",
                unique_path="data/unique.tsv")
GEO = engine.load_rules("rules_geo.pl")
if GEO:
    E = engine.Engine(E.facts, list(E.rules) + list(GEO), unique=E.unique)

LINE = "=" * 74
MARK = {"root": "根", "solved": "解", "fact": "事实", "fact_dead": "事实·后续全死",
        "rule": "规则", "rule_failed": "规则·体全死", "no_fact": "无此关系",
        "no_match": "无匹配行", "budget": "撞预算", "depth_max": "撞深度",
        "ok": "通过", None: "未定"}


def walk(node, depth=0, out=None, maxn=80):
    if out is None:
        out = []
    if len(out) >= maxn:
        if not out or out[-1] != "  ...（树太大，截断显示）":
            out.append("  ...（树太大，截断显示）")
        return out
    out.append("%s[%s] %s%s"
               % ("  " * depth, MARK.get(node["status"], node["status"]),
                  node["goal"],
                  ("   <- " + node["detail"]) if node.get("detail") else ""))
    for c in node.get("children", []):
        walk(c, depth + 1, out, maxn)
    return out


def show(tree, maxn=80):
    for line in walk(tree, 0, None, maxn):
        print("  " + line)


print(LINE)
print("一、成功查询：结论有出处，一条条能对上")
print(LINE)
q = E.query("上级链", "昆山市", "?Y", limit=1, want_tree=True)
print("  上级链(昆山市, ?Y)  ->  %s（%d 节点）"
      % (q["status"], q["stats"]["nodes"]))
print("  解：%s" % ("、".join("、".join(v.values()) for v in q["solutions"])))
print()
print("  证明树：")
show(q["tree"])
print()
print("  读法：根下面每一条 rule 是一次「规则头对上了」；")
print("  rule 下面的 fact 是它为了满足规则体第一个目标而命中的事实；")
print("  再下面是后续目标的展开，一直到「解」这个叶子。")
print()

print(LINE)
print("二、失败查询：两条支路，一条通一条死，树里分得开")
print(LINE)
q = E.query("上级链", "浦东新区", "?Y", limit=8, want_tree=True)
print("  上级链(浦东新区, ?Y)  ->  %s（%d 节点）"
      % (q["status"], q["stats"]["nodes"]))
print("  解：%s" % ("、".join("、".join(v.values()) for v in q["solutions"])))
print()
print("  证明树：")
show(q["tree"], maxn=60)
print()

print(LINE)
print("三、和流水账对比：同样的信息，混不混在一起")
print(LINE)
qt = E.query("上级链", "浦东新区", "?Y", limit=8, want_trace=True)
print("  流水账里的卡点（trace.misses）：")
for m in qt["trace"]["misses"]:
    print("    第 %d 层  %-12s %s" % (m["d"], m["ev"], m["goal"]))
print()
print("  -> 第 3 层那个 no_match `上级(上海市, ?Y)` 属于哪条支路？")
print("     光看这张表答不上来，因为它和「规则1的成功记录」混在同一个列表里。")
print()
q2 = E.query("上级链", "浦东新区", "?Y", limit=8, want_tree=True)
tree = q2["tree"]
rules = tree["children"][0]["children"] if tree["children"] else []
print("  树里同样的位置：")
for i, n in enumerate(rules):
    if n["status"] == "rule":
        tag = "走通"
    elif n["status"] == "rule_failed":
        tag = "整条死"
    elif n["status"] == "ok":
        tag = "有产出"
    else:
        tag = n["status"]
    print("    支路 %d  [%s] %s  (%s)" % (i + 1, MARK.get(n["status"], n["status"]),
                                          n["goal"], tag))
print()
print("  -> 哪条支路死了，一眼就看出来。")
print()

print(LINE)
print("四、零侵入验证：不带树 vs 带树，搜索成本必须一模一样")
print(LINE)
cases = [
    ("上级链", "昆山市", "?Y"),
    ("上级链", "浦东新区", "?Y"),
    ("省会归属", "余杭区", "?C"),
    ("上级", "昆山市", "?Y"),
    ("所在省", "浦东新区", "?P"),
]
print("  %-24s %-14s %-14s %s" % ("查询", "不带树 n/t", "带树 n/t", "一致"))
all_same = True
for pred, a, b in cases:
    r1 = E.query(pred, a, b, limit=8)
    r2 = E.query(pred, a, b, limit=8, want_tree=True)
    s1 = "%d/%d" % (r1["stats"]["nodes"], r1["stats"]["tries"])
    s2 = "%d/%d" % (r2["stats"]["nodes"], r2["stats"]["tries"])
    same = (s1 == s2) and (r1["status"] == r2["status"])
    all_same = all_same and same
    print("  %-24s %-14s %-14s %s"
          % ("%s(%s, %s)" % (pred, a, b), s1, s2, "是" if same else "**否**"))
print()
if all_same:
    print("  -> 建树不吃搜索成本，只是把走过的路记下来。")
else:
    print("  -> **建树改变了搜索行为**，必须查。")
print()
print("  注意这里比的是「节点数、尝试次数、结论」，不是内存。")
print("  建树当然会多分配字典 —— 那是 O(节点) 的空间，跟搜索规模同阶，不会爆。")
print()

print(LINE)
print("五、树的规模")
print(LINE)
print("  %-24s %-10s %-10s" % ("查询", "引擎节点", "树节点数"))
for pred, a, b in cases:
    q = E.query(pred, a, b, limit=8, want_tree=True)

    def cnt(n):
        return 1 + sum(cnt(c) for c in n.get("children", []))

    print("  %-24s %-10d %-10d" % ("%s(%s, %s)" % (pred, a, b),
                                   q["stats"]["nodes"], cnt(q["tree"])))
print()
print("  树节点数和引擎节点数同量级，不是指数膨胀 ——")
print("  因为每个节点只在「这个目标被真正展开」时建一次，回溯不重复建。")