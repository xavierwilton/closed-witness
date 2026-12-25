# -*- coding: utf-8 -*-
"""engine —— 最小 Prolog 式推理内核

只认三样东西：
    原子     张三            一个名字，不带引号
    变量     X 或 ?X         首字母大写，或问号开头
    字面量   爸爸(张三, 张四)  谓词名 + 括号里的参数
            后继(零)         参数本身也可以是字面量，可以嵌很多层

一个谓词可以由两种东西定义：
    事实   facts.tsv 一行        爸爸 <TAB> 张三 <TAB> 张四
    规则   rules.pl  一行        祖父(X,Z) :- 爸爸(X,Y), 爸爸(Y,Z).

本文件里没有、也不许出现任何具体关系名（爸爸/祖父/首都…）。
加知识、加规则，都不用动这里一行。这是 E2 的判据。

嵌套项为什么必须有：
    没有它，连「后继」都表达不了，只能把结论一条条喂进事实表。
    有了它，两条规则就能算任意大数的加法 —— 这叫「造」，不是「背」。
"""

import os
import re


def _strip_tag(s):
    """Y$12 -> ?Y。只用于显示，不参与任何判定。"""
    return re.sub(r"([A-Za-z]+)\$(\d+)", r"?\1", s)


# ---------------- 项的类型 ----------------
# 参数只有两种形态：
#   str            原子（"张三"）或变量（"?X"）
#   tuple          复合项 (谓词名, [参数...])，参数再递归
def is_var(x):
    return isinstance(x, str) and bool(x) and (x[0].isupper() or x[0] == "?")


def bare(s):
    return s[1:] if (isinstance(s, str) and s.startswith("?")) else s


def show(x):
    """把项还原成人能读的写法。"""
    if isinstance(x, tuple):
        return "%s(%s)" % (x[0], ", ".join(show(a) for a in x[1]))
    return str(x)


# ---------------- 解析 ----------------
def _split_top(text, sep=","):
    """按顶层分隔符切分，括号内的不算。'a(1,2), b(3)' -> ['a(1,2)', 'b(3)']"""
    parts, cur, depth = [], [], 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == sep and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    if cur:
        parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def _parse_one(text, i):
    """从 text[i] 开始解析一个项，返回 (项, 新位置)。"""
    n = len(text)
    while i < n and text[i] in " \t":
        i += 1
    start = i
    while i < n and text[i] not in " (,)\t":
        i += 1
    name = text[start:i]
    if not name:
        raise ValueError("这里应该有个名字，却读到 %r（位置 %d）" % (text[max(0, i - 10):i + 10], i))

    while i < n and text[i] in " \t":
        i += 1
    if i < n and text[i] == "(":
        i += 1
        args = []
        while i < n and text[i] in " \t":
            i += 1
        if i < n and text[i] == ")":
            return (name, []), i + 1
        while True:
            arg, i = _parse_one(text, i)
            args.append(arg)
            while i < n and text[i] in " \t":
                i += 1
            if i < n and text[i] == ",":
                i += 1
                continue
            if i < n and text[i] == ")":
                return (name, args), i + 1
            raise ValueError("括号没配平：%r" % text)
    return name, i


def parse_arg(text):
    """解析一个参数，可以是原子/变量，也可以是嵌套字面量。"""
    text = text.strip()
    if not text:
        raise ValueError("空参数")
    x, i = _parse_one(text, 0)
    rest = text[i:].strip()
    if rest:
        raise ValueError("参数后面还有多余内容：%r" % text)
    return x


def parse_term(text):
    """解析一个完整字面量，顶层必须是带括号的。'爸爸(张三, 张四)' -> ('爸爸', ['张三', '张四'])"""
    x, i = _parse_one(text, 0)
    rest = text[i:].strip()
    if rest:
        raise ValueError("字面量后面还有多余内容：%r" % text)
    if not isinstance(x, tuple):
        raise ValueError("这是原子不是字面量：%r" % text)
    return x


def parse_rule(line):
    """'祖父(X,Z) :- 爸爸(X,Y), 爸爸(Y,Z).' -> (head, [body...])
    没有 ':-' 的当纯事实规则（body 为空）。整行 # 开头是注释。"""
    raw = line.strip()
    if not raw or raw.startswith("#"):
        return None
    raw = raw.rstrip(".").strip()
    if ":-" in raw:
        head_s, body_s = raw.split(":-", 1)
        head = parse_term(head_s.strip())
        body = [parse_term(t) for t in _split_top(body_s)]
    else:
        head = parse_term(raw)
        body = []
    return head, body


def load_rules(path):
    rules = []
    if not os.path.exists(path):
        return rules
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            r = parse_rule(line.split("  #")[0])
            if r:
                rules.append(r)
    return rules


def load_facts(path):
    """TSV：关系 <TAB> 参数1 <TAB> 参数2 ...
    参数可以是嵌套字面量。行尾两个空格加 # 之后是注释。
    空文件完全合法（E1 就靠它）。"""
    facts = {}
    if not os.path.exists(path):
        return facts
    with open(path, encoding="utf-8-sig") as f:
        for ln, line in enumerate(f, 1):
            line = line.split("  #")[0].rstrip("\r\n")
            if not line.strip():
                continue
            parts = [p.strip() for p in line.split("\t")]
            if len(parts) < 2:
                raise ValueError("%s 第%d行：至少要有 关系和 主体，收到 %r" % (path, ln, line))
            try:
                pred, args = parts[0], [parse_arg(p) for p in parts[1:]]
            except ValueError as exc:
                raise ValueError("%s 第%d行解析失败：%s" % (path, ln, exc))
            facts.setdefault((pred, len(args)), []).append(tuple(args))
    return facts


# ---------------- 替换与统一 ----------------
def _walk(x, subst):
    """顺着变量绑定表一路追到底，避免 X->Y->张三 这种链"""
    seen = 0
    while is_var(x) and x in subst:
        x = subst[x]
        seen += 1
        if seen > 256:
            raise RuntimeError("变量绑定出现环: %r" % x)
    return x


def _resolve(x, subst):
    """深度求值：把复合项内部的变量也换掉，直到全是常量。
    只用于输出。_walk 只管变量链，不管项的内部。"""
    x = _walk(x, subst)
    if isinstance(x, tuple):
        return x[0], [_resolve(a, subst) for a in x[1]]
    return x


def _unify(a, b, subst):
    """让 a 和 b 相等。能则返回新的绑定表，不能返回 None。"""
    a = _walk(a, subst)
    b = _walk(b, subst)
    if a == b:
        return dict(subst)
    if is_var(a):
        s = dict(subst)
        s[a] = b
        return s
    if is_var(b):
        s = dict(subst)
        s[b] = a
        return s
    # 复合项对复合项：谓词名相同、元数相同，再逐个参数合一
    if isinstance(a, tuple) and isinstance(b, tuple):
        if a[0] != b[0] or len(a[1]) != len(b[1]):
            return None
        s = subst
        for x, y in zip(a[1], b[1]):
            s = _unify(x, y, s)
            if s is None:
                return None
        return s
    return None


# ---------------- 引擎 ----------------
class UndefinedPredicate(Exception):
    """查询了一个从没注册过的谓词。

    和 UNKNOWN 要分开：UNKNOWN 是「知识不够，推不出来」，回答本身是诚实的；
    未注册是「线没接上」，这时候给出的任何 UNKNOWN 都在撒谎 ——
    它假装自己在说「不知道」，实际是在说「我没装这个功能」。
    """


class Engine:
    def __init__(self, facts, rules, max_depth=64, unique=None, strict_pred=False,
                 closed=None, sorts=None, sig=None, use_index=True,
                 default_node_budget=None):
        self.facts = facts          # {(谓词, 元数): [参数元组...]}
        self.rules = rules          # [(head, [body...])]
        self.max_depth = max_depth
        self.unique = dict(unique or {})   # {(谓词, 元数): 决定位} 单值约束
        # 可穷尽声明：{(谓词, 元数): 固定位}。语义见 load_closed()。
        # 和 unique 是两种不同的知识，不能互相替代：
        #   unique 说「这个关系本来只能有一个值」-> 多值就是矛盾，报 VIOLATION
        #   closed 说「这个关系的取值能被完整枚举」-> 多值是正常的，枚举完就能判假
        # 同一个谓词不能同时声明两者，否则判据自相矛盾。加载时不拦，negate 里以 unique 优先。
        self.closed = dict(closed or {})
        # 种类表：{对象: 种类}。回答「这个对象是什么东西」。
        # 只在这里存，不在代码里判断任何具体种类名 —— 引擎不知道「人」意味着什么。
        self.sorts = dict(sorts or {})
        # 签名表：{谓词: {位: 种类}}。回答「这个关系的这一位只接受什么东西」。
        #
        # 这张表补的是一个比「未注册」更细的洞：
        #     昆山市 在 汇报 上没有任何取值，且该关系声明为可穷尽枚举 —— 空集即证明为假
        # 上面这句是 L-032 的真实输出。它在逻辑上并不错：昆山市 确实不向任何人汇报。
        # 但这不是「不是」，这是「这个问题本身不成立」—— 昆山市 不是人。
        # 把范畴错误答成 NO，等于用一个听起来像结论的答案掩盖了一个错问题，
        # 和 M001 同一形态：结论看着对，依据是错的。
        #
        # 缺省为空：不声明签名就完全不检查，与加这个功能之前逐位一致。
        self.sig = {k: dict(v) for k, v in (sig or {}).items()}
        # 谓词注册表：事实库里出现过的 + 规则头里声明过的。
        # 两层都要，因为派生谓词（如 所在省）事实库里根本没有，只有规则头。
        #
        # 这张表要解决的是一个和 M001 同源的盲区：
        #     「这个谓词压根没定义（漏挂规则文件 / 模板拼错名字）」  -> UNKNOWN
        #     「谓词定义了，但事实库里缺这条数据（开放世界正常态）」  -> UNKNOWN
        # 对外长得一模一样，于是漏加载能完美伪装成「守住了开放世界纪律」。
        # L-024 就栽在这上面：忘挂 rules_geo.pl，所有 所在省 查询都变成 UNKNOWN，
        # 看着像纪律生效，实际是规则没进来。
        self.known = set(facts.keys()) | {(h[0], len(h[1])) for h, _ in rules}
        # 大写开头的取值集合。只为一件事：认出「既像变量、又确实是实体」的写法。
        #
        # 构造一次，查询时 O(1) 命中。这个集合存在的理由见 _var_ambiguity()：
        # 引擎用「首字母大写 = 变量」，而真实图谱的实体名恰好习惯大写开头，
        # 两者撞在一起时引擎会静默地给出错答案。收集这份名单，是为了在撞上的
        # 那一刻把它说出来，而不是让它安静地算完。
        self.upper_literals = {v for rows in facts.values() for row in rows
                               for v in row
                               if isinstance(v, str) and v and v[0].isupper()}
        self.strict_pred = strict_pred   # True 时，未注册谓词直接抛异常而不是返回 UNKNOWN
        self._tag = 0
        # 求解成本计数器。给「重算成本」提供客观数字：
        #   nodes  搜索树展开的节点数（进一次 _solve 算一个）
        #   tries  真正尝试过的匹配次数（事实行 / 规则头）
        # 两者都只增，查询时取增量，不跨查询累计。
        self.nodes = 0
        self.tries = 0
        # 推导轨迹。默认关，关着的时候只多一个 if 判断，不改任何语义。
        # 开着的时候记下每条被用上的事实、穿过的规则、以及卡住的子目标。
        # 上限 trace_max 防止深搜索把内存吃光 —— 轨迹是给人看的，不是全量日志。
        self.trace_on = False
        self.trace = []
        self.trace_max = 500
        # 审计刹车。limit 是「拿够 N 个解就停」，node_budget 是「跑够 N 个节点就停」，
        # 两者互不替代：想看穷尽路径就把 limit 放很大，靠这里的预算兜底停机，
        # 否则递归规则在放开 limit 之后会一路往深处钻，撞 max_depth 之前先把时间耗光。
        #
        # default_node_budget：引擎级默认预算，query 单次没传 node_budget 时用它。
        #
        # 为什么需要引擎级而不是每次调用传：negate 内部要发起三次 query
        # （验「本来就成立」、单值探针、可穷尽探针），这三处不经过用户，
        # 用户没有任何地方能逐次传参。于是 default_node_budget 一旦设上，
        # negate 的三次取证自动都受它管 —— 这是「不让截断从旁门溜进判定」的唯一办法。
        #
        # 为什么默认 None：不设时 _stop_at 恒为 None，_solve 里所有新增的
        # 预算判断第一个条件就不成立。零侵入不是靠「小心点」，是靠短路。
        self.default_node_budget = default_node_budget
        self._stop_at = None
        self._budget_hit = False    # 这次查询有没有被预算掐断
        self._depth_hit = False     # 这次查询有没有撞深度上限
        # 证明树。默认不建 —— parent 传 None 时 _solve 连一个字典都不分配，
        # 所以旧调用路径的对象分配和执行顺序与加这个功能之前逐位一致。
        self.tree_max = 4000        # 树节点上限，防止深回溯把树撑成一张巨大的网
        self._tree_nodes = 0
        # 首参倒排索引：{(谓词, 元数): {首参值: [行...]}}
        #
        # 纯加速，不改任何语义。只覆盖「首参已经绑成常量字符串」的查询：
        # 常量查询、以及递归里变量已经被绑定的那一层，都能从这里 O(1) 取候选行，
        # 不用再线性扫整张事实表。首参还是自由变量的查询照旧全扫。
        #
        # 为什么只索引首参：事实匹配的绝大多数选择性来自第一槽
        # （上级(昆山市, ?)、汇报(?X, ?Y) 里前者才是定点的）。多建几列索引
        # 收益递减，而每多一份索引就多一处和 facts 不同步的机会。
        #
        # 首参不是字符串的行（复合项，如皮亚诺的后继(零)）不进索引 ——
        # 它们本来就匹配不上字符串查询，所以索引查不到它们不影响答案。
        #
        # 约束：索引在构造时一次建好，之后不许再改 self.facts。
        # 现有所有调用方都是「造好 dict 再交给 Engine」，没有人中途改表。
        self.idx0 = {}
        # use_index=False 时索引整个不建，退回加索引之前的全扫路径。
        # 存在的唯一目的是给 demo 一条能对照的臂：同一个库、同一个查询，
        # 开和关必须给出逐字相同的答案。没有这条臂，「索引没改语义」就只是句声明。
        self.use_index = use_index
        if use_index:
            for _k, _rows in facts.items():
                _d = {}
                for _r in _rows:
                    if _r and isinstance(_r[0], str):
                        _d.setdefault(_r[0], []).append(_r)
                self.idx0[_k] = _d

    def _log(self, **kw):
        if self.trace_on and len(self.trace) < self.trace_max:
            self.trace.append(kw)

    def _seen_object(self, name):
        """这个对象在事实库里出现过没有。

        只为「空集能不能判假」服务：主体从未出现时，空集说明的是「库里没这个人」，
        而不是「它和某关系无关」。这两件事必须分开。
        引擎在这里只做结构判断，不知道任何领域名。
        """
        for rows in self.facts.values():
            for row in rows:
                for v in row:
                    if v == name:
                        return True
        return False

    def _var_ambiguity(self, args):
        """参数里有没有「本来想当常量、却会被当成变量」的写法。

        引擎用「首字母大写 = 变量」区分变量和常量（Prolog 的习惯）。中文没有
        大小写，这条约定在中文数据上从没出过事；一接真实图谱就出事 —— DBpedia
        和 Wikidata 的实体名恰好习惯大写开头，于是 Category:Chess 被当成变量，
        匹配任意值。

        这个坑最坏的地方不是算错，是不报错。实测过一次：200 条根本不存在的边
        全部返回 IS_TRUE，没有一条异常。整个结果看上去非常正常，只是全错。

        这里不改文法。改文法要重写所有规则、所有 demo 里的变量、以及全部查询
        调用，而真正的问题从来不是「大写能当变量」，是「两种意思撞在一起时
        没人吭声」。所以只做一件事：如果一个大写开头的参数**确实在事实库里
        作为取值出现过**，它就有歧义，一律报出来，让调用方自己决定 ——
        当常量就加 '_' 前缀，当变量就补 '?X'。

        只有两种情况会命中：数据里真有这个大写取值，且有人在查询里这么写了。
        """
        hits = []
        for a in args:
            if (isinstance(a, str) and a and a[0].isupper()
                    and a in self.upper_literals):
                hits.append(a)
        return hits

    def _check_sig(self, pred, args):
        """这个问题的前提成不成立。返回 None 表示没意见，否则返回一条结论。

        三种情况分开，不能压成一种：

            参数种类和签名不符     -> ILL_TYPED  「问错了」
            参数不在任何种类表里   -> UNKNOWN    「不知道它是什么东西」
            没声明签名 / 这位没声明 -> None        「不检查」

        为什么第三种必须是 None 而不是放行：签名是纯增量。
        没声明 = 回到加这个功能之前的行为，这样旧库、旧 demo、旧调用一行都不用改。

        为什么第二种不能算 ILL_TYPED：种类表里没登记，说明的是**种类表不全**，
        不是**这个问题错了**。把「我不知道它是什么」说成「它不能出现在这里」，
        就是又一次拿缺数据冒充否定 —— 本线一直在防的那类静默失效。
        """
        # 歧义检查放在签名之前：签名只是「另加的检查」，关了签名也不能让
        # 这种写法悄悄跑过去。两件事互不依赖。
        amb = self._var_ambiguity(args)
        if amb:
            return {"status": "ILL_TYPED",
                    "why": "「%s」有歧义：首字母大写会被当成变量（匹配任意值），"
                           "但它又确实是库里的取值 —— 引擎不猜。"
                           "当常量就加 '_' 前缀写成「_%s」，当变量就写「?%s」"
                           % ("、".join(amb), amb[0], amb[0]),
                    "evidence": {"var_ambiguous": list(amb),
                                 "ill_typed": True}}
        sig = self.sig.get(pred)
        if not sig:
            return None
        for i, a in enumerate(args):
            if is_var(a):
                continue                       # 变量不检查：它还没被绑成具体对象
            want = sig.get(i)
            if want is None:
                continue                       # 这一位没声明种类，不检查
            got = self.sorts.get(a)
            if got is None:
                return {"status": "UNKNOWN",
                        "why": "「%s」不在种类表里，无法判断它能不能出现在 %s 的第 %d 位 —— "
                               "这不是「它不该在这儿」，是种类表没登记它"
                               % (a, pred, i + 1),
                        "evidence": {"sort_missing": True, "position": i,
                                     "sort_want": want}}
            if got != want:
                return {"status": "ILL_TYPED",
                        "why": "「%s」是 %s，而 %s 的第 %d 位要求 %s —— "
                               "前提就不成立，既不能说「是」也不能说「不是」"
                               % (a, got, pred, i + 1, want),
                        "evidence": {"sort_got": got, "sort_want": want,
                                     "position": i, "ill_typed": True}}
        return None

    def related_preds(self, pred, arity):
        """目标谓词沿规则体可达的全部谓词（含自身）。

        用途：判「这个对象属不属于这个查询的体系」。
        杭州市 出现在 上级(余杭区, 杭州市) 的第二槽 —— 它是行政区体系里的一员，
        只是它自己的上级没录；苏州大学 只出现在 类型(苏州大学, 学校) 里，
        跟 上级 体系毫无关系。两者在「上级(?,?) 查不到」上完全同构，
        唯一能把它们分开的，是它们各自出现在哪些关系里。

        遇到环就停（seen 集合），递归规则不会让它转不出来。
        这一层不含任何领域知识 —— 它只顺着规则图走，不知道什么叫「行政区」。
        """
        seen = set()
        stack = [(pred, arity)]
        while stack:
            p, a = stack.pop()
            if (p, a) in seen:
                continue
            seen.add((p, a))
            for head, body in self.rules:
                if head[0] != p or len(head[1]) != a:
                    continue
                for g in body:
                    stack.append((g[0], len(g[1])))
        return seen

    def _show_g(self, goal, subst):
        """把一个目标排成带当前绑定的可读形式。

        规则每次调用会把变量改名成 X$12 这种内部编号，显示时还原成 ?X ——
        内部编号是机制细节，不该出现在给人看的轨迹里。
        """
        pred, args = goal
        body = ", ".join(show(_resolve(a, subst)) for a in args)
        return _strip_tag("%s(%s)" % (pred, body))

    def _instantiate(self, head, body):
        """规则每次使用前，把里面的变量换成新名字。
        不这么做，递归时会串味（第 2 层的 Y 覆盖第 1 层的 Y）。"""
        self._tag += 1
        t = self._tag

        def rn(x):
            if is_var(x):
                return "%s$%d" % (bare(x), t)
            if isinstance(x, tuple):
                return x[0], [rn(a) for a in x[1]]
            return x

        return rn(head), [rn(b) for b in body]

    # ---------- 核心：深度优先 + 回溯 ----------
    def _solve(self, goals, subst, depth, parent=None):
        self.nodes += 1
        # 证明树节点：parent 为 None 时一个对象都不建，旧调用路径逐位不变。
        # 这是整套改动的零侵入保证 —— 不开树的时候，_solve 的执行序列
        # 和加这个功能之前完全一样，连一次字典分配都不多。
        node = None
        if parent is not None and self._tree_nodes < self.tree_max:
            self._tree_nodes += 1
            node = {"goal": (self._show_g(goals[0], subst) if goals else "✓"),
                    "status": None, "detail": None, "depth": depth,
                    "children": []}
            parent["children"].append(node)
        elif parent is not None:
            parent.setdefault("truncated", True)

        if self._stop_at is not None and self.nodes > self._stop_at:
            self._budget_hit = True
            if node is not None and node["status"] is None:
                node["status"] = "budget"
            self._log(d=depth, ev="budget",
                      goal=self._show_g(goals[0], subst) if goals else "-")
            return
        if depth > self.max_depth:
            self._depth_hit = True
            if node is not None and node["status"] is None:
                node["status"] = "depth_max"
            self._log(d=depth, ev="depth_max",
                      goal=self._show_g(goals[0], subst) if goals else "-")
            return
        if not goals:
            if node is not None:
                node["status"] = "solved"
            yield subst
            return

        (pred, args), rest = goals[0], goals[1:]
        arity = len(args)
        produced = 0
        n_bound = 0        # 合一成功的次数：结构上「能对上」

        # 1) 先试事实
        # 首参已经绑成常量字符串时走倒排索引，只扫候选行；否则全扫。
        # 两条路给出的行集合完全一样（索引只是把「首参对不上」的行提前筛掉），
        # 所以答案不变，变的只有 tries —— 那是真实省下来的工作，该反映出来。
        rows = self.facts.get((pred, arity), ())
        if self.use_index and args:
            _k0 = _walk(args[0], subst)
            if isinstance(_k0, str) and not is_var(_k0):
                _cand = self.idx0.get((pred, arity))
                if _cand is not None:
                    rows = _cand.get(_k0, ())
        for row in rows:
            # 硬熔断：预算耗尽就不再试剩下的兄弟分支。
            #
            # 只在 _solve 入口查预算的话，被挡回去的只是「这一次」：
            # 父层的 for 会把剩下的兄弟逐个再送进 _solve，每个都在门口被挡回去，
            # 但每次进门先 nodes += 1 —— 预算 5 实跑 46 就是这么来的。
            # 高出度节点（真实图谱里「国籍 = 美国」下面挂几十万条边）正是
            # max_depth 抓不到、入口级软刹车也拦不住的那一类形状：浅，但极宽。
            #
            # 用 >= 而不是 >：本层节点已经是最后一个可用名额时，就不许再派生子节点。
            # 这样子节点总数不会超过预算；入口那句仍然保留 >，因为它的语义是
            # 「已经超了才拦」，和这里「刚好用满就不许再扩张」是两件事。
            if self._stop_at is not None and self.nodes >= self._stop_at:
                self._budget_hit = True
                break
            self.tries += 1
            s = subst
            for x, y in zip(args, row):
                s = _unify(x, y, s)
                if s is None:
                    break
            if s is not None:
                n_bound += 1
                self._log(d=depth, ev="fact", goal=self._show_g(goals[0], subst),
                          pred=pred, row=[show(v) for v in row])
                fnode = None
                if node is not None and self._tree_nodes < self.tree_max:
                    self._tree_nodes += 1
                    # 注意不能写 show(row)：row 是「参数元组」，不是「项」。
                    # show() 遇到 tuple 会当成 谓词(args) 来渲染，
                    # 于是 ("昆山市","苏州市") 会变成「昆山市(苏, 州, 市)」。
                    fnode = {"goal": self._show_g(goals[0], subst), "status": "fact",
                             "detail": "%s(%s)" % (pred, ", ".join(show(v) for v in row)),
                             "depth": depth + 1, "children": []}
                    node["children"].append(fnode)
                before = produced
                for sol in self._solve(rest, s, depth + 1, parent=fnode):
                    produced += 1
                    if node is not None and node["status"] is None:
                        node["status"] = "ok"
                    yield sol
                # 事实对上了，但它后面的目标全死 —— 这条支路也是尸体，得留在树里
                if fnode is not None and produced == before and fnode["status"] == "fact":
                    fnode["status"] = "fact_dead"

        # 2) 再试规则
        n_heads = 0
        for head, body in self.rules:
            # 同一道硬熔断，规则侧也要有。只补事实侧的版本会留一个盲区：
            # 递归规则（上级链、传递闭包）的宽度来自规则，不来自事实行，
            # 底下那一层可能只有 1 条事实、却有 N 条规则同时在试。
            if self._stop_at is not None and self.nodes >= self._stop_at:
                self._budget_hit = True
                break
            hp, hargs = head
            if hp != pred or len(hargs) != arity:
                continue
            n_heads += 1
            self.tries += 1
            h2, b2 = self._instantiate(head, body)
            s = subst
            for x, y in zip(args, h2[1]):
                s = _unify(x, y, s)
                if s is None:
                    break
            if s is not None:
                n_bound += 1
                self._log(d=depth, ev="rule", goal=self._show_g(goals[0], subst),
                          head=show(head))
                rnode = None
                if node is not None and self._tree_nodes < self.tree_max:
                    self._tree_nodes += 1
                    # 显示整条规则而不是只显示头：上级链 有两条规则，头长得一样，
                    # 只写头的话树上两条支路没法区分，等于白留
                    rnode = {"goal": self._show_g(goals[0], subst), "status": "rule",
                             "detail": "%s :- %s"
                                       % (show(head), ", ".join(show(g) for g in body)),
                             "depth": depth + 1, "children": []}
                    node["children"].append(rnode)
                before = produced
                # 规则体接在剩余目标前面，这就实现了「规则调用规则」和递归
                for sol in self._solve(list(b2) + list(rest), s, depth + 1, parent=rnode):
                    produced += 1
                    if node is not None and node["status"] is None:
                        node["status"] = "ok"
                    yield sol
                # 规则头对上了、体里全走不通：这条支路是「规则不够用」的现场，
                # 保留下来，多跳失败时才能一眼看出是哪一条支路断在第几跳
                if rnode is not None and produced == before and rnode["status"] == "rule":
                    rnode["status"] = "rule_failed"

        # 一条路都没走通。卡点分三类，诊断完全不同，不能混成一句「查不出」：
        #   no_fact      这个关系在知识库里根本没有（既没数据也没规则）
        #   no_match     这一类数据有，但没有一条能对上这个具体目标 —— 缺的是特定一条
        #   rule_failed  有规则头匹配上了，但规则体里的目标全失败 —— 规则不够用，或它依赖的缺了
        # 关键：判「能不能对上」用 n_bound（合一成功次数），不是 produced。
        # 回溯时同一个目标会被再次调用，第二次已经没新解可产出，但结构明明能对上，
        # 那种情况不算卡点，它只是「这条路走过了、走不通」，真卡点在下游已经记过。
        if n_bound == 0:
            n_rows = len(self.facts.get((pred, arity), ()))
            ev = "no_fact" if (n_rows == 0 and n_heads == 0) else "no_match"
            if node is not None and node["status"] is None:
                node["status"] = ev
            self._log(d=depth, ev=ev, goal=self._show_g(goals[0], subst),
                      n_rows=n_rows, n_heads=n_heads)
        elif produced == 0 and n_heads > 0:
            # 规则头对上了、体里全走不通：这是「规则不够用」的传导点，留作参考
            if node is not None and node["status"] is None:
                node["status"] = "rule_failed"
            self._log(d=depth, ev="rule_failed", goal=self._show_g(goals[0], subst),
                      n_rows=len(self.facts.get((pred, arity), ())), n_heads=n_heads)
        elif node is not None and node["status"] is None:
            node["status"] = "ok"

    def _pack_trace(self):
        """把原始记录整理成几份：全过程、卡点、用到的事实。"""
        miss_kinds = ("no_fact", "no_match", "rule_failed")
        misses = [t for t in self.trace if t.get("ev") in miss_kinds]
        # 根因 = 最深的那条「结构上就对不上」（no_fact / no_match）。
        # 上层的 rule_failed 只是把失败传上来，不是病因。
        roots = [t for t in misses if t.get("ev") in ("no_fact", "no_match")]
        root = max(roots, key=lambda t: t.get("d", 0)) if roots else None
        return {
            "steps": list(self.trace),
            "misses": misses,
            "root_cause": root,
            "fact_hits": [t for t in self.trace if t.get("ev") == "fact"],
            "budget_hit": self._budget_hit,
            "depth_hit": self._depth_hit,
            "max_depth": max((t.get("d", 0) for t in self.trace), default=0),
        }

    # ---------- 对外接口（固定协议） ----------
    def query(self, pred, *args, limit=32, want_trace=False, node_budget=None,
              want_tree=False):
        """args 里首字母大写或 ? 开头的当变量；也可以直接传复合项 ("后继", ["零"])。

        返回 {'status': 'FOUND', 'solutions': [...]}  或  {'status': 'UNKNOWN'}
        查询无变量时 solutions 为 [{}]（即「存在」）。

        UNKNOWN 的含义只有一个：知识和规则都推不出这条。
        它不是 FALSE，也不是出错。第一版不支持否定，所以永远不返回 FALSE。

        want_trace=True 时多返回一个 'trace'：
            steps      全过程（用到了哪条事实、穿了哪条规则、哪个子目标卡住）
            misses     卡住的子目标 —— 事实缺在哪一跳，看这个
            fact_hits  真正被用上的事实行
            max_depth  这次查询最深捅到第几层
        默认关。关着的时候不多做任何事，语义与之前逐位一致。

        node_budget 审计刹车：给「放开 limit 看穷尽路径」用。
        递归规则在 limit 放大后会一路往深处钻，靠这个预算兜底停机；
        被它掐断时 trace 里会留一条 ev="budget"。
        """
        n0, t0 = self.nodes, self.tries
        self._budget_hit = False
        self._depth_hit = False
        key = (pred, len(args))
        undefined = key not in self.known
        if undefined and self.strict_pred:
            # 严格模式：接线错了就当场炸，不许它退化成一个看着很正常的 UNKNOWN
            raise UndefinedPredicate(
                "%s/%d 既没有事实、也没有规则头 —— 漏挂规则文件或谓词名拼错"
                % (pred, len(args)))
        goals = [(pred, [parse_arg(a) if isinstance(a, str) and "(" in a else a for a in args])]

        # 前提成不成立 —— 和 negate 共用同一个 _check_sig，不另写一份判据。
        #
        # 为什么 query 也要拦：negate 只回答是非问，开放问句走的是 query。
        # 「昆山市向谁汇报？」在 query 里原本返回 UNKNOWN + 空解，
        # 和「张三没有上级」长得一模一样 —— 又是一次拿合法返回值掩盖非法前提。
        #
        # 只在常量槽位上检查，不做跨槽位变量合一：
        # 同一个变量同时落在「要求人」和「要求行政区」的两个槽位上，
        # 那是变量级静态类型合一，属于另一个概念。真的出现了，查询自己会返回空解，
        # 到那时候再有据可依地做，比现在先猜着做要干净。
        #
        # 返回契约保持原样：还是那个 dict，只多一个 status 取值。
        # 不新建结果对象类型，因为调用方已经在按 status 分支，多一种取值是自然延伸。
        bad = self._check_sig(pred, goals[0][1])
        if bad is not None:
            ev = bad.get("evidence", {})
            stats = {"nodes": self.nodes - n0, "tries": self.tries - t0,
                     "truncated": False, "max_depth": self.max_depth,
                     "budget_hit": False, "depth_hit": False,
                     "unknown_predicate": undefined,
                     # 三种「status 不能当结论用」的原因，必须各自可辨：
                     #   unknown_predicate —— 谓词压根没注册，接线错了
                     #   ill_typed         —— 知道它是什么，但它不该在这儿，问错了
                     #   sort_missing      —— 不知道它是什么，种类表没登记，是缺数据
                     # 前两版这里把 sort_missing 也写成 ILL_TYPED，等于拿缺数据冒充
                     # 否定 —— 正是本线一直在防的那类静默失效，只是换了层皮。
                     "ill_typed": bool(ev.get("ill_typed")),
                     "sort_missing": bool(ev.get("sort_missing"))}
            out = {"status": bad["status"], "stats": stats,
                   "why": bad["why"], "evidence": ev}
            if want_trace:
                self.trace = []
                out["trace"] = []
            if want_tree:
                out["tree"] = {"goal": "%s/%d 查询" % (pred, len(args)),
                               "status": bad["status"].lower(), "detail": bad["why"],
                               "depth": 0, "children": []}
            return out
        if want_trace:
            self.trace = []
            self.trace_on = True
        self._tree_nodes = 0
        root = None
        if want_tree:
            root = {"goal": "%s/%d 查询" % (pred, len(args)), "status": "root",
                    "detail": None, "depth": 0, "children": []}
        # 单次传入优先，没传就落到引擎级默认值（default_node_budget）。
        # 两者都没有 -> _stop_at 为 None -> _solve 里所有预算判断全部短路。
        # 「默认关、关了就一模一样」靠这句话成立，不靠注释承诺。
        nb = node_budget if node_budget is not None else self.default_node_budget
        self._stop_at = (self.nodes + nb) if nb else None
        # 查询变量提前算出来，供按绑定去重用（原来在收集完之后才算）
        var_args = [a for a in goals[0][1] if is_var(a)]
        try:
            gens = self._solve(goals, {}, 0, parent=root)
            sols = []
            seen = set()
            for s in gens:
                # 按「查询变量的绑定」去重，不是按证明路径。
                #
                # 为什么必须有这一步：树状层级里一个答案只有一条路径，
                # 路径数 = 答案数，所以「把每条证明当一个解」看不出问题。
                # 一旦结构里出现菱形（一个人向两条线汇报，两条线最后汇到同一个上级），
                # 同一个答案就有多条路径 —— 实测 4 层菱形 limit=200 会吐 200 条，
                # 去重后只有 6 个真答案。对外表现为「答案重复」「limit 被废答案挤占」。
                #
                # 无变量查询（是非问）不去重、也不提前 break：
                # 它只要一个解就够，但提前退出会改变 nodes 计数，
                # 让所有历史成本基线瞬间不可比。这一条路径保持逐位不变。
                if var_args:
                    k = tuple(show(_resolve(v, s)) for v in var_args)
                    if k in seen:
                        continue
                    seen.add(k)
                sols.append(s)
                if len(sols) >= limit:
                    break
        finally:
            if want_trace:
                self.trace_on = False
            self._stop_at = None

        # 成本只算这一次查询消耗的增量。被 limit 提前截断时，
        # nodes 是「拿到 limit 个解为止」的成本，不等于穷尽的成本。
        stats = {"nodes": self.nodes - n0,
                 "tries": self.tries - t0,
                 "truncated": len(sols) >= limit,
                 "max_depth": self.max_depth,
                 # 这两个是「这次查询没跑完」的独立标记，不是判定结果。
                 # 有它们为真时，status 不能当结论用 —— UNKNOWN 可能只是没跑完。
                 "budget_hit": self._budget_hit,
                 "depth_hit": self._depth_hit,
                 # 第三类「UNKNOWN 不算数」：谓词压根没注册。
                 # 和上面两个并列，都是「status 不能当结论用」的原因，但性质不同：
                 # 前两个是跑没跑完，这个是线有没有接上。
                 "unknown_predicate": undefined}

        if not sols:
            out = {"status": "UNKNOWN", "stats": stats}
            if want_trace:
                out["trace"] = self._pack_trace()
            if want_tree:
                out["tree"] = root
            return out

        if not var_args:
            out = {"status": "FOUND", "solutions": [{}], "stats": stats}
            if want_trace:
                out["trace"] = self._pack_trace()
            if want_tree:
                out["tree"] = root
            return out

        # subst 的 key 是原始变量名（可能带 ?）。不能先 bare 再查，
        # 否则 ?X 会被查成 X、查不到绑定，解里就原样回显变量名。
        packed = [{bare(v): show(_resolve(v, s)) for v in var_args} for s in sols]
        out = {"status": "FOUND", "solutions": packed, "stats": stats}
        if want_trace:
            out["trace"] = self._pack_trace()
        if want_tree:
            out["tree"] = root
        return out

    # ---------- 否定：只做「证明为假」，不做「没找到就算假」 ----------
    def negate(self, pred, *args):
        """证明 P(*args) 不成立。

        这个方法的回答有三种，第四种是「不敢答」：
            IS_TRUE    这条本来就成立
            NO         能正面证明它不成立
            VIOLATION  声明了单值，却推出了多个取值 —— 数据或规则违反约束
            UNKNOWN    证明不了，所以不说不是

        **唯一允许的说「不是」的依据是单值约束**：
            P 的决定位 k 唯一确定其余位置，且已经能推出 P 在给定 k 下的取值 v，
            只要 v 和要问的那个值不同，就必然是假。
        推不出 v，就无从证明，返回 UNKNOWN。

        绝不用枚举为空来判假。枚举为空只说明「库里没写」，
        和「事实上不存在」是两件事 —— 这正是 open-world 的底线。
        """
        # 1) 这个谓词到底有没有注册 —— 先于一切判断
        # 没注册时绝不能说「推不出来」：推不出来是知识不够，没注册是线没接上。
        # 两者在外部看起来都是 UNKNOWN，必须在这里分开。
        if (pred, len(args)) not in self.known:
            return {"status": "UNKNOWN",
                    "why": "%s/%d 在事实库和规则头里都没有注册 —— "
                           "这不是「推不出来」，是接线没接上（漏挂规则文件或谓词名拼错）"
                           % (pred, len(args)),
                    "unknown_predicate": True}

        # 1.5) 前提成不成立 —— 比「谓词有没有注册」更细的一层
        # 注册了只能说明「有这么个关系」，不说明「这个对象能出现在这位上」。
        # 昆山市 不向任何人汇报：逻辑上没错，但这不是一个该被回答的问题。
        # 放在「本来就成立」之前，是因为脏事实不该靠类型检查和事实打架来发现 ——
        # 那是 checkup 的活（事实与签名不符要报冲突），运行时只按声明判。
        bad = self._check_sig(pred, args)
        if bad is not None:
            return bad

        # 2) 再看他是不是本来就成立
        r0 = self.query(pred, *args, limit=1)
        if r0["status"] == "FOUND":
            return {"status": "IS_TRUE", "why": "这条本来就成立，无需证明为假"}

        key = (pred, len(args))

        # 3) 单值约束：这个关系本来只能有一个值
        if key in self.unique:
            k = self.unique[key]
            pat = [args[i] if i == k else ("?_U%d" % i) for i in range(len(args))]
            r = self.query(pred, *pat, limit=8)
            # 探针没跑完时，看到的取值集合不是全集，任何结论都不算数。
            # 这里以前只判 status，不看 truncated —— 取值一多就会静默只看前 8 个，
            # 然后拿残集去判「不是」。这是 M001 的同款形态，补上。
            st = r["stats"]
            if st.get("budget_hit") or st.get("depth_hit") or st.get("truncated"):
                return {"status": "UNKNOWN",
                        "why": "单值探针没跑完（截断/预算/深度），取证不完整，不能判假",
                        "evidence": {"probe": st}}
            if r["status"] != "FOUND":
                return {"status": "UNKNOWN",
                        "why": "推不出 %s(%s) 的任何取值，无法证明为假 —— 缺数据不等于为假"
                               % (pred, args[k]),
                        "evidence": {"probe": st}}

            vals = r["solutions"]
            if len(vals) > 1:
                return {"status": "VIOLATION",
                        "why": "声明了单值，却推出 %d 个取值：%s —— 数据或规则违反约束"
                               % (len(vals), [list(v.values()) for v in vals]),
                        "evidence": vals}

            got = vals[0]
            same = all(str(got.get("_U%d" % i)) == str(args[i])
                       for i in range(len(args)) if i != k)
            if same:
                return {"status": "IS_TRUE", "why": "枚举结果就是这个值"}
            targets = [args[i] for i in range(len(args)) if i != k]
            return {"status": "NO",
                    "why": "%s 唯一确定的取值是 %s，不是 %s，所以这条不成立"
                           % (pred, "、".join(str(v) for v in got.values()),
                              "、".join(str(t) for t in targets)),
                    "evidence": {"derived": [got.get("_U%d" % i)
                                             for i in range(len(args)) if i != k],
                                 "position": k}}

        # 4) 可穷尽声明（Local CWA）：这个关系的取值能被完整枚举，允许多值
        #
        # 和单值约束的区别就在这里：矩阵组织里张三真的有两个上级，多值是正常的，
        # 不能说「声明了单值却推出两个值」就报 VIOLATION —— 那是声明错了，不是数据错了。
        # 但只要这个关系是「能被穷尽枚举」的，枚举完不在集合里，就是**证明为假**。
        #
        # 判假的两个前提，缺一不可：
        #   (a) 关系被人工声明为可穷尽（closed.tsv，不在代码里猜）
        #   (b) 这次枚举真的穷尽了（truncated / budget_hit / depth_hit 全为假）
        # (b) 是这条路上最容易出事的地方：limit 截断时「没看到」会被读成「不存在」。
        if key in self.closed:
            k = self.closed[key]
            pat = [args[i] if i == k else ("?_C%d" % i) for i in range(len(args))]
            # 探针故意取 CLOSED_LIMIT + 1 条：要分清「刚好 200 条、已经穷尽」和
            # 「至少 201 条、超出上限」。判据 len(sols) >= limit 落在 query 的形参 limit 上，
            # 所以多要这一条就够，判据本身不用动 —— 改成 > 反而会漏判「恰好 limit 条但还有更多」。
            # 代价：答案数 CLOSED_LIMIT 时 nodes 由 201 变 202（多取一条）。
            r = self.query(pred, *pat, limit=CLOSED_LIMIT + 1)
            st = r["stats"]
            if st.get("budget_hit") or st.get("depth_hit") or st.get("truncated"):
                return {"status": "UNKNOWN",
                        "why": "可穷尽枚举没跑完（%s），「没看到」不等于「不存在」，不能判假"
                               % "、".join(n for n, v in
                                          (("截断", st.get("truncated")),
                                           ("撞预算", st.get("budget_hit")),
                                           ("撞深度", st.get("depth_hit"))) if v),
                        "evidence": {"probe": st}}

            # UNKNOWN 时 query 不返回 solutions 键（不是空列表，是压根没有这个键）
            vals = r.get("solutions") or []
            targets = [args[i] for i in range(len(args)) if i != k]
            # 枚举为空也是结论：关系可穷尽、穷尽后一条都没有 -> 证明为假。
            # 这一句是 Local CWA 的全部价值，也是它唯一的风险：
            # 数据漏了一行，答案就从「不知道」变成「不是」。所以 closed 必须人工声明。
            #
            # 但空集有两种，不能混（L-030 的教训）：
            #   主体在库里、只是没有这个关系的取值  -> 空集即假，这是 Local CWA 的本意
            #   主体压根不在库里                    -> 连问题都问不成，必须 UNKNOWN
            # 不分开的话，「某个不存在的人不向张三汇报」会答 NO —— 那是把「没这个词」
            # 当成了「这件事不成立」，正是本线一直在防的那类静默失效。
            if not vals:
                if not self._seen_object(args[k]):
                    return {"status": "UNKNOWN",
                            "why": "「%s」在事实库里从未出现过 —— 这不是「它和 %s 没关系」，"
                                   "是这个对象本身不在库中，无法判真也无法判假"
                                   % (args[k], pred),
                            "evidence": {"probe": st, "absent": True}}
                return {"status": "NO",
                        "why": "%s 在 %s 上没有任何取值，且该关系声明为可穷尽枚举 —— "
                               "空集即证明为假" % (args[k], pred),
                        "evidence": {"derived": [], "position": k, "probe": st}}

            got = [v for v in vals
                   if all(str(v.get("_C%d" % i)) == str(args[i])
                          for i in range(len(args)) if i != k)]
            if got:
                return {"status": "IS_TRUE",
                        "why": "可穷尽枚举里有这个取值（共 %d 个取值）" % len(vals)}
            return {"status": "NO",
                    "why": "%s 在 %s 上的取值可穷尽枚举为 %s（共 %d 个，已穷尽），"
                           "不含 %s，所以这条不成立"
                           % (args[k], pred,
                              "、".join(str(v.get("_C%d" % i))
                                       for v in vals for i in range(len(args)) if i != k),
                              len(vals), "、".join(str(t) for t in targets)),
                    "evidence": {"derived": [v.get("_C%d" % i) for v in vals
                                             for i in range(len(args)) if i != k],
                                 "position": k, "probe": st, "exhausted": True}}

        return {"status": "UNKNOWN",
                "why": "没有对 %s/%d 声明单值约束，也没有声明可穷尽枚举，"
                       "无从证明为假" % (pred, len(args))}


SELF_MAX_ROWS = 16

# 可穷尽枚举的探针上限。超过就判「没跑完」，绝不用残集去判假。
# 200 是「组织里一个人的直接上级数」的极大上界；真撞上是数据有问题，不是引擎不够。
CLOSED_LIMIT = 200


def load_unique(path):
    """单值约束：谓词 <TAB> 元数 <TAB> 决定位 <TAB> 说明

    「决定位 = 0」意思是：第 0 位定了，其余位置就唯一。
    这是引擎敢说「不是」的唯一依据，所以它必须是一份显式的、可以逐条审的声明，
    不能藏在代码里，也不能由程序自己推断。
    """
    out = {}
    if not path or not os.path.exists(path):
        return out
    with open(path, encoding="utf-8-sig") as f:
        for ln, line in enumerate(f, 1):
            line = line.rstrip("\r\n").split("  #")[0]
            if not line.strip():
                continue
            parts = line.split("\t")
            if parts[0].strip() == "谓词":
                continue
            if len(parts) < 3:
                raise ValueError("%s 第%d行至少要三列（谓词/元数/决定位）" % (path, ln))
            pred = parts[0].strip()
            try:
                arity = int(parts[1].strip())
                pos = int(parts[2].strip())
            except ValueError:
                raise ValueError("%s 第%d行：元数和决定位必须是整数" % (path, ln))
            if not (0 <= pos < arity):
                raise ValueError("%s 第%d行：决定位 %d 超出元数 %d" % (path, ln, pos, arity))
            out[(pred, arity)] = pos
    return out


def load_sorts(path):
    """种类成员：种类 <TAB> 成员 [<TAB> 说明]

    返回 {对象: 种类}。一个对象只能属于一个种类 —— 这条限制不是偷懒，
    是为了让「这是什么」永远有唯一答案。多归属（既是人又是员工）需要的是
    种类之间的包含关系，那是另一个概念，等真的需要时再说，现在硬塞会立刻变复杂。

    重复登记且种类不同时直接报错，不许后一条覆盖前一条：
    覆盖会静默丢数据，而这张表正是用来判「该不该问」的。
    """
    out = {}
    if not path or not os.path.exists(path):
        return out
    with open(path, encoding="utf-8-sig") as f:
        for ln, line in enumerate(f, 1):
            line = line.rstrip("\r\n").split("  #")[0]
            if not line.strip():
                continue
            parts = line.split("\t")
            if parts[0].strip().startswith("#"):
                continue
            if len(parts) < 2 or not parts[0].strip() or not parts[1].strip():
                raise ValueError("%s 第%d行至少要两列（种类/成员）" % (path, ln))
            sort, name = parts[0].strip(), parts[1].strip()
            if name in out and out[name] != sort:
                raise ValueError("%s 第%d行：「%s」已登记为 %s，不能再登记为 %s —— "
                                 "一个对象只能属于一个种类"
                                 % (path, ln, name, out[name], sort))
            out[name] = sort
    return out


def load_sig(path):
    """谓词签名：谓词 <TAB> 位 <TAB> 种类 [<TAB> 说明]

    返回 {谓词: {位: 种类}}，位从 0 数（和 unique 的决定位同一套编号）。
    位允许留空声明全部位，也允许只声明某几位 —— 只声明「第 1 位是行政区」也合法，
    没声明的那几位就是不检查。部分声明比强制全声明实用：真实数据里常有
    「这个关系的第二个参数是自由文本」这种情况。
    """
    out = {}
    if not path or not os.path.exists(path):
        return out
    with open(path, encoding="utf-8-sig") as f:
        for ln, line in enumerate(f, 1):
            line = line.rstrip("\r\n").split("  #")[0]
            if not line.strip():
                continue
            parts = line.split("\t")
            if parts[0].strip().startswith("#"):
                continue
            if len(parts) < 3:
                raise ValueError("%s 第%d行至少要三列（谓词/位/种类）" % (path, ln))
            pred = parts[0].strip()
            try:
                pos = int(parts[1].strip())
            except ValueError:
                raise ValueError("%s 第%d行：位必须是整数" % (path, ln))
            if pos < 0:
                raise ValueError("%s 第%d行：位不能是负数" % (path, ln))
            out.setdefault(pred, {})[pos] = parts[2].strip()
    return out


def boot(identity_path, facts_path, rules_path, extra=None, unique_path=None,
         closed_path=None, sorts_path=None, sig_path=None, **kw):
    """启动。身份是必要条件：没有它，不许运行。

    这不是「读不到就跳过」，而是「读不到就死」。
    身份和知识的区别就体现在这里：
        缺 facts_path     -> 照常启动，只是什么都不知道
        缺 identity_path  -> 拒绝启动

    红区容量上限写在这里，不是写内容。
        内容放外部 -> 可查、可验证、删了就失忆
        容量放内核 -> 由机制强制稀缺，不能无限膨胀

    超限就拒绝启动，不许自动挤掉 —— 「砍哪条」是价值判断，
    程序算不出来，必须交给人。这也是 L-005 认过的边界。

    引擎不认识任何领域名，只数行数。
    """
    ident = load_facts(identity_path)
    n = sum(len(v) for v in ident.values())
    if n == 0:
        raise RuntimeError(
            "拒绝启动：身份文件缺失或为空（%s）。\n"
            "没有身份就不运行 —— 这是本程序的第一条约束。" % identity_path
        )
    if n > SELF_MAX_ROWS:
        raise RuntimeError(
            "拒绝启动：身份有 %d 条，超过上限 %d 条。\n"
            "红区必须稀缺。请先决定砍哪几条，再启动。" % (n, SELF_MAX_ROWS)
        )
    return build([identity_path, facts_path] + list(extra or []), rules_path,
                 unique_path=unique_path, closed_path=closed_path,
                 sorts_path=sorts_path, sig_path=sig_path, **kw)


def build(facts_path, rules_path, unique_path=None, closed_path=None,
          sorts_path=None, sig_path=None, **kw):
    """facts_path 可以是单个路径，也可以是路径列表。

    多文件时按顺序合并，同一谓词的行追加而不是覆盖。
    身份和知识物理分开存（identity.tsv / facts.tsv），
    但引擎只管查，不关心一条事实来自哪个文件 —— 引擎里不许出现分区概念。

    unique_path 读单值约束：哪些谓词的哪一位唯一决定其余。
    没有这个文件就不做任何否定 —— 缺省是「不许说不是」，不是「默认可以说」。

    closed_path 读可穷尽声明：哪些关系的取值可以被完整枚举（允许多值）。
    同样缺省为空 —— 不声明就只会停在 UNKNOWN，不会因为「没看到」而说「不是」。
    """
    if isinstance(facts_path, (list, tuple)):
        facts = {}
        for p in facts_path:
            for k, rows in load_facts(p).items():
                facts.setdefault(k, []).extend(rows)
    else:
        facts = load_facts(facts_path)
    unique = load_unique(unique_path) if unique_path else {}
    closed = load_closed(closed_path) if closed_path else {}
    sorts = load_sorts(sorts_path) if sorts_path else {}
    sig = load_sig(sig_path) if sig_path else {}
    return Engine(facts, load_rules(rules_path), unique=unique, closed=closed,
                  sorts=sorts, sig=sig, **kw)


def load_closed(path):
    """可穷尽声明：谓词 <TAB> 元数 <TAB> 固定位 <TAB> 说明

    和 load_unique 的列一样，但语义完全不同，这是最容易被搞混的地方：

        unique   「这个关系本来只能有一个值。」
                 多值 = 声明与数据矛盾 -> VIOLATION
                 用途：行政区划的上级（一个区只属于一个市）

        closed   「这个关系的取值能被完整枚举。」
                 多值 = 正常 -> 枚举出来，不在集合里才算假
                 用途：矩阵组织的直接汇报（张三可以向两个人汇报）

    共同点：两者都是「证明为假」的依据，都必须人工声明，都不能由程序猜。

    为什么不能用 unique 硬套多值关系：矩阵组织里有人说「张三有两个上级，
    这是数据错误」，但这不是错误。用 unique 描述它，只会每次查询都报 VIOLATION，
    而这个问题恰恰是所有真实组织里最常见的情况。

    为什么 closed 有风险：空集判假的依据是「数据全」，而不是「逻辑必然」。
    漏录一行，答案就从「不知道」变成「不是」。所以这张表必须逐条人工审，
    并且每条都要能说清「我凭什么保证这个关系的数据是完整的」。
    """
    out = {}
    if not path or not os.path.exists(path):
        return out
    with open(path, encoding="utf-8-sig") as f:
        for ln, line in enumerate(f, 1):
            line = line.rstrip("\r\n").split("  #")[0]
            if not line.strip():
                continue
            parts = line.split("\t")
            if parts[0].strip() == "谓词":
                continue
            if len(parts) < 3:
                raise ValueError("%s 第%d行至少要三列（谓词/元数/固定位）" % (path, ln))
            pred = parts[0].strip()
            try:
                arity = int(parts[1].strip())
                pos = int(parts[2].strip())
            except ValueError:
                raise ValueError("%s 第%d行：元数和固定位必须是整数" % (path, ln))
            if not (0 <= pos < arity):
                raise ValueError("%s 第%d行：固定位 %d 超出元数 %d" % (path, ln, pos, arity))
            out[(pred, arity)] = pos
    return out