# -*- coding: utf-8 -*-
"""L-031 第二领域压力测试：多重汇报（矩阵组织）。

为什么要挑这个领域
------------------
现有架构有一个从没被挑战过的假设：**层级是树**。
中国行政区划恰好严格单继承，所以 data/unique.tsv 里那三条单值约束
是领域本身"送"的，不是架构验证过的。
一个真实组织里，一个人可以同时向两个上级汇报，两条线最后又汇到同一个更高层 ——
这是菱形，不是树。这一节就是拿菱形去顶那个假设。

怎么读这个文件
--------------
每一节先打印实测，再断言。任何一条断言不成立就 exit 1。
断言里出现的"改前"数字都注明来自哪个快照，不是凭记忆写的。
"""
import sys
import engine

FAIL = []


def check(ok, label, detail=""):
    print("   %s %s%s" % ("✅" if ok else "❌", label, ("  " + detail) if detail else ""))
    if not ok:
        FAIL.append(label)


print("=" * 74)
print("L-031 第二领域压力测试：多重汇报（矩阵组织）")
print("=" * 74)

# ---------------------------------------------------------------- 节一
print()
print("【一】先排掉一个会让整轮实验作废的坑：命名判据")
print("-" * 74)
print("engine.is_var() 判据是「首字母大写 或 ? 开头」。")
print("所以英文大写开头的对象名会被静默当成变量 —— 这不是新发现（L-026 登记过 Grace），")
print("但用它来构造实验数据，会把「查某个具体节点」变成「全域搜索」，结论全是假的。")
print()
for name in ("L0a", "l0a", "甲区", "赵六", "Grace", "?X"):
    print("   %-8s is_var = %s" % (name, engine.is_var(name)))
print()
check(engine.is_var("L0a") is True, "大写开头 L0a 被判为变量（已知限制）")
check(engine.is_var("l0a") is False, "小写开头 l0a 是常量")
check(engine.is_var("甲区") is False, "中文对象名不受影响")

# 实证：同一个谓词，常量位写成大写开头会被当成「找任意主体」。
# 这条坑以前是静默的：查询照常返回 IS_TRUE / 解，看不出任何异常。
# 现在引擎在入口就拦下来（_var_ambiguity），因为「L0a」既是库里的取值、
# 又长得像变量 —— 两种意思撞在一起时，引擎不替调用方猜。
F = engine.load_facts("data/mi_facts.tsv")
R = engine.load_rules("data/mi_rules.pl")
E = engine.Engine(F, R)
q_bad = engine.Engine({("汇报", 2): [("汇报", "L0a", "L1a")]}, R).query("汇报", "L0a", "?Y")
q_ok = engine.Engine({("汇报", 2): [("l0a", "l1a")]}, R).query("汇报", "l0a", "?Y")
bad_sol = q_bad.get("solutions")
ok_sol = q_ok.get("solutions")
print()
print("   数据只有 1 行 ('汇报','L0a','L1a')，声明元数 2（行里多了谓词名，见节六）：")
print("     查 汇报(L0a, ?Y)  ->", q_bad["status"], bad_sol)
print("   数据 ('l0a','l1a')：")
print("     查 汇报(l0a, ?Y)  ->", q_ok["status"], ok_sol)
check(q_bad["status"] == "ILL_TYPED"
      and q_bad.get("evidence", {}).get("var_ambiguous") == ["L0a"],
      "「L0a」既是库里取值又像变量 -> ILL_TYPED + var_ambiguous（不再是静默当变量）")
check(ok_sol is not None and len(ok_sol) == 1,
      "同一份数据改成小写后正常命中 1 条 —— 拦的是歧义，不是大写")

# ---------------------------------------------------------------- 节二
print()
print("【二】重复解：同一个答案走了两条路径，被当成两个答案")
print("-" * 74)
print("组织矩阵：张三 → 李四、张三 → 王五、李四 → 赵六、王五 → 赵六、赵六 → 钱七")
print("赵六 同时是 李四 和 王五 的上级，所以「张三的汇报链」里 赵六 有两条路径。")
print()
for lim in (3, 4, 32):
    r = E.query("汇报链", "张三", "?Y", limit=lim)
    vals = [list(s.values())[0] for s in r["solutions"]]
    print("   limit=%-3d 返回 %d 条 %-30s nodes=%-3d truncated=%s"
          % (lim, len(vals), str(vals), r["stats"]["nodes"], r["stats"]["truncated"]))
print()
r32 = E.query("汇报链", "张三", "?Y", limit=32)
v32 = [list(s.values())[0] for s in r32["solutions"]]
check(len(v32) == 4, "limit=32 只返回 4 条（李四/王五/赵六/钱七）",
      "改前 engine.py.bak_20261225d 实测 6 条：['李四','王五','赵六','钱七','赵六','钱七']")
check(len(set(v32)) == len(v32), "返回的解两两不同，没有重复答案")
check(r32["stats"]["nodes"] == 27, "去重没让搜索变贵（改前改后都是 27 节点）")

# ---------------------------------------------------------------- 节三
print()
print("【三】路径数与答案数分离：菱形越深，倍率越大")
print("-" * 74)
print("构造 D 层菱形：每层两个节点，每个节点连到下一层两个节点。")
print("（节点名必须小写开头，否则又踩节一那个坑）")
print()
expect = {4: 6, 6: 10, 8: 14}
before = {4: 14, 6: 62, 8: 254}   # engine.py.bak_20261225d 实测
for D in (4, 6, 8):
    rows = []
    for d in range(D - 1):
        for a in ("a", "b"):
            for b in ("a", "b"):
                rows.append(("n%d%s" % (d, a), "n%d%s" % (d + 1, b)))
    q = engine.Engine({("汇报", 2): rows}, R).query("汇报链", "n0a", "?Y", limit=5000)
    vals = [list(s.values())[0] for s in q["solutions"]]
    print("   D=%d 事实%2d行  返回 %3d 条  去重后 %2d 条  nodes=%-4d  改前 %3d 条（%.0f 倍）"
          % (D, len(rows), len(vals), len(set(vals)), q["stats"]["nodes"],
             before[D], before[D] / max(1, len(set(vals)))))
    check(len(vals) == expect[D], "D=%d 答案数 = %d" % (D, expect[D]))
    check(len(set(vals)) == len(vals), "D=%d 无重复答案" % D)
print()
print("   读法：nodes 在改前改后完全一致（59/251/1019），说明去重只是过滤输出，")
print("   没有改变搜索。变的是「对外吐多少条」—— D=8 时从 254 条压到 14 条。")
print("   这条路在树状库里永远走不到：一个答案只有一条路径，路径数恒等于答案数。")

# ---------------------------------------------------------------- 节四
print()
print("【四】树状老库：去重必须是 no-op")
print("-" * 74)
print("行政区划是严格单继承，一个答案只有一条路径，所以去重不该改变任何东西。")
print()
Fo = engine.build("facts.tsv", "rules.pl", unique_path="data/unique.tsv")
cases = [("上级链", "昆山市", "?Y", 2, 11), ("上级链", "浦东新区", "?Y", 1, 7),
         ("省会归属", "余杭区", "?C", 1, 13), ("上级", "昆山市", "苏州市", 1, 2)]
for pred, a1, a2, n, nodes in cases:
    q = Fo.query(pred, a1, a2, limit=32)
    got = len(q.get("solutions") or [])
    print("   %-8s(%-6s,%-6s) → %d 条  nodes=%d" % (pred, a1, a2, got, q["stats"]["nodes"]))
    check(got == n and q["stats"]["nodes"] == nodes,
          "%s(%s,%s) 仍是 %d 条 / %d 节点" % (pred, a1, a2, n, nodes))

# ---------------------------------------------------------------- 节五
print()
print("【五】剩下的真缺口：单值约束挡不住「合法多值」")
print("-" * 74)
print("矩阵组织里张三真的有两个直接上级。但 negate() 判「不是」的唯一依据是单值约束，")
print("单值约束的前提是「这个关系本来只能有一个值」。这两件事在数据层长得一模一样。")
print()
E2 = engine.Engine(F, R, unique={("汇报", 2): 0})
r_true = E2.negate("汇报", "张三", "李四")
r_multi = E2.negate("汇报", "张三", "赵六")
print("   声明 汇报 单值后：")
print("     negate(汇报,张三,李四) =", r_true["status"], "（这条本来就成立）")
print("     negate(汇报,张三,赵六) =", r_multi["status"], "—", r_multi.get("why"))
print()
print("   VIOLATION 在这里是**正确**的：你声明了单值，数据却是多值，系统如实报告矛盾。")
print("   错的是声明本身。真正缺的能力是：让关系能声明「合法多值」，")
print("   这样 negate 才能在多值关系上回答「不向 X 汇报」而不是永远 VIOLATION 或 UNKNOWN。")
print("   这一项未实现，登记为缺口，不在本轮改。")
print()
check(r_true["status"] == "IS_TRUE", "已成立的关系判 IS_TRUE")
check(r_multi["status"] == "VIOLATION", "合法多值在单值声明下被判 VIOLATION（已知边界）")
no_unique = engine.Engine(F, R).negate("汇报", "张三", "赵六")
check(no_unique["status"] == "UNKNOWN", "不声明单值时不误报，停在 UNKNOWN（守纪律）")

# ---------------------------------------------------------------- 节六
print()
print("【六】顺带记一笔：事实行不能带谓词名")
print("-" * 74)
print("load_facts() 存的是「纯参数元组」，不含谓词名。手写 facts 字典时若把谓词名塞进行里，")
print("行就比声明元数长一位，zip(args, row) 会**静默截断**，谓词名被当成第一个参数。")
print("本轮探针就栽在这上面：数据 ('汇报','L0a','L1a') + 元数 2 → 谓词名成了参数，")
print("再叠加节一的大写变量，直接构造出自环，跑了半天以为发现了「路径爆炸」。")
print()
q_shift = engine.Engine({("汇报", 2): [("汇报", "l0a", "l1a")]}, R).query("汇报", "汇报", "?Y")
print("   数据 ('汇报','l0a','l1a')，元数 2，查 汇报(汇报, ?Y) →",
      q_shift["status"], q_shift.get("solutions"))
check(q_shift["status"] == "FOUND", "谓词名确实被当成第一参数匹配上了（静默截断实证）")
print("   现有引擎不校验行长度与元数是否一致 —— 只影响手写字典，load_facts 路径不会触发。")

# ---------------------------------------------------------------- 总账
print()
print("=" * 74)
if FAIL:
    print("不通过：%d 条断言失败" % len(FAIL))
    for f in FAIL:
        print("   -", f)
    sys.exit(1)
print("全部通过。本轮结论：路径≠答案 这个缺陷在树状库里不可见，在菱形里 18 倍放大；")
print("去重修复它，且零成本、对树状库是 no-op。合法多值的否定能力仍是缺口。")
print("=" * 74)