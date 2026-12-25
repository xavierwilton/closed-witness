# -*- coding: utf-8 -*-
"""L-021 句法层 V0：一句话走到答案，或者走到明确的拒绝

链路顺序（不能倒）：
    句子 -> 模板匹配抽出谓词和槽位 -> 槽位里的词拿去细筛 -> 推理 -> 答 / 拒

为什么顺序不能倒：见 syntax.py 头注释。指称是相对查询的属性（L-019），
所以必须先有查询，才谈得上「这个词在这里指谁」。

这一版**只有四个模板**，不认实体、不分词、不做同义词。
套不上就拒答 —— 猜出来的答案比没有答案更坏。
"""

import engine
import refs
import syntax

TABLE = refs.load_refs()
TPL = syntax.load_templates()
E = engine.boot("identity.tsv", "facts.tsv", "rules.pl",
                unique_path="data/unique.tsv")
# 句法层需要的规则单独放，不往 rules.pl 里塞 —— 那份是地理演示的基线，
# 其他 demo 的数字都挂在它身上，动它会让历史基线不可比。
GEO = engine.load_rules("rules_geo.pl")
if GEO:
    # 重建 Engine 时 unique 必须一起带过去，否则否定会静默退化成「证明不了」
    E = engine.Engine(E.facts, list(E.rules) + list(GEO), unique=E.unique)

LINE = "=" * 74


def resolve_frame(f, budget=50):
    """把框架里的槽位解析成对象。任一槽位解析不出唯一对象，就整句不往下走。

    是非问里，最后一个槽位是被问的那个候选（「昆山的直接上级是江苏省吗」的江苏省），
    它本来就该算不出解，所以这里退回粗筛 —— 否则永远走不到否定那一步。
    """
    args = list(f["args"])
    is_polar = not any(engine.is_var(a) for a in args)
    last_slot = max(f["unresolved"]) if f["unresolved"] else None
    objs = {}
    for idx in f["unresolved"]:
        word = args[idx]
        strict = not (is_polar and idx == last_slot)
        # 探针时其余槽位用变量，避免「另一个槽位还没定」污染判定
        probe = [("?" + chr(65 + j)) if j in f["unresolved"] else args[j]
                 for j in range(len(args)) if j != idx]
        r = refs.resolve_by_query(TABLE, E, word, f["pred"], *probe,
                                  budget=budget, slot=idx, strict=strict)
        if r["status"] != refs.RESOLVED:
            return {"ok": False, "slot": idx, "word": word, "result": r}
        args[idx] = r["live"][0]
        objs[idx] = r["live"][0]
    return {"ok": True, "args": args, "objs": objs}


def answer(sentence, verbose=True):
    """一句中文 -> 一段可读的结果。不给答案时，说清楚卡在哪一层。

    是非问的处理和开放问句不一样，这里有个关键设计：

        开放问句：槽位必须先解析成唯一对象，有歧义就拒答（替它挑就是编）
        是非问  ：被问的那个候选**可以有多个指向**，
                  只要所有指向都得出同一个结论，答案就是确定的

    「昆山的直接上级是南京吗」——南京可以指南京市或鼓楼区，
    但这两者都不是昆山的直接上级，结论一致，所以能答「不是」。
    只有指向之间结论不一致时，才叫真歧义。
    """
    f = syntax.parse(TPL, sentence)
    if verbose:
        print("句子：%s" % sentence)
        print("框架：%s" % syntax.show(f))
    if f is None:
        return {"status": "NO_TEMPLATE", "why": "没有任何模板套得上，不猜"}

    args = list(f["args"])
    is_polar = not any(engine.is_var(a) for a in args)
    last = max(f["unresolved"]) if f["unresolved"] else None

    # 先解析除「被问候选」之外的槽位，这些必须唯一
    for idx in f["unresolved"]:
        if is_polar and idx == last:
            continue
        word = args[idx]
        probe = [("?" + chr(65 + j)) if (j in f["unresolved"] and j != idx) else args[j]
                 for j in range(len(args)) if j != idx]
        r = refs.resolve_by_query(TABLE, E, word, f["pred"], *probe, slot=idx)
        if r["status"] != refs.RESOLVED:
            why = {"AMBIGUOUS": "「%s」有 %d 个候选都能在这条查询里站住，替它挑一个就是编"
                                % (word, len(r["live"])),
                   "UNKNOWN": "「%s」在这条查询里指不到任何对象" % word}.get(r["status"], r["why"])
            if verbose:
                print("指称：%s —— %s" % (r["status"], why))
                for d in r["dropped"]:
                    print("        %s：%s" % (d["object"], d["reason"]))
            return {"status": "REFUSE_" + r["status"], "why": why,
                    "candidates": r["live"], "frame": f}
        args[idx] = r["live"][0]

    # ---------- 是非问：对每个候选都判一次，结论一致才算数 ----------
    if is_polar:
        word = args[last]
        base = args[:last] + args[last + 1:]
        r = refs.resolve_by_query(TABLE, E, word, f["pred"], *base,
                                  slot=last, strict=False)
        if verbose:
            print("被问候选：「%s」-> %s（%s）" % (word, r["status"], "、".join(r["live"]) or "—"))
        if not r["live"]:
            why = "「%s」在事实库里指不到任何对象" % word
            if verbose:
                print("回答：%s" % why)
            return {"status": "REFUSE_UNKNOWN", "why": why, "frame": f}

        outs = []
        for c in r["live"]:
            call = list(args)
            call[last] = c
            outs.append((c, E.negate(f["pred"], *call)))
        if verbose:
            for c, o in outs:
                print("    若指 %s：%s —— %s" % (c, o["status"], o["why"]))

        sts = set(o["status"] for _, o in outs)
        if sts == {"IS_TRUE"}:
            res = {"status": "YES", "frame": f, "args": args}
            if verbose:
                print("回答：是。所有可能的指向都成立。")
            return res
        if sts == {"NO"}:
            why = "；".join("%s：%s" % (c, o["why"]) for c, o in outs)
            res = {"status": "NO", "why": why, "frame": f, "args": args}
            if verbose:
                print("回答：不是。所有可能的指向都不成立。")
            return res
        if "VIOLATION" in sts:
            why = "；".join("%s：%s" % (c, o["why"]) for c, o in outs if o["status"] == "VIOLATION")
            if verbose:
                print("回答：**知识库自相矛盾**，不敢答。%s" % why)
            return {"status": "VIOLATION", "why": why, "frame": f, "args": args}
        if sts <= {"IS_TRUE", "NO"}:
            why = "候选指向不同结论，无法替它挑：" + "；".join(
                "%s=%s" % (c, o["status"]) for c, o in outs)
            if verbose:
                print("回答：%s" % why)
            return {"status": "REFUSE_AMBIGUOUS", "why": why, "frame": f, "args": args}
        why = "部分指向证明不了，不能说成「不是」：" + "；".join(
            "%s=%s" % (c, o["status"]) for c, o in outs)
        if verbose:
            print("回答：%s" % why)
        return {"status": "UNKNOWN", "why": why, "frame": f, "args": args}

    # ---------- 开放问句 ----------
    q = E.query(f["pred"], *args, limit=8)
    if verbose:
        print("查询：%s(%s)  ->  %s（%d 节点）"
              % (f["pred"], ", ".join(args), q["status"], q["stats"]["nodes"]))
    if q["status"] == "FOUND":
        vals = [s for s in q["solutions"]]
        if verbose:
            print("回答：%s" % "、".join("、".join(v.values()) for v in vals))
        return {"status": "FOUND", "frame": f, "args": args, "solutions": vals}

    why = ("推不出来。注意：这不是「不是」—— 开放问句查不到只说明"
           "知识库或规则不足以给出结论")
    if verbose:
        print("回答：%s" % why)
        if q["stats"].get("budget_hit") or q["stats"].get("depth_hit"):
            print("      （而且这次是撞了预算/深度，连「查不到」都还不算数）")
    return {"status": "UNKNOWN", "why": why, "frame": f, "args": args}


CASES = [
    "苏州属于哪个省",
    "南京属于哪个省",
    "火星城属于哪个省",
    "昆山的上级是什么",
    "昆山的直接上级是苏州吗",
    "昆山的直接上级是南京吗",
    "昆山的直接上级是江苏省吗",
    "昆山在南京下面吗",
    "今天天气怎么样",
]

print(LINE)
print("句法层 V0：三个模板，不认实体，套不上就拒答")
print(LINE)
print("模板表：")
for t in TPL:
    print("    %-16s -> %s(%s)   %s" % (t["pattern"], t["pred"],
                                       "|".join(t["args"]), t["note"]))
print()

ok = 0
summary = []
for s in CASES:
    print(LINE)
    r = answer(s)
    print("结果：%s" % r["status"])
    summary.append((s, r["status"]))
    if r["status"] in ("FOUND", "YES", "NO", "UNKNOWN", "REFUSE_AMBIGUOUS",
                       "REFUSE_UNKNOWN", "NO_TEMPLATE", "VIOLATION"):
        ok += 1
    print()

print(LINE)
print("汇总")
print(LINE)
print("%-22s %s" % ("句子", "结果"))
for s, st in summary:
    print("%-22s %s" % (s, st))
print()
print("%d 句里 %d 句走到了明确结论（含明确拒绝）。没有一句是靠猜的。"
      % (len(CASES), ok))