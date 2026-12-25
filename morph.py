# -*- coding: utf-8 -*-
"""morph —— 把英语单词编成字符列表，交给规则引擎

这一层只做编码，不做判断。
「walk 的复数是什么」不在这里回答，由 rules_morph.pl 决定。
换一套规则，同一个词会得到不同答案 —— 这正是我们要验证的东西。
"""

import os

import engine

HERE = os.path.dirname(os.path.abspath(__file__))
RULES = os.path.join(HERE, "rules_morph.pl")
WORDS = os.path.join(HERE, "data", "morph_words.tsv")
IRREGULAR = os.path.join(HERE, "data", "morph_irregular.tsv")

NIL = "空"
CONS = "序"


def enc(s):
    """'walk' -> 序(w, 序(a, 序(l, 序(k, 空))))"""
    x = NIL
    for ch in reversed(s):
        x = (CONS, [ch, x])
    return x


def dec(t):
    """字符列表 -> 字符串。遇到非 序 结构就停，不猜。"""
    out = []
    while isinstance(t, tuple) and t[0] == CONS:
        out.append(t[1][0])
        t = t[1][1]
    return "".join(out)


def load_irregular(path=IRREGULAR):
    """读例外词表：word / plural。这是记忆，不是规则。"""
    rows = []
    if not path or not os.path.exists(path):
        return rows
    with open(path, encoding="utf-8-sig") as f:
        for ln, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            parts = line.split("\t")
            if ln == 1 and parts[0].strip() == "word":
                continue
            if len(parts) != 2:
                raise ValueError("%s 第%d行应为两列，收到 %d 列" % (path, ln, len(parts)))
            rows.append((parts[0].strip(), parts[1].strip()))
    return rows


def build(rules_path=RULES, irregular_path=IRREGULAR):
    """造引擎。

    irregular_path=None 时不装例外表，只有规则 —— 那是 V0 的快照，
    L-014 里 34/35 那组数字必须能原样复现，不能被后来的东西改写。
    """
    facts = {}
    rows = load_irregular(irregular_path)
    if rows:
        # 例外表在磁盘上是人能读的字符串，进引擎前编码成字符列表。
        # 编码由程序做，手写一定错。
        facts[("例外", 2)] = [(enc(w), enc(p)) for w, p in rows]
    return engine.Engine(facts, engine.load_rules(rules_path), max_depth=64)


def ask(e, pred, word, limit=8):
    """问引擎任何一个谓词。

    谓词不存在时引擎按协议返回 UNKNOWN，不是报错 —— 这就是「我不会」。
    返回 (结果, 状态, 成本, 解个数)。
    """
    r = e.query(pred, enc(word), "?R", limit=limit)
    stat = r["stats"]["nodes"]
    sols = r["solutions"] if r["status"] == "FOUND" else []
    if not sols:
        return None, "UNKNOWN", stat, 0
    return dec(engine.parse_arg(sols[0]["R"])), "FOUND", stat, len(sols)


def plural(e, word, limit=8):
    """问引擎：这个词的复数是什么。"""
    return ask(e, "复数", word, limit)


def load_words(path=WORDS):
    """读词表：word / gold / group。这是测试用例，不是知识。"""
    rows = []
    with open(path, encoding="utf-8-sig") as f:
        for ln, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            parts = line.split("\t")
            if ln == 1 and parts[0].strip() == "word":
                continue
            if len(parts) != 3:
                raise ValueError("%s 第%d行应为三列，收到 %d 列" % (path, ln, len(parts)))
            rows.append((parts[0].strip(), parts[1].strip(), parts[2].strip()))
    return rows