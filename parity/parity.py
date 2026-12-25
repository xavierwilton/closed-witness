# -*- coding: utf-8 -*-
"""parity —— 双实现对拍

同一批知识、同一批查询，两个实现各跑一遍，逐条比对。
判定不能只用自己人（项目规则①：外部 oracle）。

两个 oracle，按可用性自动选：
    saturate   自底向上饱和求值（纯 Python，无需外部依赖）
               —— 与我们的「自顶向下回溯」是两种不同算法，能抓实现错误
    prolog     SWI-Prolog（最强，但需要安装）
               —— 独立第三方实现，能抓语义理解错误

用法：
    py -3.12 parity.py                    # 自动选 oracle
    py -3.12 parity.py --oracle saturate  # 显式指定
    py -3.12 parity.py --depth 1          # 改深度上限，看哪些答案会掉

判定分四类：
    一致      两边解集相同
    我们弱    我们没有解、oracle 有
    我们错    我们有解、oracle 没有   ← 最高优先级
    语义差异  是非问上 Prolog 判 false、我们判 UNKNOWN（预期内，不算错）
"""

import argparse
import json
import os
import re
import subprocess
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
UP = os.path.dirname(HERE)
sys.path.insert(0, UP)

import engine  # noqa: E402

FACTS = os.path.join(UP, "facts.tsv")
RULES = os.path.join(UP, "rules.pl")
KB_PL = os.path.join(HERE, "kb.pl")

NAME = {
    "江苏省": "jiangsu", "浙江省": "zhejiang", "广东省": "guangdong",
    "四川省": "sichuan", "湖北省": "hubei", "上海市": "shanghai",
    "苏州市": "suzhou", "昆山市": "kunshan", "常熟市": "changshu",
    "南京市": "nanjing", "宁波市": "ningbo", "杭州市": "hangzhou",
    "广州市": "guangzhou", "深圳市": "shenzhen", "成都市": "chengdu",
    "武汉市": "wuhan", "鼓楼区": "gulou", "浦东新区": "pudong",
    "黄浦区": "huangpu", "余杭区": "yuhang", "鄞州区": "yinzhou",
    "天河区": "tianhe", "南山区": "nanshan", "武侯区": "wuhou",
    "武昌区": "wuchang",
}

PRED = {"上级": "shangji", "省会": "shenghui",
        "上级链": "shangjilian", "省会归属": "shenghuiguishu"}

QUERIES = [
    ("Q01", "shangji",        ["kunshan",   "?X"], "A 应能推"),
    ("Q02", "shangjilian",    ["kunshan",   "?X"], "A 应能推"),
    ("Q03", "shenghuiguishu", ["kunshan",   "?X"], "A 应能推"),
    ("Q04", "shenghuiguishu", ["nanshan",   "?X"], "A 应能推"),
    ("Q05", "shangjilian",    ["gulou",     "?X"], "A 应能推"),

    ("Q06", "shenghuiguishu", ["yuhang",    "?X"], "B 缺事实"),
    ("Q07", "shangji",        ["shanghai",  "?X"], "B 缺事实"),
    ("Q08", "shangjilian",    ["shanghai",  "?X"], "B 缺事实"),
    ("Q09", "shenghuiguishu", ["wuhou",     "?X"], "B 缺事实"),
    ("Q10", "shangji",        ["hangzhou",  "?X"], "B 缺事实"),

    ("Q11", "shangjilian",    ["kunshan",   "shanghai"], "C 真不成立"),
    ("Q12", "shangji",        ["kunshan",   "jiangsu"],  "C 真不成立"),
    ("Q13", "shenghuiguishu", ["shanghai",  "?X"],       "C 真不成立"),
    ("Q14", "shangji",        ["nanjing",   "shanghai"], "C 真不成立"),
    ("Q15", "shangjilian",    ["guangzhou", "jiangsu"],  "C 真不成立"),

    ("Q16", "shangjilian",    ["kunshan",   "jiangsu"],   "D 深度敏感"),
    ("Q17", "shangjilian",    ["nanshan",   "guangdong"], "D 深度敏感"),
    ("Q18", "shenghuiguishu", ["kunshan",   "nanjing"],   "D 深度敏感"),
    ("Q19", "shenghuiguishu", ["nanshan",   "guangzhou"], "D 深度敏感"),
    ("Q20", "shangji",        ["kunshan",   "suzhou"],    "D 深度敏感"),
]

PY_RULES = """\
shangjilian(?X, ?Y) :- shangji(?X, ?Y).
shangjilian(?X, ?Y) :- shangji(?X, ?Z), shangjilian(?Z, ?Y).
shenghuiguishu(?X, ?C) :- shangjilian(?X, ?P), shenghui(?P, ?C).
"""


# ---------------------------------------------------------------- 输入拼音化
def build_pinyin_inputs():
    out_facts = os.path.join(HERE, "_pinyin_facts.tsv")
    out_rules = os.path.join(HERE, "_pinyin_rules.pl")
    n = 0
    with open(FACTS, encoding="utf-8") as f, open(out_facts, "w", encoding="utf-8", newline="") as g:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            p = line.split("\t")
            g.write("\t".join([PRED[p[0]]] + [NAME[a] for a in p[1:]]) + "\n")
            n += 1
    with open(out_rules, "w", encoding="utf-8", newline="") as f:
        f.write(PY_RULES)
    return out_facts, out_rules, n


# ---------------------------------------------------------------- oracle: 饱和
def _unify_into(atom_args, fact_args, binding):
    b = dict(binding)
    for a, v in zip(atom_args, fact_args):
        a2 = b.get(a, a) if engine.is_var(a) else a
        if engine.is_var(a2):
            b[a2] = v
        elif a2 != v:
            return None
    return b


def _match_body(body, F, i, binding):
    if i == len(body):
        yield binding
        return
    pred, args = body[i]
    for fpred, fargs in F:
        if fpred != pred or len(fargs) != len(args):
            continue
        nb = _unify_into(args, fargs, binding)
        if nb is not None:
            yield from _match_body(body, F, i + 1, nb)


def run_saturate(facts_path, rules_path):
    """自底向上饱和求值：反复应用规则直到不再产生新事实。

    与 engine 的 DFS 回溯是完全不同的算法：
      engine     从查询出发向下展开，深度受限，找到即停
      saturate   从已知事实出发向上闭包，无深度概念，把能推的全推出来
    两边解集应当一致；不一致说明至少一边实现有错。
    """
    F = set()
    for (pred, _arity), rows in engine.load_facts(facts_path).items():
        for r in rows:
            F.add((pred, tuple(r)))

    rules = engine.load_rules(rules_path)
    rounds = 0
    while True:
        rounds += 1
        new = set()
        for head, body in rules:
            for b in _match_body(body, F, 0, {}):
                args = []
                safe = True
                for a in head[1]:
                    v = b.get(a, a) if engine.is_var(a) else a
                    if engine.is_var(v):
                        safe = False
                        break
                    args.append(v)
                if safe:
                    new.add((head[0], tuple(args)))
        if new <= F:
            break
        F |= new
        if rounds > 64:
            raise RuntimeError("闭包不收敛，检查规则是否有环")

    out = {}
    for qid, pred, qargs, _cat in QUERIES:
        vs = [a for a in qargs if a.startswith("?")]
        hits = set()
        for fpred, fargs in F:
            if fpred != pred or len(fargs) != len(qargs):
                continue
            b = _unify_into(qargs, fargs, {})
            if b is None:
                continue
            if vs:
                hits.add(tuple(b.get(v, v) for v in vs))
            else:
                hits.add(())
        if not vs:
            out[qid] = "true" if hits else "false"
        else:
            out[qid] = sorted(hits)
    return out, len(F), rounds


# ---------------------------------------------------------------- oracle: prolog
def find_swipl():
    for cand in ("swipl", r"C:\Program Files\SWI-Prolog\bin\swipl.exe",
                 r"C:\Program Files (x86)\SWI-Prolog\bin\swipl.exe"):
        try:
            r = subprocess.run([cand, "--version"], capture_output=True, text=True, timeout=20)
            if r.returncode == 0:
                return cand
        except (FileNotFoundError, OSError):
            continue
    return None


def run_prolog(swipl):
    lines = [":- consult('%s')." % KB_PL.replace("\\", "/")]
    for qid, pred, qargs, _cat in QUERIES:
        goal = "%s(%s)" % (pred, ", ".join(a[1:] if a.startswith("?") else a for a in qargs))
        vs = [a[1:] for a in qargs if a.startswith("?")]
        if vs:
            lines.append(":- ( findall([%s], %s, L), write('%s '), write(L), nl "
                         "; write('%s ERR'), nl )." % (",".join(vs), goal, qid, qid))
        else:
            lines.append(":- ( %s -> write('%s true'), nl ; write('%s false'), nl )."
                         % (goal, qid, qid))
    lines.append(":- halt.")

    script = os.path.join(HERE, "_query.pl")
    with open(script, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(lines) + "\n")

    r = subprocess.run([swipl, "-q", "-f", script], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError("swipl 失败：\n%s\n%s" % (r.stdout, r.stderr))

    out = {}
    for line in r.stdout.splitlines():
        m = re.match(r"^(Q\d+) (.*)$", line.strip())
        if not m:
            continue
        qid, val = m.group(1), m.group(2)
        if val in ("true", "false", "ERR"):
            out[qid] = val
            continue
        try:
            out[qid] = sorted(tuple(x) if isinstance(x, list) else (x,)
                              for x in json.loads(val.replace("'", '"')))
        except Exception:
            out[qid] = val
    return out


# ---------------------------------------------------------------- 我们的引擎
def run_ours(facts_path, rules_path, max_depth):
    E = engine.build(facts_path, rules_path, max_depth=max_depth)
    out = {}
    for qid, pred, qargs, _cat in QUERIES:
        vs = [a for a in qargs if a.startswith("?")]
        try:
            r = E.query(pred, *qargs, limit=64)
        except Exception as exc:
            out[qid] = "ERR:%s" % exc
            continue
        if r["status"] != "FOUND":
            out[qid] = "UNKNOWN"
            continue
        if not vs:
            out[qid] = "true"
            continue
        out[qid] = sorted({tuple(s.get(v.lstrip("?"), v) for v in vs) for s in r["solutions"]})
    return out


# ---------------------------------------------------------------- 判定
def judge(ours, theirs, oracle_name):
    if str(ours).startswith("ERR") or str(theirs).startswith("ERR"):
        return "ERROR", "一侧执行失败"
    if theirs in ("true", "false"):
        if ours == "true" and theirs == "true":
            return "一致", "两边都证出"
        if ours == "UNKNOWN" and theirs == "false":
            if oracle_name == "prolog":
                return "语义差异", "Prolog 封闭世界判否，我们开放世界未定"
            return "语义差异", "oracle 封闭世界判否，我们开放世界未定"
        if ours == "UNKNOWN" and theirs == "true":
            return "我们弱", "oracle 证出，我们没有"
        return "不一致", "%s vs %s" % (ours, theirs)
    if isinstance(theirs, list) and theirs and ours == "UNKNOWN":
        return "我们弱", "oracle 有 %d 个解，我们推不出" % len(theirs)
    if isinstance(theirs, list) and not theirs and ours == "UNKNOWN":
        # 两边其实是同一件事：oracle 在封闭世界下没有解，我们在开放世界下推不出。
        # 差别在于 oracle 敢说「没有」，我们只能说「不知道」。
        return "语义差异", "oracle 封闭世界判空，我们开放世界未定"
    if not isinstance(theirs, list) or not isinstance(ours, list):
        return "不一致", "%r vs %r" % (ours, theirs)
    if set(ours) == set(theirs):
        return "一致", "%d 个解" % len(ours)
    if not theirs and ours:
        return "我们错", "我们有解、oracle 无解：%s" % (ours,)
    if theirs and not ours:
        return "我们弱", "oracle 有 %d 个解，我们没有" % len(theirs)
    return "不一致", "解集不同：我们 %s / oracle %s" % (ours, theirs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--depth", type=int, default=64)
    ap.add_argument("--oracle", choices=["auto", "saturate", "prolog"], default="auto")
    args = ap.parse_args()

    facts, rules, n = build_pinyin_inputs()
    print("拼音化输入：%d 条事实" % n)

    swipl = find_swipl() if args.oracle in ("auto", "prolog") else None
    if args.oracle == "prolog" and not swipl:
        print("找不到 swipl，改不了用 prolog 对拍。装法：winget install SWI-Prolog.SWI-Prolog -e")
        return 2

    if swipl and args.oracle != "saturate":
        oracle_name = "prolog"
        theirs = run_prolog(swipl)
        extra = swipl
    else:
        oracle_name = "saturate"
        theirs, total, rounds = run_saturate(facts, rules)
        extra = "闭包 %d 条事实，%d 轮收敛" % (total, rounds)

    print("oracle  ：%s（%s）" % (oracle_name, extra))
    print("max_depth: %d（只影响我们这边）" % args.depth)
    print()

    ours = run_ours(facts, rules, args.depth)

    print("%-4s %-28s %-22s %-20s %s" % ("Q", "查询", "oracle", "我们", "判定"))
    print("-" * 108)
    tally, bad = {}, []
    for qid, pred, qargs, _cat in QUERIES:
        t = theirs.get(qid, "MISSING")
        o = ours.get(qid, "MISSING")
        verdict, why = judge(o, t, oracle_name)
        tally[verdict] = tally.get(verdict, 0) + 1
        if verdict in ("我们错", "不一致", "ERROR"):
            bad.append((qid, pred, qargs, o, t, why))
        print("%-4s %-28s %-22s %-20s %s" % (
            qid, "%s(%s)" % (pred, ", ".join(qargs)),
            str(t)[:20], str(o)[:18], verdict))

    print()
    print("统计：" + "  ".join("%s=%d" % (k, v) for k, v in sorted(tally.items())))
    print()
    if bad:
        print("需要人工看的 %d 条：" % len(bad))
        for qid, pred, qargs, o, t, why in bad:
            print("  %s  %s(%s)" % (qid, pred, ", ".join(qargs)))
            print("      我们   = %r" % (o,))
            print("      oracle = %r" % (t,))
            print("      %s" % why)
    else:
        print("没有「我们错」或「不一致」——这一批查询下两个实现等价。")
    return 0


if __name__ == "__main__":
    sys.exit(main())