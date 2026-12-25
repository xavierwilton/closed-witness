# -*- coding: utf-8 -*-
"""admit —— 证据准入

职责只有一个：按 AGENT_RULES.md 技术约束 C，把「获取器交来的原始证据」筛成
「推理引擎能吃的事实库」。本文件是三道闸门里的第二道，不是引擎，不参与推理。

    外部世界 → 获取器 → evidence.tsv（带 source_id）
                        → admit（本文件，按等级准入）
                        → facts.tsv（干净事实，引擎只认这个）
                        → engine.py

输入
    sources.tsv          来源ID <TAB> 等级 <TAB> 覆盖谓词 <TAB> 说明
    evidence.tsv         谓词 <TAB> 参数... <TAB> 来源ID

输出
    ../facts.tsv         谓词 <TAB> 参数...
    ../evidence_index.tsv  谓词 <TAB> 参数... <TAB> 来源ID <TAB> 等级

准入规则（技术约束 C）
    L1 / L2  -> 进 facts.tsv
    L3       -> 只算候选，本版不入库
    L4       -> 拒绝
    来源未登记 / 来源未覆盖该谓词 -> 一律拒绝

本文件里没有、也不许出现任何具体关系名。加谓词只改 tsv。
"""

import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
UP = os.path.dirname(HERE)

LEVEL_TO_BUCKET = {"L1": "FACT", "L2": "FACT", "L3": "CANDIDATE", "L4": "REJECT"}


def _rows(path):
    """读 TSV，跳过空行与 # 注释，返回 [(行号, [字段...])]"""
    out = []
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8-sig") as f:
        for ln, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            out.append((ln, [x.strip() for x in line.split("\t")]))
    return out


def read_sources(path):
    src = {}
    for ln, p in _rows(path):
        if len(p) < 4:
            raise ValueError("sources.tsv 第 %d 行：需要 4 列，收到 %d 列" % (ln, len(p)))
        sid, level, covers, note = p[0], p[1], p[2], p[3]
        if level not in LEVEL_TO_BUCKET:
            raise ValueError("sources.tsv 第 %d 行：等级 %r 不在 L1/L2/L3/L4" % (ln, level))
        src[sid] = {
            "level": level,
            "covers": [c.strip() for c in covers.split(",") if c.strip()],
            "note": note,
        }
    return src


def compute(sources_path, evidence_path):
    """只算，不写任何文件。

    把「筛选」和「落盘」分开，是为了能有一个只读的核对模式：
    facts.tsv 到底是不是 evidence.tsv 筛出来的，必须能在不动任何文件的前提下问出来。
    """
    src = read_sources(sources_path)
    if not src:
        raise ValueError("来源登记表是空的，按技术约束 C 不许开闸")

    fact, cand, reject = [], [], []

    for ln, p in _rows(evidence_path):
        if len(p) < 3:
            raise ValueError("evidence.tsv 第 %d 行：至少要 谓词+1参数+来源，收到 %d 列" % (ln, len(p)))
        pred, args, sid = p[0], p[1:-1], p[-1]
        key = "%s/%d" % (pred, len(args))

        if sid not in src:
            reject.append((ln, key, "来源 %r 未登记，按 L4 处理" % sid))
            continue
        s = src[sid]
        if key not in s["covers"]:
            reject.append((ln, key, "来源 %r 未覆盖 %s" % (sid, key)))
            continue

        bucket = LEVEL_TO_BUCKET[s["level"]]
        if bucket == "FACT":
            fact.append((pred, args, sid, s["level"]))
        elif bucket == "CANDIDATE":
            cand.append((ln, key, "等级 %s 只算候选，本版不入库" % s["level"]))
        else:
            reject.append((ln, key, "等级 %s 不得入事实库" % s["level"]))

    return fact, cand, reject, src


def check(facts_path, fact):
    """库里的每一行，是不是都能被 evidence 筛出来。

    两个方向都要查，缺一个就查不干净：

        orphan  库里有、evidence 产不出来   -> 有人绕过入口直接改了 facts.tsv
        ghost   evidence 产得出、库里没有   -> 闸门和库脱节，筛出来没落地

    只查 orphan 是不够的：那样「evidence 空了」也会全绿，因为库里没有一行是孤儿。
    光有 orphan 一道，等于只防「多塞」，不防「该有的没进来」。
    """
    fs = set()
    if os.path.exists(facts_path):
        for ln, p in _rows(facts_path):
            fs.add(tuple(p))
    made = set((pred,) + tuple(args) for pred, args, _sid, _lv in fact)
    orphan = sorted(fs - made)
    ghost = sorted(made - fs)
    return orphan, ghost, len(fs), len(made)


def check_index(index_path, fact):
    """来源索引是不是和这次筛出来的一致。

    索引 stale 比索引缺失更坏：它长得像一份可信的溯源表，但少的那几条
    恰恰是最晚进来的那批 —— 谁去查都会得出「这些事实没有来源」的错结论。

    只比「事实 + 来源」两列，不比等级（等级由 sources.tsv 决定，改等级不必重写索引行）。
    """
    want = set((pred,) + tuple(args) + (sid,) for pred, args, sid, _lv in fact)
    got = set()
    if os.path.exists(index_path):
        for _ln, p in _rows(index_path):
            if len(p) < 3:
                continue
            got.add(tuple(p[:len(p) - 1]))   # 最后一列是等级，不参与比较
    return sorted(want - got), sorted(got - want)


def write(fact, facts_out, index_out):
    # 事实库按 谓词/元数 分组排序，重复行保留（重复由引擎侧去重，不在这里吞掉）
    with open(facts_out, "w", encoding="utf-8", newline="") as f:
        for pred, args, sid, level in fact:
            f.write("\t".join([pred] + list(args)) + "\n")
    write_index(fact, index_out)


def write_index(fact, index_out):
    with open(index_out, "w", encoding="utf-8", newline="") as f:
        f.write("# 谓词\t参数...\t来源ID\t等级\n")
        for pred, args, sid, level in fact:
            f.write("\t".join([pred] + list(args) + [sid, level]) + "\n")


def main(argv):
    sources_path = os.path.join(HERE, "sources.tsv")
    evidence_path = os.path.join(HERE, "evidence.tsv")
    facts_out = os.path.join(UP, "facts.tsv")
    index_out = os.path.join(UP, "evidence_index.tsv")

    # 默认只核对，不写。想落盘必须显式 --write。
    #
    # 原来这个脚本只有一个行为：跑一下就覆盖 facts.tsv。
    # 那意味着「看一眼现在准入了多少条」也会顺手改写事实库 —— 一个只读的意图
    # 配了一个写入的动作，是 L-041 之前最大的一个坑。
    mode = "check"
    for a in argv[1:]:
        if a == "--write":
            mode = "write"
        elif a == "--check":
            mode = "check"
        elif a == "--index-only":
            mode = "index"
        else:
            print("用法：py -3.12 kb/admit.py [--check|--write|--index-only]")
            return 2

    fact, cand, reject, src = compute(sources_path, evidence_path)

    print("来源登记 %d 个：" % len(src))
    for sid, s in src.items():
        print("  %-26s %s  covers=%s" % (sid, s["level"], ",".join(s["covers"])))
    print()
    print("准入 FACT      : %d 条" % len(fact))
    print("候选 CANDIDATE : %d 条（本版不入库）" % len(cand))
    for ln, key, why in cand:
        print("  第 %d 行 %s —— %s" % (ln, key, why))
    print("拒绝 REJECT    : %d 条" % len(reject))
    for ln, key, why in reject:
        print("  第 %d 行 %s —— %s" % (ln, key, why))
    print()

    if mode == "write":
        write(fact, facts_out, index_out)
        print("已写出 -> %s" % os.path.relpath(facts_out, UP))
        print("已写出 -> %s" % os.path.relpath(index_out, UP))
        return 0

    if mode == "index":
        write_index(fact, index_out)
        print("已重写 -> %s（facts.tsv 未改动）" % os.path.relpath(index_out, UP))
        return 0

    orphan, ghost, n_lib, n_made = check(facts_out, fact)
    print("核对 %s" % os.path.relpath(facts_out, UP))
    print("  库里 %d 条，evidence 能筛出 %d 条" % (n_lib, n_made))
    print()
    miss, extra = check_index(index_out, fact)
    bad = False
    if not orphan and not ghost:
        print("  ✅ 库与 evidence 完全一致")
    if orphan:
        bad = True
        print("  ❌ 库里有 %d 条没有出处（有人绕过入口改了 facts.tsv）：" % len(orphan))
        for r in orphan:
            print("       %s" % " \t ".join(r))
    if ghost:
        bad = True
        print("  ❌ evidence 能筛出 %d 条但库里没有（闸门和库脱节）：" % len(ghost))
        for r in ghost:
            print("       %s" % " \t ".join(r))
    if miss or extra:
        bad = True
        print("  ❌ 来源索引 stale：缺 %d 条、多 %d 条" % (len(miss), len(extra)))
        for r in miss:
            print("       缺 %s" % " \t ".join(r))
        for r in extra:
            print("       多 %s" % " \t ".join(r))
        print("       修法：py -3.12 kb/admit.py --index-only")
    if bad:
        print()
        print("  「没有出处」不等于错，但它意味着这条事实的来路已经查不到了。")
        print("  补法二选一：补进 kb/evidence.tsv 并登记来源，或者从 facts.tsv 删掉。")
        return 1
    print("  ✅ 来源索引与事实库一致")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))