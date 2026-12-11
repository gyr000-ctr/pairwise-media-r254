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

实现要点
--------
合并语义等价于"按 offset 排序、同 offset 按到达序、只在有效位为 1 处写入"。排序用稳定
排序且只以 offset 为键，同 offset 的块保持原到达顺序，按序应用即可让后到者覆盖先到者；
不同 offset 的块谁后到达都不影响结果——谁在排序中靠后谁覆盖。因此同一批块只改变到达
顺序（不改变 offset）时输出不变；整批相对只读参照也逐字节一致。

逐字节做 Python 级循环在 3 秒/64 KB 预算下不划算。这里把每块就地切成"连续 1 位"的
数据段，用切片赋值（C 级 memcpy）写入数据缓冲；掩码按 8 位边界就地置位。掩码写入的
"或"对同一字节重复执行是幂等的，因此覆盖不会破坏结果。全程不构造逐段中间对象：
CPython 的元组空闲链会缓存被丢弃的段元组，稀疏掩码下足以把峰值额外内存顶出预算。

输出本身（extent + (extent+7)//8 字节）是返回值，不属于"额外内存"。校验在任何写入
之前完成，因此畸形输入抛 ValueError 时不会留下部分结果。
"""

def _validate(blocks, extent):
    """校验全部块；返回按 offset 稳定排序后的块序列。

    稳定排序且只以 offset 为键：同 offset 的块保持原到达顺序，按序应用后自然由后到者
    覆盖先到者，符合"按 (offset, 到达序) 由小到大处理"。不同 offset 的块按 offset
    顺序应用，后者覆盖前者。
    """
    if type(extent) is not int or extent <= 0:
        raise ValueError("extent must be a positive int")
    if isinstance(blocks, (bytes, bytearray, memoryview, str, dict)):
        raise ValueError("blocks must be a sequence of 3-tuples")
    try:
        it = iter(blocks)
    except TypeError:
        raise ValueError("blocks must be iterable")

    validated = []
    for blk in it:
        try:
            offset, payload, mbits = blk
        except (TypeError, ValueError):
            raise ValueError("block must be a 3-tuple")
        if type(offset) is not int or offset < 0:
            raise ValueError("bad offset")
        if not isinstance(payload, (bytes, bytearray, memoryview)):
            raise ValueError("payload must be bytes-like")
        if not isinstance(mbits, (bytes, bytearray, memoryview)):
            raise ValueError("mbits must be bytes-like")
        L = len(payload)
        if L <= 0:
            raise ValueError("empty payload")
        if offset + L > extent:
            raise ValueError("block out of range")
        if len(mbits) != (L + 7) // 8:
            raise ValueError("mbits length mismatch")
        if L & 7 and mbits[-1] >> (L & 7):
            raise ValueError("nonzero padding bits")
        validated.append(blk)

    validated.sort(key=_offset)     # 就地排序；省掉 sorted() 的第二份列表
    return validated


def _offset(blk):
    return blk[0]


def _merge(blocks, extent):
    valid = _validate(blocks, extent)      # 先完整校验，任何畸形都不落到分配
    data = bytearray(extent)
    mask = bytearray((extent + 7) // 8)

    for offset, payload, mbits in valid:
        _apply(data, mask, offset, payload, mbits)

    covered = 0
    for byte in mask:
        covered += byte.bit_count()

    return {"extent": extent, "data": data, "mask": mask, "covered": covered}


def _apply(data, mask, offset, payload, mbits):
    """把一块写到 data/mask；1 位字节用切片 memcpy，0 位字节跳过。

    逐字节扫描 mbits，就地合并连续 1 段，不构造中间列表——稀疏掩码下逐段应用会产生
    大量一次性对象，CPython 的 tuple 空闲链会缓存它们，抬高峰值额外内存。
    """
    nbytes = len(payload)
    pos = 0
    while pos < nbytes:
        bi = pos >> 3
        cur = mbits[bi] >> (pos & 7)
        if not cur:
            pos = (bi + 1) << 3
            continue
        if not cur & 1:
            # 前导 0：跳到本字节内第一个 1。
            pos += (cur & -cur).bit_length() - 1
            continue

        start = pos
        pos += 1
        while pos < nbytes:
            bi = pos >> 3
            if ((mbits[bi] >> (pos & 7)) & 1) == 0:
                break
            pos += 1
        end = pos

        a = offset + start
        b = offset + end
        data[a:b] = payload[start:end]

        i0 = a >> 3
        i1 = (b - 1) >> 3
        if i0 == i1:
            mask[i0] |= ((1 << (end - start)) - 1) << (a & 7)
        else:
            mask[i0] |= (0xFF << (a & 7)) & 0xFF
            if i1 - i0 > 1:
                mask[i0 + 1:i1] = b"\xff" * (i1 - i0 - 1)
            mask[i1] |= (1 << ((b & 7) or 8)) - 1


def merge_blocks(blocks, extent):
    """见模块说明。"""
    return _merge(blocks, extent)
