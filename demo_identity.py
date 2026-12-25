# -*- coding: utf-8 -*-
"""demo_identity —— 让它念出自己的身份

关键不在输出好看，在于：这些话是从 identity.tsv **查出来的**，
不是写在代码里的。把那一行删掉，它就不认那一条。

最后一条提问是故意问一个库里没有的，
用来区分「知道」和「不知道」——它不会编。
"""

import engine

E = engine.boot("identity.tsv", "facts.tsv", "rules.pl", extra=["zones.tsv"])


def ask(q, pred, *args):
    r = E.query(pred, *args, limit=32)
    print("问：" + q)
    if r["status"] == "UNKNOWN":
        print("  我不知道。（库里没有这条，我不编）")
    else:
        for s in r["solutions"]:
            print("  " + "、".join(str(v) for v in s.values()))
    print()


ask("你是谁？", "身份", "本体", "?X")
ask("你由什么构成？", "构成", "本体", "?X")
ask("谁制造了你？", "制造者", "本体", "?X")
ask("谁在执行你？", "执行者", "本体", "?X")
ask("你的目的是什么？", "目的", "本体", "?X")
ask("你不能做什么？", "边界", "本体", "?X")
ask("你运行在哪个大模型上？", "运行于", "本体", "?X")
ask("你的版本是多少？", "版本", "本体", "?X")

# 分区登记：它属于哪个区、那个区多重、谁能写
r = E.query("区", "身份", "?路径", "?级", "?重算", "?可逆", "?写权", limit=8)
print("问：我的身份属于哪个区？")
if r["status"] == "UNKNOWN":
    print("  我不知道。（库里没有这条，我不编）")
else:
    for s in r["solutions"]:
        v = list(s.values())
        print("  路径 %s，%s 级，%s，%s，写权限：%s" % (v[0], v[1], v[2], v[3], v[4]))
print()