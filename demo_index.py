# -*- coding: utf-8 -*-
"""首参倒排索引：证明它只省工作量，不动答案。

跑法：py -3.12 demo_index.py

L-041 压出的事实：上级事实 22 → 101 条，tries 22 → 101，严格线性。
要压的不是数据量，是这条线性。索引把「扫整张表」换成「按首参取候选行」。

这个 demo 只回答两个问题：
    1. 开了索引，答案是不是一个字都没变？
    2. 数据量从 101 涨到 2001，tries 还会不会跟着涨？
"""
import engine

LINE = "=" * 74


def line(t=""):
    print(t)


def check(ok, msg):
    print(("   ✅ " if ok else "   ❌ ") + msg)
    if not ok:
        raise SystemExit(1)


def scale(n):
    """造一个指定行数的上级库：循环复制浙江数据，每轮加同一个后缀。"""
    base = engine.load_facts("data/zj_facts.tsv")[("上级", 2)]
    out = []
    i = 0
    while len(out) < n:
        for r in base:
            out.append((r[0] + "#%d" % i, r[1] + "#%d" % i))
            if len(out) >= n:
                break
        i += 1
    return {("上级", 2): out}


line(LINE)
line("首参倒排索引：只省工作量，不动答案")
line(LINE)

# ---------- 一 ----------
line()
line("【一】开和关，答案必须逐字相同")
line("-" * 74)
ZJ = engine.load_facts("data/zj_facts.tsv")
RULES = engine.load_rules("rules.pl")
UNIQ = engine.load_unique("data/unique.tsv")

E_ON = engine.Engine(ZJ, RULES, unique=UNIQ, use_index=True)
E_OFF = engine.Engine(ZJ, RULES, unique=UNIQ, use_index=False)

probes = [
    ("上级", "杭州市西湖区", "?Y"),
    ("上级", "金华市义乌市", "?Y"),
    ("上级", "杭州市", "?Y"),
    ("上级", "浙江省", "?Y"),
    ("上级", "不存在的市", "?Y"),
    ("上级", "?X", "杭州市"),
    ("上级", "?X", "?Y"),
    ("上级链", "杭州市西湖区", "?Y"),
    ("上级链", "丽水市景宁畲族自治县", "?Y"),
    ("上级链", "杭州市", "?Y"),
    ("上级链", "?X", "浙江省"),
    ("省会归属", "温州市鹿城区", "?C"),
    ("省会归属", "衢州市开化县", "?C"),
]

diff = 0
tot_on = tot_off = 0
for pred, *args in probes:
    a = E_ON.query(pred, *args)
    b = E_OFF.query(pred, *args)
    sa = (a["status"], a.get("solutions"))
    sb = (b["status"], b.get("solutions"))
    same = sa == sb
    if not same:
        diff += 1
    tot_on += a["stats"]["tries"]
    tot_off += b["stats"]["tries"]
    line("   %-8s %-22s %-8s 开 tries=%-4d 关 tries=%-5d %s"
         % (pred, "%s %s" % tuple(args), a["status"],
            a["stats"]["tries"], b["stats"]["tries"], "同" if same else "★不同"))
check(diff == 0, "%d 个查询，答案逐字相同" % len(probes))
line("   tries 合计：开 %d，关 %d（省 %.1f%%）"
     % (tot_on, tot_off, 100.0 * (1 - tot_on / float(tot_off))))

# ---------- 二 ----------
line()
line("【二】数据量涨 20 倍，tries 涨不涨")
line("-" * 74)
line("   同一个查询 上级('杭州市#0', ?Y)，只改库里有多少行。")
line("   %-8s %-12s %-12s %-10s" % ("行数", "开索引 tries", "关索引 tries", "比值"))
rows = []
for n in (101, 501, 1001, 2001):
    F = scale(n)
    on = engine.Engine(F, RULES, use_index=True).query("上级", "杭州市#0", "?Y")
    off = engine.Engine(F, RULES, use_index=False).query("上级", "杭州市#0", "?Y")
    assert (on["status"], on.get("solutions")) == (off["status"], off.get("solutions")), "答案漂移"
    assert on["status"] == "FOUND", "查询必须命中"
    rows.append((n, on["stats"]["tries"], off["stats"]["tries"]))
    line("   %-8d %-12d %-12d %-10s"
         % (n, on["stats"]["tries"], off["stats"]["tries"],
            "%.0fx" % (off["stats"]["tries"] / float(max(1, on["stats"]["tries"])))))

on_tries = {r[1] for r in rows}
check(len(on_tries) == 1, "开索引时 tries 恒定（%s），与行数无关" % sorted(on_tries))
check(rows[-1][2] > rows[0][2] * 10, "关索引时 tries 随行数线性增长")
line()
line("   2001 行下，关索引要扫 %d 次，开索引只扫 %d 次 —— %.0f 倍。"
     % (rows[-1][2], rows[-1][1], rows[-1][2] / float(rows[-1][1])))

# ---------- 三 ----------
line()
line("【三】边界：首参是自由变量时，索引帮不上忙（也不该帮）")
line("-" * 74)
F = scale(501)
on = engine.Engine(F, RULES, use_index=True).query("上级", "?X", "?Y", limit=10000)
off = engine.Engine(F, RULES, use_index=False).query("上级", "?X", "?Y", limit=10000)
line("   501 行，query('上级', '?X', '?Y') 穷尽 -> 开 tries=%d（%d 解），关 tries=%d（%d 解）"
     % (on["stats"]["tries"], len(on.get("solutions") or []),
        off["stats"]["tries"], len(off.get("solutions") or [])))
check(on["stats"]["tries"] == off["stats"]["tries"] == 501,
      "首参自由时两条路都扫全部 501 行 —— 没有选择性可用，全扫是对的")
check(len(on.get("solutions") or []) == len(off.get("solutions") or []), "解的个数也一致")
line()
line("   这里没有「优化空间被浪费」，只有「该走哪条路」：")
line("   首参绑成常量才有多样性可筛；全变量查询本来就要看每一行。")
line("   给全变量查询硬塞一个索引，只会把「扫 N 行」换成「扫 N 行 + 查一次表」。")

# ---------- 四 ----------
line()
line("【四】结论")
line("-" * 74)
line("   1. 13 个查询，开和关的 (status, solutions) 逐字相同，一处差异都没有。")
line("   2. 行数 101 → 2001（20 倍），开索引的 tries 一个没涨；关索引涨了 20 倍。")
line("   3. 全变量查询两条路一样 —— 索引不假装能优化它做不到的事。")
line()
line("   要提醒一句：verify_verbatim 那 7 个 demo 没有一个打印 tries，")
line("   所以它证明的是「答案没漂」，不是「成本没变」。成本变没变，得看这个 demo。")
line()
line(LINE)