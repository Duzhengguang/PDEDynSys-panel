# -*- coding: utf-8 -*-
"""DDE / PDE-lite 运行时核对（dynsys80 · 4.0 时滞 + 偏微分）

直接驱动面板所调用的引擎函数，验证 4.0 专属的两条新代码路径真实跑通：
  · B5 DDE：规格解析 → 平衡点延拓 / 时滞积分 / 特征根与稳定性；
  · B6 PDE-lite：规格解析 → 平衡点 / 平凡分支延拓 / 时间序列 + 剖面图。

与 dyns70 的 sde_runtime_check 同构：**用引擎真算**，而非仅查控件。

用法: python dde_runtime_check.py <根目录>
      根目录 = dynsys13 (基线) 或 dynsys80 (重构态)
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


def _owner(app):
    """控件与方法归属: 重构态在 HomoPanel, 基线态在 App。"""
    return getattr(app, "homo", app)


def _drain(msgq, tag):
    """取出并清空指定标签的消息。"""
    out = []
    q = getattr(msgq, "queue", [])
    while q:
        m = q.popleft()
        if m and m[0] == tag:
            out.append(m)
    return out


def main():
    app = G.App()
    app.update()
    ow = _owner(app)

    # worker 里 `should_stop` 读 `self.token.cancelled`。
    # 真实流程由 `_start_panel_run` 建 token, 这里直调 worker 需自行建一个。
    from dynanasys.engine import CancelToken
    app.token = CancelToken()

    # ---- 1. B5 DDE 规格解析 ----
    try:
        ds = ow._read_dde_sys()
        check("DDE 规格解析成功", ds is not None)
        if ds is None:
            return 1
        check("DDE tau = 1.0", abs(float(ds.tau) - 1.0) < 1e-12,
              f"{ds.tau}")
        check("DDE 维数 1", ds.dim == 1, f"dim={ds.dim}")
    except Exception as exc:  # noqa: BLE001
        check("DDE 规格解析", False, f"{type(exc).__name__}: {exc}")
        return 1

    # ---- 2. B5 DDE 平衡点延拓（on_dde_cont 所调 continue_dde）----
    try:
        got = ow._dde_common()
        check("DDE 共用输入校验通过", got is not None)
        sys_dde, cfg = got
        ow._run_dde_cont(sys_dde, cfg)
        msgs = _drain(app.msgq, "dde")
        check("DDE 延拓经 msgq 回传", len(msgs) > 0, f"消息数={len(msgs)}")
        if msgs:
            txt = msgs[-1][2]
            check("DDE 延拓报告非空", len(txt) > 0, f"len={len(txt)}")
            check("DDE 延拓报告无错误", "[错误]" not in txt,
                  txt[:120])
            check("DDE 延拓报告含折点/分支点信息",
                  ("折点" in txt or "分支点" in txt or "Hopf" in txt
                   or "特征根" in txt or "μ" in txt or "mu" in txt),
                  txt[:120])
    except Exception as exc:  # noqa: BLE001
        check("DDE 延拓运行", False, f"{type(exc).__name__}: {exc}")

    # ---- 3. B5 DDE 时滞积分（on_dde_integrate 所调 integrate + dde_figures）----
    try:
        ow.dde_tend_var.set("10")
        ow.dde_h_var.set("0.01")
        sys_dde = ow._read_dde_sys()
        h = min(0.01, sys_dde.tau / 10.0)
        cfg = {"t_end": 10.0, "h": h, "x0": [0.5]}
        ow._run_dde_integrate(sys_dde, cfg)
        msgs = _drain(app.msgq, "dde")
        check("DDE 积分经 msgq 回传", len(msgs) > 0, f"消息数={len(msgs)}")
        if msgs:
            _, figs, txt = msgs[-1]
            check("DDE 积分产出图件", len(figs) > 0, f"figs={len(figs)}")
            check("DDE 积分报告含 x(T)", "x(T)" in txt, txt[:120])
    except Exception as exc:  # noqa: BLE001
        check("DDE 积分运行", False, f"{type(exc).__name__}: {exc}")

    # ---- 4. B5 DDE 特征根与稳定性（on_dde_roots 所调 stability_report）----
    try:
        got = ow._dde_common()
        sys_dde, cfg = got
        ow._run_dde_roots(sys_dde, cfg)
        msgs = _drain(app.msgq, "dde")
        check("DDE 特征根经 msgq 回传", len(msgs) > 0, f"消息数={len(msgs)}")
        if msgs:
            txt = msgs[-1][2]
            check("DDE 特征根报告非空", len(txt) > 0, f"len={len(txt)}")
            check("DDE 特征根报告无错误", "[错误]" not in txt, txt[:120])
    except Exception as exc:  # noqa: BLE001
        check("DDE 特征根运行", False, f"{type(exc).__name__}: {exc}")

    # ---- 5. B6 PDE 规格解析 ----
    try:
        ps = ow._read_pde_sys()
        check("PDE 规格解析成功", ps is not None)
        if ps is None:
            return 1
        check("PDE 参数含 r", "r" in ps.param_names, f"{ps.param_names}")
        check("PDE 维数 = N * 变量数", ps.dim == ps.K * ps.n_vars,
              f"dim={ps.dim} K={ps.K} n={ps.n_vars}")
    except Exception as exc:  # noqa: BLE001
        check("PDE 规格解析", False, f"{type(exc).__name__}: {exc}")
        return 1

    # ---- 6. B6 PDE 平衡点 / 稳定性（on_pde_eq）----
    try:
        ow._run_pde_eq(ps)
        msgs = _drain(app.msgq, "pde")
        check("PDE 平衡点经 msgq 回传", len(msgs) > 0, f"消息数={len(msgs)}")
        if msgs:
            txt = msgs[-1][2]
            check("PDE 平衡点报告非空", len(txt) > 0, f"len={len(txt)}")
            check("PDE 平衡点报告无错误", "[错误]" not in txt, txt[:120])
    except Exception as exc:  # noqa: BLE001
        check("PDE 平衡点运行", False, f"{type(exc).__name__}: {exc}")

    # ---- 7. B6 PDE 平凡分支延拓（on_pde_cont 所调 continue_branch）----
    try:
        got = ow._pde_common()
        check("PDE 共用输入校验通过", got is not None)
        sys_pde, cfg = got
        cfg["guess"] = np.zeros(sys_pde.dim)
        ow._run_pde_cont(sys_pde, cfg)
        msgs = _drain(app.msgq, "pde")
        check("PDE 延拓经 msgq 回传", len(msgs) > 0, f"消息数={len(msgs)}")
        if msgs:
            txt = msgs[-1][2]
            check("PDE 延拓报告非空", len(txt) > 0, f"len={len(txt)}")
            check("PDE 延拓报告无错误", "[错误]" not in txt, txt[:120])
    except Exception as exc:  # noqa: BLE001
        check("PDE 延拓运行", False, f"{type(exc).__name__}: {exc}")

    # ---- 8. B6 PDE 时间序列（on_pde_ts 所调 simulate + figures）----
    try:
        ow.pde_tend_var.set("2")
        sys_pde = ow._read_pde_sys()
        dt = ow._pde_stable_dt(sys_pde)
        cfg = {"t_end": 2.0, "dt": dt}
        ow._run_pde_ts(sys_pde, cfg)
        msgs = _drain(app.msgq, "pde")
        check("PDE 时间序列经 msgq 回传", len(msgs) > 0, f"消息数={len(msgs)}")
        if msgs:
            _, figs, txt = msgs[-1]
            check("PDE 时间序列产出图件", len(figs) > 0, f"figs={len(figs)}")
            check("PDE 时间序列报告含剖面", "剖面" in txt, txt[:120])
    except Exception as exc:  # noqa: BLE001
        check("PDE 时间序列运行", False, f"{type(exc).__name__}: {exc}")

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
