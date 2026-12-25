# -*- coding: utf-8 -*-
"""refs —— 指称接口 V0

一个问题：一个词，指的是事实库里的哪个对象？

答案只有三种，不许有第四种：
    RESOLVED   唯一确定，给出对象
    AMBIGUOUS  多个候选都站得住，全部列出，**不替它挑**
    UNKNOWN    没有任何依据，**不默认指到任何一个**

关键在于：歧义和未知不是人手工标的，是拿候选去撞事实库撞出来的。
词条只说明「这个词可能指哪些对象」，能不能站得住由事实库裁决。

这一层不改引擎，也不往引擎里塞任何东西。
"""

import os

HERE = os.path.dirname(os.path.abspath(__file__))
REFS = os.path.join(HERE, "data", "refs.tsv")

RESOLVED = "RESOLVED"
AMBIGUOUS = "AMBIGUOUS"
UNKNOWN = "UNKNOWN"


def load_refs(path=REFS):
    """读词条：词 / 对象。同一个词多行 = 多个候选。"""
    table = {}
    with open(path, encoding="utf-8-sig") as f:
        for ln, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            parts = line.split("\t")
            if ln == 1 and parts[0].strip() == "词":
                continue
            if len(parts) != 2:
                raise ValueError("%s 第%d行应为两列，收到 %d 列" % (path, ln, len(parts)))
            word, obj = parts[0].strip(), parts[1].strip()
            if not word or not obj:
                raise ValueError("%s 第%d行有空字段" % (path, ln))
            table.setdefault(word, []).append(obj)
    return table


def live_objects(facts):
    """事实库里真正出现过的对象。一个对象要能参与推理，必须至少出现在一条事实里。"""
    seen = set()
    for rows in facts.values():
        for args in rows:
            for a in args:
                if isinstance(a, str):
                    seen.add(a)
    return seen


def in_scope(engine, obj, pred, arity):
    """这个对象是否出现在「目标谓词可达的任何关系」的事实里。

    这是细筛的一道补丁，专门修「事实层缺口被伪装成指称层失败」：

        余杭区 查 所在省 —— 卡在 d4 上级(杭州市,?Y)，卡点里根本没有 余杭区
        杭州市 查 所在省 —— 卡在 d1 上级(杭州市,?Y)，卡点里全是 杭州市

    第二种情况下，光看「卡点在不在被解析对象附近」是分不出来的：
    杭州市（是行政区，只是上级没录）和 苏州大学（是学校，本来就不该有上级）
    在单跳 no_match 上长得一模一样。

    真正的区别在**它们各自出现在哪些关系里**：
        杭州市 出现在 上级 的第二槽（余杭区的上级就是它）—— 它属于这个体系
        苏州大学 只出现在 类型 里，而 类型 不在 上级 的可达集合中 —— 它不属于

    所以判据是：对象是否出现在 pred 沿规则体可达的那些谓词的事实里。
    命中的话，指称层放行，失败交还给事实层 —— 这就把 L-016 的两层分开了。
    """
    rel = engine.related_preds(pred, arity)
    for key, rows in engine.facts.items():
        if key not in rel:
            continue
        for r in rows:
            for v in r:
                if isinstance(v, str) and v == obj:
                    return True
    return False


def resolve(table, facts, word):
    """粗筛：把词落到对象上，只看「对象在事实库里出现过没有」。

    返回一个决策记录，不是结果本身 —— 每一步都要能看：
        status      RESOLVED / AMBIGUOUS / UNKNOWN
        word        原词
        candidates  词条里登记过的全部候选（可能为空）
        live        能在事实库里站住的候选
        dropped     被事实库筛掉的候选，以及它为什么被筛掉
        why         这次判定的理由，人话
        trace       逐级记录，供追溯
    """
    cands = table.get(word, [])
    trace = [{"step": "查词条", "word": word, "candidates": list(cands)}]

    if not cands:
        why = "词条里没有这个词"
        trace.append({"step": "判定", "status": UNKNOWN, "why": why})
        return {"status": UNKNOWN, "word": word, "candidates": [],
                "live": [], "dropped": [], "why": why, "trace": trace}

    seen = live_objects(facts)
    live, dropped = [], []
    for c in cands:
        if c in seen:
            live.append(c)
        else:
            dropped.append({"object": c, "reason": "事实库里从没出现过这个对象，它接不上任何推理"})
    trace.append({"step": "撞事实库", "live": live, "dropped": dropped})

    if not live:
        why = "词条认识这个词，但候选对象在事实库里一个都没有，指不到东西"
        status = UNKNOWN
    elif len(live) == 1:
        why = "只有一个候选能在事实库里站住"
        status = RESOLVED
    else:
        why = "有 %d 个候选都能在事实库里站住，无法替它挑选" % len(live)
        status = AMBIGUOUS

    trace.append({"step": "判定", "status": status, "why": why})
    return {"status": status, "word": word, "candidates": list(cands),
            "live": live, "dropped": dropped, "why": why, "trace": trace}


def resolve_by_query(table, engine, word, pred, *args, budget=50, slot=0, strict=True):
    """细筛：候选对象必须能在「当前这条查询」里真算出解，才算站得住。

    和 resolve() 的区别只有一句：
        resolve()           判据是「这个对象在事实库的任何地方出现过没有」—— 粗筛
        resolve_by_query()  判据是「这个对象放进这条查询能不能出解」—— 细筛

    粗筛的漏洞很实在：苏州大学如果在别的事实里出现过，粗筛就认它站得住，
    可它在 `上级链` 这条查询里根本接不上。细筛没有这个漏洞，因为判据就是查询本身，
    连带多层规则、递归规则一起管用 —— 探针借的是引擎，不是另造一套索引。

    slot 指定这个词落在第几个参数位置（0 起）。

    strict=False 时退回粗筛，只判「这个词能不能指到事实库里真实存在的对象」。
    **否定语境必须用这个**：是非问里被问的那个候选本来就该算不出解
    （「昆山的直接上级是江苏省吗」，江苏省确实不是），
    拿「能不能出解」去筛它，会把它当指不到对象，永远走不到否定那一步。
    """
    cands = table.get(word, [])
    trace = [{"step": "查词条", "word": word, "candidates": list(cands)}]

    if not cands:
        why = "词条里没有这个词"
        trace.append({"step": "判定", "status": UNKNOWN, "why": why})
        return {"mode": "query", "status": UNKNOWN, "word": word, "candidates": [],
                "live": [], "dropped": [], "why": why, "trace": trace,
                "probes": [], "budget": budget, "exhausted": True,
                "unfinished": [], "rescued": []}

    live, dropped, probes = [], [], []
    # 只算一次：既给粗筛用，也给最后那一层「不存在 vs 不在体系」用
    seen_all = live_objects(engine.facts)
    unfinished = []          # 跑不完的 —— 既不能算站得住，也不能算被筛掉
    rescued = []             # 指称通过、但查询算不出来的 —— 缺口在事实层
    if not strict:
        # 否定语境：只要求能指到真实对象，不要求它能出解
        for c in cands:
            probes.append({"object": c, "ok": c in seen_all, "status": "coarse",
                           "nodes": 0, "budget_hit": False, "depth_hit": False})
            if c in seen_all:
                live.append(c)
            else:
                dropped.append({"object": c,
                                "reason": "「%s」在事实库里从未出现过，接不上任何推理" % c,
                                "kind": "absent"})
        trace.append({"step": "粗筛（否定语境）", "live": live, "dropped": dropped})
        if not live:
            why = "词条认识这个词，但候选对象在事实库里一个都没有"
            status = UNKNOWN
        elif len(live) == 1:
            why = "只有一个候选能在事实库里站住"
            status = RESOLVED
        else:
            why = "有 %d 个候选都能在事实库里站住，无法替它挑选" % len(live)
            status = AMBIGUOUS
        trace.append({"step": "判定", "status": status, "why": why})
        return {"mode": "coarse", "status": status, "word": word, "candidates": list(cands),
                "live": live, "dropped": dropped, "why": why, "trace": trace,
                "probes": probes, "budget": budget,
                "exhausted": True, "unfinished": [], "rescued": []}

    for c in cands:
        call = list(args)
        call.insert(slot, c)
        r = engine.query(pred, *call, limit=1, node_budget=budget)
        st = r["stats"]
        ok = (r["status"] == "FOUND")
        rec = {"object": c, "ok": ok, "status": r["status"],
               "nodes": st["nodes"],
               "budget_hit": st.get("budget_hit", False),
               "depth_hit": st.get("depth_hit", False)}
        probes.append(rec)
        trace.append({"step": "探针",
                      "query": "%s(%s)" % (pred, ", ".join(
                          str(x) for x in (list(args)[:slot] + [c] + list(args)[slot:]))),
                      "status": r["status"], "nodes": st["nodes"], "ok": ok})
        if ok:
            live.append(c)
        elif st.get("budget_hit") or st.get("depth_hit"):
            # 关键：预算/深度掐断时返回的 UNKNOWN，含义是「没跑完」，不是「站不住」。
            # 把它当筛掉就是静默失效 —— 结论会悄悄变错，而且看起来一切正常。
            unfinished.append(c)
            dropped.append({"object": c,
                            "reason": "探针没跑完（%s），无法判定 —— 不是筛掉，是预算不够"
                                      % ("撞预算" if st.get("budget_hit") else "撞深度"),
                            "kind": "unfinished"})
        elif in_scope(engine, c, pred, len(call)):
            # 指称层放行，但这条查询本身算不出来 —— 缺口在事实层，不在指称层。
            # 救援对象单独记，别让它和「真站得住」混在一起。
            live.append(c)
            rec["rescued"] = True
            rescued.append(c)
        else:
            # 这里必须再分一层 —— L-016 的分层曾经在这一点上退化：
            #   丙市（库里压根没这个对象）
            #   某大学（库里有，但它只出现在「类型」这类与本次查询无关的关系里）
            # 两者在 in_scope 判否后走的是同一个分支，外部只看到 UNKNOWN，
            # 看不出该去补数据、还是该去改词条/类型。
            # 现在用 kind 把两者分开：
            #   absent        对象不存在，补事实没用，先看指称
            #   out_of_scope  对象存在但不在这个关系的体系里，该查类型/挂错规则
            if c in seen_all:
                dropped.append({"object": c,
                                "reason": "「%s」在事实库里存在，但只出现在与 %s 无关的关系中，"
                                          "不属于这条查询的体系（探针 %s，%d 节点）"
                                          % (c, pred, r["status"], st["nodes"]),
                                "kind": "out_of_scope"})
            else:
                dropped.append({"object": c,
                                "reason": "「%s」在事实库里从未出现过，接不上任何推理"
                                          "（探针 %s，%d 节点）" % (c, r["status"], st["nodes"]),
                                "kind": "absent"})
    trace.append({"step": "裁决", "live": live, "dropped": dropped})

    if not live:
        why = "词条认识这个词，但候选对象没有一个能在这条查询里算出东西"
        status = UNKNOWN
    elif len(live) == 1:
        why = "只有一个候选能在这条查询里算出东西"
        status = RESOLVED
    else:
        why = "有 %d 个候选都能算出东西，无法替它挑选" % len(live)
        status = AMBIGUOUS

    trace.append({"step": "判定", "status": status, "why": why})
    return {"mode": "query", "status": status, "word": word, "candidates": list(cands),
            "live": live, "dropped": dropped, "why": why, "trace": trace,
            "probes": probes, "budget": budget,
            # exhausted=False 表示有候选没跑完，这时 status 不能当结论用
            "exhausted": not unfinished, "unfinished": unfinished,
            # rescued 里的对象：指称成立，但这条查询本身算不出 —— 去查事实层
            "rescued": rescued}


def show(r):
    """把决策记录排成人能读的几行。"""
    out = ["%s -> %s  （%s）" % (r["word"], r["status"], r["why"])]
    if r["candidates"]:
        out.append("    词条候选：%s" % "、".join(r["candidates"]))
    if r["live"]:
        out.append("    站得住  ：%s" % "、".join(r["live"]))
    for d in r["dropped"]:
        out.append("    被筛掉  ：%s —— %s" % (d["object"], d["reason"]))
    return "\n".join(out)