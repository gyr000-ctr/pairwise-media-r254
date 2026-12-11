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


_GOLD = json.loads(base64.b64decode("eyJzMSI6eyJkIjpbWyJjb3VudCIseyJpIjo0MDB9XSxbImZvbGQiLHsiaSI6MTQwNDEzODM2MTM1NDU2MDc3OTZ9XSxbImtpbmRzIix7ImwiOlt7ImkiOjgyfSx7ImkiOjk2fSx7ImkiOjEwNH0seyJpIjoxMTh9XX1dLFsibGFzdF9zZXEiLHsiaSI6NDUyMX1dXX0sInMyIjp7ImQiOltbImNvdW50Iix7ImkiOjI1MH1dLFsiZm9sZCIseyJpIjoxNzg5MjQ2OTk5MzE3Mzc2MjgyNX1dLFsia2luZHMiLHsibCI6W3siaSI6NjJ9LHsiaSI6NjV9LHsiaSI6NjZ9LHsiaSI6NTd9XX1dLFsibGFzdF9zZXEiLHsiaSI6Mjg4N31dXX0sInMzIjp7ImQiOltbImNvdW50Iix7ImkiOjEyMH1dLFsiZm9sZCIseyJpIjoyMDI2OTY0ODU3NTUzNzk3ODEyfV0sWyJraW5kcyIseyJsIjpbeyJpIjoyOX0seyJpIjozMX0seyJpIjoyN30seyJpIjozM31dfV0sWyJsYXN0X3NlcSIseyJpIjo1MjA3fV1dfX0=").decode("utf-8"))
_ENTRY = getattr(core, "decode_stream")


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
