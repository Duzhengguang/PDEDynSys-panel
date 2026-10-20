# -*- coding: utf-8 -*-
"""SDE 运行时核对（dyns70 · 3.0 分数阶 + 随机）。

直接驱动面板所调用的引擎函数，验证两条全新代码路径真实跑通：
  · 载入 SDE 预设 -> 自动切到 sde 模式；
  · run_all_stochastic 出图 + 报告非空（即 _worker 的 SDE 分支所调引擎）；
  · A2 D-bifurcation 经 msgq 回传结果（即 codim._run_a2 所调 sbifur 引擎）。

与 dyns60 的 bif_runtime_check / basic_runtime_check 同构：用引擎真算，
而非仅查控件。
"""
from __future__ import annotations

import os
import sys

_ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
sys.path.insert(0, _ROOT)

import numpy as np  # noqa: E402

import run_gui as G  # noqa: E402

_results = []


def check(name, ok, detail=""):
    _results.append((name, bool(ok), detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}"
          + (f"  {detail}" if detail and not ok else ""), flush=True)


def main():
    app = G.App()
    app.update()

    # ---- 1. 载入 SDE 预设 -> 自动切到 sde ----
    try:
        app.load_preset("随机广义Sprott-C(加性噪声)")
        app.update()
        sk = app.sys.sys_kind.get()
        s = app.on_parse(silent=True)
        check("载入SDE预设后系统类型=sde", sk == "sde", f"{sk}")
        check("SDE预设解析出 n_noise 系统", hasattr(s, "n_noise"),
              f"type={type(s).__name__}")
        check("SDE预设参数无 dW",
              not any(k.startswith("dW") for k in s.param_names),
              f"{list(s.param_names)}")
    except Exception as exc:  # noqa: BLE001
        check("载入SDE预设", False, f"{type(exc).__name__}: {exc}")

    # ---- 2. run_all_stochastic 实际跑通（即 _worker 的 SDE 分支）----
    try:
        # 减小数目以加速核对
        app.sys.sd_nmc_var.set("5")
        cfg = app._collect_config()
        figs, report, saved = G.run_all_stochastic(
            app.system, cfg, token=None, log=lambda *a, **k: None)
        check("run_all_stochastic 出图非空", len(figs) > 0,
              f"figs={len(figs)}")
        check("run_all_stochastic 报告非空", len(report) > 0,
              f"lines={len(report)}")
    except Exception as exc:  # noqa: BLE001
        check("run_all_stochastic 运行", False, f"{type(exc).__name__}: {exc}")

    # ---- 3. A2 D-bifurcation 实际跑通（即 codim._run_a2）----
    try:
        system = app.system
        pname = system.param_names[0] if system.param_names else "a"
        cfg = {"mode": "D", "param": pname, "lo": 0.0, "hi": 6.0,
               "ic": [0.0] * system.dim, "n_scan": 12,
               "t_trans": 50.0, "t_win": 200.0, "dt": 0.02}
        app.codim._run_a2(system, cfg)
        q = getattr(app.msgq, "queue", [])
        codim_msgs = [m for m in q if m[0] == "codim"]
        check("A2 D-bifurcation 经 msgq 回传结果",
              len(codim_msgs) > 0 and len(codim_msgs[-1][1]) > 0,
              f"codim消息={len(codim_msgs)}")
    except Exception as exc:  # noqa: BLE001
        check("A2 D-bifurcation 运行", False, f"{type(exc).__name__}: {exc}")

    app.destroy()

    npass = sum(1 for _, ok, _ in _results if ok)
    nfail = len(_results) - npass
    print(f"\n结果: {npass}/{len(_results)} 通过")
    if nfail:
        print("FAIL 项:")
        for nm, ok, d in _results:
            if not ok:
                print(f"  - {nm}  {d}")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
