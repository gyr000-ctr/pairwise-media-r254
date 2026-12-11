# -*- coding: utf-8 -*-
"""种子语料：乱序到达的 int32 采样片段。"""
import array
import random

BAD = {}
_ALIGN = 4


def _samples(seed, n):
    rnd = random.Random(seed)
    arr = array.array("i", (rnd.randrange(-1000000, 1000001) for _ in range(n)))
    return arr.tobytes()


def _frags(buf, pieces, seed):
    step = (len(buf) // pieces) // _ALIGN * _ALIGN
    if step <= 0:
        step = _ALIGN
    frags = []
    off = 0
    while off < len(buf):
        take = min(step, len(buf) - off)
        frags.append((off, buf[off:off + take]))
        off += take
    random.Random(seed).shuffle(frags)
    return frags


_SPEC = {
    "a": (101, 65536, 8),
    "b": (202, 40960, 16),
    "c": (303, 8192, 3),
    "big": (404, 262144, 64),
}


def build(name):
    seed, samples, pieces = _SPEC[name]
    buf = _samples(seed, samples)
    return {"fragments": _frags(buf, pieces, seed + 7), "span": len(buf)}


def variants(name):
    seed, samples, pieces = _SPEC[name]
    buf = _samples(seed, samples)
    out = []
    for i, k in enumerate((3, 5, 11)):
        frags = _frags(buf, k, seed + 31 + i)
        out.append({"fragments": frags, "span": len(buf)})
    return out


def _bad_gap():
    kw = build("c")
    frags = list(kw["fragments"])
    frags.pop(1)
    return {"fragments": frags, "span": kw["span"]}


def _bad_align():
    kw = build("c")
    frags = list(kw["fragments"])
    off, pay = frags[0]
    frags[0] = (off + 2, pay)
    return {"fragments": frags, "span": kw["span"]}


def _bad_over():
    kw = build("c")
    frags = list(kw["fragments"])
    frags.sort(key=lambda x: x[0])
    off, pay = frags[-1]
    frags[-1] = (off, pay + b"\x00\x00\x00\x00")
    return {"fragments": frags, "span": kw["span"]}


def _bad_empty():
    kw = build("c")
    frags = list(kw["fragments"])
    off, _ = frags[0]
    frags.append((off, b""))
    return {"fragments": frags, "span": kw["span"]}


def _bad_len():
    kw = build("c")
    frags = list(kw["fragments"])
    off, pay = frags[0]
    frags[0] = (off, pay[:-2])
    return {"fragments": frags, "span": kw["span"]}


def _bad_span():
    kw = build("c")
    return {"fragments": list(kw["fragments"]), "span": kw["span"] + 2}


def _bad_conflict():
    kw = build("c")
    frags = sorted(kw["fragments"], key=lambda x: x[0])
    off0, pay0 = frags[0]
    off1, pay1 = frags[1]
    if off1 - off0 < _ALIGN or len(pay0) < _ALIGN:
        return _bad_gap()
    new = bytes([pay0[-4] ^ 0xFF]) + pay0[-3:] + pay1
    frags[1] = (off1 - _ALIGN, new)
    return {"fragments": frags, "span": kw["span"]}


BAD.update({
    "gap": _bad_gap,
    "align": _bad_align,
    "over": _bad_over,
    "empty": _bad_empty,
    "len": _bad_len,
    "span": _bad_span,
    "conflict": _bad_conflict,
})

NAMES = ["a", "b", "c"]

BUDGET = {"case": "big", "peak": 4096, "seconds": 1.50}
