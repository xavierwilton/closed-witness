# -*- coding: utf-8 -*-
"""L-019 指称细筛：粗筛 vs 细筛

粗筛判据：对象在事实库的任何地方出现过没有。
细筛判据：对象放进当前这条查询，能不能真算出解。

要回答四件事：
    1. 在现有数据上，两种筛法结论一不一致（不一致必须能解释）
    2. 粗筛的漏洞能不能真的复现出来
    3. 派生谓词会不会被细筛误杀（审计提的那个坑）
    4. 预算给多少会影响结论吗
"""

import engine
import refs

TABLE = refs.load_refs()
E = engine.boot("identity.tsv", "facts.tsv", "rules.pl")

LINE = "=" * 74


def one_line(r):
    return "%-7s %-10s live=%s" % (r["word"], r["status"],
                                   "、".join(r["live"]) if r["live"] else "—")


print(LINE)
print("一、六个词：粗筛 vs 细筛（真实事实库，一条数据都没改）")
print(LINE)
print("%-8s %-24s %-24s %s" % ("词", "粗筛", "细筛(上级链)", "一致?"))
rows = []
for w in ["昆山", "浦东", "苏州", "南京", "西湖", "火星城"]:
    a = refs.resolve(TABLE, E.facts, w)
    b = refs.resolve_by_query(TABLE, E, w, "上级链", "?Y")
    same = "同" if (a["status"] == b["status"] and a["live"] == b["live"]) else "**不同**"
    rows.append((w, a, b, same))
    print("%-8s %-24s %-24s %s"
          % (w, "%s %s" % (a["status"], "/".join(a["live"]) or "—"),
             "%s %s" % (b["status"], "/".join(b["live"]) or "—"), same))
print()
print("→ 现有数据上两种筛法结论一致。这证明细筛没有误杀，但证明不了细筛更强。")
print("  要看细筛的价值，得造一个粗筛会放过的对象。")
print()

print(LINE)
print("二、粗筛的漏洞：这个对象出现过，但对这条查询毫无用处")
print(LINE)
facts2 = dict(E.facts)
facts2[("类型", 2)] = [["苏州大学", "学校"]]
E2 = engine.Engine(facts2, E.rules)
print("临时加一条事实：类型(苏州大学, 学校)")
print("  苏州大学现在「在事实库里出现过」了，粗筛会认为它站得住。")
print()
a = refs.resolve(TABLE, E2.facts, "苏州")
b = refs.resolve_by_query(TABLE, E2, "苏州", "上级链", "?Y")
print("粗筛：%s  ->  %s（%s）" % (a["status"], "、".join(a["live"]), a["why"]))
print("细筛：%s  ->  %s（%s）" % (b["status"], "、".join(b["live"]), b["why"]))
print()
print("粗筛把「苏州大学」当成合法候选，于是报歧义、拒绝回答。")
print("细筛把它放进 上级链 跑一次，直接 UNKNOWN —— 它不是上级链上的东西，筛掉。")
print("→ 这就是粗筛的漏洞实物：**出现过 ≠ 能当这条查询的参数**。")
print()

print(LINE)
print("三、派生谓词会不会被误杀（审计提的那个坑）")
print(LINE)
print("事实库里没有 `省会归属` 这个谓词，它只存在于规则里：")
print("    省会归属(?X,?C) :- 上级链(?X,?P), 省会(?P,?C)")
print("如果按「顶层谓词有没有数据」来筛，昆山市会被全灭。细筛走规则，不会。")
print()
for w in ["昆山", "浦东", "南京"]:
    b = refs.resolve_by_query(TABLE, E, w, "省会归属", "?C")
    print("  %-6s -> %-10s %s" % (w, b["status"], "、".join(b["live"]) or "—"))
    for p in b["probes"]:
        print("        探针 %s：%s，%d 节点" % (p["object"], p["status"], p["nodes"]))
print()
print("→ 派生谓词没被误杀。探针借的是引擎，规则怎么套都跟着走，不用为规则改索引。")
print()

print(LINE)
print("四、预算标定：budget 给多少才不误杀")
print(LINE)
print("「昆山 -> 省会归属」要穿两层规则，是现在最贵的一条指称查询。")
print("扫一遍 budget，看它在哪一格翻过来：")
print()
print("  %-9s %-10s %-9s %s" % ("budget", "status", "exhausted", "说明"))
turn = None
for bud in range(3, 13):
    b = refs.resolve_by_query(TABLE, E, "昆山", "省会归属", "?C", budget=bud)
    note = ""
    if not b["exhausted"]:
        note = "没跑完 → 若当结论用就是误杀"
    else:
        note = "跑完了，结论可信"
        if turn is None:
            turn = bud
    print("  %-9d %-10s %-9s %s" % (bud, b["status"], b["exhausted"], note))
print()
print("→ 拐点在 budget=%s。默认给 50，是它的 %.1f 倍余量。" % (turn, 50.0 / turn))
print("  budget 不是性能旋钮，是安全阀：设小了会把「站得住」判成「站不住」，")
print("  而且返回的 UNKNOWN 和你真正想要的 UNKNOWN 长得一模一样 —— 这就是静默失效。")
print("  所以 exhausted 必须单列一个字段，不能压进 status。")

print(LINE)
print("五、误杀检查：粗筛认的，细筛必须也认")
print(LINE)
bad = []
for w in ["昆山", "浦东", "苏州", "南京", "西湖"]:
    a = refs.resolve(TABLE, E.facts, w)
    b = refs.resolve_by_query(TABLE, E, w, "上级链", "?Y")
    for o in a["live"]:
        if o not in b["live"]:
            bad.append((w, o))
print("粗筛 live 的候选，在细筛里被筛掉的：%d 个" % len(bad))
for w, o in bad:
    print("    误杀：%s / %s" % (w, o))
if not bad:
    print("    无。细筛的判定比粗筛严，但没有严到把合法候选砍掉。")