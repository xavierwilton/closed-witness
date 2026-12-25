# -*- coding: utf-8 -*-
"""签名与种类：把「问错了」从「不是」里分出来。

跑法：py -3.12 demo_typed.py

这一节要回答的问题只有一个：
    昆山市不向张三汇报  ——  这句话到底是「不成立」，还是「根本不成句」？

L-032 的答案是前一种：空集即证明为假 -> NO。
结论读起来没错，但它把两件不同的事压成了一件事。这个 demo 就是为了把它们分开。
"""
import checkup
import engine

def line(t=""):
    print(t)

def check(ok, msg):
    print(("   ✅ " if ok else "   ❌ ") + msg)
    if not ok:
        raise SystemExit(1)

line("=" * 74)
line("签名与种类：把「问错了」从「不是」里分出来")
line("=" * 74)

# 建一个混库：组织成员 + 行政区放在同一张事实表里。
# 这不是造出来的怪场景 —— 真实系统里一个库里装多种对象是常态，
# 一旦混装，「这个对象能不能出现在这个关系上」就没有任何机制在管了。
F = engine.load_facts("data/mi_facts.tsv")
for k, rows in engine.load_facts("facts.tsv").items():
    F.setdefault(k, []).extend(rows)
RULES = list(engine.load_rules("data/mi_rules.pl")) + list(engine.load_rules("rules.pl"))
CLOSED = engine.load_closed("data/closed.tsv")
SORTS = engine.load_sorts("data/sorts.tsv")
SIG = engine.load_sig("data/sig.tsv")

E = engine.Engine(F, RULES, closed=CLOSED, sorts=SORTS, sig=SIG)
E_old = engine.Engine(F, RULES, closed=CLOSED)          # 不传 sorts/sig = 加功能之前

line()
line("【一】先看旧行为：不声明签名时，范畴错误被答成「不是」")
line("-" * 74)
for args in (("张三", "赵六"), ("昆山市", "张三"), ("苏州市", "李四")):
    r = E_old.negate("汇报", *args)
    line("   negate('汇报', '%s', '%s') -> %-8s %s"
         % (args[0], args[1], r["status"], r.get("why", "")[:52]))
line()
line("   三条都是 NO。前一条对，后两条是拿「昆山市不是人」当成了「这条不成立」。")
line("   问题在于它们读起来完全一样 —— 用户看不出哪条是真的结论。")

line()
line("【二】声明签名后：同一个引擎，同一个库，答案开始分层")
line("-" * 74)
CASES = [
    ("张三", "赵六", "NO",         "人对人，正常判假"),
    ("张三", "李四", "IS_TRUE",    "人对人，本来就成立"),
    ("昆山市", "张三", "ILL_TYPED", "行政区对人：第一位不该是行政区"),
    ("张三", "昆山市", "ILL_TYPED", "人对行政区：第二位不该是行政区"),
]
for a, b, want, note in CASES:
    r = E.negate("汇报", a, b)
    line("   negate('汇报', '%s', '%s') -> %-9s %s"
         % (a, b, r["status"], r.get("why", "")[:56]))
    line("      %s" % note)
    check(r["status"] == want, "%s 向 %s 汇报：%s" % (a, b, want))

line()
line("   注意 ILL_TYPED 那句话本身：")
line("   「前提就不成立，既不能说「是」也不能说「不是」」")
line("   这不是拒绝回答。这是明确告诉调用方：换一个问题，别在这个问题上追答案。")

line()
line("【三】种类表没登记的对象：不许冒充 ILL_TYPED")
line("-" * 74)
r = E.negate("汇报", "路人甲", "张三")
line("   negate('汇报', '路人甲', '张三') -> %s" % r["status"])
line("      %s" % r.get("why", ""))
check(r["status"] == "UNKNOWN", "未登记对象必须停在 UNKNOWN")
check(r.get("evidence", {}).get("sort_missing") is True, "必须带 sort_missing 标记")
line()
line("   为什么不报 ILL_TYPED：种类表里没这个名字，说明的是「表不全」，")
line("   不是「他不能出现在这儿」。把缺数据说成范畴错误，就是又一次拿缺数据冒充否定。")

line()
line("【四】没有签名的谓词：一行都不受影响")
line("-" * 74)
r = E.negate("上级", "张三", "苏州市")       # 上级 没在 sig.tsv 里
line("   negate('上级', '张三', '苏州市') -> %s" % r["status"])
line("      %s" % r.get("why", "")[:64])
check(r["status"] == "UNKNOWN", "未声明签名的谓词行为不变")
line()
r2 = E_old.negate("上级", "张三", "苏州市")
check(r2["status"] == r["status"] and r2.get("why") == r.get("why"),
      "未声明签名的谓词：有无 sorts/sig 输出逐字相同")

line()
line("【五】签名只声明一位也合法")
line("-" * 74)
E_PART = engine.Engine(F, RULES, closed=CLOSED, sorts=SORTS,
                       sig={"汇报": {1: "人"}})     # 只管第二位
r = E_PART.negate("汇报", "昆山市", "张三")
line("   只声明第 2 位是人：negate('汇报','昆山市','张三') -> %s" % r["status"])
check(r["status"] == "NO", "第一位没声明 = 不检查 = 回到旧行为")
r = E_PART.negate("汇报", "张三", "昆山市")
line("   只声明第 2 位是人：negate('汇报','张三','昆山市') -> %s" % r["status"])
check(r["status"] == "ILL_TYPED", "声明了的那一位照样拦")
line()
line("   部分声明比强制全声明实用：真实数据里常有「第二个参数是自由文本」这种位，")
line("   逼着全声明，只会让人随便填一个种类名把表糊过去。")

line()
line("【六】范畴错误优先于一切判据")
line("-" * 74)
line("   昆山市 同时触碰两条判据：签名不符、且 汇报 是可穷尽枚举。")
line("   必须先判范畴 —— 问题不成立时，枚举出来什么都说明不了。")
r = E.negate("汇报", "昆山市", "谁")
line("   negate('汇报','昆山市','谁') -> %s" % r["status"])
check(r["status"] == "ILL_TYPED", "范畴错误优先于可穷尽枚举")

line()
line("【七】一句话的三种退化，现在可以分辨了")
line("-" * 74)
demo = [("汇报", ("张三", "赵六")), ("汇报", ("昆山市", "张三")), ("汇报", ("路人甲", "张三"))]
line("   %-26s %-10s %s" % ("问的什么", "答案", "依据"))
line("   " + "-" * 68)
for pred, args in demo:
    r = E.negate(pred, *args)
    ev = r.get("evidence", {})
    if r["status"] == "NO":
        tag = "可穷尽枚举，不含该值"
    elif r["status"] == "ILL_TYPED":
        tag = "种类不符：%s 不是 %s" % (ev.get("sort_got"), ev.get("sort_want"))
    else:
        tag = "种类表未登记"
    line("   %-26s %-10s %s" % ("%s(%s)" % (pred, ",".join(args)), r["status"], tag))

line()
line("【八】自查：事实里有没有违反签名的行")
line("-" * 74)
line("   签名是新引入的一份权威数据。它一旦和库里的事实打架，运行时就会变成")
line("   「ILL_TYPED 挡住的其实是真事实」—— 又一种看起来对、依据错。所以必须能扫。")
# 扫描实现只有一份：checkup.scan_fact_sig。这里 import 复用，不再自己抄一遍 ——
# 两处口径已经分过岔（checkup 把「种类不符」和「未登记」分成硬错误和提示），
# 再各留一份实现，迟早会走样。
bad, unknown = checkup.scan_fact_sig(F, SIG, SORTS)
line("   混库（组织成员 + 行政区）里，带签名的谓词共 %d 条事实行" % len(F.get(("汇报", 2), [])))
if bad:
    line("   发现 %d 处冲突：" % len(bad))
    for pred, i, v, got, want in bad:
        line("      %s 第 %d 位：%s 是 %s，签名要求 %s" % (pred, i + 1, v, got, want))
elif unknown:
    line("   没有种类不符；%d 处未登记（缺数据，运行时给 UNKNOWN，不算问错了）：" % len(unknown))
    for pred, i, v, want in unknown:
        line("      %s 第 %d 位：%s 未登记，签名要求 %s" % (pred, i + 1, v, want))
else:
    line("   ✅ 没有冲突：每条 汇报 事实的两位，登记的种类都是 人")

line()
line("   对照臂：往库里塞一条 汇报(昆山市, 张三)，检查必须变红")
F_BAD = dict(F)
F_BAD[("汇报", 2)] = list(F[("汇报", 2)]) + [("昆山市", "张三")]
bad2, _ = checkup.scan_fact_sig(F_BAD, SIG, SORTS)
line("   塞完后冲突 %d 处" % len(bad2))
for pred, i, v, got, want in bad2:
    line("      %s 第 %d 位：%s 是 %s，签名要求 %s" % (pred, i + 1, v, got, want))
check(len(bad2) == 1, "脏事实必须被扫出来（1 处）")
check(bad2[0][2] == "昆山市" and bad2[0][3] == "行政区", "扫出来的必须是 昆山市/行政区")

line()
line("   这条臂证明的是「签名不会静默失效」。没有它，sorts.tsv 只是装饰。")

line()
line("【九】开放问句也要拦：query 里的范畴错误")
line("-" * 74)
line("   negate 只管是非问。「昆山市向谁汇报？」走的是 query，原本返回 UNKNOWN + 空解，")
line("   和「张三没有上级」长得一模一样。")
r = E.query("汇报", "昆山市", "?X")
line("   query('汇报', '昆山市', '?X') -> %s" % r["status"])
line("      %s" % r.get("why", "")[:60])
check(r["status"] == "ILL_TYPED", "query 也要拦范畴错误")
check(r.get("stats", {}).get("ill_typed") is True, "stats 里带 ill_typed 标记")

line()
line("   覆盖缺口：未登记对象走 query 这一支，第一版没测到 ——")
line("   而那一支把所有 bad 结论一律写成 ILL_TYPED，")
line("   等于拿「种类表没登记」冒充「这个问题问错了」。同一种静默失效，换了层皮。")
r = E.query("汇报", "路人甲", "?X")
st = r.get("stats", {})
line("   query('汇报', '路人甲', '?X') -> %s  ill_typed=%s sort_missing=%s"
     % (r["status"], st.get("ill_typed"), st.get("sort_missing")))
check(r["status"] == "UNKNOWN", "未登记对象必须 UNKNOWN，不是 ILL_TYPED")
check(st.get("sort_missing") is True, "stats 里带 sort_missing 标记")
check(st.get("ill_typed") is False, "不许标 ill_typed —— 那是另一件事")

r = E.query("汇报", "张三", "?X")
line("   query('汇报', '张三', '?X') -> %s，%d 个解"
     % (r["status"], len(r.get("solutions") or [])))
check(r["status"] == "FOUND", "正常查询不受影响")

line()
line("   脏事实对照臂：库里塞一条 汇报(昆山市, 张三)，query 仍然必须拦在门口")
F_DIRTY = dict(F)
F_DIRTY[("汇报", 2)] = list(F[("汇报", 2)]) + [("昆山市", "张三")]
E_DIRTY = engine.Engine(F_DIRTY, RULES, closed=CLOSED, sorts=SORTS, sig=SIG)
r = E_DIRTY.query("汇报", "昆山市", "?X")
line("   query('汇报', '昆山市', '?X') -> %s" % r["status"])
check(r["status"] == "ILL_TYPED", "脏数据不许被当成正常解吐出来")
line("   ✅ 前提检查在检索之前，脏事实压根没机会露头")

line()
line("   同一个脏库，不声明签名时：脏解会原样吐出来")
E_OLD_DIRTY = engine.Engine(F_DIRTY, RULES, closed=CLOSED)
r = E_OLD_DIRTY.query("汇报", "昆山市", "?X")
line("   -> %s，解：%s" % (r["status"], r.get("solutions")))
check(r["status"] == "FOUND" and r["solutions"] == [{"X": "张三"}],
      "不声明时脏解直出（这就是要声明签名的原因）")

line()
line("   两句话的区别：一条把脏数据当成答案，一条把问题挡在门外。")
line("   引擎本身不知道哪条对 —— 它只知道 sorts.tsv 里写了什么。")

line()
line("=" * 74)
line("五种说法，五个修法：")
line("   接线错   -> 挂规则文件 / 改谓词名")
line("   没跑完   -> 放预算 / 加深深度")
line("   不在库   -> 补事实")
line("   问错了   -> 改问题（本条新增）")
line("   真不知道 -> 开放世界正常停住")
line("=" * 74)