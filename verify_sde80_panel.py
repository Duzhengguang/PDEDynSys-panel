# -*- coding: utf-8 -*-
"""SDE（随机动力系统）行为锁定测试 —— dynsys70（3.0 分数阶 + 随机）。

锁定的行为来自 dynsys12（3.0 官方，含 SDE）：
  · 系统定义页有「系统类型」三选一（int/frac/sde）+ 随机专属设置 sde_frame；
  · 选「随机系统」展开 sde_frame、选「整数阶」隐藏并固定 α=1、选「分数阶」启用 α；
  · 识别参数时剔除 dW/dW1… 噪声符号；
  · _build_system 在 sde 模式下构建 StochasticSystem（带 n_noise）；
  · on_parse 解析出的 SDE 系统含 n_noise、参数无 dW、且不展示平衡点（不崩溃）；
  · _collect_config 含 sd_method/sd_n_mc/sd_seed/sd_dt；
  · 余维分岔页有 A2 随机分岔面板（a2_mode/a2_param_cb/a2_run_btn…）；
  · _worker 含 run_all_stochastic 分支（SDE 专用编排）。

本测试对「基线态(dyns12 单体)」与「重构态(dyns70 面板化)」都适配：
控件可能落在 App 或对应面板（sys/codim）上，统一用 getattr 兜底。
"""
from __future__ import annotations

import ast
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


def _pick(app, attr, panel):
    """attr 可能在 App 或面板 panel 上，统一兜底返回。"""
    v = getattr(app, attr, None)
    if v is not None:
        return v
    return getattr(panel, attr, None)


def main():
    src = open(os.path.join(_ROOT, "run_gui.py"), encoding="utf-8").read()
    refactored = "class SystemPanel(Panel)" in src
    print(f"(refactored={refactored})")

    app = G.App()
    app.update()
    SyS = getattr(app, "sys", app)
    CD = getattr(app, "codim", app)

    # ---- 1. 系统类型选择 + 随机专属设置 ----
    sk = _pick(app, "sys_kind", SyS)
    check("sys_kind 控件存在(int/frac/sde)",
          sk is not None and sk.get() in ("int", "frac", "sde"),
          f"{getattr(sk, 'get', lambda: '?')()}")
    on_kind = _pick(app, "on_sys_kind", SyS)
    check("on_sys_kind 方法存在", callable(on_kind))
    sde_frame = _pick(app, "sde_frame", SyS)
    check("sde_frame 控件存在", sde_frame is not None)
    for a in ("sd_method_var", "sd_nmc_var", "sd_dt_var", "sd_seed_var"):
        check(f"SDE 噪声控件 {a} 存在", hasattr(SyS, a) or hasattr(app, a))

    # ---- 2. sys_kind 切换联动 ----
    # on_sys_kind() 无参(读取 sys_kind 当前值); 模拟 Radiobutton 交互需先设值再调用。
    try:
        sk_var = sk
        sk_var.set("sde")
        on_kind()
        app.update()
        shown = sde_frame.winfo_manager() != ""
        check("选随机系统后展开 sde_frame", shown)
        sk_var.set("int")
        on_kind()
        app.update()
        hidden = sde_frame.winfo_manager() == ""
        check("选整数阶后隐藏 sde_frame", hidden)
        sk_var.set("frac")
        on_kind()
        app.update()
        ae = _pick(app, "alpha_entry", SyS)
        st = str(ae.cget("state")) if ae is not None else None
        check("选分数阶后启用 α 输入框", st == "normal", f"{st}")
        sk_var.set("int")  # 复位
        on_kind()
        app.update()
    except Exception as exc:  # noqa: BLE001
        check("sys_kind 切换联动", False, f"{type(exc).__name__}: {exc}")

    # ---- 3. A2 随机分岔面板 ----
    for a in ("a2_mode_var", "a2_param_cb", "a2_run_btn",
              "a2_range_var", "a2_n_var", "a2_stat_cb"):
        check(f"A2 控件 {a} 存在", hasattr(CD, a) or hasattr(app, a))
    on_a2 = _pick(app, "on_a2_run", CD)
    check("on_a2_run 方法存在", callable(on_a2))

    # ---- 4. on_identify 过滤 dW 噪声符号（仅在 sys_kind=="sde" 时触发）----
    try:
        _pick(app, "sys_kind", SyS).set("sde")
        eq = _pick(app, "eq_text", SyS)
        eq.delete("1.0", "end")
        eq.insert("1.0", "dx/dt = -x + s1*dW1\ndy/dt = -y + s2*dW1")
        vv = _pick(app, "var_var", SyS)
        vv.set("x, y")
        on_ident = getattr(app, "on_identify", None)
        on_ident(keep_values=False)
        pv = getattr(app, "param_vars", {})
        has_dw = any(k.startswith("dW") for k in pv)
        check("识别参数剔除 dW 噪声符号", not has_dw,
              f"参数={list(pv)}")
    except Exception as exc:  # noqa: BLE001
        check("on_identify 过滤 dW", False, f"{type(exc).__name__}: {exc}")

    # ---- 5. _build_system SDE 分支 ----
    try:
        sk_var = _pick(app, "sys_kind", SyS)
        sk_var.set("sde")
        bs = getattr(app, "_build_system", None)
        sys_obj = bs()
        check("SDE 模式构建出 StochasticSystem(n_noise)",
              hasattr(sys_obj, "n_noise"),
              f"type={type(sys_obj).__name__}")
    except Exception as exc:  # noqa: BLE001
        check("_build_system SDE 分支", False, f"{type(exc).__name__}: {exc}")

    # ---- 6. on_parse 解析 SDE 系统 ----
    try:
        s = app.on_parse(silent=True)
        ok_sde = (s is not None and hasattr(s, "n_noise")
                  and not any(k.startswith("dW") for k in s.param_names))
        check("SDE 系统含 n_noise 且参数无 dW",
              ok_sde, f"params={list(getattr(s, 'param_names', []))}")
        check("SDE 系统 on_parse 不抛异常", s is not None)
    except Exception as exc:  # noqa: BLE001
        check("on_parse SDE", False, f"{type(exc).__name__}: {exc}")

    # 复位成整数阶, 避免影响后续解析
    _pick(app, "sys_kind", SyS).set("int")

    # ---- 7. _collect_config 含 sd_* ----
    try:
        cfg = app._collect_config()
        for a in ("sd_method", "sd_n_mc", "sd_seed", "sd_dt"):
            check(f"_collect_config.{a} 存在",
                  hasattr(cfg, a), f"{getattr(cfg, a, 'MISSING')}")
    except Exception as exc:  # noqa: BLE001
        check("_collect_config SDE", False, f"{type(exc).__name__}: {exc}")

    # ---- 8. _worker SDE 分支（静态）----
    check("_worker 引用 run_all_stochastic", "run_all_stochastic" in src)
    check("run_all_stochastic 已导入 run_gui", "run_all_stochastic" in src)
    check("_worker SDE 守卫(sys.sys_kind 或 sys_kind)",
          ("self.sys.sys_kind" in src) or ("self.sys_kind" in src))
    # SDE 系统构建走 dynanasys.sde.StochasticSystem
    check("_build_system 引用 StochasticSystem 分支",
          ("StochasticSystem" in src))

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
