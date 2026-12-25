# -*- coding: utf-8 -*-
"""syntax —— 句法层 V0：模板匹配，只抽框架，不认词

这一层只做一件事：把一句话变成「谓词 + 槽位」的框架。

它**不做**：分词、词性、依存、实体识别。
它**只做**：拿模式去套，套上了就把槽位里的那串字原样交出去。

为什么连实体都不认，是因为顺序反了会出事：
    先认实体，再拼查询  -> 实体是在真空中认的，认错了后面全错
    先定框架，再填槽位  -> 槽位里的词是「这条查询的参数」，
                           能不能站住由查询自己裁决（refs 细筛）

第二句就是 L-019 定下来的东西：指称是相对于查询的属性。
所以句法层必须把谓词先确定下来，再去解析词，顺序不能倒。

没套上任何模板就返回 None —— 不猜、不模糊匹配、不部分匹配。
"""

import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(HERE, "data", "templates.tsv")

TRAILING = "？?。.！! \t"


def norm(s):
    """只做最保守的归一：去首尾空白和句末标点。不做同义词、不改字。"""
    return s.strip().rstrip(TRAILING).strip()


def load_templates(path=TEMPLATES):
    """读模板。模式里的 {A} {B} 变成正则捕获组，其余字符原样转义。"""
    out = []
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8-sig") as f:
        for ln, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 3:
                raise ValueError("%s 第%d行至少要三列（模式/谓词/参数）" % (path, ln))
            pattern = parts[0].strip()
            pred = parts[1].strip()
            arg_tpl = [a.strip() for a in parts[2].strip().split("|")]
            note = parts[3].strip() if len(parts) > 3 else ""

            names = []
            pieces = []
            i = 0
            for m in re.finditer(r"\{(\w+)\}", pattern):
                pieces.append(re.escape(pattern[i:m.start()]))
                pieces.append("(.+?)")
                names.append(m.group(1))
                i = m.end()
            pieces.append(re.escape(pattern[i:]))
            # (.+?) 太懒，末尾会吞不全；用全串匹配 + 锚定，配合 non-greedy 已足够
            rx = re.compile("^" + "".join(pieces) + "$")

            out.append({"pattern": pattern, "pred": pred, "args": arg_tpl,
                        "note": note, "slots": names, "regex": rx,
                        "n_slot": len(names)})
    # 最长模式优先：让「{A}的省会是哪里」先于更短的模板被尝试
    out.sort(key=lambda t: -len(t["pattern"]))
    return out


def parse(templates, sentence):
    """一句话 -> 框架。套不上任何一个模板就 None。

    返回：
        sentence   原句（归一后）
        pattern    命中的模式
        pred       谓词
        args       参数列表，槽位位置被替换成槽位里的原样文字
        slots      {槽位名: 文字}
        unresolved 哪些参数位置是槽位（需要后续解析成对象）
    """
    s = norm(sentence)
    for t in templates:
        m = t["regex"].match(s)
        if not m:
            continue
        slots = dict(zip(t["slots"], m.groups()))
        args, needs = [], []
        for idx, a in enumerate(t["args"]):
            mm = re.fullmatch(r"\{(\w+)\}", a)
            if mm:
                args.append(slots[mm.group(1)])
                needs.append(idx)
            else:
                args.append(a)
        return {"sentence": s, "pattern": t["pattern"], "pred": t["pred"],
                "args": args, "slots": slots, "unresolved": needs}
    return None


def show(f):
    if f is None:
        return "（没有任何模板套得上）"
    return "%s  ->  %s(%s)   槽位：%s" % (
        f["sentence"], f["pred"], ", ".join(f["args"]),
        "、".join("%s=%s" % (k, v) for k, v in f["slots"].items()))