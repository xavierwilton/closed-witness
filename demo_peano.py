# -*- coding: utf-8 -*-
"""重做的第一件事：验证引擎能「造」，不是「背」。

事实文件是空的。整个算术只有两条规则：
    加(?X, 零, ?X).
    加(?X, 后继(?Y), 后继(?Z)) :- 加(?X, ?Y, ?Z).

没有任何一条 3+4=7 写死在数据里。算出来的都是推出来的。
"""

import engine

E = engine.build("peano.tsv", "peano.pl")


def 数(n):
    return "零" if n == 0 else "后继(%s)" % 数(n - 1)


def 反(s):
    n = 0
    while isinstance(s, str) and s.startswith("后继(") and s.endswith(")"):
        s = s[3:-1].strip()
        n += 1
    return n if s == "零" else None


print("事实条数：%d" % sum(len(v) for v in E.facts.values()))
print("规则条数：%d" % len(E.rules))
print()

for a, b in [(2, 3), (5, 7), (10, 20), (0, 0), (1, 100)]:
    r = E.query("加", 数(a), 数(b), "?Z")
    if r["status"] == "FOUND":
        z = r["solutions"][0]["Z"]
        v = 反(z)
        print("%2d + %2d = %s   (节点 %d%s)" % (
            a, b, "算不出" if v is None else v,
            r["stats"]["nodes"], "，超深度" if v is None else ""))
    else:
        print("%2d + %2d -> %s   (节点 %d，深度上限 %d)" % (
            a, b, r["status"], r["stats"]["nodes"], r["stats"]["max_depth"]))