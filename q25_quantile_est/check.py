# -*- coding: utf-8 -*-
"""行为验收：分位数位次与只读参照一致、非法输入被拒、资源与吞吐。"""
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


_GOLD = json.loads(base64.b64decode("eyJwIjp7ImNvdW50Ijo2MDAwMCwiZXhhY3QiOlsyMTg3NSwzMjcwMiw1NjgwMiw2NDY3Ml0sInJhbmtzIjpbMTQ5OTksMjk5OTksNTM5OTksNTkzOTldLCJ2bWF4Ijo2NTUzNSwidm1pbiI6MH0sInQiOnsiY291bnQiOjYwMDAwLCJleGFjdCI6WzIzMDI0LDMyNzc4LDUwODIzLDYwOTI4XSwicmFua3MiOlsxNDk5OSwyOTk5OSw1Mzk5OSw1OTM5OV0sInZtYXgiOjY1MzE0LCJ2bWluIjo1OH0sInUiOnsiY291bnQiOjYwMDAwLCJleGFjdCI6WzE2NTAxLDMyOTM3LDU4OTQyLDY0ODk2XSwicmFua3MiOlsxNDk5OSwyOTk5OSw1Mzk5OSw1OTM5OV0sInZtYXgiOjY1NTM1LCJ2bWluIjowfX0=").decode("utf-8"))
_ENTRY = core.quantile_estimates


def _check_case(name, want, bad):
    got = _ENTRY(**cases.build(name))
    if int(got.get("count", -1)) != want["count"]:
        bad.append("count:" + name)
    if int(got.get("vmin", -1)) != want["vmin"] or int(got.get("vmax", -1)) != want["vmax"]:
        bad.append("range:" + name)
    vals = [int(v) for v in got.get("values", [])]
    if len(vals) != len(want["ranks"]):
        bad.append("len:" + name)
        return vals
    if any(vals[i] > vals[i + 1] for i in range(len(vals) - 1)):
        bad.append("mono:" + name)
    flat = cases.samples(name)
    limit = want["count"] // 100
    for i, rank in enumerate(want["ranks"]):
        pos = 0
        for x in flat:
            if x < vals[i]:
                pos += 1
        if abs(pos - rank) > limit:
            bad.append("rank:%s:%d" % (name, i))
    for i, var in enumerate(cases.variants(name)):
        other = [int(v) for v in _ENTRY(**var).get("values", [])]
        if other != vals:
            bad.append("var:%s:%d" % (name, i))
    return vals


def main():
    bad = []
    for name in cases.NAMES:
        _check_case(name, _GOLD[name], bad)
    for name in sorted(cases.BAD):
        try:
            _ENTRY(**cases.BAD[name]())
        except ValueError:
            pass
        except Exception as exc:            # noqa: BLE001
            bad.append("raised:%s:%s" % (name, type(exc).__name__))
        else:
            bad.append("accepted:" + name)
    _check_case(cases.NAMES[0], _GOLD[cases.NAMES[0]], bad)
    budget = cases.BUDGET
    kwargs = cases.build(budget["case"])
    tracemalloc.start()
    _ENTRY(**kwargs)
    tracemalloc.stop()
    tracemalloc.start()
    tracemalloc.reset_peak()
    t0 = time.perf_counter()
    _ENTRY(**kwargs)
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
    print("OK cases=%d bad=%d peak=%dB %.3fs" % (len(cases.NAMES), len(cases.BAD), peak, dt))


if __name__ == "__main__":
    main()
