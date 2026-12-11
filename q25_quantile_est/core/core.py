# -*- coding: utf-8 -*-
"""流式分位数估计入口。

输入
----
* chunks 是按块序号升序排列的字节块，拼起来是无符号 16 位小端采样序列；
  块边界可以落在任意字节处，单个采样允许跨块，所有块的总字节数必须是偶数。
* fractions 是严格递增的分数序列，每个取值都在开区间 (0, 1) 内，且非空。

参考口径
--------
精确分位数取最近秩定义：把全部采样升序排列，分数 f 对应第 r 个采样，
r = max(1, ceil(f * count))。本次估计值在同一个升序序列里的位次与 r-1 的
偏差不得超过采样总数的 1%。

约束
----
* 采样总数为 0、总字节数为奇数、fractions 越界或非递增时，调用必须抛 ValueError，
  且不返回部分结果；调用方随后仍可继续使用。
* 峰值额外内存不超过 12 KB。

返回 dict
--------
count  : 采样总数
vmin   : 采样最小值
vmax   : 采样最大值
values : 与 fractions 一一对应的整数估计值，随 fractions 非递减
"""


def quantile_estimates(chunks, fractions):
    """见模块说明。"""
    raise NotImplementedError
