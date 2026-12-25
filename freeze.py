# -*- coding: utf-8 -*-
"""冻结指纹：出结论前必须钉住「这一版代码 + 这一版数据」。

为什么要有这个文件
------------------
项目规则第⑤条：分析产物必须带 git HEAD + 冻结 blob sha + 数据行数，
不匹配不许出结论。

这条规矩不是为了好看。它的靶子是**报告陈旧**：
一个结论在 12 月 20 日是对的，12 月 25 日数据补了 8 条，同一句话就变成假话了。
L-024 已经踩过一次（补完数据，两个 demo 的叙述全在说假话）。

以前的替代品是「手工 .bak_ 快照 + 文件 sha256」。它能退回，但退不回
「这个结论当时对着哪一版数据行」——因为 .bak_ 只存代码，不存数据，
而且没有任何东西保证那张 .bak 和工作区一致。

用法
----
    py -3.12 freeze.py              # 打印指纹块，复制进台账
    py -3.12 freeze.py --check      # 工作区必须干净，否则 exit 1
    py -3.12 freeze.py --assert <sha前缀>   # 校验 HEAD，不符 exit 1

--check 是这道闸门的执行形式：**有未提交改动时，本轮的结论一律不算数**。
因为「跑出来的数字」和「仓库里的代码」已经是两件事了。

注意：--check 只管「干净」，不管「对不对」。它拦的是"忘了提交就出结论"，
拦不住"提交了但结论算错"。后者靠 uvbench / verify_verbatim / 对照臂。
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))

# 代码文件：用 sha256 前 16 位（和台账里一直用的口径一致）
CODE = ["engine.py", "refs.py", "checkup.py", "uvbench.py", "verify_verbatim.py"]

# 数据文件：用有效行数（跳过空行、注释行、表头），这是第⑤条要的「数据行数」。
#
# 表头行数**显式写死**，不靠「首列长得像不像表头」去猜。
# 猜的那一版把 refs.tsv 的 13 条词条报成了 14 行 —— 因为它的首列是「词/对象」，
# 不在猜的名单里。这本身就是 M001 的小号版本：判断依据藏在启发式里，
# 错了也不会报错，只会安静地少算/多算一行。
#
# 格式：(类型, 表头行数)
DATA = {
    "facts.tsv": ("tab", 0),          # 上级 22 + 省会 6
    "identity.tsv": ("tab", 0),       # 11 条身份
    "rules.pl": ("line", 0),
    "rules_geo.pl": ("line", 0),
    "data/unique.tsv": ("tab", 1),    # 表头「谓词 元数 决定位 说明」是普通行，要减
    "data/closed.tsv": ("tab", 1),
    "data/mistakes.tsv": ("tab", 1),
    # templates.tsv 的表头是「# 模式 …」，已经被 # 注释规则吃掉，
    # 这里再减 1 就多减了 —— 实测过一次报 3 而实际是 4 个模板
    "data/templates.tsv": ("tab", 0),
    "data/refs.tsv": ("tab", 1),      # 表头「词 对象」
    "data/uv_facts.tsv": ("tab", 0),
    "data/mi_facts.tsv": ("tab", 0),
    # sorts/sig 的表头都是「# …」，已被 # 注释规则吃掉，各自再减 1 就是多减
    "data/sorts.tsv": ("tab", 0),     # 8 个种类成员
    "data/sig.tsv": ("tab", 0),       # 4 个位声明
    # kb 两表的表头也是「# …」，同样已被吃掉
    "kb/sources.tsv": ("tab", 0),     # 3 个登记来源
    "kb/evidence.tsv": ("tab", 0),    # 28 条原始证据
    # 浙江全量样本：101 条上级 + 1 条省会，与主库物理隔离
    "data/zj_facts.tsv": ("tab", 0),  # 102 条
    # 组织域（L-048）：多值 + 有环，用来压树状域压不出的东西
    "data/org_facts.tsv": ("tab", 0),   # 18 条：10 条属部门 + 8 条归口
    "data/org_rules.pl": ("line", 0),   # 2 条归口链规则
    "data/org_closed.tsv": ("tab", 0),  # 1 条：属部门/2 固定第 0 位
    "data/org_cycle.tsv": ("tab", 0),   # 2 条：甲部<->乙部 的环
    # 元层规则（L-049）：从观测推原因、从原因推修法。不含任何领域名。
    "data/why_rules.pl": ("line", 0),   # 6 条原因 + 6 条修法
    # 程序分析样本（L-050）：3 条语句 + 3 条先后关系
    "data/code_facts.tsv": ("tab", 0),   # 6 条
    "data/code_rules.pl": ("line", 0),   # 1 条规则
    "data/code_closed.tsv": ("tab", 0),  # 1 条：先声明/2 固定第 0 位
}


def run(args):
    try:
        p = subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()
    except FileNotFoundError:
        return 127, "", "git 不可用"


def head():
    code, out, _ = run(["git", "rev-parse", "--short", "HEAD"])
    if code != 0:
        return "NO-COMMIT"
    return out


def dirty():
    """返回未提交改动的行数。0 = 干净。"""
    code, out, err = run(["git", "status", "--porcelain"])
    if code != 0:
        return -1, err or "git status 失败"
    lines = [l for l in out.splitlines() if l.strip()]
    return len(lines), "\n".join(lines)


def count_lines(path, kind, skip):
    """有效行数 = 非空、非注释行 减去 表头行数。

    表头行数由 DATA 显式给出，不从内容猜。
    """
    full = os.path.join(ROOT, path)
    if not os.path.exists(full):
        return None
    body = []
    with open(full, encoding="utf-8-sig") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            body.append(s)
    return max(0, len(body) - skip)


def sha16(path):
    import hashlib
    full = os.path.join(ROOT, path)
    if not os.path.exists(full):
        return "MISSING"
    h = hashlib.sha256()
    with open(full, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()[:16]


def main():
    argv = sys.argv[1:]
    h = head()

    if argv and argv[0] == "--assert":
        if len(argv) < 2:
            print("用法：py -3.12 freeze.py --assert <sha前缀>")
            return 2
        want = argv[1].upper()
        got = h.upper()
        if got == "NO-COMMIT" or not got.startswith(want):
            print("❌ HEAD 不符：期望 %s 开头，实际 %s" % (want, got))
            print("   结论对应的代码版本已经不是这一版了，不许出数。")
            return 1
        print("✅ HEAD %s 与期望一致" % got)
        return 0

    print("=" * 62)
    print("冻结指纹　HEAD %s" % h)
    print("=" * 62)
    for p in CODE:
        print("  %-20s %8d B  %s"
              % (p, os.path.getsize(os.path.join(ROOT, p)) if os.path.exists(os.path.join(ROOT, p)) else 0,
                 sha16(p)))
    print("  " + "-" * 58)
    for p, (kind, skip) in DATA.items():
        n = count_lines(p, kind, skip)
        print("  %-20s %10s" % (p, "%d 行" % n if n is not None else "缺失"))
    print("=" * 62)

    if argv and argv[0] == "--check":
        n, detail = dirty()
        if n < 0:
            print("❌ 无法判断工作区状态：%s" % detail)
            return 1
        if n > 0:
            print("❌ 工作区有 %d 处未提交改动 —— 本轮结论不算数" % n)
            print("   跑出来的数字属于「工作区」，不属于「仓库」。先提交，再出结论。")
            print()
            for line in detail.splitlines()[:12]:
                print("   " + line)
            if len(detail.splitlines()) > 12:
                print("   …（共 %d 处）" % n)
            return 1
        print("✅ 工作区干净，HEAD %s 的结论可追溯" % h)
        return 0

    if h == "NO-COMMIT":
        print()
        print("⚠ 还没有第一次提交。--check 现在无意义（什么都算未提交）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())