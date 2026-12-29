#!/usr/bin/env python3
"""Print the indices of GPUs that look idle, for choosing CUDA_VISIBLE_DEVICES.

A GPU counts as free when, in every one of N samples, its memory in use is below --max-mem-mib and its
utilisation is below --max-util. This only reads nvidia-smi. It cannot know about reservations, so when
another system owns a GPU gate (for example a job manager), ask that gate first and treat this as a second check.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time


def sample() -> dict[int, tuple[int, int]]:
    out = subprocess.run(["nvidia-smi", "--query-gpu=index,memory.used,utilization.gpu",
                          "--format=csv,noheader,nounits"], capture_output=True, text=True, check=True).stdout
    rows = {}
    for line in out.strip().splitlines():
        i, mem, util = (int(x.strip()) for x in line.split(","))
        rows[i] = (mem, util)
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=5)
    ap.add_argument("--interval", type=float, default=2.0)
    ap.add_argument("--max-mem-mib", type=int, default=1500)
    ap.add_argument("--max-util", type=int, default=5)
    a = ap.parse_args()
    free = None
    for k in range(a.samples):
        snap = sample()
        ok = {i for i, (mem, util) in snap.items() if mem < a.max_mem_mib and util < a.max_util}
        free = ok if free is None else free & ok
        if k + 1 < a.samples:
            time.sleep(a.interval)
    print(",".join(str(i) for i in sorted(free or [])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
