# 相关工作：三条理论线，和本项目的位置

结论先说：这个项目的三个核心机制在理论上**都有名字，也都不是新的**。
写清这一点比声称"没人做过"更有用 —— 前者可以被检验，后者只能被证伪。

---

## 一、局部封闭世界（Local Closed World Assumption, LCWA）

`closed.tsv` 的每一行都是一条 LCWA：某个谓词在某个"窗口"内是完整的。

Cortés-Calabuig 等人的形式是 `LCWA(P(x̄), Ψ[x̄])` —— 一个谓词加一个窗口条件 Ψ，
他们称之为 "window of expertise"（专长窗口）。

- **Cortés-Calabuig, Denecker, Arieli, Bruynooghe.**
  *Approximate Query Answering in Locally Closed Databases.* AAAI 2007.
- **同作者.** *Accuracy and Efficiency of Fixpoint Methods for Approximate
  Query Answering in Locally Complete Databases.* KR 2008.
  这篇给出了本项目 `negate` 那个 closed 分支的理论基础：LCWA 下的
  3-valued interpretation 构成单调算子，有最小不动点，**多项式时间可算**。
  本项目的做法（枚举 → 判空 → 出 NO）就是这个不动点计算的一个特例。
- **Denecker, Cortés-Calabuig, Bruynooghe, Arieli.**
  *Towards a Logical Reconstruction of a Theory for Locally Closed Databases.*
  区分"数据库传达的数据"与"关于数据在哪完整"的元知识 —— 这就是本项目
  `facts.tsv` 与 `closed.tsv` 分开存放的理论依据。
- **Doherty, Łukaszewicz, Szałas.**
  *Efficient Reasoning Using the Local Closed-World Assumption.* AIMSA 2000.
  把 LCWA 用在逻辑推理与规划上，声称 sound + complete + PTIME。
  **这是本项目在"逻辑编程载体"上最接近的前作**，比数据库那条线更近。
- **Etzioni, Golden, Weld.**
  *Sound and Efficient Closed-World Reasoning for Planning.*
  LCWA 在规划领域的源头之一。

## 二、完整性感知查询（completeness-aware query answering）

- **Motro.** *Integrity = Validity + Completeness.* TODS 1989.
  概念起点：完整性是数据质量的一半，且完整性可以是**部分**的。
- **Levy.** *Obtaining Complete Answers from Incomplete Databases.* VLDB 1996.
- **Razniewski, Nutt.** *Completeness of Queries over Incomplete Databases.*
  VLDB 2011.
  建立了 **TC（table completeness）** 与 **QC（query completeness）** 两套声明，
  核心问题是 TC 能否推出 QC。**本项目的 `closed.tsv` 相当于 TC 语句**，
  `negate` 出 NO 相当于一次 QC 判定。

  但两者在**怎么得到 QC 结论**上不同，这个区别值得点明：那篇的 QC 是
  **静态的**——给定 TC 声明和查询结构，靠 entailment 就能推出答案是否完整，
  不需要真去扫数据。本项目的 QC 是**动态的**——真枚举、真判空，
  靠这一次运行的结果说话。不是高下之分，是两种东西：文献算的是
  "逻辑上能不能推出"，本项目算的是"这一次算完了没有"。
  **正因为是动态判定，截断才会成为一个语义问题；静态判定里不存在
  "算到一半"这个状态。**
- **Razniewski, Korn, Nutt, Srivastava.**
  *Identifying the Extent of Completeness of Query Answers over Partially
  Complete Databases.* SIGMOD 2015.
  用带通配符的 completeness pattern 表达"哪部分完整"（如 `(Mon, 2, *, *)`），
  并把关系代数算子改造成能对 pattern 做运算（pattern algebra）。
  **表达力比本项目的 `closed.tsv` 强得多** —— 本项目只能"固定某一位、通配其余位"。
- **Nutt, Razniewski.** *Completeness of Queries over SQL databases.*
  落到 SQL 上。

## 三、为什么没有 / 为什么不是（why-not provenance）

- **Lee, Ludäscher, Glavic.**
  *PUG: a framework and practical implementation for why and why-not provenance.*
  VLDB Journal 2018.
  **开源实现：https://github.com/IITDBGroup/PUG**
  做法是把 Datalog 程序改写成能同时捕获成功与失败推导的 firing rules，
  再翻译成关系代数 → SQL，交给数据库后端执行。
- **Lee, Ludäscher, Glavic.** *Provenance summaries for answers and non-answers.*
  PVLDB 2018. 采样式摘要，解决 why-not 解释过大的问题。
- **Bidoit, Herschel, Tzompanaki.**
  *Efficient Computation of Polynomial Explanations of Why-Not Questions.*
  CIKM 2015.
- **Huang, Chen, Doan, Naughton.**
  *On the Provenance of Non-Answers to Queries over Extracted Data.* PVLDB.

## 四、完整性假设本身

- **Galárraga, Teflioudi, Hose, Suchanek.** *AMIE: association rule mining under
  incomplete evidence.* WWW 2013. 提出 **PCA（partial completeness assumption）**。
- **Galárraga et al.** *Fast rule mining in ontological knowledge bases with AMIE+.*
  VLDB Journal 2015.
- **Razniewski, Nutt, et al.**
  *Completeness, Recall, and Negation in Open-World Knowledge Bases: A Survey.*
  arXiv 2305.05403. 把一整排"完整性信号"（No-Change、Popularity、
  Class Pattern Oracle）系统化。

---

## 本项目到底剩什么

| | 文献 | 本项目 | 判定 |
|---|---|---|---|
| 表达"哪部分完整" | 带通配符的 pattern，可任意组合 | 只能固定某一位、通配其余 | **弱于文献** |
| 判"不是"的依据 | LCWA 最小不动点 | 同左，限 primitive LCWA | **同构，更窄** |
| 诊断"哪一层缺" | 不区分 | 分五类，各有修法 | **文献未覆盖** |
| 数到一半没钱了 | 完整性文献里不作为语义因素；"算力有限怎么推理"另有专门一支 | **降级 UNKNOWN** | **本框架内未见** |
| 载体 | SQL / Datalog / 数据库中间件 | 纯 Python 回溯引擎 | **同构，换载体** |
| 表达力 | 一阶 / 合取查询 | Horn 子句 | **弱于文献** |

前两行和最后两行是重复造轮子，应当承认。

第三、四行要说得更紧一点，否则就是过度宣称：

**第四行（截断即 UNKNOWN）**——准确的说法不是"没人做过有界推理"。
anytime algorithm（Dean & Boddy, *An Analysis of Time-Dependent Planning*,
AAAI 1988）和 resource-bounded reasoning 在 AI 里是成熟的一支：

- **Zilberstein.** *Resource-Bounded Reasoning in Intelligent Systems.*
  ACM Computing Surveys 1998. 这一支的纲领性综述。
- **Zilberstein.** *Using Anytime Algorithms in Intelligent Systems.*
  AI Magazine 1996. 算力-质量的权衡如何刻画与调度。
- Prolog 里用深度限制的元解释器做有界推理，也是标准技巧。

所以**准确的说法是：LCWA / 完整性推理这一支，从未把运行时截断接进否定判定。**
它们那里完整性是个逻辑声明，"引擎算不完"这件事根本不在模型里。
两边的接合点没人占，不是"有界推理没人做"。

**第三行（五层诊断）**——why-not 文献解释"哪个事实缺"，
不解释"哪一层机制缺"。

这两点是否真的没人做过，只能说到这一步：在上述文献里没找到。
不是断言，是检索结果。

---

## 如果要继续往下走

最短的路径不是写，是做一个能证伪的实验。但**别测错东西**：

不要只测"单跳查询的 TC → QC 准确率"。本项目表达力弱于 SIGMOD 2015 的
completeness pattern，拿弱表达去跑别人的 benchmark，最好的结果也只是
复现出一个略弱的数字，证明不了任何东西。

该测的是剩下那两条。做法：取一个带多跳推理规则的 Wikidata 子图，
把深度 / 步数上限做成可调参数，然后验两件事。

1. **预算下的 soundness（零误杀）**
   把预算逐级调低，检查是否**只在预算真的耗尽时出 UNKNOWN**，
   绝不因为搜索树没展开完就把"没找到"误判成 NO。
   这一条测崩了，整个"不撒谎"的定位就是假的。

2. **五层诊断的区分度**
   人为制造五种故障——缺事实、缺封闭声明、缺规则、预算截断、真否定——
   看诊断能不能 100% 把它们分开。分不开，就等于又退回到一个 UNKNOWN 了事。

做出来的结论应该能压成一句话："在算力受限的真实图谱推理里，
这个引擎不撒谎，而且能告诉你它为什么不知道。"
而不是"我比文献表达能力强"——后半句是假的，前半句可以验。