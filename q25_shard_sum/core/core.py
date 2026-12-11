# -*- coding: utf-8 -*-
"""乱序到达的 int32 采样片段求和入口。

片段约定
--------
* fragments 是 (offset, payload) 的序列，offset 是 payload 第一个字节在整卷中的字节偏移。
* payload 里是 int32 小端采样；offset 与 payload 长度都必须是 4 的倍数。
* 片段的并集必须恰好铺满 [0, span)，允许片段之间重叠（重传），span 是 4 的倍数。
* 按 offset 升序相邻的两个片段，其重叠区必须逐字节相同。

约束
----
* 以上任一条被破坏（含留有空隙、越界、长度为 0、对齐不合法、重叠区内容不一致），
  调用必须抛 ValueError，且不返回部分结果；调用方随后仍可继续使用。
* 片段到达顺序任意，结果不得依赖到达顺序。

返回 dict
--------
count : span 覆盖到的采样个数
total : 全部采样的精确整数和（不得退化为浮点）
min   : 采样最小值
max   : 采样最大值
"""


def sum_fragments(fragments, span):
    """见模块说明。"""
    raise NotImplementedError
