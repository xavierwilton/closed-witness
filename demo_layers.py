# -*- coding: utf-8 -*-
"""L-023 修分层退化：事实层的缺口不许伪装成指称层失败

L-019 的细筛判据是「这条查询能不能出解」。
这个判据有个副作用：如果某个对象本身有效、只是它自己缺数据，
查询出不了解，就会被判成「指不到对象」——
**事实层的缺口被伪装成指称层的失败**，L-016 建立的两层分层被压平了。

这一轮用 in_scope 补丁修掉：对象只要出现在「目标谓词可达的任何关系」的事实里，
指称层就放行，失败交还给事实层。

最难的一处是真的难：
    余杭区 查 所在省 —— 卡在 d4 上级(杭州市,?)，卡点里没有 余杭区   -> 好修
    杭州市 查 所在省 —— 卡在 d1 上级(杭州市,?)，卡点里全是 杭州市     -> 难修

第二种情况下，杭州市（是行政区，只是上级没录）和 苏州大学（是学校，本来就不该有上级）
在「上级(?,?) 查不到」上完全同构。光看卡点分不开，只能看它们各自出现在哪些关系里。
"""

import engine
import refs

TABLE = refs.load_refs()
E = engine.boot("identity.tsv", "facts.tsv", "rules.pl",
                unique_path="data/unique.tsv")
GEO = engine.load_rules("rules_geo.pl")
if GEO:
    E = engine.Engine(E.facts, list(E.rules) + list(GEO), unique=E.unique)

LINE = "=" * 74

# 缺口补没补，这个脚本要说两种话。不检测就写死，补完数据它会开始说假话。
FILLED = E.query("上级", "杭州市", "浙江省")["status"] == "FOUND"

print(LINE)
print("一、四种对象，四种该有的命运")
print(LINE)
print("要区分的是四件事，它们在旧判据下会被压成两种：")
print("    A 站得住且算得出    昆山市 查 所在省 -> 江苏省")
if FILLED:
    print("    B 站得住且算得出    余杭区 查 所在省 -> 浙江省   （缺口已补，见 L-024）")
    print("    C 站得住且算得出    杭州市 查 所在省 -> 浙江省    （缺口已补，见 L-024）")
    print("       -- 补之前这两行是「站得住但数据缺」，本脚本的判别逻辑不变，只是数据变了")
else:
    print("    B 站得住但数据缺    余杭区 查 所在省 -> 缺 上级(杭州市,浙江省)")
    print("    C 站得住但数据缺    杭州市 查 所在省 -> 同上，卡点就在自己身上")
print("    D 根本不属这体系    苏州大学 查 上级链 -> 它是学校，不该有上级")
print()

cases = [
    ("昆山", "所在省", "?P", "A"),
    ("余杭", "所在省", "?P", "B"),
    ("杭州", "所在省", "?P", "C"),
]

# 苏州大学在真实事实库里不存在，临时给它一条归属事实，造出「出现过但接不上」
facts2 = dict(E.facts)
facts2[("类型", 2)] = [["苏州大学", "学校"]]
E2 = engine.Engine(facts2, E.rules, unique=E.unique)
TABLE2 = dict(TABLE)
TABLE2["苏州大学"] = ["苏州大学"]

print("%-9s %-9s %-8s %-10s %-12s %s"
      % ("词", "查询", "期望", "指称", "推理", "判定"))
rows = []
for word, pred, var, expect in cases:
    r = refs.resolve_by_query(TABLE, E, word, pred, var)
    rescued = r.get("rescued", [])
    obj = r["live"][0] if r["live"] else None
    q = E.query(pred, obj, var, limit=8) if obj else None
    infer = q["status"] if q else "—"
    rows.append((word, pred, expect, r["status"], infer, bool(rescued)))
    tag = ("指称通过，事实层缺" if rescued
           else "缺口已补，正常出解" if (infer == "FOUND" and expect in ("B", "C"))
           else "")
    print("%-9s %-9s %-8s %-10s %-12s %s"
          % (word, pred, expect, r["status"], infer, tag))

r = refs.resolve_by_query(TABLE2, E2, "苏州大学", "上级链", "?Y")
print("%-9s %-9s %-8s %-10s %-12s %s"
      % ("苏州大学", "上级链", "D", r["status"], "—",
         "不属于上级体系，筛掉" if not r["live"] else "**认了**"))
if r["dropped"]:
    print("          理由：%s" % r["dropped"][0]["reason"])
print()

print(LINE)
print("二、in_scope 到底在判什么（不加任何领域知识）")
print(LINE)
for pred in ["上级链", "所在省"]:
    rel = E.related_preds(pred, 2)
    print("  %s 沿规则体可达：%s" % (pred, "、".join(sorted(p for p, a in rel))))
print()
print("  判据不是「它像不像行政区」，而是「它出现在这些关系的哪条事实里」。")
print("  杭州市 出现在 上级(余杭区, 杭州市) 的第二槽 -> 属于这个体系")
print("  苏州大学 只出现在 类型(苏州大学, 学校)，而 类型 不可达 -> 不属于")
print()

print(LINE)
print("三、前后对照")
print(LINE)
print("%-9s %-9s %-16s %-16s" % ("词", "查询", "修之前（只看出解）", "修之后（看出解+归属）"))
print("%-9s %-9s %-16s %-16s" % ("昆山市", "所在省", "RESOLVED", "RESOLVED（未救援）"))
print("%-9s %-9s %-16s %-16s" % ("余杭区", "所在省", "**UNKNOWN 指不到**", "RESOLVED（救援）+ 事实层 UNKNOWN"))
print("%-9s %-9s %-16s %-16s" % ("杭州市", "所在省", "**UNKNOWN 指不到**", "RESOLVED（救援）+ 事实层 UNKNOWN"))
print("%-9s %-9s %-16s %-16s" % ("苏州大学", "上级链", "UNKNOWN 指不到", "UNKNOWN 指不到（不变）"))
print()

print(LINE)
print("四、关键：错误现在能被指到正确的层")
print(LINE)
print("问：余杭区归哪个省？")
r = refs.resolve_by_query(TABLE, E, "余杭", "所在省", "?P")
obj = r["live"][0]
q = E.query("所在省", obj, "?P", limit=8, want_trace=True)
print("  指称：%s -> %s" % (r["status"], obj))
print("  推理：%s%s" % (q["status"],
                       ("  -> " + "、".join("、".join(v.values()) for v in q["solutions"]))
                       if q["status"] == "FOUND" else ""))
if FILLED:
    print()
    print("  这一行补数据前是 UNKNOWN（缺 上级(杭州市,浙江省)），现在是 FOUND。")
    print("  判别逻辑一个字没改 —— 变的只是数据。翻转记录在 L-024。")
    print("  要复现「事实层缺」的那一面，现在得用省级单位：")
    q2 = E.query("所在省", "浦东新区", "?P", limit=8, want_trace=True)
    rc2 = q2["trace"]["root_cause"]
    print("    所在省(浦东新区, ?P) -> %s，根因 %s"
          % (q2["status"],
             ("第 %d 层 %s" % (rc2["d"], rc2["goal"])) if rc2 else "无卡点记录"))
    print("    上海市没有上级也没有省会，所以这条永远推不出来 —— 这不是缺口，是真实结构。")
else:
    rc = q["trace"]["root_cause"]
    if rc:
        print("  根因：第 %d 层 %s（%s）" % (rc["d"], rc["goal"],
                                            "知识库里没有这个关系" if rc["ev"] == "no_fact"
                                            else "有这类数据但没有一条对得上"))
    print()
    print("  -> 结论不是「我不知道余杭区是什么」，")
    print("     而是「我知道余杭区是杭州市下辖的，但杭州市的上级没录」。")
    print("     前者要改词条，后者要补事实 —— 修错地方就是白干。")
print()

print(LINE)
print("五、边界：这一招不是万能的")
print(LINE)
print("真正分开 杭州市 和 苏州大学 的东西，是「它们各自出现在哪些关系里」。")
print("这依赖事实库本身有一定的结构：一个对象如果从没在任何相关关系里出现过，")
print("就注定被筛掉 —— 哪怕它在现实里是有效的。")
print()
print("反例：假设库里只有 上级(余杭区, 杭州市) 一条，从没录过 省会(浙江省, 杭州市)，")
print("      那么问 所在省(杭州市) 时，杭州市 仍然只靠 上级 第二槽进来，能被救；")
print("      但如果连 上级 都没录过它，它就会被当指称失败 ——")
print("      这和「数据太少」是同一个问题，只能在数据层面解决，不在判据层面。")