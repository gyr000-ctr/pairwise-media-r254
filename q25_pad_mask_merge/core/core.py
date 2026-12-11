# -*- coding: utf-8 -*-
"""padding 掩码合并入口。

块约定
------
* blocks 是 (offset, payload, mbits) 的序列，offset 是 payload 首字节在整条缓冲里的
  字节偏移，payload 长度 L 大于 0，mbits 长度必须是 (L + 7) // 8。
* payload 第 i 个字节的有效位是 mbits 的第 i 位（低位在前）；L 不是 8 的倍数时，
  mbits 末字节的高位必须为 0。
* 0 <= offset，offset + L <= extent，extent 大于 0。
* 到达顺序任意，同一 offset 出现多次时以到达更晚的那块为准。

合并口径
--------
按 (offset, 到达序) 由小到大处理：有效位为 1 的字节写入该块的字节，为 0 的字节保留
已有值；缓冲与掩码初值全 0。输出必须与只读参照逐字节相同。

约束
----
* 任一块越界、长度为 0、mbits 长度不符或末字节高位非 0 时，调用必须抛 ValueError，
  且不返回部分结果；调用方随后仍可继续使用。
* 峰值额外内存不超过 64 KB。

返回 dict
--------
extent  : 整条缓冲长度
data    : 长度 extent 的缓冲（bytes 或 bytearray）
mask    : 长度 (extent + 7) // 8 的位图，第 i 位为 1 表示该字节已被写入
covered : 位图中置位的个数
"""


def merge_blocks(blocks, extent):
    """见模块说明。"""
    raise NotImplementedError
