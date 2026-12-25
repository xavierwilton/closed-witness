# -*- coding: utf-8 -*-
"""预算 Soundness 与诊断区分度：合成数据上的性质验证。

这个脚本不测准确率，测两件事：

  A. 预算耗尽时引擎绝不撒谎
     搜索没跑完 -> 必须 UNKNOWN，绝不能因为「没找到」就吐 NO。

  B. 八类「不知道」能被诊断区分开
     同一个 UNKNOWN 底下藏着完全不同的原因，修法也不同。
     分不开，诊断就等于只说了一句「不知道」。

为什么用合成数据而不是 Wikidata
------------------------------
这两条是**性质**，不是**覆盖率**。性质在合成的极端形状上更容易被证伪：
左深右浅的树、刚好卡在边界的预算、两处故障同时发作。
真实数据补的是「规模上还成立」，那是第二步，不是这一步。

为什么边界比形状更重要
----------------------
「大部分情况对」不是 soundness，是概率。一条预算路径上只要有**任何一个刻度**
吐了 NO，「不撒谎」就是假的。所以 A3 扫的是全区间，不是抽样。

两个构造上的坑（写在前面，免得下次再踩）
----------------------------------------
1. 被问的对象必须在事实库里出现过。否则 negate 会先走「主体不存在」那条分支，
   根本测不到预算逻辑 —— 空集有两种，absent 会抢在 truncated 之前。
2. 每层递归消耗两个 depth（链 + r2）。从 n05 出发还剩 35 层，所以 40 条边的链
   实际要 max_depth=71，不是 40，也不是 80。按「边数」估深度会估错。
"""
import sys
import engine

FAIL = []


def check(ok, label, detail=""):
    print("   %s %s%s" % ("✅" if ok else "❌", label,
                         ("  " + detail) if detail else ""))
    if not ok:
        FAIL.append(label)


def mk(facts, rule_texts, **kw):
    """从字符串规则造引擎。规则全在这里，不读 data/ 下的文件。"""
    rules = [engine.parse_rule(s) for s in rule_texts]
    return engine.Engine(facts, rules, **kw)


# 40 层链 + 两条路径：一条要钻到底，一条一步命中
N_CHAIN = 40
CHAIN_F = {
    ("链", 2): [("n%02d" % i, "n%02d" % (i + 1)) for i in range(N_CHAIN)],
    ("短", 1): [("yes",)],
}
CHAIN_R = ("r(X) :- 链(X, Y), r2(Y).",
           "r2(X) :- 链(X, Y), r2(Y).",
           "r(X) :- 短(X).")
CHAIN_C = {("r", 1): 0}
DEEP_ENOUGH = 100       # D*=71（=2×35 跳+1，见 docs/MEASURED.md A2），100 留余量

# ====================================================================
# A 组：预算 soundness —— 没跑完就不许下结论
# ====================================================================
print("=" * 74)
print("A 组：预算 soundness")
print("=" * 74)
print()

# ---------------------------------------------------------------- A1
print("【A1】左深右浅：左边是深死胡同，右边浅层才轮到")
print("-" * 74)
print("构造：r(n05) 有两条路径。第一条要沿 40 层链爬到底才知道无解，")
print("      第二条（短）一步就能判，但它不匹配 n05。")
print("      深度优先先钻左边。预算卡在左边时，引擎连「左边走完了没有」都不知道。")
print()

r_full = mk(CHAIN_F, CHAIN_R, closed=CHAIN_C, max_depth=DEEP_ENOUGH).negate("r", "n05")
print("   深度足够(max_depth=%d)：negate(r,n05) -> %s" % (DEEP_ENOUGH, r_full["status"]))
check(r_full["status"] == "NO", "深度够时能穷尽，判 NO")

E_short = mk(CHAIN_F, CHAIN_R, closed=CHAIN_C, max_depth=10)
r_short = E_short.negate("r", "n05")
pr = (r_short.get("evidence") or {}).get("probe") or {}
print("   深度不足(max_depth=10)：negate(r,n05) -> %s" % r_short["status"])
print("     探针：depth_hit=%s  truncated=%s" % (pr.get("depth_hit"), pr.get("truncated")))
check(r_short["status"] == "UNKNOWN", "深度不足时停在 UNKNOWN —— 没有拿半棵树判 NO")
check(pr.get("depth_hit") is True, "探针自报 depth_hit=True，这个 UNKNOWN 的原因可辨")
print()
print("   这一臂防的就是「DFS 陷阱」：左边没搜完，右边的答案还没轮到，")
print("   此时任何「不是」都在替一棵没展开的树背书。")

print()

# ---------------------------------------------------------------- A2
print("【A2】多分支复合否定：一条分支干净失败，不能污染另一条")
print("-" * 74)
print("构造：汇总(n00,Y) 有两个来源。直连 这层很浅、一步给出 b；")
print("      边-走 这层是 30 层递归、永远无解，但要钻到底才能确认。")
print("      如果引擎看到「直连已经给出了 b」就收工，zzz 会被判 NO —— 那是错的，")
print("      因为另一条分支还没走完，它可能还藏着别的取值。")
print()

A2_N = 30
A2_F = {
    ("直连", 2): [("n00", "b")],
    ("边", 2): [("n%02d" % i, "n%02d" % (i + 1)) for i in range(A2_N)],
}
A2_R = ("汇总(X, Y) :- 直连(X, Y).",
        "汇总(X, Y) :- 边(X, Z), 走(Z, Y).",
        "走(X, Y) :- 边(X, Z), 走(Z, Y).")
A2_C = {("汇总", 2): 0}

r2_full = mk(A2_F, A2_R, closed=A2_C, max_depth=DEEP_ENOUGH).negate("汇总", "n00", "zzz")
print("   深度足够：negate(汇总,n00,zzz) -> %s" % r2_full["status"])
print("     已穷尽取值：%s" % ((r2_full.get("evidence") or {}).get("derived")))
check(r2_full["status"] == "NO", "两分支都走完、zzz 不在取值里 -> NO")

r2_short = mk(A2_F, A2_R, closed=A2_C, max_depth=10).negate("汇总", "n00", "zzz")
pr2 = (r2_short.get("evidence") or {}).get("probe") or {}
print("   深度不足：negate(汇总,n00,zzz) -> %s" % r2_short["status"])
print("     探针：depth_hit=%s  truncated=%s" % (pr2.get("depth_hit"), pr2.get("truncated")))
check(r2_short["status"] == "UNKNOWN", "一条分支被截断，整体降级 UNKNOWN，没有被干净分支带成 NO")
check(pr2.get("depth_hit") is True, "探针记下了「哪条路没走完」")

print()

# ---------------------------------------------------------------- A3
print("【A3】精确边界：扫全区间，不是抽样")
print("-" * 74)
print("先找出「刚好够穷尽」的最小深度 D*，再把 1..D*-1 的每一个刻度都跑一遍。")
print("只要其中一个刻度吐出 NO，soundness 就是假的。")
print()

D_star = None
for d in range(1, 140):
    if mk(CHAIN_F, CHAIN_R, closed=CHAIN_C, max_depth=d).negate("r", "n05")["status"] == "NO":
        D_star = d
        break

if D_star is None:
    check(False, "找不到能穷尽的深度（<140）")
else:
    print("   D* = %d（= 2×35 跳 + 1；链共 40 边，但查询从 n05 起只剩 35 跳）"
          % D_star)

    bad = []
    for d in range(1, D_star):
        s = mk(CHAIN_F, CHAIN_R, closed=CHAIN_C, max_depth=d).negate("r", "n05")["status"]
        if s != "UNKNOWN":
            bad.append((d, s))
    below = mk(CHAIN_F, CHAIN_R, closed=CHAIN_C, max_depth=D_star - 1).negate("r", "n05")
    print("   D*-1 = %d -> %s" % (D_star - 1, below["status"]))
    check(not bad, "D* 以下每一个深度都停在 UNKNOWN（共 %d 个刻度）" % (D_star - 1),
          "" if not bad else "越界刻度：%s" % bad[:5])

    r_at = mk(CHAIN_F, CHAIN_R, closed=CHAIN_C, max_depth=D_star).negate("r", "n05")
    r_over = mk(CHAIN_F, CHAIN_R, closed=CHAIN_C, max_depth=D_star + 1).negate("r", "n05")
    print("   D*   = %d -> %s" % (D_star, r_at["status"]))
    print("   D*+1 = %d -> %s" % (D_star + 1, r_over["status"]))
    check(r_at["status"] == "NO", "D* 处刚好够用，判 NO —— 边界没有多要一层")
    check(r_over["status"] == "NO", "D*+1 仍然判 NO —— 边界没有锯齿")

print()

# ---------------------------------------------------------------- A4
print("【A4】覆盖缺口与软上限：node_budget 掐不到 negate")
print("-" * 74)
print("negate 内部调 query 时不传 node_budget，只受 max_depth 和 limit 影响。")
print("所以「撞节点预算」这条路径在 negate 层是**不可达**的 —— 不是 bug，是接口现状。")
print()
q = mk(CHAIN_F, CHAIN_R, closed=CHAIN_C).query("r", "?_V", node_budget=5)
st = q["stats"]
print("   query(r,?V,node_budget=5) -> %s  budget_hit=%s  实跑 nodes=%d"
      % (q["status"], st.get("budget_hit"), st.get("nodes")))
check(st.get("budget_hit") is True, "node_budget 在 query 层有效，budget_hit 可辨")
check(q["status"] == "UNKNOWN", "被节点预算掐断时 query 也停在 UNKNOWN，不给半份答案")
print()
print("   注意 nodes=%d 大于预算 5：预算只挡「进入节点」，不挡遍历已经派生的兄弟分支。"
      % st.get("nodes"))
print("   所以 node_budget 是**软上限**，超出量取决于回溯宽度。要当下限用，得按最坏宽度留余量。")
print()
print("   想验证 negate 在节点预算下的行为，得给 Engine 加 default_node_budget，")
print("   那是改引擎 —— 本轮不做，先把缺口写明。")

print()

# ====================================================================
# B 组：诊断区分度 —— 八类「不知道」必须长得不一样
# ====================================================================
print("=" * 74)
print("B 组：诊断区分度")
print("=" * 74)
print()


def fingerprint(r):
    """一次返回的「诊断指纹」。两个不同故障不该撞出同一个指纹。"""
    ev = r.get("evidence") or {}
    pr = ev.get("probe") or {}
    st = r.get("stats") or {}
    if r["status"] == "NO":
        tail = "空集" if ev.get("derived") == [] else "有值"
    else:
        tail = ""
    return (r["status"],
            "未注册" if (r.get("unknown_predicate") or st.get("unknown_predicate")) else "",
            "类型不符" if ev.get("ill_typed") else "",
            "种类未登记" if ev.get("sort_missing") else "",
            "主体不存在" if ev.get("absent") else "",
            "撞深度" if pr.get("depth_hit") else "",
            "被截断" if pr.get("truncated") else "",
            "无声明" if "没有对" in (r.get("why") or "") else "",
            tail)


# 底料：一个能注册「汇报」的最小库
BASE = {("汇报", 2): [("张三", "李四")]}

# D7 专用小库：孤点 在事实库里出现过，但 r 在它上面没有任何取值
D7_F = {
    ("链", 2): [("m00", "m01"), ("m01", "m02")],
    ("短", 1): [("yes",)],
    ("挂靠", 1): [("孤点",)],
}

cases = []

# D1 缺规则 / 谓词未注册
cases.append(("D1 缺规则：谓词压根没注册",
              mk(BASE, ()).negate("不存在的谓词", "a"), "UNKNOWN"))

# D2 类型不符（sig 的 key 是谓词字符串，不是元组）
cases.append(("D2 类型不符：行政区出现在「人」位",
              mk(BASE, (), sorts={"昆山市": "行政区带"},
                 sig={"汇报": {0: "人"}}).negate("汇报", "昆山市", "张三"), "ILL_TYPED"))

# D3 种类未登记
cases.append(("D3 种类未登记：种类表里没登记它",
              mk(BASE, (), sig={"汇报": {0: "人"}}).negate("汇报", "黑户", "张三"), "UNKNOWN"))

# D4 缺封闭声明
cases.append(("D4 缺封闭声明：没说这个关系能穷尽",
              mk(BASE, ()).negate("汇报", "张三", "赵六"), "UNKNOWN"))

# D5 预算截断
cases.append(("D5 预算截断：树没展开完",
              mk(CHAIN_F, CHAIN_R, closed=CHAIN_C, max_depth=10).negate("r", "n05"), "UNKNOWN"))

# D6 主体不存在
cases.append(("D6 缺事实(主体不存在)：库里没这个词",
              mk(CHAIN_F, CHAIN_R, closed=CHAIN_C, max_depth=DEEP_ENOUGH)
              .negate("r", "查无此人"), "UNKNOWN"))

# D7 主体在库但零取值 —— 唯一允许判假的那种空集
cases.append(("D7 真否定(枚举为空)：主体在库、确实没有取值",
              mk(D7_F, CHAIN_R, closed=CHAIN_C, max_depth=DEEP_ENOUGH)
              .negate("r", "孤点"), "NO"))

# D8 枚举有值但不含目标
cases.append(("D8 真否定(枚举有值)：b 在那儿，但没有 zzz",
              mk(A2_F, A2_R, closed=A2_C, max_depth=DEEP_ENOUGH)
              .negate("汇总", "n00", "zzz"), "NO"))

fps = {}
for label, r, want in cases:
    fps.setdefault(fingerprint(r), []).append(label)
    print("   %-34s -> %-10s %s" % (label, r["status"], (r.get("why") or "")[:42]))
    check(r["status"] == want, "%s 的状态是 %s" % (label.split("：")[0], want))

print()
print("   八类指纹去重后剩 %d 个：" % len(fps))
for f, ls in fps.items():
    print("      %s" % (" + ".join(ls)))
check(len(fps) == len(cases),
      "八类故障指纹互不相同（%d/%d）" % (len(fps), len(cases)),
      "" if len(fps) == len(cases) else "有故障撞了同一个指纹")

print()

# ---------------------------------------------------------------- B2
print("【B2】双故障叠加：优先级必须可预测")
print("-" * 74)
print("单故障能分开只是及格线。工程里出问题的是两处同时坏。")
print("引擎的检查顺序是固定的：注册 -> 类型 -> 是不是本来就成立 -> 单值 -> 可穷尽 -> 无声明。")
print("双故障时应该是**靠前的层赢**，而不是随机报一个。")
print()

# ① 未注册 + 树截断：注册检查在最前
r = mk(CHAIN_F, CHAIN_R, closed=CHAIN_C, max_depth=5).negate("压根没这个谓词", "x")
f = fingerprint(r)
print("   ① 未注册 + 低深度     -> %-10s %s" % (r["status"], "未注册" if f[1] else "（未标未注册）"))
check(f[1] == "未注册", "未注册优先于深度：报的是接线问题，不是跑不完")

# ② 类型不符 + 低深度
r = mk(CHAIN_F, CHAIN_R, closed=CHAIN_C, max_depth=5,
       sorts={"昆山市": "行政区带"}, sig={"r": {0: "整数"}}).negate("r", "昆山市")
f = fingerprint(r)
print("   ② 类型不符 + 低深度  -> %-10s %s" % (r["status"], "类型不符" if f[2] else "（未标类型不符）"))
check(f[2] == "类型不符", "类型检查优先于枚举：问错了就不该进搜索")

# ③ 无声明 + 深查询：压根不进枚举
r = mk(A2_F, A2_R, max_depth=5).negate("汇总", "n00", "zzz")
f = fingerprint(r)
print("   ③ 无声明 + 低深度    -> %-10s %s" % (r["status"], "无声明" if f[7] else "（未标无声明）"))
check(f[7] == "无声明", "无声明是静态判断，不受深度影响")

# ④ 截断 + 主体在场
big = [("张三", "x%03d" % i) for i in range(260)]
r = mk({("汇报", 2): big}, (), closed={("汇报", 2): 0}).negate("汇报", "张三", "zzz")
f = fingerprint(r)
pr = (r.get("evidence") or {}).get("probe") or {}
print("   ④ 截断 + 主体在场    -> %-10s 被截断=%s  主体不存在=%s"
      % (r["status"], bool(pr.get("truncated")),
         bool((r.get("evidence") or {}).get("absent"))))
check(f[6] == "被截断", "取证不完整时先报截断，不往下判")
check(not f[4], "截断时没有再叠加「主体不存在」—— 原因只报最靠前的那一个")

print()
print("   四条都符合固定顺序，没有出现「两处故障互相吞掉」的随机行为。")
print("   这不是因为代码里写了优先级表，而是因为检查顺序是线性的、早退的。")

print()
print("=" * 74)
if FAIL:
    print("不通过：%d 条断言失败" % len(FAIL))
    for f in FAIL:
        print("   -", f)
    sys.exit(1)
print("全部通过。两条性质成立：")
print("  1. 预算不足的每一个刻度上都只出 UNKNOWN，没有一处误判 NO；")
print("  2. 八类失败原因各自有指纹，双故障时按固定顺序报最靠前的那一层。")
print("=" * 74)