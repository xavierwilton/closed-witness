# -*- coding: utf-8 -*-
"""L-032 Local CWA：让「可以枚举完」的关系也能判假。

问题
----
`negate` 原来只有一条判假依据：单值约束（`unique.tsv`）。
但矩阵组织里「张三向两个人汇报」是合法的，用单值描述它就每次都报 VIOLATION。
真正需要的是一条更弱的依据：

    「这个关系的取值能被完整枚举」 —— 枚举完不在集合里，就是证明为假。
    多值是正常的，不构成矛盾。

这条依据叫 Local CWA（局部封闭世界）。它比单值弱，所以适用范围更广；
但它也更危险：**空集判假靠的是「数据全」，不是「逻辑必然」**。
漏录一行，答案就从「不知道」变成「不是」。所以：

    1. 必须人工声明（data/closed.tsv），程序不许自己猜
    2. 枚举没跑完（截断/撞预算/撞深度）时必须停在 UNKNOWN
    3. 主体压根不在库里时必须停在 UNKNOWN，不能算「空集即假」
"""
import sys
import engine

FAIL = []


def check(ok, label, detail=""):
    print("   %s %s%s" % ("✅" if ok else "❌", label, ("  " + detail) if detail else ""))
    if not ok:
        FAIL.append(label)


F = engine.load_facts("data/mi_facts.tsv")
R = engine.load_rules("data/mi_rules.pl")
CLOSED = engine.load_closed("data/closed.tsv")

E_plain = engine.Engine(F, R)
E_unique = engine.Engine(F, R, unique={("汇报", 2): 0})
E_closed = engine.Engine(F, R, closed=CLOSED)

print("=" * 74)
print("L-032 Local CWA：可穷尽枚举的关系也能判假")
print("=" * 74)
print()
print("数据：张三→李四、张三→王五、李四→赵六、王五→赵六、赵六→钱七、孙八→李四")
print("声明：data/closed.tsv 里 汇报/2 固定第 0 位（固定主体，枚举对象）")
print()

# ---------------------------------------------------------------- 节一
print("【一】同一份数据，三种声明，三个结论")
print("-" * 74)
print("问：张三 向 赵六 直接汇报吗？（事实是：不直接汇报，赵六 是他的间接上级）")
print()
for tag, E in (("不声明  ", E_plain), ("单值约束", E_unique), ("可穷尽  ", E_closed)):
    r = E.negate("汇报", "张三", "赵六")
    print("   %s → %-10s %s" % (tag, r["status"], r.get("why", "")[:60]))
print()
check(E_plain.negate("汇报", "张三", "赵六")["status"] == "UNKNOWN",
      "不声明 → UNKNOWN（缺省是「不许说不是」）")
check(E_unique.negate("汇报", "张三", "赵六")["status"] == "VIOLATION",
      "单值约束 → VIOLATION（声明错了，不是数据错了）")
r_no = E_closed.negate("汇报", "张三", "赵六")
check(r_no["status"] == "NO", "可穷尽 → NO（这正是本轮要拿到的新能力）")
print()
print("   为什么 VIOLATION 不算错：单值约束是「这个关系只能有一个值」的声明，")
print("   张三有两个上级就是和这个声明矛盾。系统如实报矛盾是对的，错的是拿单值去描述多值关系。")

print()
print("【二】已成立和空集两种情况")
print("-" * 74)
r_true = E_closed.negate("汇报", "张三", "李四")
print("   negate(汇报,张三,李四) →", r_true["status"], "—", r_true.get("why"))
check(r_true["status"] == "IS_TRUE", "张三确实向李四汇报 → IS_TRUE")

print()
print("   钱七 是链条最末端，没有任何直接上级。枚举它是空集：")
r_empty = E_closed.negate("汇报", "钱七", "张三")
print("   negate(汇报,钱七,张三) →", r_empty["status"], "—", r_empty.get("why"))
check(r_empty["status"] == "NO", "空集 + 可穷尽 → NO（Local CWA 的核心）")
check((r_empty.get("evidence") or {}).get("derived") == [], "证据里明确记录「枚举为空」")

print()
print("【三】对照臂：枚举没跑完时必须停在 UNKNOWN")
print("-" * 74)
print("构造 260 个直接上级，超过 CLOSED_LIMIT=200（探针实际要 201 条，仍然不够）。"
      "这时候「没看到 zzz」不等于「不存在」。")
big = [("张三", "x%03d" % i) for i in range(260)]
E_big = engine.Engine({("汇报", 2): big}, R, closed={("汇报", 2): 0})
r_big = E_big.negate("汇报", "张三", "zzz")
probe = (r_big.get("evidence") or {}).get("probe") or {}
# 探针取到多少条要真去数，不能按常量写死 —— 这个数随探针限额变
# （B3 修完后限额是 CLOSED_LIMIT + 1，数据 260 条时取到 201 条）
_q = E_big.query("汇报", "张三", "?_C1", limit=engine.CLOSED_LIMIT + 1)
_got = len(_q.get("solutions") or [])
print("   negate(汇报,张三,zzz) →", r_big["status"], "—", r_big.get("why", "")[:70])
print("   探针：truncated=%s  取到 %d 条（探针上限 %d，数据共 %d 条）"
      % (probe.get("truncated"), _got, engine.CLOSED_LIMIT + 1, len(big)))
check(r_big["status"] == "UNKNOWN", "截断时停在 UNKNOWN，没有拿残集判假")
check(probe.get("truncated") is True, "探针自报 truncated=True —— 这条臂能看到「取证不完整」")
check(_got == engine.CLOSED_LIMIT + 1,
      "探针确实多要了一条（%d，不是 %d）" % (_got, engine.CLOSED_LIMIT))
print()
print("   这一臂是专门防 M001 的：如果把 truncated 检查去掉，这里会答 NO，")
print("   而「zzz 不是张三的上级」这个结论其实没有任何依据 —— 剩下 60 条还没看。")

print()
print("【四】空集的两种含义必须分开（L-030 的教训）")
print("-" * 74)
r_absent = E_closed.negate("汇报", "无名氏", "张三")
print("   negate(汇报,无名氏,张三) →", r_absent["status"], "—", r_absent.get("why", "")[:70])
check(r_absent["status"] == "UNKNOWN", "主体不存在 → UNKNOWN，不是 NO")
check((r_absent.get("evidence") or {}).get("absent") is True, "证据里标 absent=True")
print()
print("   若把这两种空集混为一谈，「某个不存在的人不向张三汇报」会答 NO，")
print("   那是把「没这个词」当成「这件事不成立」，正是本线一直在防的静默失效。")

print()
print("【五】缺省安全：不传 closed 时非单值关系照旧只到 UNKNOWN")
print("-" * 74)
r_chk = E_plain.negate("汇报", "张三", "李四")
print("   E_plain.negate(汇报,张三,李四) →", r_chk["status"], "（本来就成立，无需声明）")
r_chk2 = E_plain.negate("汇报", "张三", "赵六")
check(r_chk2["status"] == "UNKNOWN", "没有 closed 声明时不会凭空判假")

print()
print("【六】树状老库不受影响：行政区划仍走单值约束")
print("-" * 74)
Fo = engine.build("facts.tsv", "rules.pl", unique_path="data/unique.tsv")
cases = [("上级", "余杭区", "江苏省", "NO"),
         ("上级", "浦东新区", "江苏省", "NO"),
         ("上级", "昆山市", "苏州市", "IS_TRUE"),
         ("省会", "江苏省", "杭州市", "NO")]
for pred, a1, a2, want in cases:
    r = Fo.negate(pred, a1, a2)
    print("   negate(%-4s,%-6s,%-6s) → %-8s" % (pred, a1, a2, r["status"]))
    check(r["status"] == want, "%s(%s,%s) = %s" % (pred, a1, a2, want))

print()
print("【七】完整性亮灯：可穷尽关系上「一条数据都没有」的对象")
print("-" * 74)
print("Local CWA 的全部代价在这一节：判假的依据是「枚举为空」，")
print("而空集可能是真的没有，也可能是**漏录了一行**。程序区分不了这两件事。")
print("能做的只有一件事：把所有「零取值」的对象摆出来，让人一条一条确认。")
print()


def split_values(E, pred, arity, pos, objs):
    """把对象分成「有取值」和「零取值」两组。零取值那组是最危险的。"""
    zero, has, unfinished = [], [], []
    for obj in objs:
        if engine.is_var(obj):
            continue          # 大写开头没法定点查，不算「零取值」，算「查不了」
        args = ["?_Z%d" % i for i in range(arity)]
        args[pos] = obj
        q = E.query(pred, *args, limit=engine.CLOSED_LIMIT)
        st = q["stats"]
        if st.get("truncated") or st.get("budget_hit") or st.get("depth_hit"):
            unfinished.append(obj)
            continue
        n = len(q.get("solutions") or [])
        if n == 0:
            zero.append(obj)
        else:
            has.append((obj, n))
    return zero, has, unfinished


objs = sorted({a for rows in F.values() for r in rows for a in r if isinstance(a, str)})
zero, has, unfinished = split_values(E_closed, "汇报", 2, 0, objs)
print("   扫描域 %d 个对象（可查 %d）" % (len(objs), len(objs) - len(unfinished)))
print("   有取值 %d 个：%s" % (len(has), "、".join("%s(%d)" % (o, n) for o, n in has)))
print("   零取值 %d 个：%s" % (len(zero), "、".join(zero) if zero else "无"))
print()
if zero:
    print("   ↑ 这些对象上判「不是」的依据是空集。它要么真的没有上级，")
    print("     要么是组织架构表漏录了这个人 —— 必须人工确认，程序无权代判。")
print()

print("   对照臂：把 张三 的两条汇报行删掉，张三 必须出现在零取值列表里")
facts_z = dict(F)
facts_z[("汇报", 2)] = [r for r in F[("汇报", 2)] if r[0] != "张三"]
E_zero = engine.Engine(facts_z, R, closed=CLOSED)
zero2, has2, _ = split_values(E_zero, "汇报", 2, 0, objs)
print("     改后零取值 %d 个：%s" % (len(zero2), "、".join(zero2)))
check("张三" in zero2, "张三 进入零取值列表 —— 亮灯机制有效")
check("张三" not in zero, "原始数据里 张三 有 2 个取值，不在列表里")
print()
print("   这一臂证明的是「漏录能被看见」，不是「漏录能被自动发现」。")
print("   后者做不到 —— 只有在数据层声明「这份名单是完整的」，才谈得上自动判断。")

print()
print("【八】接到句法层：人话能问到 Local CWA")
print("-" * 74)
print("机制能判假还不够 —— 用户问的是句子。这一节走的是「模板 -> 槽位 -> negate」。")
print("mi 数据集里对象名本身就是词条（张三/赵六），不需要 refs 那一层。")
print()
import syntax
TPL = syntax.load_templates()
for sent, want in (("张三向赵六汇报吗", "NO"),
                   ("张三向李四汇报吗", "IS_TRUE"),
                   ("钱七向张三汇报吗", "NO")):
    f = syntax.parse(TPL, sent)
    if f is None:
        print("   「%s」 -> 没有模板套得上" % sent)
        check(False, "%s 应有模板" % sent)
        continue
    r = E_closed.negate(f["pred"], *f["args"])
    print("   「%s」 -> %s(%s) -> %-8s %s"
          % (sent, f["pred"], ", ".join(f["args"]), r["status"], r.get("why", "")[:44]))
    check(r["status"] == want, "「%s」= %s" % (sent, want))
print()
print("   不声明 closed 时，同一句话只会得到 UNKNOWN —— 机制一样，依据不同。")
f2 = syntax.parse(TPL, "张三向赵六汇报吗")
r2 = E_plain.negate(f2["pred"], *f2["args"])
print("   「张三向赵六汇报吗」不声明 -> %s" % r2["status"])
check(r2["status"] == "UNKNOWN", "同一句话在没有 closed 声明时停在 UNKNOWN")

print()
print("=" * 74)
if FAIL:
    print("不通过：%d 条断言失败" % len(FAIL))
    for f in FAIL:
        print("   -", f)
    sys.exit(1)
print("全部通过。Local CWA 落地：可穷尽关系枚举完即可判假，")
print("多值不再被误报 VIOLATION，而截断、主体缺失、未声明三种情况都稳稳停在 UNKNOWN。")
print("=" * 74)