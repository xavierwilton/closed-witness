# -*- coding: utf-8 -*-
"""demo_retrieve —— 检索器冒烟测试

四条任务描述，每个都人工标了「应该命中哪些」。
同时算出 Precision / Recall —— 但这四条**不是独立测试集**：
描述和触发词都是我写的，指标只能当冒烟，不能当结论。
真正的独立集要等别人写、或者等它自己去撞。
"""

import sys

import retrieve

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

CASES = [
    ("多种子实验",
     "准备运行一个多种子实验，比较两种模型的准确率，并根据结果判断是否保留新方案。",
     {"M001", "M002", "M003", "M005", "M008"}),
    ("跨运算迁移",
     "把在加法上学到的模型直接用于减法，看能不能不训练就答对。",
     {"M004"}),
    ("性能优化",
     "比较两个优化器的速度，节点数少了一半，但棋力没变。",
     {"M006"}),
    ("无风险任务",
     "把昆山市的上级查出来。",
     set()),
    ("对抗：词撞但无关",
     "用加法的规则算出三加四，把结果直接用于下一道题。",
     set()),
]

tp = fp = fn = 0

for name, task, truth in CASES:
    r = retrieve.retrieve(task)
    got = {c["id"] for c in r["candidates"]}
    hit = got & truth
    tp += len(hit)
    fp += len(got - truth)
    fn += len(truth - got)

    print("【%s】" % name)
    print("  任务：%s" % task)
    print("  命中：%d / %d 个触发词，穷尽=%s" % (r["checked"], r["total_cues"], r["exhausted"]))
    if not r["candidates"]:
        print("  候选：无 —— 没找到相关历史错误。这不代表没有风险。")
    for c in r["candidates"]:
        mark = "✓" if c["id"] in truth else "✗"
        print("  %s %s  分=%d  %s  「%s」" % (
            mark, c["id"], c["score"], c["severity"], " / ".join(c["hits"])))
    print()

p = tp / (tp + fp) if tp + fp else 0.0
rec = tp / (tp + fn) if tp + fn else 0.0
print("冒烟指标（非独立集，不作结论）：")
print("  Precision %.2f   Recall %.2f   TP %d  FP %d  FN %d" % (p, rec, tp, fp, fn))