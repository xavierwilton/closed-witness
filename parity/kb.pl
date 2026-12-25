% kb.pl —— 与 facts.tsv + rules.pl 逐条对应的 Prolog 版
% 用途：独立第二实现对拍（项目规则①：判定不能只用自己人）
%
% 只做一件事：把同样的 20 条事实、同样的 2 条规则，用 Prolog 写一遍。
% 不改进、不修正、不补数据——原样对应，否则对拍失去意义。

% ---- 名称映射（Prolog 里中文原子要加引号，拼音更稳）----
% 省市：jiangsu 江苏  zhejiang 浙江  guangdong 广东  sichuan 四川  hubei 湖北
%       shanghai 上海
% 城市：suzhou 苏州  kunshan 昆山  changshu 常熟  nanjing 南京  ningbo 宁波
%       hangzhou 杭州  guangzhou 广州  shenzhen 深圳  chengdu 成都  wuhan 武汉
% 区县：gulou 鼓楼  pudong 浦东  huangpu 黄浦  yuhang 余杭  yinzhou 鄞州
%       tianhe 天河  nanshan 南山  wuhou 武侯  wuchang 武昌

% ---- 事实：15 条 上级/2（顺序与 evidence.tsv 一致）----
shangji(suzhou,    jiangsu).
shangji(kunshan,   suzhou).
shangji(changshu,  suzhou).
shangji(nanjing,   jiangsu).
shangji(gulou,     nanjing).
shangji(pudong,    shanghai).
shangji(huangpu,   shanghai).
shangji(yuhang,    hangzhou).
shangji(yinzhou,   ningbo).
shangji(ningbo,    zhejiang).
shangji(tianhe,    guangzhou).
shangji(nanshan,   shenzhen).
shangji(shenzhen,  guangdong).
shangji(wuhou,     chengdu).
shangji(wuchang,   wuhan).

% ---- 事实：5 条 省会/2 ----
shenghui(jiangsu,   nanjing).
shenghui(zhejiang,  hangzhou).
shenghui(guangdong, guangzhou).
shenghui(sichuan,   chengdu).
shenghui(hubei,     wuhan).

% ---- 规则：2 条（与 rules.pl 逐字对应）----
shangjilian(X, Y) :- shangji(X, Y).
shangjilian(X, Y) :- shangji(X, Z), shangjilian(Z, Y).

shenghuiguishu(X, C) :- shangjilian(X, P), shenghui(P, C).