# -*- coding: utf-8 -*-
"""种子语料：确定性构造二进制记录流。"""
import random

MAXP = 1024

BAD = {}


def _tag(body):
    t = 0x1D0F
    for b in body:
        t = ((t << 5) ^ t ^ b) & 0xFFFF
    return t


def _rec(kind, seq, payload):
    body = bytes([kind, len(payload) & 0xFF, (len(payload) >> 8) & 0xFF])
    body += seq.to_bytes(4, "little") + payload
    return body + _tag(body).to_bytes(2, "little")


def _stream(seed, n, maxp):
    rnd = random.Random(seed)
    out = []
    seq = rnd.randrange(0, 5000)
    for _ in range(n):
        plen = rnd.randrange(maxp + 1)
        payload = bytes(rnd.randrange(256) for _ in range(plen))
        out.append(_rec(rnd.randrange(4), seq, payload))
        seq += rnd.randrange(1, 4)
    return b"".join(out)


def _cut(buf, seed, mode):
    if mode == 0:
        return [buf]
    if mode == 1:
        return [buf[i:i + 1] for i in range(len(buf))]
    rnd = random.Random(seed)
    out = []
    i = 0
    while i < len(buf):
        k = rnd.randrange(1, 129)
        out.append(buf[i:i + k])
        i += k
    return out


_SPEC = {
    "s1": (11, 400, 28, 0),
    "s2": (23, 250, 12, 0),
    "s3": (37, 120, 64, 0),
    "big": (9001, 1600, 40, 4096),
}


def build(name):
    seed, n, maxp, cut = _SPEC[name]
    buf = _stream(seed, n, maxp)
    if cut == 0:
        return {"chunks": [buf]}
    return {"chunks": [buf[i:i + cut] for i in range(0, len(buf), cut)]}


def variants(name):
    seed, n, maxp, cut = _SPEC[name]
    buf = _stream(seed, n, maxp)
    return [{"chunks": _cut(buf, seed + 1, m)} for m in (1, 2)]


def _good(seed=77, n=40):
    return _stream(seed, n, 20)


def _bad_trunc():
    return {"chunks": [_good()[:-3]]}


def _bad_tag():
    buf = bytearray(_good())
    buf[10] ^= 0x40
    return {"chunks": [bytes(buf)]}


def _bad_kind():
    buf = bytearray(_good())
    buf[0] = 9
    return {"chunks": [bytes(buf)]}


def _bad_plen():
    buf = bytearray(_good())
    buf[1] = 0xFF
    buf[2] = 0x07
    return {"chunks": [bytes(buf)]}


def _bad_seq():
    return {"chunks": [_rec(0, 5, b"abc") + _rec(1, 5, b"de")]}


def _bad_tail():
    return {"chunks": [_good() + b"\x00\x01\x02"]}


def _bad_dup():
    body = _rec(2, 9, b"zz")
    return {"chunks": [body + body]}


BAD.update({
    "trunc": _bad_trunc,
    "tag": _bad_tag,
    "kind": _bad_kind,
    "plen": _bad_plen,
    "seq": _bad_seq,
    "tail": _bad_tail,
    "dup": _bad_dup,
})

NAMES = ["s1", "s2", "s3"]

BUDGET = {"case": "big", "peak": 4096, "seconds": 2.00}
