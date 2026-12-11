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

实现
----
两遍扫描、固定小内存，结果精确（不依赖概率近似）：

1. 第一遍把 16 位取值的高 8 位当作粗桶（256 桶，每桶 uint32 计数），
   同时记录最小/最大值。粗桶只用来定位每个目标秩落在哪个高 8 位区间。
2. 第二遍只对目标秩所在的那几个粗桶统计低 8 位细桶；同桶目标共享一次
   统计，观察桶数超过 _MAX_FINE 时分批，每批重新扫流。于是每个目标秩
   在桶内可以精确落位，返回的取值与全量排序后的最近秩取样完全一致，
   与切块方式无关。

峰值额外内存由 256 个粗计数、至多 _MAX_FINE 个 256 项细计数、
一张高 8 位到细桶的映射表和每个分数一个秩/桶的小数组构成；不缓存
任何采样，因此内存与流量无关。所有状态都是调用内的局部变量，
可重入、线程安全。
"""

import array
import math
import sys

_LITTLE = sys.byteorder == "little"

_COARSE_BITS = 8
_COARSE_N = 1 << _COARSE_BITS
_FINE_N = 1 << (16 - _COARSE_BITS)
_MASK = _FINE_N - 1
# 一次第二遍最多同时统计多少个目标粗桶的细分布。它把细桶内存钉在
# _MAX_FINE * 1024 字节；分数很多、落点分散时，只是多扫几遍流。
_MAX_FINE = 4

__all__ = ["quantile_estimates"]


def _validate_fractions(fractions):
    """校验并返回分数列表副本：非空、严格递增、均在 (0, 1) 内。"""
    try:
        fracs = list(fractions)
    except TypeError:
        raise ValueError("fractions must be an iterable of floats") from None
    if not fracs:
        raise ValueError("fractions must not be empty")
    prev = None
    for f in fracs:
        try:
            ok = 0.0 < f < 1.0          # NaN 在这里自然为 False
        except TypeError:
            raise ValueError("fraction is not comparable") from None
        if not ok:
            raise ValueError("fraction out of open interval (0, 1): %r" % (f,))
        if prev is not None and not (f > prev):
            raise ValueError("fractions must be strictly increasing")
        prev = f
    return fracs


def _iter_u16(chunks):
    """按小端序逐个产出 uint16 采样，正确处理跨块切断与奇数字节块。"""
    carry = -1
    swap = not _LITTLE
    for chunk in chunks:
        mv = memoryview(chunk)
        if mv.ndim != 1 or mv.format != "B" or mv.itemsize != 1:
            try:
                mv = mv.cast("B")
            except Exception:
                raise ValueError("chunks must be bytes-like") from None
        n = mv.nbytes
        if n == 0:
            continue
        i = 0
        if carry >= 0:
            yield carry | (mv[0] << 8)
            i = 1
            carry = -1
        end = n - ((n - i) & 1)
        if end > i:
            if swap:
                for k in range(i, end, 2):
                    yield mv[k] | (mv[k + 1] << 8)
            else:
                for v in mv[i:end].cast("H"):
                    yield v
        if end < n:
            carry = mv[n - 1]
    if carry >= 0:
        raise ValueError("total byte count must be even, got an odd trailing byte")


def _materialize(chunks):
    """让 chunks 可被重放两次；可重复读的缓冲区原样使用，不复制数据。

    输入约定是块序列（可重复遍历）。一次性迭代器也能接受，但需要把块
    引用留存下来才能做第二遍，此时额外内存与块的个数成正比；定长小内存
    的承诺针对调用方已持有块序列的情形。
    """
    if isinstance(chunks, (list, tuple)):
        return chunks
    if isinstance(chunks, (bytes, bytearray, memoryview)):
        return (chunks,)
    if isinstance(chunks, (str, int, float)) or not hasattr(chunks, "__iter__"):
        raise ValueError("chunks must be an iterable of bytes-like blocks")
    try:
        return list(chunks)
    except TypeError:
        raise ValueError("chunks must be an iterable of bytes-like blocks") from None


def _count_histogram(chunks):
    """第一遍：粗桶计数 + 极值 + 采样总数。"""
    coarse = array.array("I", [0]) * _COARSE_N
    count = 0
    vmin = 1 << 16
    vmax = -1
    for v in _iter_u16(chunks):
        coarse[v >> _COARSE_BITS] += 1
        count += 1
        if v < vmin:
            vmin = v
        if v > vmax:
            vmax = v
    return coarse, count, vmin, vmax


def _targets(fracs, count):
    """每个分数对应的最近秩（1 基）。"""
    targets = array.array("I")
    for f in fracs:
        r = int(math.ceil(f * count))
        if r < 1:
            r = 1
        elif r > count:
            r = count
        targets.append(r)
    return targets


def _locate(coarse, targets):
    """把目标秩归位到粗桶，返回 (桶号, 桶前累计) 两个定长小数组。

    目标秩随分数非递减，一次扫过粗桶的前缀和即可逐个归位；不缓存
    256 项前缀和，避免额外的 Python 整数列表。
    """
    buckets = array.array("H")
    befores = array.array("I")
    total = 0
    ti = 0
    n_targets = len(targets)
    for b in range(_COARSE_N):
        nxt = total + coarse[b]
        while ti < n_targets and targets[ti] <= nxt:
            buckets.append(b)
            befores.append(total)
            ti += 1
        total = nxt
    return buckets, befores


def _refine(chunks, buckets, befores, targets):
    """第二遍起：在目标粗桶内用低 8 位细桶精确落位。

    同桶的目标共享一次细桶统计；同时需要观察的粗桶超过 _MAX_FINE 个时
    分批处理，每批只保留 _MAX_FINE 个细桶，内存不随分数个数增长。
    """
    n_targets = len(targets)
    values = array.array("H", [0]) * n_targets
    slot_map = array.array("b", [0]) * _COARSE_N
    fine = [array.array("I", [0]) * _FINE_N for _ in range(_MAX_FINE)]

    pos = 0
    while pos < n_targets:
        stop = pos
        distinct = []
        seen = set()
        while stop < n_targets and len(distinct) < _MAX_FINE:
            b = buckets[stop]
            if b not in seen:
                seen.add(b)
                distinct.append(b)
            stop += 1

        for idx, b in enumerate(distinct):
            slot_map[b] = idx + 1
        for idx in range(len(distinct)):
            fine[idx] = array.array("I", [0]) * _FINE_N
        for v in _iter_u16(chunks):
            slot = slot_map[v >> _COARSE_BITS]
            if slot:
                fine[slot - 1][v & _MASK] += 1
        for b in distinct:
            slot_map[b] = 0

        for k in range(pos, stop):
            r = targets[k]
            b = buckets[k]
            loc = distinct.index(b)
            acc = befores[k]
            for low in range(_FINE_N):
                acc += fine[loc][low]
                if acc >= r:
                    values[k] = (b << _COARSE_BITS) | low
                    break
        pos = stop

    return values


def quantile_estimates(chunks, fractions):
    """见模块说明。"""
    fracs = _validate_fractions(fractions)
    chunks = _materialize(chunks)

    coarse, count, vmin, vmax = _count_histogram(chunks)
    if count == 0:
        raise ValueError("empty sample stream")

    targets = _targets(fracs, count)
    buckets, befores = _locate(coarse, targets)
    values = _refine(chunks, buckets, befores, targets)

    # 最近秩随分数非递减；浮点边界上再兜一层，保证返回值非递减。
    for i in range(1, len(values)):
        if values[i] < values[i - 1]:
            values[i] = values[i - 1]

    return {"count": count, "vmin": vmin, "vmax": vmax,
            "values": values.tolist()}
