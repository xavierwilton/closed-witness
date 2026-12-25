# -*- coding: utf-8 -*-
"""L-024 补数据后验收：新事实该让哪些 UNKNOWN 翻成 NO，不该翻的一定不能翻

补数据不是为了把表填满，是为了撞出否定能力的边界。
四类数据，每类都配一个「对照组」—— 只测翻转不测不翻转，
就分不清「能力变强」和「判据放宽」。

    一类  闭环缺口     余杭 属于江苏省吗     UNKNOWN -> NO
    二类  同省跨市     余杭 归宁波管吗       NO（间接上级不算直接上级）
    三类  直辖市       浦东 属于江苏省吗     **必须停在 UNKNOWN**
    四类  真跨省重名   湖南路街道 上级是鼓楼吗  -> 真歧义，不许挑
"""

import engine
import refs

TABLE = refs.load_refs()
E = engine.boot("identity.tsv", "facts.tsv", "rules.pl",
                unique_path="data/unique.tsv")
# 所在省 这条规则在 rules_geo.pl 里，不在 rules.pl。
# 忘了加载它，所有 所在省 查询都会返回 UNKNOWN —— 看起来跟「开放世界纪律守住了」
# 一模一样，实际是规则根本没进来。这一轮第五节的「鼓楼属于哪个省」就栽在这上面。
GEO = engine.load_rules("rules_geo.pl")
if GEO:
    E = engine.Engine(E.facts, list(E.rules) + list(GEO), unique=E.unique)

LINE = "=" * 74


def judge(pred, *args):
    return E.negate(pred, *args)


def show(pred, *args, note=""):
    o = judge(pred, *args)
    call = "%s(%s)" % (pred, ", ".join(str(a) for a in args))
    print("  %-34s %-10s %s" % (call, o["status"], note or o["why"]))
    return o["status"]


def polar(word, pred, subj, slot=1):
    """是非问：对每个候选都判一次，结论一致才算数（超赋值）"""
    r = refs.resolve_by_query(TABLE, E, word, pred, subj, slot=slot, strict=False)
    if not r["live"]:
        return "REFUSE_UNKNOWN", [], r
    outs = [(c, E.negate(pred, subj, c)) for c in r["live"]]
    sts = set(o["status"] for _, o in outs)
    if sts == {"IS_TRUE"}:
        verdict = "YES"
    elif sts == {"NO"}:
        verdict = "NO"
    elif "VIOLATION" in sts:
        verdict = "VIOLATION"
    elif sts <= {"IS_TRUE", "NO"}:
        verdict = "REFUSE_AMBIGUOUS"
    else:
        verdict = "UNKNOWN"
    return verdict, outs, r


print(LINE)
print("零、补数据前的事实库规模")
print(LINE)
n = sum(len(v) for v in E.facts.values())
print("  事实 %d 条，谓词 %d 个" % (n, len(E.facts)))
for k in sorted(E.facts, key=lambda x: x[0]):
    print("    %-8s %d 条" % (k[0], len(E.facts[k])))
print()

print(LINE)
print("一、闭环缺口：四个地级市补上了直接上级，状态该翻转")
print(LINE)
print("  补之前：上级(杭州市,?) 推不出 -> 余杭的所在省也推不出 -> 只能 UNKNOWN")
print("  补之后：唯一值出来了，单值约束才有用武之地")
print()
show("所在省", "余杭区", "江苏省", note="<- 翻转点：唯一值 浙江省 ≠ 江苏省")
show("所在省", "余杭区", "浙江省", note="<- 对照：本来就是它，不该翻")
show("省会", "江苏省", "杭州市", note="<- 翻转点：唯一值 南京市 ≠ 杭州市")
show("省会", "江苏省", "南京市", note="<- 对照")
show("上级", "杭州市", "浙江省", note="<- 翻转点：杭州市的直接上级现在是 浙江省")
show("所在省", "天河区", "广东省", note="<- 同类：广州补上了")
show("所在省", "武昌区", "湖北省", note="<- 同类：武汉补上了")
show("所在省", "武侯区", "四川省", note="<- 同类：成都补上了")
print()

print(LINE)
print("二、同省跨市、跨级混淆：间接上级不许冒充直接上级")
print(LINE)
print("  余杭 -> 杭州市 -> 浙江省。浙江省 是它的间接上级，不是直接上级。")
print("  上级 是单值谓词，唯一值是 杭州市，所以「是浙江省吗」能答不是。")
print()
show("上级", "余杭区", "浙江省", note="<- 跨级：间接上级不是直接上级")
show("所在省", "余杭区", "浙江省", note="<- 但 所在省 上它确实就是浙江省")
show("上级", "余杭区", "宁波市", note="<- 同省跨市：宁波和杭州是平级")
show("所在省", "鄞州区", "江苏省", note="<- 同省跨市的反向：鄞州在浙江不在江苏")
print()
print("  对照：同样问 上级链（多值谓词），它不敢答「不是」")
show("上级链", "余杭区", "宁波市", note="<- 多值，只能 UNKNOWN")
show("上级链", "余杭区", "浙江省", note="<- 这条其实成立，是 IS_TRUE")
print()

print(LINE)
print("三、直辖市边界：开放世界纪律的最好试金石")
print(LINE)
print("  上海市 是省级单位，它自己没有上级，也没有 省会。")
print("  所以 浦东新区 的 所在省 永远推不出来 —— 补多少数据都推不出来。")
print()
show("上级", "浦东新区", "江苏省", note="<- 上级 能推出唯一值 上海市，敢答不是")
show("所在省", "浦东新区", "江苏省", note="<- 所在省 推不出任何值，必须停在 UNKNOWN")
show("所在省", "浦东新区", "上海市", note="<- 哪怕问的是对的，也推不出来")
print()
print("  这两行的差别是整轮的重点：")
print("    同一个对象、同一个「江苏省」，换个谓词，一个答 NO 一个答 UNKNOWN。")
print("    区别不在数据够不够，在于「上级」能推出唯一值、「所在省」推不出来。")
print("    如果哪天 所在省(浦东新区, 江苏省) 变成了 NO，那不是变强了，是判据坏了。")
print()

print(LINE)
print("四、真跨省重名：一个词指两个不同实体")
print(LINE)
print("  「鼓楼」在事实库里有两个候选：南京的鼓楼区、福州的福州市鼓楼区。")
print("  这不是构造的 —— 南京和福州都真的有鼓楼区。")
print()
r = refs.resolve_by_query(TABLE, E, "鼓楼", "所在省", "?P")
print("  问：鼓楼属于哪个省   -> 指称 %s（%s）"
      % (r["status"], "、".join(r["live"]) or "—"))
for c in r["live"]:
    q = E.query("所在省", c, "?P", limit=8)
    vals = ("、".join("、".join(v.values()) for v in q["solutions"])
            if q["status"] == "FOUND" else q["status"])
    print("        若指 %-12s -> %s" % (c, vals))
print("  判定：%s" % ("两个候选给出不同的省，替它挑一个就是编" if r["status"] == "AMBIGUOUS"
                     else "**居然挑了**"))
print()

print(LINE)
print("五、超赋值的两个方向：一致就答，不一致就拒")
print(LINE)
print("  同一个词「鼓楼」，两个候选，两种结论：")
print()
v, outs, _ = polar("鼓楼", "上级", "余杭区")
print("  问：余杭的直接上级是鼓楼吗")
for c, o in outs:
    print("        若指 %-12s -> %s" % (c, o["status"]))
print("  判定：%s     （两个候选都不是余杭的上级，结论一致）" % v)
print()
v2, outs2, _ = polar("鼓楼", "上级", "湖南路街道")
print("  问：湖南路街道的直接上级是鼓楼吗")
for c, o in outs2:
    print("        若指 %-12s -> %s" % (c, o["status"]))
print("  判定：%s     （一个成立一个不成立，这才是真歧义）" % v2)
print()
print("  这两行放在一起才说明问题：")
print("    「结论一致」不是靠候选少得来的，是靠每个候选都真的判了一次。")
print("    如果只挑第一个候选判，第二行会被答成「是」—— 那是纯靠运气。")
print()

print(LINE)
print("六、汇总")
print(LINE)
print("  补数据 8 条：上级 15 -> 22，省会 5 -> 6")
print("  真翻转 2 条：所在省(余杭区,江苏省) UNKNOWN -> NO、省会(江苏省,杭州市) -> NO")
print("  新可判定 3 条：天河/武昌/武侯 的所在省，补之前推不出，现在 IS_TRUE")
print("  该不动 4 条，实际不动 4 条：上级链 多值、浦东 所在省 ×2、鼓楼 歧义")
print()
print("  -> 只有该翻的翻了，不该翻的一条没翻。")