# -*- coding: utf-8 -*-
"""retrieve —— 历史错误检索 V0

输入一段任务描述，输出「可能相关」的历史错误候选。

它不是判决器：
    命中只说明「有相似特征」，不说明「已经犯了这个错」。
    每条候选都带 UNVERIFIED，等证据来定。

它也不做语义理解：
    纯子串匹配，确定性、可重复、可解释。
    先用它建基线，以后再谈模型判断 ——
    否则分不清是「检索有效」，还是「模型编了一个听起来合理的解释」。

它只读，不写。不改 mistakes.tsv，不改 cue 表，不碰 facts。
"""

import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
MISTAKES = os.path.join(HERE, "data", "mistakes.tsv")
CUES = os.path.join(HERE, "data", "mistake_cues.tsv")


def load_cues(path=CUES):
    """读触发词表：mistake_id <TAB> cue。表头跳过，空行跳过，列数不对就报错。"""
    table = {}
    with open(path, encoding="utf-8-sig") as f:
        for ln, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            parts = line.split("\t")
            if ln == 1 and parts[0].strip() == "mistake_id":
                continue
            if len(parts) != 2:
                raise ValueError("%s 第%d行应为两列，收到 %d 列" % (path, ln, len(parts)))
            mid, cue = parts[0].strip(), parts[1].strip()
            if not mid or not cue:
                raise ValueError("%s 第%d行有空字段" % (path, ln))
            table.setdefault(mid, []).append(cue)
    if not table:
        raise ValueError("%s 是空的，检索器没有触发词可用" % path)
    return table


def load_mistakes(path=MISTAKES):
    """只读历史记录，标准 TSV 解析，一个字段都不改。"""
    rows = {}
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            mid = (r.get("mistake_id") or "").strip()
            if mid:
                rows[mid] = r
    if not rows:
        raise ValueError("%s 是空的" % path)
    return rows


def retrieve(task, cues=None, mistakes=None):
    """返回一个报告，不是判决。

    ran        有没有真的跑（空任务 = 没跑）
    found      有没有命中任何一条
    exhausted  所有触发词是否都比对完了
    stop_reason 为什么停
    candidates 候选列表，每条带 UNVERIFIED 和命中词
    proofs     每个命中词在原文里的位置与上下文，供人核对
    """
    cues = cues if cues is not None else load_cues()
    mistakes = mistakes if mistakes is not None else load_mistakes()

    text = (task or "").lower()
    if not text.strip():
        return {"ran": False, "found": False, "exhausted": False,
                "stop_reason": "empty_task", "candidates": [], "proofs": [],
                "checked": 0, "total_cues": sum(len(v) for v in cues.values())}

    total = sum(len(v) for v in cues.values())
    checked = 0
    hits = {}
    proofs = []

    for mid in sorted(cues):
        for cue in cues[mid]:
            checked += 1
            pos = text.find(cue.lower())
            if pos >= 0:
                hits.setdefault(mid, []).append(cue)
                proofs.append({
                    "id": mid,
                    "cue": cue,
                    "at": pos,
                    "context": text[max(0, pos - 8):pos + len(cue) + 8],
                })

    candidates = []
    for mid in sorted(hits, key=lambda m: (-len(hits[m]), m)):
        row = mistakes.get(mid, {})
        candidates.append({
            "id": mid,
            "score": len(hits[mid]),
            "hits": hits[mid],
            "related": "UNVERIFIED",
            "severity": (row.get("severity") or "").strip(),
            "detection_rule": (row.get("detection_rule") or "").strip(),
        })

    return {
        "ran": True,
        "found": bool(hits),
        "exhausted": checked == total,
        "stop_reason": "done",
        "candidates": candidates,
        "proofs": proofs,
        "checked": checked,
        "total_cues": total,
    }