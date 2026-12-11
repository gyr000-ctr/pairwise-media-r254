# -*- coding: utf-8 -*-
"""种子语料：uint16 采样流。"""
import array
import random

FRACTIONS = [0.25, 0.5, 0.9, 0.99]
BAD = {}


def _pack(values):
    return array.array("H", values).tobytes()


def _uniform(seed, n):
    rnd = random.Random(seed)
    return [rnd.randrange(65536) for _ in range(n)]


def _trimix(seed, n):
    rnd = random.Random(seed)
    out = []
    for _ in range(n):
        w = rnd.randrange(4)
        if w == 0:
            out.append(rnd.randrange(0, 21845))
        elif w == 3:
            out.append(rnd.randrange(43691, 65536))
        else:
            out.append(rnd.randrange(21845, 43691))
    return out


def _tri(seed, n):
    rnd = random.Random(seed)
    return [(rnd.randrange(65536) + rnd.randrange(65536)) // 2 for _ in range(n)]


_GEN = {"u": _uniform, "p": _trimix, "t": _tri}
_SPEC = {
    "u": (707, 60000, 512),
    "p": (808, 60000, 1024),
    "t": (909, 60000, 2048),
    "big": (1001, 300000, 65536),
}


def _cut(buf, cut):
    return [buf[i:i + cut] for i in range(0, len(buf), cut)]


def _values(name):
    seed, n, _ = _SPEC[name]
    gen = _GEN.get(name, _uniform)
    return gen(seed, n)


def build(name):
    seed, n, cut = _SPEC[name]
    return {"chunks": _cut(_pack(_values(name)), cut), "fractions": FRACTIONS}


def samples(name):
    return _values(name)


def variants(name):
    buf = _pack(_values(name))
    out = []
    for k in (2, 130, 1021):
        out.append({"chunks": [buf[i:i + k] for i in range(0, len(buf), k)],
                    "fractions": FRACTIONS})
    return out


def _bad_odd():
    return {"chunks": [b"\x01\x02\x03"], "fractions": FRACTIONS}


def _bad_empty():
    return {"chunks": [], "fractions": FRACTIONS}


def _bad_zero():
    return {"chunks": [b"\x00\x00"], "fractions": [0.0, 0.5]}


def _bad_one():
    return {"chunks": [b"\x00\x00"], "fractions": [0.5, 1.0]}


def _bad_order():
    return {"chunks": [b"\x00\x00"], "fractions": [0.9, 0.5]}


def _bad_none():
    return {"chunks": [b"\x00\x00"], "fractions": []}


BAD.update({
    "odd": _bad_odd,
    "empty": _bad_empty,
    "zero": _bad_zero,
    "one": _bad_one,
    "order": _bad_order,
    "none": _bad_none,
})

NAMES = ["u", "p", "t"]

BUDGET = {"case": "big", "peak": 16384, "seconds": 3.50}
