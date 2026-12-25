# -*- coding: utf-8 -*-
"""知识库体检：把「查询撞上才发现」变成「主动扫一遍就发现」

三类问题，一趟扫完：

    一 单值冲突   声明了单值却推出 2+ 个取值（VIOLATION 的主动版）
                  覆盖派生谓词（所在省），不只扫基础事实
    二 悬空谓词   规则体引用了事实和规则头里都没有的谓词
                  漏挂规则文件、谓词名手滑，都在这层被抓住
    三 扫描截断   体检自己撞了 budget_hit / depth_hit
                  这一节是体检的体检 —— 没有它，前两类报 0 个问题
                  也可能只是「没扫到」，而「没扫到」和「扫过没问题」
                  在输出上是同一个 0

退出码：全绿 0，有问题 1。可以直接挂进 CI。

设计上的一条硬约束：
    体检只报告，不修改、不建议、不自动修。
    数据该不该改是人决定的，体检的职责是把问题摆到桌面上。
"""

import os
import sys

import engine

LINE = "=" * 74
LIMIT = 16


def all_objects(facts):
    """给定事实表里出现过的所有对象。体检的扫描域就是它 —— 库外的对象无从谈起。

    参数收 facts 字典（不是 Engine），因为体检要扫的是「合并后的事实」：
    光扫主库会把 mi 域和浙江库的实体全漏掉，那些实体上的单值约束就没人验。
    """
    seen = set()
    for rows in facts.values():
        for args in rows:
            for a in args:
                if isinstance(a, str):
                    seen.add(a)
    return sorted(seen)


def split_checkable(objs):
    """把对象分成「能当常量查」和「引擎会当变量」两组。

    engine.is_var() 的判据是「首字母大写或以 ? 开头」——这是 Prolog 惯例，
    但代价是：一个叫 Grace 的对象没法作为常量塞进查询。
    query("上级", "Grace", "?B") 实际查的是 上级(?Y, ?B)，把整张表拉了出来。

    第一版体检没做这一步，于是把 Grace 报成「推出 23 个取值」的单值冲突 ——
    三处假阳性，全是工具自己造的。中文对象名不受影响（"江".isupper() 为 False），
    所以这个坑一直没暴露，直到体检第一次扫到英文名。

    这类对象不是「检查通过」，是「检查不了」。两者必须分开说。
    """
    ok, skipped = [], []
    for o in objs:
        (skipped if engine.is_var(o) else ok).append(o)
    return ok, skipped


def scan_unique(E, objs):
    """一、单值冲突：对每个声明了单值的谓词，逐个对象看它能不能推出两个值。"""
    conflicts, truncated = [], []
    nq = 0
    for (pred, ar), pos in sorted(E.unique.items()):
        for obj in objs:
            args = ["?" + chr(65 + i) for i in range(ar)]
            args[pos] = obj
            nq += 1
            q = E.query(pred, *args, limit=LIMIT)
            st = q["stats"]
            if st.get("budget_hit") or st.get("depth_hit"):
                truncated.append(("%s(%s, ...)" % (pred, obj),
                                  "撞预算" if st.get("budget_hit") else "撞深度",
                                  st["nodes"]))
                continue
            if q["status"] != "FOUND":
                continue
            vals = sorted({v for s in q["solutions"] for v in s.values()})
            if len(vals) > 1:
                conflicts.append(("%s/%d" % (pred, ar), obj, vals, len(q["solutions"])))
    return conflicts, truncated, nq


def scan_dangling(E):
    """二、悬空谓词：规则体里引用的谓词，必须能在事实键或规则头里找到。"""
    bad = []
    for head, body in E.rules:
        for g in body:
            k = (g[0], len(g[1]))
            if k not in E.known:
                bad.append(("规则 %s/%d 的规则体" % (head[0], len(head[1])), k))
    return bad


def scan_kind_dangling(sorts, sig):
    """声明体检 A：种类名对不对得上。

    两类分开，性质完全不同：

        签名引用了、sorts 里没有任何实体  -> 错误
            这条签名永远只会产出 sort_missing（每个对象都「不知道是什么」），
            检查实际上被静默旁路了。把「人」写成「仁」就是这个形态 ——
            不报错，只是整类检查悄悄失效。

        sorts 里有、签名从没引用        -> 提示，不是错
            它是用来跟签名要求的种类做对比的：「昆山市是行政区，所以它不是人」。
            没有这个对比种类，昆山市只会变成 sort_missing，反而更弱。
    """
    used = set()
    for m in sig.values():
        used.update(m.values())
    have = set(sorts.values())
    return sorted(used - have), sorted(have - used)


def scan_sig_orphan(sig, known):
    """声明体检 B：签名挂在一个事实和规则头里都不存在的谓词上。

    「汇报」手滑写成「汇告」就是这个形态：签名永远不触发，也不报错。

    注意 sig.tsv 只有谓词名、没有元数（load_sig 返回 {谓词: {位: 种类}}），
    所以这里查不出「元数写错」—— 同一个谓词名换个元数照样算命中。
    要查元数漂移得先给 sig.tsv 加一列，那是改数据格式，等真的出现再动。
    """
    names = {k[0] for k in known}
    return sorted(p for p in sig if p not in names)


def scan_fact_sig(facts, sig, sorts):
    """声明体检 D：事实里每个常量位都要过一遍签名。

    两类分开报，因为修法完全不同：

        种类不符   -> 脏数据，硬错误，得改事实或改种类表
        未登记     -> 种类表不全，提示。运行时返回的是 UNKNOWN + sort_missing，
                      不是 ILL_TYPED —— 缺数据不许冒充「问错了」。
    """
    bad, unknown = [], []
    for (pred, ar), rows in facts.items():
        s = sig.get(pred)
        if not s:
            continue
        for row in rows:
            for i, v in enumerate(row):
                want = s.get(i)
                if want is None or not isinstance(v, str) or engine.is_var(v):
                    continue
                got = sorts.get(v)
                if got is None:
                    unknown.append((pred, i, v, want))
                elif got != want:
                    bad.append((pred, i, v, got, want))
    return bad, unknown


def main():
    E = engine.boot("identity.tsv", "facts.tsv", "rules.pl",
                    unique_path="data/unique.tsv")
    GEO = engine.load_rules("rules_geo.pl")
    if GEO:
        E = engine.Engine(E.facts, list(E.rules) + list(GEO), unique=E.unique)

    # 另外两个域的事实先合并进来。体检的扫描域必须是「库里所有的对象」，
    # 而不是「主库的对象」——
    #   mi 域：汇报道系活在这里，不合并会把 汇报/2 误报成悬空签名；
    #   zj 域：浙江 102 条（L-041）原来只是压测样本，躺在独立文件里没人管。
    #          喂进去等于没喂 —— 它不违反任何约束，因为根本没有检查跑到它头上。
    MI = engine.load_facts("data/mi_facts.tsv") if os.path.exists("data/mi_facts.tsv") else {}
    MI_RULES = engine.load_rules("data/mi_rules.pl") if os.path.exists("data/mi_rules.pl") else []
    ZJ = engine.load_facts("data/zj_facts.tsv") if os.path.exists("data/zj_facts.tsv") else {}
    F_ALL = {k: list(v) for k, v in E.facts.items()}
    for _src in (MI, ZJ):
        for k, rows in _src.items():
            F_ALL.setdefault(k, []).extend(rows)

    # 单值扫描要真跑查询，所以得有一个装着全部事实的引擎。
    # 约束和规则沿用主库那份 —— 合并的是「数据」，不是「声明」。
    E_ALL = engine.Engine(F_ALL, E.rules, unique=E.unique)

    objs = all_objects(F_ALL)
    checkable, skipped = split_checkable(objs)

    print(LINE)
    print("零、体检范围")
    print(LINE)
    print("  事实 %d 条，谓词 %d 个，规则 %d 条，单值约束 %d 条"
          % (sum(len(v) for v in F_ALL.values()), len(F_ALL),
             len(E.rules), len(E.unique)))
    print("  其中主库 %d 条 / mi 域 %d 条 / zj 域 %d 条"
          % (sum(len(v) for v in E.facts.values()),
             sum(len(v) for v in MI.values()),
             sum(len(v) for v in ZJ.values())))
    print("  已注册谓词：%s" % "、".join("%s/%d" % k for k in sorted(E.known)))
    print("  扫描域：%d 个对象（可检查 %d，跳过 %d）"
          % (len(objs), len(checkable), len(skipped)))
    if skipped:
        print("  跳过的对象：%s" % "、".join(skipped))
        print("    原因：引擎把「首字母大写」的字符串当变量，这类对象没法当常量定点查询。")
        print("    注意这是「检查不了」，不是「检查通过」—— 别把它算进绿区。")
    print()

    # ---------- 一 ----------
    print(LINE)
    print("一、单值冲突（声明了单值，却推出两个以上取值）")
    print(LINE)
    print("  逐个谓词 × 逐个对象，每个对象问一次「它的值是什么」")
    conflicts, truncated, nq = scan_unique(E_ALL, checkable)
    print("  扫描了 %d 条查询（%d 个谓词 × %d 个可检查对象）"
          % (nq, len(E.unique), len(checkable)))
    print()
    if not conflicts:
        print("  没有发现冲突。")
        print("  -> 说明每一条被声明为单值的关系，在库里确实最多只有一个取值。")
    else:
        print("  发现 %d 处冲突：" % len(conflicts))
        for p, obj, vals, n in conflicts:
            print("    %-10s %-12s 推出 %d 个取值：%s" % (p, obj, len(vals), "、".join(vals)))
    print()

    # ---------- 二 ----------
    print(LINE)
    print("二、悬空谓词（规则体引用了没注册的谓词）")
    print(LINE)
    dangling = scan_dangling(E)
    print("  逐条规则检查规则体，共 %d 条规则" % len(E.rules))
    print()
    if not dangling:
        print("  没有悬空。规则体引用的每个谓词都能在事实键或规则头里找到。")
    else:
        print("  发现 %d 处悬空：" % len(dangling))
        for where, k in dangling:
            print("    %s 引用了 %s/%d —— 事实和规则头里都没有"
                  % (where, k[0], k[1]))
    print()

    # ---------- 三 ----------
    print(LINE)
    print("三、扫描截断（体检自己没跑完）")
    print(LINE)
    if not truncated:
        print("  没有截断。上面报的「没问题」是真扫过之后没问题。")
    else:
        print("  有 %d 条没跑完，这些位置上的「没问题」不算数：" % len(truncated))
        for where, why, nodes in truncated:
            print("    %-24s %s（%d 节点）" % (where, why, nodes))
    print()

    # ---------- 四 ----------
    print(LINE)
    print("四、声明体检（sorts / sig 自己有没有写错）")
    print(LINE)
    SORTS = engine.load_sorts("data/sorts.tsv")
    SIG = engine.load_sig("data/sig.tsv")
    # F_ALL / MI_RULES 在「零、体检范围」之前就合并好了（含主库 + mi + zj），
    # 这里直接复用，不再各节自己加载一遍 —— 两份合并逻辑迟早会走样。
    KNOWN_ALL = (E.known | set(MI) | set(ZJ)
                 | {(h[0], len(h[1])) for h, _ in MI_RULES})

    kinds = {}
    for v in SORTS.values():
        kinds[v] = kinds.get(v, 0) + 1
    print("  签名 %d 个谓词：%s" % (len(SIG), "、".join(sorted(SIG))))
    print("  种类成员 %d 个：%s"
          % (len(SORTS), "、".join("%s×%d" % (k, n) for k, n in sorted(kinds.items()))))
    print()

    if not SIG:
        print("  没声明签名，A / B / D 三项无从检查。")
        kind_bad, kind_unused, sig_orphan, fact_bad, fact_unknown = [], [], [], [], []
    else:
        kind_bad, kind_unused = scan_kind_dangling(SORTS, SIG)
        sig_orphan = scan_sig_orphan(SIG, KNOWN_ALL)
        fact_bad, fact_unknown = scan_fact_sig(F_ALL, SIG, SORTS)

        print("  A. 种类名悬空 —— 签名引用了、sorts 里一个实体都没有")
        if not kind_bad:
            print("     没有。每条签名要求的种类，sorts 里都有实体能照着判。")
        else:
            for k in kind_bad:
                print("     「%s」一个成员都没有 —— 这条签名永远只会返回 sort_missing，" % k)
                print("      检查被静默旁路了。八成是 sort 名拼错了。")
        if kind_unused:
            print("     提示（不算错）：%s 没被任何签名引用。" % "、".join(kind_unused))
            print("      它是用来做对比的 —— 「昆山市是行政区，所以它不是人」。")
            print("      删掉它，昆山市只会退化成 sort_missing，反而更弱。")

        print()
        print("  B. 谓词/元数漂移 —— 签名挂在不存在的关系上")
        if not sig_orphan:
            print("     没有。%d 个谓词的签名全部落在已注册的谓词上。" % len(SIG))
        else:
            for p in sig_orphan:
                print("     %s —— 事实和规则头里都没有这个谓词，这条签名永远不会触发" % p)
            print("     注：sig.tsv 不含元数，所以只能查谓词名，查不出「元数写错」。")

        print()
        print("  C. 实体重复登记")
        print("     防线在加载时：同一实体登记成两种种类，load_sorts 直接抛错，不静默覆盖。")
        print("     这一条不在这里扫，由对照臂现场验（见第五节）。")

        print()
        print("  D. 事实与签名打架 —— 逐行逐位过一遍")
        print("     扫了 %d 组事实，共 %d 条"
              % (len(F_ALL), sum(len(v) for v in F_ALL.values())))
        if not fact_bad:
            print("     没有种类不符。")
        else:
            print("     发现 %d 处种类不符（硬错误）：" % len(fact_bad))
            for pred, i, v, got, want in fact_bad:
                print("       %s 第 %d 位：%s 是 %s，签名要求 %s"
                      % (pred, i + 1, v, got, want))
        if fact_unknown:
            print("     另有 %d 处未登记（提示，不是错）：" % len(fact_unknown))
            for pred, i, v, want in fact_unknown:
                print("       %s 第 %d 位：%s 不在种类表里（要求 %s）"
                      % (pred, i + 1, v, want))
            print("     这些位置运行时返回 UNKNOWN + sort_missing —— 是「查不了」，不是「问错了」。")
    print()

    # ---------- 对照臂 ----------
    print(LINE)
    print("五、对照臂：这个检查器真的会红吗")
    print(LINE)
    print("  一个从来不报错的检查器，和一个坏掉的检查器，输出是一样的 0。")
    print("  七个检查各塞一个坏输入，确认每一条都会响：")
    print()
    # 4.1 单值冲突的对照臂：给昆山塞第二个直接上级
    facts_bad = dict(E.facts)
    facts_bad[("上级", 2)] = list(E.facts[("上级", 2)]) + [["昆山市", "无锡市"]]
    E_bad = engine.Engine(facts_bad, E.rules, unique=E.unique)
    conf_bad, _, _ = scan_unique(E_bad, ["昆山市"])
    if conf_bad:
        print("    单值扫描：注入「昆山市有两个上级」-> 扫出 %d 处，取值 %s  <- 抓住了"
              % (len(conf_bad), "、".join(conf_bad[0][2])))
    else:
        print("    单值扫描：**注入的脏数据没被抓住 —— 这一类扫描是坏的**")
    ok1 = bool(conf_bad)
    print()
    # 4.2 悬空谓词的对照臂：塞一条引用不存在谓词的规则
    bad = (("体检探针", ["?X", "?Y"]), [("根本不存在的关系", ["?X", "?Y"])])
    E_probe = engine.Engine(E.facts, list(E.rules) + [bad], unique=E.unique)
    probe = scan_dangling(E_probe)
    if probe:
        print("    悬空扫描：注入「引用 根本不存在的关系/2」-> 扫出 %d 处  <- 抓住了"
              % len(probe))
    else:
        print("    悬空扫描：**注入的坏规则没被抓住 —— 这一类扫描是坏的**")
    ok2 = bool(probe)
    print()

    # 5.3 声明体检 A：把一个种类名改错
    ok3 = True
    if SIG:
        SIG_TYPO = {p: dict(m) for p, m in SIG.items()}
        _p0 = sorted(SIG_TYPO)[0]
        _i0 = sorted(SIG_TYPO[_p0])[0]
        _good = SIG_TYPO[_p0][_i0]
        SIG_TYPO[_p0][_i0] = "这个种类不存在"
        kb, _ = scan_kind_dangling(SORTS, SIG_TYPO)
        if kb:
            print("    声明A：把「%s」写成「这个种类不存在」-> 扫出 %d 个悬空种类  <- 抓住了"
                  % (_good, len(kb)))
        else:
            print("    声明A：**拼错的种类名没被抓住 —— 这一类检查是坏的**")
            ok3 = False
        print()

    # 5.4 声明体检 B：把一个谓词名改错
    ok4 = True
    if SIG:
        SIG_ORPHAN = {(("汇告" if p == "汇报" else p)): dict(m) for p, m in SIG.items()}
        ob = scan_sig_orphan(SIG_ORPHAN, KNOWN_ALL)
        if ob:
            print("    声明B：把「汇报」写成「汇告」-> 扫出 %d 个悬空签名  <- 抓住了" % len(ob))
            print("      %s" % "、".join(ob))
        else:
            print("    声明B：**写错的谓词名没被抓住 —— 这一类检查是坏的**")
            ok4 = False
        print()

    # 5.5 声明体检 D：塞一条种类不符的事实
    ok5 = True
    if SIG:
        F_DIRTY = {k: list(v) for k, v in F_ALL.items()}
        F_DIRTY[("汇报", 2)] = F_DIRTY.get(("汇报", 2), []) + [("昆山市", "张三")]
        fb, _fu = scan_fact_sig(F_DIRTY, SIG, SORTS)
        if fb:
            print("    声明D：塞一条 汇报(昆山市, 张三) -> 扫出 %d 处种类不符  <- 抓住了"
                  % len(fb))
            print("      %s 第 %d 位：%s 是 %s，签名要求 %s"
                  % (fb[0][0], fb[0][1] + 1, fb[0][2], fb[0][3], fb[0][4]))
        else:
            print("    声明D：**注入的脏事实没被抓住 —— 这一类检查是坏的**")
            ok5 = False
        print()

    # 5.6 声明体检 D 的另一半：未登记对象必须进 unknown，不许混进硬错误
    #     「缺数据」和「问错了」是两件事。如果未登记被算进硬错误，
    #     主库多一个没登记的对象就会让体检变红，人被逼着往 sorts 里乱填种类
    #     去糊表 —— 那正是 sort_missing 这条独立状态要防的事。
    ok5b = True
    if SIG:
        F_UNK = {k: list(v) for k, v in F_ALL.items()}
        F_UNK[("汇报", 2)] = F_UNK.get(("汇报", 2), []) + [("路人甲", "张三")]
        _fb2, fu = scan_fact_sig(F_UNK, SIG, SORTS)
        if fu and not _fb2:
            print("    声明D2：塞一条 汇报(路人甲, 张三) -> 未登记 %d 处、硬错误 0 处  <- 抓住了"
                  % len(fu))
            print("      %s 第 %d 位：%s 未登记，签名要求 %s，运行时给 UNKNOWN"
                  % (fu[0][0], fu[0][1] + 1, fu[0][2], fu[0][3]))
        else:
            print("    声明D2：**未登记被混进硬错误了 —— 「缺数据」又在冒充「问错了」**")
            ok5b = False
        print()

    # 5.6 声明体检 C：同一实体登记成两种种类
    ok6 = True
    import os as _os
    import tempfile as _tf
    with _tf.TemporaryDirectory() as _td:
        _p = _os.path.join(_td, "sorts_bad.tsv")
        with open(_p, "w", encoding="utf-8") as _f:
            _f.write("人\t张三\n行政区\t张三\n")
        try:
            engine.load_sorts(_p)
        except ValueError as _e:
            print("    声明C：同一个「张三」登记成 人 和 行政区 -> 加载时抛错  <- 拦住了")
            print("      %s" % str(_e).split("——")[0].strip()[:70])
        else:
            print("    声明C：**重复登记被静默覆盖了 —— 这道防线坏了**")
            ok6 = False
    print()

    # ---------- 总账 ----------
    print(LINE)
    print("总账")
    print(LINE)
    ok_decl = (not kind_bad) and (not sig_orphan) and (not fact_bad)
    ok = (not conflicts) and (not dangling) and (not truncated) and ok_decl
    arms_ok = ok1 and ok2 and ok3 and ok4 and ok5 and ok5b and ok6
    print("  单值冲突        %d" % len(conflicts))
    print("  悬空谓词        %d" % len(dangling))
    print("  扫描截断        %d" % len(truncated))
    print("  声明·种类悬空    %d" % len(kind_bad))
    print("  声明·谓词漂移    %d" % len(sig_orphan))
    print("  声明·事实打架    %d" % len(fact_bad))
    if fact_unknown:
        print("  声明·未登记      %d  （提示，不算错：运行时返回 UNKNOWN）" % len(fact_unknown))
    print("  对照臂          %s" % ("全部正常" if arms_ok else "**有失效**"))
    if skipped:
        print("  未能检查    %d  （%s）—— 这不算绿区，是没扫到"
              % (len(skipped), "、".join(skipped)))
    print()
    if ok and arms_ok:
        print("  全绿。数据层可以放心作为证明树的输入。")
    elif not arms_ok:
        print("  体检本身不可信 —— 对照臂没全红，先修检查器，再看结论。")
    else:
        print("  有 %d 处要处理。体检只报告，改不改、怎么改是人决定的。"
              % (len(conflicts) + len(dangling) + len(truncated)
                 + len(kind_bad) + len(sig_orphan) + len(fact_bad)))
    return 0 if (ok and arms_ok) else 1


if __name__ == "__main__":
    sys.exit(main())