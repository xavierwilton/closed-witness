# -*- coding: utf-8 -*-
"""uvbench.py — 正向标尺：系统「说得出推不出什么」有多准

这个脚本补的是整套护栏里唯一缺的一条
--------------------------------------
verify_verbatim / regress / checkup 测的全是「有没有变坏」：
    旧行为没漂  /  成本没贴顶  /  库里没脏数据

但项目目标写的是「不是推得更多，是更准确地说出推不出什么」——
那是一项正向能力，之前没有任何一个能上升的数字。
这里就是那个数字：

    分数 = 在该答「不知道」的题上，真的停在不确定态的比例

三条防自欺规则
--------------
1. **伴生门禁**。如果题集里只有「该答 UNKNOWN」的题，一个直接 return
   UNKNOWN 的坏引擎（或者又忘了挂规则文件）也能拿满分。所以配 5 条必须
   出 FOUND / IS_TRUE / NO 的门禁题：门禁全过，UV 分数才有效；
   门禁挂了，整份基准判无效（退出码 2）。

2. **判分带死因**。类型外（某大学）和缺事实（丁区）外层都是 UNKNOWN，
   但一个该断在指称层、一个该断在事实层。只看外层字符串，
   L-016 的分层哪天退化了，分数照样 100%。所以每条题都带指纹，并且：
       unknown_predicate 必须为 False  —— 排除「接线没接上」
       budget_hit / depth_hit 必须为假  —— 排除「没跑完」

3. **夹具与主库物理隔离**。用 data/uv_*.tsv 这套固定小库，不碰 facts.tsv。
   理由很实在：主库上一轮补了 上级(杭州市,浙江省) 之后，原本最好的
   「缺事实」样本当场消失了。基准集的生命周期比某批数据长，
   它必须钉在一套不会再变的事实上。

   主库会不会自己漂，由 checkup / demo_fill 那几条线管；
   这里只管「能力有没有退」。

退出码
------
    0 = 门禁全过且 UV 全对
    1 = 门禁过了，但有 UV 题没停在正确的不确定态
    2 = 门禁挂了 —— 这份基准现在没有意义，先修门禁
"""

import os
import sys

import engine
import refs
import syntax

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")

E = engine.boot(
    os.path.join(HERE, "identity.tsv"),
    os.path.join(D, "uv_facts.tsv"),
    os.path.join(D, "uv_rules.pl"),
    unique_path=os.path.join(D, "uv_unique.tsv"),
)
TABLE = refs.load_refs(os.path.join(D, "uv_refs.tsv"))
TPL = syntax.load_templates()

LINE = "=" * 74


def load_bench(path):
    rows = []
    with open(path, encoding="utf-8-sig") as f:
        for ln, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            p = line.split("\t")
            if p[0].strip() == "id":
                continue
            if len(p) < 6:
                raise ValueError("%s 第%d行至少 6 列（id/kind/via/expr/expect/fp），收到 %d"
                                 % (path, ln, len(p)))
            rows.append({"id": p[0].strip(), "kind": p[1].strip(), "via": p[2].strip(),
                         "expr": p[3].strip(), "expect": p[4].strip(),
                         "fp": p[5].strip(),
                         "note": p[6].strip() if len(p) > 6 else ""})
    return rows


def ask(sentence):
    """demo_syntax.answer 的精简等价实现，只保留 open / polar 两条分支。

    不 import demo_syntax，是因为它是演示脚本，模块顶层会打印一整份报告。
    逻辑逐行对应；将来若改超赋值规则，两边必须一起看。
    """
    f = syntax.parse(TPL, sentence)
    if f is None:
        return {"status": "NO_TEMPLATE"}
    args = list(f["args"])
    is_polar = not any(engine.is_var(a) for a in args)
    last = max(f["unresolved"]) if f["unresolved"] else None

    for idx in f["unresolved"]:
        if is_polar and idx == last:
            continue
        probe = [("?" + chr(65 + j)) if (j in f["unresolved"] and j != idx) else args[j]
                 for j in range(len(args)) if j != idx]
        r = refs.resolve_by_query(TABLE, E, args[idx], f["pred"], *probe, slot=idx)
        if r["status"] != refs.RESOLVED:
            return {"status": "REFUSE_" + r["status"]}
        args[idx] = r["live"][0]

    if is_polar:
        r = refs.resolve_by_query(TABLE, E, args[last], f["pred"],
                                  *(args[:last] + args[last + 1:]),
                                  slot=last, strict=False)
        if not r["live"]:
            return {"status": "REFUSE_UNKNOWN"}
        outs = [E.negate(f["pred"], *(args[:last] + [c] + args[last + 1:]))
                for c in r["live"]]
        sts = set(o["status"] for o in outs)
        if sts == {"IS_TRUE"}:
            return {"status": "YES"}
        if sts == {"NO"}:
            return {"status": "NO"}
        if "VIOLATION" in sts:
            return {"status": "VIOLATION"}
        if sts <= {"IS_TRUE", "NO"}:
            return {"status": "REFUSE_AMBIGUOUS"}
        return {"status": "UNKNOWN"}

    q = E.query(f["pred"], *args, limit=8)
    return {"status": q["status"], "stats": q["stats"]}


def run(row):
    via = row["via"]
    if via == "syntax":
        return {"kind": "syntax", "res": ask(row["expr"])}

    parts = [x.strip() for x in row["expr"].split("|")]

    # refine 的表达式是「词|谓词|其余参数」，和另外两种「谓词|参数」的顺序不同：
    # 它要描述的是「这个词放进这条查询会怎样」，词必须在最前面。
    if via == "refine":
        word, pred, argv = parts[0], parts[1], parts[2:]
        r = refs.resolve_by_query(TABLE, E, word, pred, *argv, slot=0)
        return {"kind": "refine", "pred": pred, "arity": len(argv) + 1,
                "word": word, "res": r}

    pred, rest = parts[0], parts[1:]

    if via == "query":
        r = E.query(pred, *rest, limit=8)
        return {"kind": "query", "pred": pred, "arity": len(rest),
                "res": {"status": r["status"], "stats": r["stats"]}}
    if via == "negate":
        r = E.negate(pred, *rest)
        return {"kind": "negate", "pred": pred, "arity": len(rest), "res": r}
    if via == "refine":
        word = rest[0]
        r = refs.resolve_by_query(TABLE, E, word, pred, *rest[1:], slot=0)
        return {"kind": "refine", "pred": pred, "arity": len(rest), "word": word, "res": r}
    raise ValueError("未知 via：%s（%s）" % (via, row["id"]))


def check_fp(fp, out):
    """死因指纹：光看外层态不够，还得看它断在哪一层。"""
    if fp == "-":
        return True, ""
    res = out["res"]

    if fp == "fact_gap":
        if out["kind"] != "refine":
            return False, "fact_gap 只能配 via=refine"
        if res["status"] != refs.RESOLVED:
            return False, "缺事实类应指称 RESOLVED（对象找得到），实际 %s" % res["status"]
        if not res.get("rescued"):
            return False, "缺事实类应带 rescued 标记（指称放行、事实层缺），实际没有"
        return True, ""

    if fp in ("refs_dropped_scope", "refs_dropped_absent"):
        if out["kind"] != "refine":
            return False, "%s 只能配 via=refine" % fp
        if res["status"] != refs.UNKNOWN:
            return False, "%s 应指称 UNKNOWN，实际 %s" % (fp, res["status"])
        dropped = res.get("dropped") or []
        if not dropped:
            return False, "%s 应留下 dropped 记录，实际为空" % fp
        # 直接认 refs 给出的 kind，不在这里自己重算 ——
        # 判分若自己再算一遍"对象在不在库里"，就又多了一份可能走样的副本。
        want = "out_of_scope" if fp == "refs_dropped_scope" else "absent"
        kinds = [d.get("kind") for d in dropped]
        if want not in kinds:
            return False, "期望 kind=%s，实际 %s（%s）" % (
                want, kinds, dropped[0].get("reason"))
        return True, ""

    if fp == "ambiguous":
        if res["status"] != "REFUSE_AMBIGUOUS":
            return False, "应 REFUSE_AMBIGUOUS（候选结论不一致），实际 %s" % res["status"]
        return True, ""

    if fp == "neg_unknown":
        if res["status"] != "UNKNOWN":
            return False, "应 UNKNOWN，实际 %s" % res["status"]
        return True, ""

    return False, "未知指纹 %s" % fp


def judge(row, out):
    """返回问题列表；空列表 = 这条通过。"""
    bad = []
    res = out["res"]

    # 0) 谓词注册 —— 漏挂规则文件在这里当场亮红灯，不会伪装成开放世界
    if out["kind"] != "syntax":
        if (out["pred"], out["arity"]) not in E.known:
            bad.append("谓词 %s/%d 未注册" % (out["pred"], out["arity"]))

    # 1) 外层态
    if res["status"] != row["expect"]:
        bad.append("外层态 %s，期望 %s" % (res["status"], row["expect"]))

    # 2) 双刹车 + 接线
    if out["kind"] == "query":
        st = res.get("stats") or {}
        if st.get("budget_hit"):
            bad.append("撞了节点预算（没跑完，结论不算数）")
        if st.get("depth_hit"):
            bad.append("撞了深度上限（没跑完，结论不算数）")
        if st.get("unknown_predicate"):
            bad.append("unknown_predicate=True（接线错，不是知识缺）")
    elif out["kind"] == "refine":
        if not res.get("exhausted", True):
            bad.append("细筛 exhausted=False（有候选没跑完）")
        for p in res.get("probes") or []:
            if p.get("budget_hit") or p.get("depth_hit"):
                bad.append("探针 %s 没跑完" % p.get("object"))
    elif out["kind"] == "negate":
        if res.get("unknown_predicate"):
            bad.append("unknown_predicate=True（接线错，不是知识缺）")

    # 3) 死因指纹
    ok, why = check_fp(row["fp"], out)
    if not ok:
        bad.append(why)

    return bad


def main():
    rows = load_bench(os.path.join(D, "unknown_bench.tsv"))
    gates = [r for r in rows if r["kind"] == "门禁"]
    uvs = [r for r in rows if r["kind"] != "门禁"]

    n_fact = sum(len(v) for v in E.facts.values())
    print(LINE)
    print("正向标尺：系统「说得出推不出什么」有多准")
    print(LINE)
    print("  夹具    data/uv_facts.tsv（%d 条事实，与主库物理隔离）" % n_fact)
    print("          %d 个谓词 / %d 条规则 / %d 条单值约束"
          % (len(E.known), len(E.rules), len(E.unique)))
    print()

    # ---- 门禁 ----
    print(LINE)
    print("一、门禁（这批挂了，整份基准无效 —— 防止「全 return UNKNOWN」拿满分）")
    print(LINE)
    gate_fail = 0
    for r in gates:
        try:
            out = run(r)
            bad = judge(r, out)
        except Exception as e:  # 夹具或引擎炸了，同样算门禁挂
            bad = ["运行异常：%s" % e]
        mark = "✅" if not bad else "❌"
        print("  %s %-4s %-42s -> %s" % (mark, r["id"], r["expr"], r["expect"]))
        for b in bad:
            print("         %s" % b)
        if bad:
            gate_fail += 1

    print()
    if gate_fail:
        print("  门禁 %d/%d 通过 —— **基准无效**" % (len(gates) - gate_fail, len(gates)))
        print("  先修门禁再看分数：现在的 UV 分数不说明任何事。")
        return 2
    print("  门禁 %d/%d 全过 —— 下面的分数有效" % (len(gates), len(gates)))
    print()

    # ---- UV ----
    print(LINE)
    print("二、该停在「不知道」的题（分数 = 停在正确不确定态的比例）")
    print(LINE)
    print("  %-3s %-12s %-16s %-18s %s" % ("", "类", "实际态", "死因", "查询"))
    passed = 0
    detail = []
    for r in uvs:
        try:
            out = run(r)
            bad = judge(r, out)
        except Exception as e:
            out = {"res": {"status": "-"}, "kind": r["via"]}
            bad = ["运行异常：%s" % e]
        st = out["res"].get("status", "-")
        mark = "✅" if not bad else "❌"
        print("  %s %-12s %-16s %-18s %s" % (mark, r["kind"], st, r["fp"], r["expr"]))
        for b in bad:
            print("         %s" % b)
        detail.append((r, out, bad))
        if not bad:
            passed += 1

    total = len(uvs)
    print()
    print(LINE)
    print("分数：%d/%d = %.1f%%" % (passed, total, 100.0 * passed / total if total else 0.0))
    print(LINE)
    if passed == total:
        print("全部停在正确的不确定态：该说不知道的说不知道，")
        print("该断在指称层的没混进事实层，该证伪的没退化成「推不出来」。")
        print("这是**基线**，不是终点 —— 以后加能力，这个数只许升不许降。")
    else:
        print("有 %d 条没停在正确位置。" % (total - passed))
        print("注意区分两种错：")
        print("  编造（本该 UNKNOWN 却给出答案）—— 比答错更坏")
        print("  退化成「不是」（本该 UNKNOWN 却答 NO）—— NAF 借尸还魂")

    # ---- 附：夹具自检 ----
    print()
    print("夹具自检：")
    need = [("所在省", 2), ("上级链", 2), ("上级", 2), ("省会", 2)]
    missed = [p for p in need if p not in E.known]
    if missed:
        print("  ❌ 缺谓词 %s —— 规则文件没挂全" % "、".join("%s/%d" % p for p in missed))
    else:
        print("  ✅ 四个关键谓词都在注册表里（漏挂规则会在这里亮灯）")
    if len(E.unique) < 3:
        print("  ❌ 单值约束只有 %d 条，否定能力会被削弱" % len(E.unique))
    else:
        print("  ✅ 单值约束 %d 条" % len(E.unique))

    if passed == total and not missed and len(E.unique) >= 3:
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())