shangjilian(?X, ?Y) :- shangji(?X, ?Y).
shangjilian(?X, ?Y) :- shangji(?X, ?Z), shangjilian(?Z, ?Y).
shenghuiguishu(?X, ?C) :- shangjilian(?X, ?P), shenghui(?P, ?C).
