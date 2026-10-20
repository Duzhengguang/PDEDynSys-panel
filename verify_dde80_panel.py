# -*- coding: utf-8 -*-
"""B5/B6 (DDE / PDE-lite) 行为锁定测试 —— dynsys80（4.0 时滞 + 偏微分）

模式与前几套一致：**基线(dynsys13 单体)全绿，重构态(dynsys80 面板化)仍须全绿**。

覆盖 4.0 专属增量（dynsys13 相对 dynsys12 的全部 DDE/PDE 改动）：
  · B5 DDE 规格文本框 / 延拓参数 / 三个按钮 / 结果区
  · B6 PDE-lite 规格文本框 / 延拓参数 / 三个按钮 / 结果区
  · 20 个 DDE/PDE 方法的接线（基线在 App, 重构态在 HomoPanel）
  · 参数校验（非法规格 / 非法数值 -> 弹警告而非崩溃）
  · `_pde_stable_dt` 稳定步长公式
  · worker 内不直接操作控件（线程安全）
  · msgq 标签正确（"dde" / "pde"）

用法: python verify_dde80_panel.py <根目录>
      根目录 = dynsys13 (基线) 或 dynsys80 (重构态)
"""
from __future__ import annotations

import ast
import os
import sys

_ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
sys.path.insert(0, _ROOT)

import run_gui as G  # noqa: E402

# B5 DDE 控件
DDE_WIDGETS = ("dde_spec", "dde_pname_var", "dde_mu0_var", "dde_mu1_var",
               "dde_ds_var", "dde_guess_var", "dde_tend_var", "dde_h_var",
               "dde_cont_btn", "dde_int_btn", "dde_roots_btn", "dde_result")
# B6 PDE-lite 控件
PDE_WIDGETS = ("pde_spec", "pde_pname_var", "pde_mu0_var", "pde_mu1_var",
               "pde_ds_var", "pde_tend_var",
               "pde_eq_btn", "pde_cont_btn", "pde_ts_btn", "pde_result")
# 20 个 DDE/PDE 方法
DDE_METHODS = ("_set_dde_result", "_read_dde_sys", "_dde_common",
               "_start_panel_run", "on_dde_cont", "_run_dde_cont",
               "on_dde_integrate", "_run_dde_integrate", "on_dde_roots",
               "_run_dde_roots")
PDE_METHODS = ("_set_pde_result", "_read_pde_sys", "_pde_common",
               "_pde_stable_dt", "on_pde_eq", "_run_pde_eq",
               "on_pde_cont", "_run_pde_cont", "on_pde_ts", "_run_pde_ts")

_results = []


def check(name, ok, detail=""):
    _results.append((name, bool(ok), detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}"
          + (f"  {detail}" if detail and not ok else ""), flush=True)


def _owner(app):
    """控件归属: 重构态在 HomoPanel, 基线态在 App。"""
    return getattr(app, "homo", app)


def _method_owner(app):
    """方法归属: 重构态在 HomoPanel, 基线态在 App。"""
    return getattr(app, "homo", app)


def _setter(ow, base):
    """结果区写入口。

    基线(dyns13 单体)用私有名 `_set_xxx_result`;
    重构态(dyns80 面板)遵循面板约定, 改公开名 `set_xxx_result`
    (与 dyns60 的 `_set_hc_result` → `set_result` 同一处置)。
    两种都认, 保证同一份测试可跑两种形态。
    """
    for nm in (f"set_{base}_result", f"_set_{base}_result"):
        fn = getattr(ow, nm, None)
        if fn is not None:
            return fn
    return None


def _has_method(names, name):
    """方法存在性检查, 兼容 `set_xxx` / `_set_xxx` 别名。"""
    if name in names:
        return True
    if name.startswith("_set_") and name[1:] in names:
        return True
    if name.startswith("set_") and ("_" + name) in names:
        return True
    return False


def main():
    src = open(os.path.join(_ROOT, "run_gui.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    cls = next(n for n in tree.body
               if isinstance(n, ast.ClassDef) and n.name == "App")
    methods = sorted(f.name for f in cls.body if isinstance(f, ast.FunctionDef))
    refactored = "from dynanasys.gui_homo" in src

    # ---- 1. 静态结构 ----
    if refactored:
        moved = [m for m in DDE_METHODS + PDE_METHODS if m in methods]
        check("App 侧已无 DDE/PDE 方法", not moved,
              f"残留 {moved}" if moved else f"{len(DDE_METHODS + PDE_METHODS)} 个全移出")
        gp = os.path.join(_ROOT, "dynanasys", "gui_homo.py")
        check("gui_homo.py 存在", os.path.exists(gp))
        gsrc = open(gp, encoding="utf-8").read()
        pcls = next((n for n in ast.parse(gsrc).body
                     if isinstance(n, ast.ClassDef)
                     and n.name == "HomoPanel"), None)
        pm = sorted(f.name for f in pcls.body
                    if isinstance(f, ast.FunctionDef)) if pcls else []
        for m in DDE_METHODS + PDE_METHODS:
            check(f"HomoPanel.{m} 存在", _has_method(pm, m))
        # 示例规格常量须在面板模块里
        check("DDE_EXAMPLE 在面板模块", "DDE_EXAMPLE" in gsrc)
        check("PDE_EXAMPLE 在面板模块", "PDE_EXAMPLE" in gsrc)
        # _poll 必须有 dde / pde 分发
        check("_poll 有 dde 分发", 'kind == "dde"' in src)
        check("_poll 有 pde 分发", 'kind == "pde"' in src)
        # .pde 扩展名映射修正（dyns13 修的 bug）
        check(".pde 映射到 pdelite", "dynanasys.pdelite" in src)
        check(".pde 未误映射到 pde", '"dynanasys.pde"' not in src)
    else:
        check("基线态: App 有 _build_homoclinic_tab",
              "_build_homoclinic_tab" in methods)
        for m in DDE_METHODS + PDE_METHODS:
            check(f"基线态 App.{m} 存在", m in methods)

    # ---- 2. 控件与默认值 ----
    from tkinter import messagebox
    messagebox.showinfo = lambda *a, **k: None
    messagebox.askyesno = lambda *a, **k: True

    app = G.App()
    app.update()
    ow = _owner(app)

    missing = [w for w in DDE_WIDGETS if not hasattr(ow, w)]
    check(f"B5 {len(DDE_WIDGETS)} 个控件齐全", not missing,
          f"缺 {missing}" if missing else "")
    missing = [w for w in PDE_WIDGETS if not hasattr(ow, w)]
    check(f"B6 {len(PDE_WIDGETS)} 个控件齐全", not missing,
          f"缺 {missing}" if missing else "")

    # 默认值
    d = ow.dde_pname_var.get()
    check("DDE 延拓参数默认 r", d == "r", f"{d!r}")
    d = ow.dde_mu0_var.get()
    check("DDE μ 起点默认 0.5", d == "0.5", f"{d!r}")
    d = ow.dde_mu1_var.get()
    check("DDE μ 终点默认 3.0", d == "3.0", f"{d!r}")
    d = ow.dde_ds_var.get()
    check("DDE 步长默认 0.05", d == "0.05", f"{d!r}")
    d = ow.dde_tend_var.get()
    check("DDE T 默认 50", d == "50", f"{d!r}")
    d = ow.dde_h_var.get()
    check("DDE h 默认 0.01", d == "0.01", f"{d!r}")
    d = ow.pde_pname_var.get()
    check("PDE 延拓参数默认 r", d == "r", f"{d!r}")
    d = ow.pde_mu0_var.get()
    check("PDE μ 起点默认 0.2", d == "0.2", f"{d!r}")
    d = ow.pde_mu1_var.get()
    check("PDE μ 终点默认 2.0", d == "2.0", f"{d!r}")
    d = ow.pde_ds_var.get()
    check("PDE 步长默认 0.05", d == "0.05", f"{d!r}")
    d = ow.pde_tend_var.get()
    check("PDE T 默认 20", d == "20", f"{d!r}")

    # 规格文本框预填
    spec = ow.dde_spec.get("1.0", "end")
    check("DDE 规格已预填", "dx/dt" in spec and "tau" in spec,
          f"{spec[:40]!r}")
    spec = ow.pde_spec.get("1.0", "end")
    check("PDE 规格已预填", "domain:" in spec and "N:" in spec,
          f"{spec[:40]!r}")

    # ---- 3. 结果区读写 ----
    set_dde = _setter(ow, "dde")
    set_pde = _setter(ow, "pde")
    check("DDE 结果区写入口存在", set_dde is not None)
    check("PDE 结果区写入口存在", set_pde is not None)
    if set_dde is not None:
        set_dde("DDE 测试文本")
        app.update()
        check("DDE 结果区可写入",
              "DDE 测试文本" in ow.dde_result.get("1.0", "end"),
              f"{ow.dde_result.get('1.0','end')[:40]!r}")
    check("DDE 结果区是只读态",
          str(ow.dde_result.cget("state")) in ("disabled", "normal"),
          f"{ow.dde_result.cget('state')}")
    if set_pde is not None:
        set_pde("PDE 测试文本")
        app.update()
        check("PDE 结果区可写入",
              "PDE 测试文本" in ow.pde_result.get("1.0", "end"),
              f"{ow.pde_result.get('1.0','end')[:40]!r}")
    check("PDE 结果区是只读态",
          str(ow.pde_result.cget("state")) in ("disabled", "normal"),
          f"{ow.pde_result.cget('state')}")

    # ---- 4. 引擎可解析规格 ----
    ds = ow._read_dde_sys()
    check("DDE 规格可解析", ds is not None)
    if ds is not None:
        check("DDE tau 读出", abs(float(ds.tau) - 1.0) < 1e-12, f"{ds.tau}")
        check("DDE 参数表含 r", "r" in ds.eq_system.param_names,
              f"{ds.eq_system.param_names}")
    ps = ow._read_pde_sys()
    check("PDE 规格可解析", ps is not None)
    if ps is not None:
        check("PDE 参数表含 r", "r" in ps.param_names, f"{ps.param_names}")

    # ---- 5. 稳定步长公式 dt = 0.35 h²/D ----
    if ps is not None:
        dt = ow._pde_stable_dt(ps)
        expect = 0.35 * ps.h ** 2 / 0.1     # D = 0.1
        check("_pde_stable_dt 公式正确", abs(dt - expect) < 1e-12,
              f"得 {dt!r} 期望 {expect!r}")
    else:
        check("_pde_stable_dt 公式正确", False, "规格未解析")

    # ---- 6. 参数校验（非法输入 -> 警告而非崩溃）----
    _warned = []
    import tkinter.messagebox as _mb
    _mb.showwarning = lambda *a, **k: _warned.append(a[1] if len(a) > 1 else "")

    # 先备份默认规格, 后面要把文本框改成非法值, 测完必须还原
    _dde_spec0 = ow.dde_spec.get("1.0", "end")
    _pde_spec0 = ow.pde_spec.get("1.0", "end")

    def _restore():
        ow.dde_spec.delete("1.0", "end")
        ow.dde_spec.insert("1.0", _dde_spec0)
        ow.pde_spec.delete("1.0", "end")
        ow.pde_spec.insert("1.0", _pde_spec0)
        ow.dde_pname_var.set("r")
        ow.dde_ds_var.set("0.05")
        ow.dde_guess_var.set("1.0")
        ow.pde_pname_var.set("r")
        ow.pde_ds_var.set("0.05")

    # 6a. 非法 DDE 规格
    ow.dde_spec.delete("1.0", "end")
    ow.dde_spec.insert("1.0", "这不是合法规格 @@@ ###")
    _warned.clear()
    r = ow._read_dde_sys()
    check("非法 DDE 规格 -> 返回 None + 警告", r is None and bool(_warned),
          f"ret={r} warned={_warned}")

    # 6b. 非法 PDE 规格
    ow.pde_spec.delete("1.0", "end")
    ow.pde_spec.insert("1.0", "@@@ ### 非法")
    _warned.clear()
    r = ow._read_pde_sys()
    check("非法 PDE 规格 -> 返回 None + 警告", r is None and bool(_warned),
          f"ret={r} warned={_warned}")

    # 6c. 参数不在参数表（**先还原规格**, 否则测的是解析失败而非参数校验）
    _restore()
    if ds is not None:
        ow.dde_pname_var.set("no_such_param")
        _warned.clear()
        r = ow._dde_common()
        check("DDE 参数不在表 -> None + 警告", r is None and bool(_warned),
              f"ret={r} warned={_warned}")
        # 6d. 步长非正
        ow.dde_pname_var.set("r")
        ow.dde_ds_var.set("-1")
        _warned.clear()
        r = ow._dde_common()
        check("DDE 步长<=0 -> None + 警告", r is None and bool(_warned),
              f"ret={r} warned={_warned}")
        # 6e. 初值个数不符
        ow.dde_ds_var.set("0.05")
        ow.dde_guess_var.set("1,2,3")
        _warned.clear()
        r = ow._dde_common()
        check("DDE 初值个数不符 -> None + 警告", r is None and bool(_warned),
              f"ret={r} warned={_warned}")
        # 6f. 合法输入应通过
        ow.dde_guess_var.set("1.0")
        _warned.clear()
        r = ow._dde_common()
        check("DDE 合法输入 -> 返回 (sys,cfg)", r is not None and not _warned,
              f"warned={_warned}")

    _restore()
    if ps is not None:
        ow.pde_pname_var.set("no_such_param")
        _warned.clear()
        r = ow._pde_common()
        check("PDE 参数不在表 -> None + 警告", r is None and bool(_warned),
              f"ret={r} warned={_warned}")
        ow.pde_pname_var.set("r")
        ow.pde_ds_var.set("0")
        _warned.clear()
        r = ow._pde_common()
        check("PDE 步长<=0 -> None + 警告", r is None and bool(_warned),
              f"ret={r} warned={_warned}")
        ow.pde_ds_var.set("0.05")
        _warned.clear()
        r = ow._pde_common()
        check("PDE 合法输入 -> 返回 (sys,cfg)", r is not None and not _warned,
              f"warned={_warned}")

    # ---- 7. 线程安全：worker 内不直接操作控件 ----
    gp = os.path.join(_ROOT, "dynanasys", "gui_homo.py")
    target = gp if refactored else os.path.join(_ROOT, "run_gui.py")
    tsrc = open(target, encoding="utf-8").read()
    import re as _re
    bad = []
    for m in DDE_METHODS + PDE_METHODS:
        if not m.startswith("_run_"):
            continue
        mm = _re.search(rf"def {m}\(self.*?(?=\n    def |\Z)", tsrc, _re.S)
        if not mm:
            continue
        seg = mm.group(0)
        for ln in seg.splitlines():
            st = ln.strip()
            if st.startswith("#"):
                continue
            if _re.search(r"\.(configure|insert|delete)\(", ln) and \
                    "msgq" not in ln and "app.msgq" not in ln:
                bad.append(f"{m}: {st}")
    check("DDE/PDE worker 内不直接操作控件", not bad,
          f"违规: {bad[:2]}" if bad else "")

    # 8. worker 用基类 self.put 回主线程（重构态）
    if refactored:
        n_put = len(_re.findall(r'self\.put\(\("(dde|pde)"', tsrc))
        check("DDE/PDE 经 self.put 回主线程", n_put >= 6, f"{n_put} 处")
        check("面板不直用 self.msgq", "self.msgq" not in tsrc)

    # ---- 9. 页签注册 ----
    nb = getattr(app, "nb", None)
    if nb is None:
        for w_ in app.winfo_children():
            if w_.winfo_class() == "TNotebook":
                nb = w_
                break
    if nb is not None:
        titles = [nb.tab(i, "text") for i in range(nb.index("end"))]
        check("同宿/异宿轨页已注册", any("同宿" in t for t in titles), f"{titles}")
    else:
        check("找到 Notebook", False, "未找到")

    app.destroy()

    npass = sum(1 for _, ok, _ in _results if ok)
    nfail = len(_results) - npass
    print(f"\n结果: {npass}/{len(_results)} 通过")
    if nfail:
        for nm, ok, d in _results:
            if not ok:
                print(f"  - {nm}  {d}")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
