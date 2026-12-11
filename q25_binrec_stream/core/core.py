# -*- coding: utf-8 -*-
"""二进制记录流解码入口。

记录字节布局（全部小端）::

    record := kind:u8 | plen:u16 | seq:u32 | payload[plen] | tag:u16
    tag    : t 初值 0x1D0F，对 kind、plen 的两个字节、seq 的四个字节、payload 逐字节
             依次执行 t = ((t << 5) ^ t ^ b) & 0xFFFF，末值即 tag。

约束
----
* kind 取 0..3；plen 不超过 1024；seq 逐条严格递增；整条流必须恰好结束在记录边界。
* 任一记录不满足上述任一条（含 tag 不符、尾部残留不完整记录），调用必须抛 ValueError，
  且不返回部分结果；调用方随后仍可继续用它处理新数据。
* chunks 是按块序号升序排列的字节块，块边界可以落在任意字节处。

返回 dict
--------
count     : 记录条数
kinds     : 长度为 4 的列表，四种 kind 各自出现次数
last_seq  : 最后一条记录的 seq（无记录时为空缺）
fold      : 折叠值。h 初值 0xCBF29CE484222325；对每条记录按顺序执行
              h = ((h ^ ((seq << 3 | kind) & 0xFFFFFFFFFFFFFFFF)) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
              h = ((h ^ plen) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
            再对 payload 的每个字节 b 执行
              h = ((h ^ b) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
"""


def decode_stream(chunks):
    """见模块说明。"""
    raise NotImplementedError
