# -*- coding: utf-8 -*-
"""probe_morph —— 验证：字符列表上的「拼」和「取末字」能不能用纯规则实现

这里不碰引擎一行代码，只用现有的嵌套项能力。
如果不通，语言线 V0 就得换方案，所以先测，不先写全。
"""
import sys

import engine

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

RULES = """
拼(空, ?Y, ?Y).
拼(序(?H, ?T), ?Y, 序(?H, ?R)) :- 拼(?T, ?Y, ?R).

末字(序(?H, 空), ?H).
末字(序(?H, ?T), ?C) :- 末字(?T, ?C).
"""


def enc(s):
    """'walk' -> 序(w, 序(a, 序(l, 序(k, 空))))"""
    x = "空"
    for ch in reversed(s):
        x = ("序", [ch, x])
    return x


def dec(t):
    """反向：字符列表 -> 字符串"""
    out = []
    while isinstance(t, tuple) and t[0] == "序":
        out.append(t[1][0])
        t = t[1][1]
    return "".join(out)


open("_probe.pl", "w", encoding="utf-8").write(RULES)
e = engine.Engine({}, engine.load_rules("_probe.pl"))

print("== 1. 拼接：wa + s 应得 was ==")
r = e.query("拼", enc("wa"), enc("s"), "?R")
print(r["status"], [s.get("R") for s in r.get("solutions", [])][:3], "nodes=%d" % r["stats"]["nodes"])

print("== 2. 拼接：walk + ed 应得 walked ==")
r = e.query("拼", enc("walk"), enc("ed"), "?R")
print(r["status"], [s.get("R") for s in r.get("solutions", [])][:3], "nodes=%d" % r["stats"]["nodes"])

print("== 3. 取末字：cat 应得 t ==")
r = e.query("末字", enc("cat"), "?C")
print(r["status"], [s.get("C") for s in r.get("solutions", [])][:3], "nodes=%d" % r["stats"]["nodes"])

print("== 4. 取末字：box 应得 x ==")
r = e.query("末字", enc("box"), "?C")
print(r["status"], [s.get("C") for s in r.get("solutions", [])][:3], "nodes=%d" % r["stats"]["nodes"])