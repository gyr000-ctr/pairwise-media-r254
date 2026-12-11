# -*- coding: utf-8 -*-
"""行为验收：与只读参照一致、非法输入被拒、资源与吞吐。"""
import base64
import json
import sys
import time
import tracemalloc

import cases
import core

# -*- coding: utf-8 -*-
import base64


def _canon(x):
    """把任意返回值折叠成可比较的 JSON 结构。"""
    if isinstance(x, (bytes, bytearray, memoryview)):
        return {"b": base64.b64encode(bytes(x)).decode("ascii")}
    if isinstance(x, dict):
        return {"d": [[str(k), _canon(v)] for k, v in sorted(x.items())]}
    if isinstance(x, (list, tuple)):
        return {"l": [_canon(v) for v in x]}
    if isinstance(x, float):
        return {"f": repr(x)}
    if isinstance(x, int):
        return {"i": int(x)}
    return {"s": str(x)}


_GOLD = json.loads(base64.b64decode("eyJhIjp7ImQiOltbImNvdW50Iix7ImkiOjY1NTM2fV0sWyJtYXgiLHsiaSI6OTk5OTczfV0sWyJtaW4iLHsiaSI6LTk5OTk5OX1dLFsidG90YWwiLHsiaSI6MzkyNzg3NjY5fV1dfSwiYiI6eyJkIjpbWyJjb3VudCIseyJpIjo0MDk2MH1dLFsibWF4Iix7ImkiOjk5OTk4M31dLFsibWluIix7ImkiOi05OTk5OTR9XSxbInRvdGFsIix7ImkiOjIxMzcxMDI3fV1dfSwiYyI6eyJkIjpbWyJjb3VudCIseyJpIjo4MTkyfV0sWyJtYXgiLHsiaSI6OTk5NzkzfV0sWyJtaW4iLHsiaSI6LTk5ODkyNH1dLFsidG90YWwiLHsiaSI6LTEwODkyOTkxfV1dfX0=").decode("utf-8"))
_ENTRY = getattr(core, "sum_fragments")


def _call(kwargs):
    return _ENTRY(**kwargs)


def main():
    bad = []
    nvar = 0
    for name in cases.NAMES:
        want = _GOLD[name]
        if _canon(_call(cases.build(name))) != want:
            bad.append("case:" + name)
        for i, var in enumerate(cases.variants(name)):
            nvar += 1
            if _canon(_call(var)) != want:
                bad.append("var:%s:%d" % (name, i))
    for name in sorted(cases.BAD):
        try:
            _call(cases.BAD[name]())
        except ValueError:
            pass
        except Exception as exc:            # noqa: BLE001
            bad.append("raised:%s:%s" % (name, type(exc).__name__))
        else:
            bad.append("accepted:" + name)
    first = cases.NAMES[0]
    if _canon(_call(cases.build(first))) != _GOLD[first]:
        bad.append("after-reject")
    budget = cases.BUDGET
    kwargs = cases.build(budget["case"])
    tracemalloc.start()
    _call(kwargs)
    tracemalloc.stop()
    tracemalloc.start()
    tracemalloc.reset_peak()
    t0 = time.perf_counter()
    _call(kwargs)
    dt = time.perf_counter() - t0
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    if peak > budget["peak"]:
        bad.append("peak:%d>%d" % (peak, budget["peak"]))
    if dt > budget["seconds"]:
        bad.append("slow:%.3f>%.3f" % (dt, budget["seconds"]))
    if bad:
        print("FAIL " + " ".join(bad[:8]))
        sys.exit(1)
    print("OK cases=%d vars=%d bad=%d peak=%dB %.3fs" % (len(cases.NAMES), nvar, len(cases.BAD), peak, dt))


if __name__ == "__main__":
    main()
