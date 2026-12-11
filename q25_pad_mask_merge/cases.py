# -*- coding: utf-8 -*-
"""种子语料：带有效位的对齐块。"""
import random

BAD = {}


def _pack_bits(bits):
    out = bytearray((len(bits) + 7) // 8)
    for i, b in enumerate(bits):
        if b:
            out[i >> 3] |= 1 << (i & 7)
    return bytes(out)


def _full_bits(n):
    return _pack_bits([1] * n)


def _mk(seed, extent, k, dup=False, sizes=(8, 13, 16, 24, 33, 48, 64)):
    rnd = random.Random(seed)
    used = {}
    blocks = []
    tries = 0
    while len(blocks) < k and tries < k * 40:
        tries += 1
        n = rnd.choice(sizes)
        if extent < n + 2:
            n = extent
        if dup and blocks and rnd.randrange(9) == 0:
            off = blocks[rnd.randrange(len(blocks))][0]
        else:
            off = rnd.randrange(0, extent - n + 1)
            if off in used and not dup:
                continue
        used[off] = True
        payload = bytes(rnd.randrange(256) for _ in range(n))
        if rnd.randrange(10) < 6:
            mbits = _full_bits(n)
        else:
            bits = [rnd.randrange(2) for _ in range(n)]
            bits[rnd.randrange(n)] = 1
            mbits = _pack_bits(bits)
        blocks.append((off, payload, mbits))
    return blocks


_SMALL = (8, 13, 16, 24, 33, 48, 64)
_LARGE = (512, 1024, 2048, 4096, 6144, 8192)
_SPEC = {
    "m1": (1313, 4096, 400, False, _SMALL),
    "m2": (1414, 8192, 600, False, _SMALL),
    "m3": (1515, 2048, 240, True, _SMALL),
    "big": (1616, 32768, 200, False, _LARGE),
}


def build(name):
    seed, extent, k, dup, sizes = _SPEC[name]
    return {"blocks": _mk(seed, extent, k, dup, sizes), "extent": extent}


def variants(name):
    seed, extent, k, dup, sizes = _SPEC[name]
    blocks = _mk(seed, extent, k, dup, sizes)
    out = []
    for s in (5, 17, 29):
        order = {}
        groups = []
        for b in blocks:
            if b[0] in order:
                groups[order[b[0]]].append(b)
            else:
                order[b[0]] = len(groups)
                groups.append([b])
        random.Random(s).shuffle(groups)
        out.append({"blocks": [b for g in groups for b in g], "extent": extent})
    return out


def _bad_masklen():
    kw = build("m1")
    blocks = list(kw["blocks"])
    off, payload, mbits = blocks[0]
    blocks[0] = (off, payload, mbits[:-1])
    return {"blocks": blocks, "extent": kw["extent"]}


def _bad_tail():
    kw = build("m1")
    blocks = list(kw["blocks"])
    for i, (off, payload, mbits) in enumerate(blocks):
        if len(payload) % 8:
            bits = bytearray(mbits)
            bits[-1] |= 0x80
            blocks[i] = (off, payload, bytes(bits))
            break
    return {"blocks": blocks, "extent": kw["extent"]}


def _bad_over():
    kw = build("m1")
    blocks = list(kw["blocks"])
    off, payload, mbits = blocks[0]
    blocks[0] = (kw["extent"] - 4, payload + b"\x00" * 8, _full_bits(len(payload) + 8))
    return {"blocks": blocks, "extent": kw["extent"]}


def _bad_empty():
    kw = build("m1")
    blocks = list(kw["blocks"])
    off, payload, mbits = blocks[0]
    blocks.append((off, b"", b""))
    return {"blocks": blocks, "extent": kw["extent"]}


def _bad_neg():
    kw = build("m1")
    blocks = list(kw["blocks"])
    off, payload, mbits = blocks[0]
    blocks[0] = (-1, payload, mbits)
    return {"blocks": blocks, "extent": kw["extent"]}


def _bad_extent():
    kw = build("m1")
    return {"blocks": list(kw["blocks"]), "extent": 0}


BAD.update({
    "masklen": _bad_masklen,
    "tail": _bad_tail,
    "over": _bad_over,
    "empty": _bad_empty,
    "neg": _bad_neg,
    "extent": _bad_extent,
})

NAMES = ["m1", "m2", "m3"]

BUDGET = {"case": "big", "peak": 65536, "seconds": 3.00}
