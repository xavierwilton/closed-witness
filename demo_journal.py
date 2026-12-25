# -*- coding: utf-8 -*-
"""demo_journal —— 跑一遍，让自述有内容

这个脚本不产生知识，只产生痕迹。
每跑一次，日志多一段；自述跟着变——它能看到自己活过几次。
"""

import engine
import journal

J = "journal.tsv"

E = engine.build("facts.tsv", "rules.pl")
n_facts = sum(len(v) for v in E.facts.values())
journal.log_start(J, "0.1", len(E.rules), n_facts, E.max_depth)

QS = [
    ("上级", "昆山市", "?X"),
    ("上级链", "昆山市", "?X"),
    ("省会归属", "昆山市", "?X"),
    ("省会归属", "南山区", "?X"),
    ("省会归属", "余杭区", "?X"),      # 缺「杭州→浙江」，注定推不出
    ("上级链", "昆山市", "上海市"),     # 结构上不成立
    ("上级", "昆山市", "?X"),          # 重复问一次，看「问得最多」怎么算
    ("上级链", "昆山市", "?X"),
]

for q in QS:
    r = E.query(*q)
    journal.log_query(J, "%s(%s)" % (q[0], ", ".join(q[1:])), r)

print(journal.autobiography(J))
print()
print("---- 日志共 %d 行 ----" % len(journal.read(J)))