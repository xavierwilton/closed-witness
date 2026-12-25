# -*- coding: utf-8 -*-
"""可穷尽枚举的边界：恰好 CLOSED_LIMIT 条 vs 超出 CLOSED_LIMIT 条。

为什么要有这个文件
------------------
B3 是一个方向保守但确实丢能力的缺陷：数据恰好 200 条、CLOSED_LIMIT=200 时，
引擎返回 UNKNOWN + truncated=True。实际已经穷尽了，却判成"没数完"。

根因不是判据写错。truncated 的判据是 len(sols) >= limit，这里的 limit 是
query 的形参，不是 CLOSED_LIMIT 常量。探针传 limit=CLOSED_LIMIT 时，
"恰好 200 条"和"至少 200 条、可能更多"在返回值上完全同形 —— 分不开。

所以修法不是把 >= 改成 >（那会让"恰好 limit 条但确实还有更多"漏判成穷尽，
方向从保守翻成撒谎），而是让探针多要一条：limit=CLOSED_LIMIT+1。
  恰好 200 条 -> 拿到 200，200 < 201，truncated=False -> 能判 NO
  201 条     -> 拿到 201，201 >= 201，truncated=True  -> 必须 UNKNOWN

两条断言必须成对，缺一不可：
  只测"恰好 200 条能判 NO"，一个把 truncated 永远写 False 的实现也能过。
  只测"201 条判 UNKNOWN"，一个把探针限额调回 200 的实现也能过。
成对之后才锁住"刚好拿完"与"还有更多"的分界。

代价与边界
----------
探针多取一条，答案数等于 CLOSED_LIMIT 时 nodes 由 201 变 202（计数口径是
"入口一次 + 每答案一次"，见 docs/MEASURED.md B1）。这个位移是预期的，
不是回归 —— 下一轮看到 202 不要当成漂移。

另有一处远期边界不用现在处理，但要记账：CLOSED_LIMIT 若调到接近数据源
的行数上限（例如 DBpedia 单次查询上限 10000），+1 会撞上限，探针会拿到
PARTIAL 而不是 truncated。届时这个判据要重新想，不能只调常量。
"""
import sys

from engine import Engine


ok = 0
fail = 0


def check(cond, name, detail=""):
    global ok, fail
    if cond:
        ok += 1
        print("  ✅ %s" % name)
    else:
        fail += 1
        print("  ❌ %s" % name)
        if detail:
            print("     %s" % detail)


def build(n):
    """n 条 rel(_hub, v001..vNNN)，第二位声明为可穷尽枚举。"""
    facts = {("rel", 2): [("_hub", "v%03d" % i) for i in range(1, n + 1)]}
    return Engine(facts, [], closed={("rel", 2): 0})


def probe(n, target="_missing"):
    e = build(n)
    r = e.negate("rel", "_hub", target)
    st = (r.get("evidence") or {}).get("probe") or {}
    return r, st


def main():
    print("=" * 66)
    print("可穷尽枚举的边界：恰好 CLOSED_LIMIT 条 vs 超一条")
    print("=" * 66)

    # ---- C1 恰好 200 条：穷尽成立，必须敢判 NO -------------------------
    print("\nC1 恰好 CLOSED_LIMIT 条（200）—— 已经穷尽，不该说不知道")
    r, st = probe(200)
    check(r["status"] == "NO", "status == NO", "实际 %s" % r["status"])
    check(st.get("truncated") is False, "truncated is False",
          "实际 %r" % st.get("truncated"))
    check(st.get("nodes") == 201, "nodes == 201（答案 200 + 入口 1）",
          "实际 %r" % st.get("nodes"))
    check(bool(r.get("evidence", {}).get("exhausted")) is True,
          "evidence.exhausted 为真（走的是穷尽分支，不是空集分支）")

    # ---- C2 201 条：确实超出了上限，必须退成 UNKNOWN -------------------
    print("\nC2 超一条（201）—— 还有没看到的取值，必须说不知道")
    r, st = probe(201)
    check(r["status"] == "UNKNOWN", "status == UNKNOWN", "实际 %s" % r["status"])
    check(st.get("truncated") is True, "truncated is True",
          "实际 %r" % st.get("truncated"))
    check(st.get("nodes") == 202, "nodes == 202（答案 201 + 入口 1）",
          "实际 %r" % st.get("nodes"))
    check(st.get("budget_hit") is False and st.get("depth_hit") is False,
          "不是因为撞预算或撞深度才退的，就是截断")

    # ---- C3 远超上限：上限语义不能被 +1 改坏 ---------------------------
    print("\nC3 远超上限（204）—— 行为与修改前一致")
    r, st = probe(204)
    check(r["status"] == "UNKNOWN", "status == UNKNOWN", "实际 %s" % r["status"])
    check(st.get("truncated") is True, "truncated is True")

    # ---- C4 存在性不受上限影响：有就是有 -------------------------------
    print("\nC4 201 条数据里问真实存在的第 201 个值 —— 有就是有")
    r, st = probe(201, target="v201")
    check(r["status"] == "IS_TRUE", "status == IS_TRUE", "实际 %s" % r["status"])

    # ---- C5 零侵入：没声明 closed 时行为不变 ---------------------------
    print("\nC5 同一份数据不声明 closed —— 无从判假，只能 UNKNOWN")
    e = Engine({("rel", 2): [("_hub", "v%03d" % i) for i in range(1, 201)]}, [])
    r = e.negate("rel", "_hub", "_missing")
    check(r["status"] == "UNKNOWN", "status == UNKNOWN", "实际 %s" % r["status"])
    check("没有对" in r.get("why", ""), "退到无声明分支，没碰探针")

    print("\n" + "=" * 66)
    print("通过 %d，失败 %d" % (ok, fail))
    if fail == 0:
        print("结论：恰好拿完能判 NO，超一条必须 UNKNOWN —— 分界被两条断言同时锁住。")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())