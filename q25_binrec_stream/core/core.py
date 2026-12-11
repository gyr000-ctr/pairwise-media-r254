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

实现说明
--------
本实现是跨块延续的字节级状态机：每个字节一进入就被归入 kind / plen / seq / payload /
tag 五段之一，payload 字节直接喂给 tag 与 fold 的累加器，从不缓存整条记录。
因此结果与切块方式完全无关，额外内存只与标量状态和返回 dict 有关，线程间无任何
共享可变状态。任何畸形都在被识别的那一刻抛出 ValueError，不会吞掉后续记录。
"""

_MASK = 0xFFFFFFFFFFFFFFFF
_PRIME = 0x100000001B3
_H0 = 0xCBF29CE484222325
_T0 = 0x1D0F
_MAX_PLEN = 1024

# 记录内字节角色
_ST_KIND = 0      # kind:u8
_ST_PLEN0 = 1     # plen 低字节
_ST_PLEN1 = 2     # plen 高字节
_ST_SEQ0 = 3
_ST_SEQ1 = 4
_ST_SEQ2 = 5
_ST_SEQ3 = 6
_ST_PAYLOAD = 7
_ST_TAG0 = 8
_ST_TAG1 = 9


def decode_stream(chunks):
    """见模块说明。"""
    st = _ST_KIND
    kind = 0
    plen = 0
    nleft = 0          # 当前记录仍待消费的 payload 字节数
    tl = 0             # 待拼装的 tag 低字节
    seq = 0
    t = _T0            # 当前记录 tag 累加器
    h = _H0            # 整卷 fold
    prev = -1          # 上一条记录的 seq；seq 为无符号，-1 作首条哨兵
    last_seq = None
    count = 0
    k0 = k1 = k2 = k3 = 0
    mask = _MASK
    prime = _PRIME
    t0 = _T0
    max_plen = _MAX_PLEN
    st_payload = _ST_PAYLOAD
    st_tag0 = _ST_TAG0

    for chunk in chunks:
        n = len(chunk)
        i = 0
        while i < n:
            if st == st_payload:
                # payload 区是热路径：按块内连续段整体推进，避免逐字节分派。
                run = nleft
                if run > n - i:
                    run = n - i
                end = i + run
                while i < end:
                    b = chunk[i]
                    t = ((t << 5) ^ t ^ b) & 0xFFFF
                    h = ((h ^ b) * prime) & mask
                    i += 1
                nleft -= run
                if nleft:
                    break          # 本块耗尽，下一块继续同一条记录
                st = st_tag0
                continue

            b = chunk[i]
            i += 1

            if st == _ST_KIND:
                if b > 3:
                    raise ValueError("kind out of range: %d" % b)
                kind = b
                t = ((t << 5) ^ t ^ b) & 0xFFFF
                st = _ST_PLEN0
            elif st == _ST_PLEN0:
                plen = b
                t = ((t << 5) ^ t ^ b) & 0xFFFF
                st = _ST_PLEN1
            elif st == _ST_PLEN1:
                plen |= b << 8
                t = ((t << 5) ^ t ^ b) & 0xFFFF
                if plen > max_plen:
                    raise ValueError("plen out of range: %d" % plen)
                nleft = plen
                seq = 0
                st = _ST_SEQ0
            elif st == _ST_SEQ0:
                seq = b
                t = ((t << 5) ^ t ^ b) & 0xFFFF
                st = _ST_SEQ1
            elif st == _ST_SEQ1:
                seq |= b << 8
                t = ((t << 5) ^ t ^ b) & 0xFFFF
                st = _ST_SEQ2
            elif st == _ST_SEQ2:
                seq |= b << 16
                t = ((t << 5) ^ t ^ b) & 0xFFFF
                st = _ST_SEQ3
            elif st == _ST_SEQ3:
                seq |= b << 24
                t = ((t << 5) ^ t ^ b) & 0xFFFF
                if seq <= prev:
                    raise ValueError("seq not strictly increasing: %d" % seq)
                prev = seq
                h = ((h ^ (((seq << 3) | kind) & mask)) * prime) & mask
                h = ((h ^ plen) * prime) & mask
                count += 1
                last_seq = seq
                if kind == 0:
                    k0 += 1
                elif kind == 1:
                    k1 += 1
                elif kind == 2:
                    k2 += 1
                else:
                    k3 += 1
                st = st_payload if plen else st_tag0
            elif st == _ST_TAG0:
                tl = b
                st = _ST_TAG1
            else:  # _ST_TAG1
                if (tl | (b << 8)) != t:
                    raise ValueError("tag mismatch")
                t = t0
                st = _ST_KIND

    if st != _ST_KIND:
        raise ValueError("stream ends inside a record")

    out = {"count": count, "kinds": [k0, k1, k2, k3], "fold": h}
    if last_seq is not None:
        out["last_seq"] = last_seq
    return out
