# -*- coding: utf-8 -*-
"""L-025 谓词未注册：让「线没接上」不再伪装成「推不出来」

L-024 踩到的坑：只加载 rules.pl、忘加载 rules_geo.pl，
所有 所在省 查询都返回 UNKNOWN —— 和「开放世界纪律守住了」一模一样。
如果当时就这么验收，第三类（直辖市边界）会被记成「通过了」，实际是规则根本没进来。

这和 M001 是同一个病根：两种完全不同的失败，对外给出同一个返回值。

    A 谓词没注册     漏挂规则文件 / 模板拼错名字   -> 应该当场亮红灯
    B 谓词注册了但缺数据                           -> UNKNOWN 才是诚实回答

现在引擎里有了 known（事实键 ∪ 规则头 ∪ 元数），A 和 B 在返回值上分开了。
"""

import engine
import refs

LINE = "=" * 74


def build(with_geo, strict=False):
    E = engine.boot("identity.tsv", "facts.tsv", "rules.pl",
                    unique_path="data/unique.tsv", strict_pred=strict)
    if with_geo:
        GEO = engine.load_rules("rules_geo.pl")
        E = engine.Engine(E.facts, list(E.rules) + list(GEO),
                          unique=E.unique, strict_pred=strict)
    return E


print(LINE)
print("一、复现 L-024 那个坑：漏挂 rules_geo.pl")
print(LINE)
E_bad = build(with_geo=False)
print("  已注册谓词：%s" % "、".join("%s/%d" % k for k in sorted(E_bad.known)))
print()
q = E_bad.query("所在省", "余杭区", "?P")
print("  查 所在省(余杭区, ?P)")
print("    status            = %s" % q["status"])
print("    unknown_predicate = %s" % q["stats"]["unknown_predicate"])
print()
print("  -> 以前这里只能看到一个光秃秃的 UNKNOWN，和「数据缺」没法区分。")
print("     现在上面多出一个 True，明确告诉你：这条查询根本不该有结果，是线没接。")
print()

print(LINE)
print("二、正常加载之后，同一个查询")
print(LINE)
E_ok = build(with_geo=True)
q = E_ok.query("所在省", "余杭区", "?P")
print("  查 所在省(余杭区, ?P)")
print("    status            = %s" % q["status"])
print("    unknown_predicate = %s" % q["stats"]["unknown_predicate"])
print("    解                = %s" % ("、".join("、".join(v.values()) for v in q["solutions"])
                                       if q["status"] == "FOUND" else "—"))
print()

print(LINE)
print("三、严格模式：接线错了就当场炸，不许它退化")
print(LINE)
E_strict = build(with_geo=False, strict=True)
try:
    E_strict.query("所在省", "余杭区", "?P")
    print("  **没有抛异常 —— 闸门没起作用**")
except engine.UndefinedPredicate as e:
    print("  抛了 UndefinedPredicate：")
    print("    %s" % e)
print()
print("  默认不抛（否则任何一个写错的谓词都能把整条流水线掀翻），")
print("  但 stats 里永远带着那个 True，谁去看都能看见。")
print()

print(LINE)
print("四、negate 也一样：不会拿「没注册」冒充「证明不了」")
print(LINE)
r = E_bad.negate("所在省", "余杭区", "江苏省")
print("  negate(所在省, 余杭区, 江苏省)")
print("    status            = %s" % r["status"])
print("    unknown_predicate = %s" % r.get("unknown_predicate", False))
print("    why               = %s" % r["why"])
print()
r = E_ok.negate("所在省", "余杭区", "江苏省")
print("  换成正常加载：")
print("    status            = %s" % r["status"])
print("    why               = %s" % r["why"])
print()

print(LINE)
print("五、对照：注册了、但真的推不出来（这才是诚实的 UNKNOWN）")
print(LINE)
q = E_ok.query("上级", "上海市", "?Y")
print("  查 上级(上海市, ?Y)   —— 上海市是省级单位，库里没有它的上级")
print("    status            = %s" % q["status"])
print("    unknown_predicate = %s   <- False，谓词是注册过的" % q["stats"]["unknown_predicate"])
q = E_ok.query("省会", "上海市", "?X")
print("  查 省会(上海市, ?X)")
print("    status            = %s" % q["status"])
print("    unknown_predicate = %s" % q["stats"]["unknown_predicate"])
print()
print("  这两条才是「我不知道」的正品。它们和第一节那个冒牌货，")
print("  以前在外部看是同一个字符串。")
print()

print(LINE)
print("六、模板里拼错谓词名，同样会亮红灯")
print(LINE)
q = E_ok.query("所再省", "余杭区", "?P")
print("  查 所再省(余杭区, ?P)   —— 故意把「在」写成「再」")
print("    status            = %s" % q["status"])
print("    unknown_predicate = %s" % q["stats"]["unknown_predicate"])
print()
print("  这类错误以前会一路走到底，最后以一个 UNKNOWN 收场，")
print("  看起来像「这个问题我答不了」，其实是「这个字我打错了」。")
print()

print(LINE)
print("汇总")
print(LINE)
print("  三类 UNKNOWN 现在各有各的标记，不再混作一谈：")
print("    unknown_predicate=True   线没接上     -> 去查规则文件挂了没 / 谓词名拼对没")
print("    budget_hit / depth_hit   没跑完       -> 去查预算和深度")
print("    以上都不是              知识不够     -> 这才是开放世界正常态")
print()
print("  判据只有一句：先确认这条规则在，再谈它推不推得出来。")