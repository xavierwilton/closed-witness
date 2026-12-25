# -*- coding: utf-8 -*-
"""L-022 否定：只做「证明为假」，不做「没找到就算假」

这一版要守住的分界线只有一条：
    能推出「X 的直接上级是 Y」+ 单值约束  ->  可以说「X 不是 Z 的上级」
    推不出 X 的直接上级                    ->  一个字都不许说

因为库里没写 ≠ 事实上不存在。这是 open-world 的底线，
也是之前所有「UNKNOWN 绝不说成不是」的纪律在否定这件事上的延续。

对照实验放在最后：同一个问题，用 NAF 会怎么答，用单值约束会怎么答。
"""

import engine
import refs

GEO = engine.load_rules("rules_geo.pl")
E = engine.boot("identity.tsv", "facts.tsv", "rules.pl",
                unique_path="data/unique.tsv")
E = engine.Engine(E.facts, list(E.rules) + list(GEO), unique=E.unique)

LINE = "=" * 74
KIND = {"IS_TRUE": "成立", "NO": "不成立（有证明）",
        "UNKNOWN": "证明不了（不说不是）", "VIOLATION": "违反单值约束"}

print(LINE)
print("单值约束表（引擎敢说「不是」的唯一依据）")
print(LINE)
for (p, ar), k in sorted(E.unique.items()):
    print("    %s/%d   决定位=%d   即：第 %d 位定了，其余唯一" % (p, ar, k, k))
print()
print("注意 上级链 不在表里 —— 它是多值的（昆山同时归苏州市和江苏省管），")
print("对它做单值否定会答错，所以它永远只能答「推不出来」。")
print()

CASES = [
    ("上级", "昆山市", "苏州市", "昆山最直接归苏州管"),
    ("上级", "昆山市", "南京市", "南京不可能是昆山的直接上级"),
    ("上级", "杭州市", "浙江省", "杭州的上级已由 L-024 补录，这条现在成立"),
    ("上级", "昆山市", "江苏省", "江苏省是昆山的间接上级，不是直接上级"),
    ("所在省", "昆山市", "江苏省", "昆山属于江苏"),
    ("所在省", "昆山市", "南京市", "南京不是省"),
    ("所在省", "余杭区", "浙江省", "余杭的上级已由 L-024 补录，这条现在成立"),
    ("上级链", "昆山市", "南京市", "上级链是多值，不做否定"),
    ("省会", "江苏省", "南京市", "江苏的省会是南京"),
    ("省会", "江苏省", "苏州市", "苏州不是江苏省会"),
    # 补数据之后最锋利的一条：命题事实上为真，系统偏偏只能答 UNKNOWN。
    ("所在省", "浦东新区", "上海市", "浦东确实在上海，但上海市没有所在省，推不出来"),
]

print(LINE)
print("一、逐条判定")
print(LINE)
print("%-28s %-11s %s" % ("命题", "判定", "理由"))
rows = []
for pred, a, b, note in CASES:
    r = E.negate(pred, a, b)
    rows.append((pred, a, b, r, note))
    print("%-28s %-11s %s" % ("%s(%s, %s)" % (pred, a, b), r["status"], r["why"]))
print()

print(LINE)
print("二、每条「不是」的证明路径（拒绝也要有出处）")
print(LINE)
n_no = sum(1 for _, _, _, r, _ in rows if r["status"] == "NO")
print("共 %d 条判定为 NO，逐条列出为什么敢这么说：" % n_no)
print()
for pred, a, b, note in CASES:
    r = E.negate(pred, a, b)
    if r["status"] == "NO":
        print("%s(%s, %s) -> NO" % (pred, a, b))
        print("    第 1 步：%s 声明为单值（决定位 %d，即第一位定了其余唯一）"
              % (pred, r["evidence"]["position"]))
        print("    第 2 步：推出 %s(%s) 的唯一取值 = %s"
              % (pred, a, "、".join(str(v) for v in r["evidence"]["derived"])))
        print("    第 3 步：%s ≠ %s，由单值性得证这条不成立"
              % ("、".join(str(v) for v in r["evidence"]["derived"]), b))
        print()
print()

print(LINE)
print("三、对照：同一批问题，NAF 会怎么答")
print(LINE)
unks = [(p, a, b, n) for p, a, b, n in CASES
        if E.negate(p, a, b)["status"] == "UNKNOWN"]
print("NAF（失败即否定）的判据是「推不出来 -> 判假」。")
print("下面这 %d 条系统答不出来，NAF 会把它们全部答成「不是」：" % len(unks))
print()
print("%-28s %-12s %-12s %s" % ("命题", "NAF 会答", "实际判定", "为什么系统不敢答"))
for p, a, b, n in unks:
    print("%-28s %-12s %-12s %s" % ("%s(%s, %s)" % (p, a, b), "NO（不是）", "UNKNOWN", n))
print()
print("→ 关键不在于「NAF 答错了几个」，而在于它答得出来这件事本身没有依据。")
print("  它不知道浦东在上海，它只知道「推不出来」，于是把推不出来当成假。")
print("  这一批数据里恰好有一条能证明它这么干有多危险：")
print("    「浦东属于上海市」事实上千真万确，系统老实说推不出来，NAF 张口就是「不是」。")
print("  L-024 补了 8 条事实之后，余杭和杭州那两条缺口没了，但这条结构性推不出来的还在 ——")
print("  补数据补不掉它，因为上海市本来就没有「所在省」。")
print()

print(LINE)
print("四、长链上的边界：为什么上级链永远不否定")
print(LINE)
r = E.negate("上级链", "昆山市", "南京市")
print("上级链(昆山市, 南京市) -> %s" % r["status"])
print("    理由：%s" % r["why"])
print()
print("上级链 是多值的（昆山 -> 苏州市 -> 江苏省），单值约束对它不成立。")
print("如果硬给它加单值，就会把「昆山归江苏省管」判成假 —— 那才是真的错。")
print("结论：能答「不是」的谓词，必须是声明了单值、且确实单值的那些。")
print()

print(LINE)
print("五、约束被违反时会不会被抓住")
print(LINE)
facts2 = dict(E.facts)
facts2[("上级", 2)] = list(E.facts[("上级", 2)]) + [["昆山市", "无锡市"]]
E2 = engine.Engine(facts2, E.rules, unique=E.unique)
r = E2.negate("上级", "昆山市", "南京市")
print("人为给昆山塞第二个直接上级（无锡市），再问「昆山不是南京的上级吧」：")
print("    -> %s" % r["status"])
print("    %s" % r["why"])
print()
print("→ 声明了单值却出现两个值，引擎不猜哪个对，直接报 VIOLATION。")
print("  这是约束表自己的一道体检：数据破了约束，它当场喊，不会悄悄挑一个用。")
print()

print(LINE)
print("汇总")
print(LINE)
from collections import Counter
c = Counter(r["status"] for _, _, _, r, _ in rows)
for k in ["IS_TRUE", "NO", "UNKNOWN", "VIOLATION"]:
    if c.get(k):
        print("    %-11s %d 条   %s" % (k, c[k], KIND[k]))
print()
print("%d 句里，说了「不是」的 %d 条，每条都给出单值约束 + 唯一取值两步证明；"
      % (len(CASES), c.get("NO", 0)))
print("说不出来的 %d 条，全部落在结构性推不出或多值谓词上，没有一条是拿「查不到」当「不是」。"
      % c.get("UNKNOWN", 0))