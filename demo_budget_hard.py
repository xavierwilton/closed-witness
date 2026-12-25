# -*- coding: utf-8 -*-
"""引擎级预算（default_node_budget）：把软刹车焊成硬熔断。

改前实测出来的两个洞
--------------------
1. node_budget 是**入口级软上限**。被掐断只影响「这一次进入」：父层的 for
   仍会把剩下的兄弟逐个送进 _solve，每个都在门口被挡回去，但每次进门
   先 nodes += 1。所以「预算 5」会实跑到预算之外去。
2. node_budget 掐不到 negate。negate 内部的三次 query 不传预算，
   只受 max_depth 和 CLOSED_LIMIT 管 —— 又浅又宽的高出度节点上，这两个都拦不住。

这个脚本验的是改完之后
----------------------
  C1 纯预算触发   只把预算卡在中间（深度够、CLOSED_LIMIT 够），negate 必须 UNKNOWN
  C2 硬熔断       节点数不再越过预算
  C3 零侵入       不设预算时，结果与改动前逐字一致（同一个 dict）
  C4 指纹不退化   预算截断与深度截断在 evidence 里仍然分得开
  C5 三条取证路径 本来就成立 / 单值探针 / 可穷尽探针，全部受同一个预算管

为什么 C1 的对照组是关键
------------------------
同一个库、同一个查询，只把 default_node_budget 从 None 换成 40：
没预算时它会老老实实枚举完 150 个取值，判 NO；有预算时它停在 UNKNOWN。
一改预算结论就变，说明拦下它的确实是预算，不是数据结构碰巧凑的。

构造注意：实体名一律小写。首字母大写会被 is_var 当成变量，
那样测的就不是预算了（M009 的老坑，真实数据上已经踩过一次）。
"""
import sys
import engine

FAIL = []


def check(ok, label, detail=""):
    print("   %s %s%s" % ("✅" if ok else "❌", label,
                         ("  " + detail) if detail else ""))
    if not ok:
        FAIL.append(label)


# 一个「浅而极宽」的主体：深度只有 1 层，宽度 150。
# 150 < CLOSED_LIMIT(200)，所以只要不被预算拦，它一定能穷尽。
W = 150
HUB_F = {("成员", 2): [("hub", "v%03d" % i) for i in range(1, W + 1)]}
HUB_CLOSED = {("成员", 2): 0}

# 20 条边的链 + 递归闭包。用来造「深度截断」和「必须走多步才找得到」两种局面。
DEEP_F = {("链", 2): [("n%02d" % i, "n%02d" % (i + 1)) for i in range(20)]}
DEEP_R = [engine.parse_rule("anc(X, Y) :- 链(X, Y)."),
          engine.parse_rule("anc(X, Y) :- 链(X, Z), anc(Z, Y).")]

print("=" * 74)
print("引擎级预算：硬熔断与零侵入")
print("=" * 74)

# ---------------------------------------------------------------- C1
print()
print("【C1】纯预算触发：深度够、枚举上限够，只有预算卡在中间")
print("-" * 74)

E_no = engine.Engine(HUB_F, [], closed=HUB_CLOSED)
r_no = E_no.negate("成员", "hub", "v999")
print("   不设预算：negate(成员, hub, v999) -> %s" % r_no["status"])
check(r_no["status"] == "NO", "不设预算时能穷尽 150 个取值，判 NO")

E_b = engine.Engine(HUB_F, [], closed=HUB_CLOSED, default_node_budget=40)
r_b = E_b.negate("成员", "hub", "v999")
probe = (r_b.get("evidence") or {}).get("probe") or {}
print("   预算 40 ：-> %s  budget_hit=%s  depth_hit=%s  truncated=%s"
      % (r_b["status"], probe.get("budget_hit"), probe.get("depth_hit"),
         probe.get("truncated")))
check(r_b["status"] == "UNKNOWN", "卡上预算后停在 UNKNOWN，没有拿残集判 NO")
check(probe.get("budget_hit") is True, "evidence 里点名是 budget_hit，不是一个笼统的截断")
check(probe.get("depth_hit") is False, "同时 depth_hit 为假 —— 不是撞深度顶替的")
check(probe.get("truncated") is False,
      "truncated 也为假 —— 真正的原因只有预算一处，不是 limit 起作用")

# ---------------------------------------------------------------- C2
print()
print("【C2】硬熔断：节点数不再越过预算")
print("-" * 74)

# 第二参必须留成变量。两个参数都是常量时，150 行全部在合一阶段就被否掉，
# 一次 _solve 都不会递归进去 —— 那样测到的是索引的速度，不是预算的边界。
for budget in (5, 20, 40):
    E2 = engine.Engine(HUB_F, [])
    q = E2.query("成员", "hub", "?X", limit=500, node_budget=budget)
    n = q["stats"]["nodes"]
    print("   预算 %-3d -> 实跑 nodes=%-4d budget_hit=%s"
          % (budget, n, q["stats"]["budget_hit"]))
    check(n <= budget, "预算 %d 时节点数 %d 没有越界" % (budget, n))

# ---------------------------------------------------------------- C3
print()
print("【C3】零侵入：不设预算，结果与改动前逐字一致")
print("-" * 74)

a = engine.Engine(HUB_F, [], closed=HUB_CLOSED).negate("成员", "hub", "v999")
b = engine.Engine(HUB_F, [], closed=HUB_CLOSED,
                  default_node_budget=None).negate("成员", "hub", "v999")
check(a == b, "default_node_budget=None 与不传参数返回同一个 dict")

qa = engine.Engine(HUB_F, []).query("成员", "hub", "v001")
qb = engine.Engine(HUB_F, [], default_node_budget=None).query("成员", "hub", "v001")
check(qa == qb, "query 这条路径也逐字一致")

# ---------------------------------------------------------------- C4
print()
print("【C4】指纹不退化：预算截断与深度截断仍然分得开")
print("-" * 74)

# 深链：20 条边，每层递归吃 2 个 depth，max_depth=3 必然撞顶
E_d = engine.Engine(DEEP_F, DEEP_R, closed={("anc", 2): 0}, max_depth=3)
r_d = E_d.negate("anc", "n00", "zzz")
pd = (r_d.get("evidence") or {}).get("probe") or {}
print("   深度截断：-> %s  budget_hit=%s  depth_hit=%s"
      % (r_d["status"], pd.get("budget_hit"), pd.get("depth_hit")))
check(r_d["status"] == "UNKNOWN", "深度不够时同样停在 UNKNOWN")

sig_b = (probe.get("budget_hit"), probe.get("depth_hit"), probe.get("truncated"))
sig_d = (pd.get("budget_hit"), pd.get("depth_hit"), pd.get("truncated"))
print("   两种 UNKNOWN 的探针指纹：预算 %s / 深度 %s" % (sig_b, sig_d))
check(sig_b != sig_d, "两种截断的指纹互不相同，没有被合并成一个 bulk 标记")

# ---------------------------------------------------------------- C5
print()
print("【C5】negate 的三条取证路径都受同一个预算管")
print("-" * 74)

# (a) 「本来就成立」这一步。
#
# 这里不能用「常量 + 常量」的查询造例子：两个参数都是常量时会走首参索引，
# 150 行在合一阶段就被否掉，一次 _solve 都不递归，预算根本没机会消耗 ——
# 测出来的「IS_TRUE」是索引的功劳，不是预算没生效。
# 要证明第 2 步也吃预算，必须让「本来就成立」这条判断本身需要烧节点：
# 用递归闭包，答案在 5 步之外。
E5a_ref = engine.Engine(DEEP_F, DEEP_R, closed={("anc", 2): 0}, max_depth=64)
r5a_ref = E5a_ref.negate("anc", "n00", "n05")
print("   不设预算：negate(anc, n00, n05) -> %s（答案在 5 步外）" % r5a_ref["status"])
check(r5a_ref["status"] == "IS_TRUE", "不设预算时能走完 5 步找到它，答 IS_TRUE")

E5a = engine.Engine(DEEP_F, DEEP_R, closed={("anc", 2): 0}, max_depth=64,
                    default_node_budget=3)
r5a = E5a.negate("anc", "n00", "n05")
p5a = (r5a.get("evidence") or {}).get("probe") or {}
print("   预算 3 ：-> %s  budget_hit=%s" % (r5a["status"], p5a.get("budget_hit")))
check(r5a["status"] == "UNKNOWN",
      "同一查询卡上预算就只答 UNKNOWN —— 不敢答，而不是答错")
check(p5a.get("budget_hit") is True,
      "这条同时证明第 2 步那次 query 也吃了预算"
      "（不受管的话它会走完 5 步直接 IS_TRUE）")

# (b) 单值探针
UNI_F = {("汇报", 2): [("zhang", "boss%02d" % i) for i in range(30)]}
E5b = engine.Engine(UNI_F, [], unique={("汇报", 2): 0}, default_node_budget=5)
r5b = E5b.negate("汇报", "zhang", "boss99")
print("   单值探针：-> %s  why=%s" % (r5b["status"], r5b.get("why", "")[:34]))
check(r5b["status"] == "UNKNOWN", "单值探针被预算掐断时不判假")
check("单值探针" in r5b.get("why", ""),
      "why 点名是单值探针没跑完，不是走到「没有声明」那条兜底")

# (c) 可穷尽探针（C1 已覆盖，这里只做一次显式对账）
check(probe.get("budget_hit") is True and r_b["status"] == "UNKNOWN",
      "可穷尽探针同样受管（与 C1 同一处证据）")

# ---------------------------------------------------------------- 汇总
print()
print("=" * 74)
if FAIL:
    print("失败 %d 项：" % len(FAIL))
    for f in FAIL:
        print("   - " + f)
    sys.exit(1)
print("全部通过。预算成了真正会说「不知道」的刹车，而不是一个可能被绕过的数字。")
print("=" * 74)