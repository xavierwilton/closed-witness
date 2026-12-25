# -*- coding: utf-8 -*-
"""L-020 回归哨兵

替代「扫 budget 找拐点」的脚本。只做两件事，跑得比人看一遍还快：

    1. 记录一批典型查询的最大 nodes，离预算天花板还有多少余量
    2. 断言所有词 × 所有谓词的细筛，unfinished 都是空的

第二条是关键。exhausted 已经从 status 独立出来，只要有候选没跑完就会亮灯；
这条断言把那盏灯接进了回归，跑一次就知道有没有暗坑。
第一条不报警，只报数 —— 警戒线是给人看的，不是自动调参。

为什么不自动调 budget：预算设多少取决于最贵的那条查询长什么样，
那是知识库的形状问题，不是常数，自动化只会把「知识库变复杂了」这件事藏起来。
"""

import engine
import refs

BUDGET = 50          # 细筛探针的默认预算
WARN_NODES = 35      # 警戒线：超过就说明 50 的余量不到 1.5 倍

TABLE = refs.load_refs()
E = engine.boot("identity.tsv", "facts.tsv", "rules.pl")

QUERIES = [
    ("上级链", "昆山市", "?Y"),
    ("上级链", "南京市", "?Y"),
    ("上级链", "鼓楼区", "?Y"),
    ("上级链", "杭州市", "?Y"),
    ("上级", "昆山市", "?Y"),
    ("上级", "鼓楼区", "?Y"),
    ("省会归属", "昆山市", "?C"),
    ("省会归属", "南京市", "?C"),
    ("省会归属", "鼓楼区", "?C"),
    ("省会归属", "浦东新区", "?C"),
    ("省会归属", "余杭区", "?C"),
    ("省会归属", "武昌区", "?C"),
]

print("=" * 74)
print("一、典型查询的节点成本（预算 %d）" % BUDGET)
print("=" * 74)
print("%-32s %-9s %-7s %-7s %s" % ("查询", "status", "nodes", "tries", "离警戒线"))
worst, worst_q = 0, None
for pred, a, b in QUERIES:
    r = E.query(pred, a, b, limit=8)
    n = r["stats"]["nodes"]
    if n > worst:
        worst, worst_q = n, "%s(%s,%s)" % (pred, a, b)
    gap = WARN_NODES - n
    print("%-32s %-9s %-7d %-7d %s"
          % ("%s(%s,%s)" % (pred, a, b), r["status"], n, r["stats"]["tries"],
             "余 %d" % gap if gap >= 0 else "**超警戒线 %d**" % -gap))
print()
print("最贵：%s，%d 节点，占预算 %.0f%%，警戒线 %d"
      % (worst_q, worst, 100.0 * worst / BUDGET, WARN_NODES))
print()

print("=" * 74)
print("二、断言：所有词 × 所有谓词，细筛都不许有候选没跑完")
print("=" * 74)
PREDS = ["上级链", "省会归属"]
bad = []
checked = 0
for w in TABLE:
    for p in PREDS:
        r = refs.resolve_by_query(TABLE, E, w, p, "?Y", budget=BUDGET)
        checked += 1
        if not r["exhausted"]:
            bad.append((w, p, r["unfinished"]))
        if r["probes"]:
            mx = max(x["nodes"] for x in r["probes"])
            if mx > worst:
                worst, worst_q = mx, "%s / %s" % (w, p)
print("检查了 %d 次细筛（%d 个词 × %d 个谓词）" % (checked, len(TABLE), len(PREDS)))
if bad:
    print("**失败**：%d 次有候选没跑完" % len(bad))
    for w, p, u in bad:
        print("    %s / %s -> %s" % (w, p, u))
else:
    print("全部 exhausted —— 没有候选被预算掐断")
print()

print("=" * 74)
print("三、总账")
print("=" * 74)
print("最贵一次查询：%s，%d 节点" % (worst_q, worst))
print("预算 %d，余量 %.1f 倍" % (BUDGET, float(BUDGET) / max(worst, 1)))
if worst >= WARN_NODES:
    print("**亮灯**：最贵查询已到警戒线 %d，该重测预算了" % WARN_NODES)
else:
    print("未到警戒线 %d，暂不需调参" % WARN_NODES)
if bad:
    print("**亮灯**：细筛出现没跑完的候选，status 不可信")
    raise SystemExit(1)