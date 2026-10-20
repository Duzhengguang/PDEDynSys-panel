# -*- coding: utf-8 -*-
"""同宿 / 异宿轨检测页面板 —— dynsys80（4.0 时滞 + 偏微分）

从 `run_gui.py` 搬出 3 个方法（130 行）+ 5 个控件。**代码逐行原样搬迁**。

本页是 80 里**最干净**的一页：
  · 不用 `_grid_row`（5 个控件全部直接创建）
  · 外部依赖只有 `on_homoclinic_run`（本页自己的回调）
  · 但**要跨线程**：worker 里算完经 msgq 回主线程更新结果区
    ⇒ 结果区与按钮由面板自己更新，`_poll` 只转发。

4.0 增量（B5 / B6，dynsys80 专属，代码逐行来自 dynsys13 4.0）：
  · B5 · DDE 时滞模块  —— 规格解析 / 方法步积分 / 特征根计数 / 平衡点延拓
  · B6 · PDE-lite 线法  —— 空间有限差分降维为大型 ODE, 复用积分 / 牛顿 / 延拓内核

B5 / B6 的控件与状态**全部归本页所有**（`dde_*` / `pde_*` 前缀），
只有进度条 / 按钮态 / 日志 / token 这类全局状态经 `self.app.*` 转发。

样式出口：无（本页不产图，只出文本报告；DDE 积分与 PDE 时序的图
由 worker 经 msgq 回传, 走宿主 `_append_cx_figs` 并入「分析结果」列表）。
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np

from dynanasys.engine import CancelToken
from dynanasys.gui_panel import Panel
from dynanasys.parser import EquationParseError


# B5/B6 面板的预填示例规格(dynsys80 4.0 专属)
DDE_EXAMPLE = """\
# 离散时滞 ODE 规格: ~ 表示时滞量, 全系统共用 tau 行
# 时滞 logistic: r > pi/(2*tau) 时非零平衡点经时滞 Hopf 失稳(这里 r=2 超临界)
dx/dt = r*x*(1 - x~)
tau = 1.0
r = 2.0
x(0) = 0.5
"""

PDE_EXAMPLE = """\
# PDE-lite 规格(线法): 空间有限差分降维为大型 ODE
# Fisher-KPP: r > D*|lambda_1| 时零解失稳, 出现非零稳态
domain: 0, 1
N: 40
bc: dirichlet
param: D = 0.1, r = 1.5
init: u = sin(pi*x)
eq: u_t = D*u_xx + r*u*(1-u)
"""


class HomoPanel(Panel):
    # 同宿 / 异宿轨检测

    tag = "homo"
    prefix = "hc_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

    def build(self, nb):
        """同宿 / 异宿轨检测页签 (Tier B)。

        B7（已实现）：沿不稳定流形外推 + 最小距离比判据, 检测同宿/异宿轨。
        B5（已实现, 4.0 专属）：DDE 时滞模块 —— 规格解析 / 特征根计数 /
            方法步积分 / 平衡点延拓 + 时滞 Hopf 定位。
        B6（已实现, 4.0 专属）：PDE-lite 线法 —— 空间有限差分降维,
            复用积分 / 牛顿 / 延拓内核。
        B8（已实现）：见「复杂性分析」页。
        """
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="同宿 / 异宿轨检测")

        ttk.Label(
            f,
            text="B7 同宿 / 异宿轨检测：先求系统全部不动点并分类, 对每个**鞍点**"
                 "沿不稳定流形方向外推多级 eps, 观察轨道是否流回鞍点附近。"
                 "判据 q = 轨道到鞍点的最小距离 / eps；存在 eps 使 q 显著小于 1 "
                 "即判为同宿轨（两端同一鞍点）或异宿轨（两端不同鞍点）。",
            foreground="#555", justify=tk.LEFT, wraplength=620
        ).pack(anchor=tk.W, pady=(0, 8))

        card = ttk.LabelFrame(f, text="B7 · 同宿 / 异宿轨检测（全版本 · 已实现）")
        card.pack(fill=tk.X, pady=(0, 6))
        self.hc_tmax_var = tk.StringVar(value="3000")
        self.hc_eps_var = tk.StringVar(value="1e-3,1e-4,1e-5,1e-6,1e-7,1e-8")
        self.hc_tol_var = tk.StringVar(value="0.2")
        row = ttk.Frame(card)
        row.pack(anchor=tk.W, padx=6, pady=6)
        ttk.Label(row, text="积分时长 T_max:").pack(side=tk.LEFT)
        ttk.Entry(row, textvariable=self.hc_tmax_var, width=9).pack(
            side=tk.LEFT, padx=(2, 12))
        ttk.Label(row, text="外推 eps 序列:").pack(side=tk.LEFT)
        ttk.Entry(row, textvariable=self.hc_eps_var, width=26).pack(
            side=tk.LEFT, padx=(2, 12))
        ttk.Label(row, text="判据阈值 q<:").pack(side=tk.LEFT)
        ttk.Entry(row, textvariable=self.hc_tol_var, width=7).pack(
            side=tk.LEFT, padx=(2, 12))
        self.hc_run_btn = ttk.Button(row, text="开始检测", width=11,
                                     command=self.run)
        self.hc_run_btn.pack(side=tk.LEFT, padx=(4, 0))
        ttk.Label(card, text="提示：eps 序列用逗号分隔, 从大到小；"
                            "T_max 越大越能看清贴近鞍点的过程。",
                  foreground="#888").pack(anchor=tk.W, padx=6, pady=(0, 6))

        wrap = ttk.Frame(f)
        wrap.pack(fill=tk.BOTH, expand=True)
        sb = ttk.Scrollbar(wrap, orient=tk.VERTICAL)
        self.hc_result = tk.Text(wrap, height=18, wrap=tk.NONE,
                                 font=("Consolas", 10), yscrollcommand=sb.set)
        sb.configure(command=self.hc_result.yview)
        self.hc_result.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.hc_result.configure(state=tk.DISABLED)

        road_wrap = ttk.Frame(f)
        road_wrap.pack(fill=tk.BOTH, expand=True, pady=(8, 0))
        rcanvas = tk.Canvas(road_wrap, highlightthickness=0)
        rsb = ttk.Scrollbar(road_wrap, orient=tk.VERTICAL,
                            command=rcanvas.yview)
        rinner = ttk.Frame(rcanvas)
        riid = rcanvas.create_window((0, 0), window=rinner, anchor=tk.NW)
        rinner.bind("<Configure>",
                    lambda _e: rcanvas.configure(
                        scrollregion=rcanvas.bbox("all")))
        rcanvas.bind("<Configure>",
                     lambda e: rcanvas.itemconfigure(riid, width=e.width))
        rcanvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        rsb.pack(side=tk.RIGHT, fill=tk.Y)
        rinner.bind("<MouseWheel>",
                    lambda e: rcanvas.yview_scroll(-1 * (e.delta // 120),
                                                   "units"))

        # ===== B5 · DDE 时滞模块(dynsys80 4.0 专属) =====
        b5 = ttk.LabelFrame(rinner, text="B5 · DDE 时滞模块"
                                        "（dynsys80 4.0 专属 · 已实现）")
        b5.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(b5, text="规格（~ 表示时滞量, 全系统共用 tau 行）:",
                  foreground="#555").pack(anchor=tk.W, padx=6, pady=(4, 0))
        self.dde_spec = tk.Text(b5, height=6, wrap=tk.NONE,
                                font=("Consolas", 9))
        self.dde_spec.insert("1.0", DDE_EXAMPLE)
        self.dde_spec.pack(fill=tk.X, padx=6, pady=(2, 4))
        row = ttk.Frame(b5)
        row.pack(fill=tk.X, padx=6, pady=2)
        ttk.Label(row, text="延拓参数:").pack(side=tk.LEFT)
        self.dde_pname_var = tk.StringVar(value="r")
        ttk.Entry(row, textvariable=self.dde_pname_var,
                  width=7).pack(side=tk.LEFT, padx=(2, 10))
        ttk.Label(row, text="μ 起点/终点:").pack(side=tk.LEFT)
        self.dde_mu0_var = tk.StringVar(value="0.5")
        self.dde_mu1_var = tk.StringVar(value="3.0")
        ttk.Entry(row, textvariable=self.dde_mu0_var,
                  width=7).pack(side=tk.LEFT, padx=(2, 2))
        ttk.Entry(row, textvariable=self.dde_mu1_var,
                  width=7).pack(side=tk.LEFT, padx=(2, 10))
        ttk.Label(row, text="步长 ds0:").pack(side=tk.LEFT)
        self.dde_ds_var = tk.StringVar(value="0.05")
        ttk.Entry(row, textvariable=self.dde_ds_var,
                  width=6).pack(side=tk.LEFT, padx=(2, 10))
        ttk.Label(row, text="平衡点初值:").pack(side=tk.LEFT)
        self.dde_guess_var = tk.StringVar(value="1.0")
        ttk.Entry(row, textvariable=self.dde_guess_var,
                  width=10).pack(side=tk.LEFT, padx=(2, 0))
        row2 = ttk.Frame(b5)
        row2.pack(fill=tk.X, padx=6, pady=2)
        ttk.Label(row2, text="积分时长 T:").pack(side=tk.LEFT)
        self.dde_tend_var = tk.StringVar(value="50")
        ttk.Entry(row2, textvariable=self.dde_tend_var,
                  width=7).pack(side=tk.LEFT, padx=(2, 12))
        ttk.Label(row2, text="步长 h(≤τ/10 自动限制):").pack(side=tk.LEFT)
        self.dde_h_var = tk.StringVar(value="0.01")
        ttk.Entry(row2, textvariable=self.dde_h_var,
                  width=7).pack(side=tk.LEFT, padx=(2, 12))
        self.dde_cont_btn = ttk.Button(row2, text="平衡点延拓", width=11,
                                       command=self.on_dde_cont)
        self.dde_cont_btn.pack(side=tk.LEFT, padx=(0, 4))
        self.dde_int_btn = ttk.Button(row2, text="时滞积分", width=11,
                                      command=self.on_dde_integrate)
        self.dde_int_btn.pack(side=tk.LEFT, padx=4)
        self.dde_roots_btn = ttk.Button(row2, text="特征根 / 稳定性",
                                        width=14, command=self.on_dde_roots)
        self.dde_roots_btn.pack(side=tk.LEFT, padx=4)
        ttk.Label(b5, text="时滞 Hopf 在 (μ, ω) 上牛顿定位; ω≈0 的穿越是"
                           "稳态分岔(折点/分支点), 不计 Hopf; "
                           "积分初值留空则用规格里的 x(0) 历史值。",
                  foreground="#888").pack(anchor=tk.W, padx=6, pady=(0, 4))
        dwrap = ttk.Frame(b5)
        dwrap.pack(fill=tk.X, padx=6, pady=(0, 6))
        dsb = ttk.Scrollbar(dwrap, orient=tk.VERTICAL)
        self.dde_result = tk.Text(dwrap, height=11, wrap=tk.NONE,
                                  font=("Consolas", 9), yscrollcommand=dsb.set)
        dsb.configure(command=self.dde_result.yview)
        self.dde_result.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        dsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.dde_result.configure(state=tk.DISABLED)

        # ===== B6 · PDE-lite 线法(dynsys80 4.0 专属) =====
        b6 = ttk.LabelFrame(rinner, text="B6 · PDE-lite（线法）"
                                        "（dynsys80 4.0 专属 · 已实现）")
        b6.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(b6, text="规格（空间区间 / 网格 N / 边界条件 / 参数 / "
                           "初值 / 方程）:",
                  foreground="#555").pack(anchor=tk.W, padx=6, pady=(4, 0))
        self.pde_spec = tk.Text(b6, height=8, wrap=tk.NONE,
                                font=("Consolas", 9))
        self.pde_spec.insert("1.0", PDE_EXAMPLE)
        self.pde_spec.pack(fill=tk.X, padx=6, pady=(2, 4))
        prow = ttk.Frame(b6)
        prow.pack(fill=tk.X, padx=6, pady=2)
        ttk.Label(prow, text="延拓参数:").pack(side=tk.LEFT)
        self.pde_pname_var = tk.StringVar(value="r")
        ttk.Entry(prow, textvariable=self.pde_pname_var,
                  width=7).pack(side=tk.LEFT, padx=(2, 10))
        ttk.Label(prow, text="μ 起点/终点:").pack(side=tk.LEFT)
        self.pde_mu0_var = tk.StringVar(value="0.2")
        self.pde_mu1_var = tk.StringVar(value="2.0")
        ttk.Entry(prow, textvariable=self.pde_mu0_var,
                  width=7).pack(side=tk.LEFT, padx=(2, 2))
        ttk.Entry(prow, textvariable=self.pde_mu1_var,
                  width=7).pack(side=tk.LEFT, padx=(2, 10))
        ttk.Label(prow, text="步长 ds0:").pack(side=tk.LEFT)
        self.pde_ds_var = tk.StringVar(value="0.05")
        ttk.Entry(prow, textvariable=self.pde_ds_var,
                  width=6).pack(side=tk.LEFT, padx=(2, 10))
        ttk.Label(prow, text="积分时长 T:").pack(side=tk.LEFT)
        self.pde_tend_var = tk.StringVar(value="20")
        ttk.Entry(prow, textvariable=self.pde_tend_var,
                  width=7).pack(side=tk.LEFT, padx=(2, 0))
        prow2 = ttk.Frame(b6)
        prow2.pack(fill=tk.X, padx=6, pady=2)
        self.pde_eq_btn = ttk.Button(prow2, text="平衡点 / 稳定性",
                                     width=15, command=self.on_pde_eq)
        self.pde_eq_btn.pack(side=tk.LEFT, padx=(0, 4))
        self.pde_cont_btn = ttk.Button(prow2, text="分支延拓", width=11,
                                       command=self.on_pde_cont)
        self.pde_cont_btn.pack(side=tk.LEFT, padx=4)
        self.pde_ts_btn = ttk.Button(prow2, text="时间序列", width=11,
                                     command=self.on_pde_ts)
        self.pde_ts_btn.pack(side=tk.LEFT, padx=4)
        ttk.Label(b6, text="时间序列步长按显式稳定界自动取 0.35·h²/D; "
                           "延拓从平凡分支(零剖面)出发, 折点/分支点在离散层"
                           "判定, 随 N 增大收敛到真 PDE 分岔参数。",
                  foreground="#888").pack(anchor=tk.W, padx=6, pady=(0, 4))
        pwrap = ttk.Frame(b6)
        pwrap.pack(fill=tk.X, padx=6, pady=(0, 6))
        psb = ttk.Scrollbar(pwrap, orient=tk.VERTICAL)
        self.pde_result = tk.Text(pwrap, height=11, wrap=tk.NONE,
                                  font=("Consolas", 9), yscrollcommand=psb.set)
        psb.configure(command=self.pde_result.yview)
        self.pde_result.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        psb.pack(side=tk.RIGHT, fill=tk.Y)
        self.pde_result.configure(state=tk.DISABLED)

        # ---- 其余项状态(仅剩 B8, 已实现) ----
        road = ttk.LabelFrame(rinner, text="其余项状态")
        road.pack(fill=tk.X, pady=(0, 6))
        r = ttk.Frame(road)
        r.pack(fill=tk.X, padx=6, pady=2)
        ttk.Label(r, text="B8 · 混沌量化补强 — 0–1 混沌检验、关联维、"
                          "替代数据检验（信息论族与拓扑熵见『复杂性分析』页）。",
                  foreground="#333", justify=tk.LEFT,
                  wraplength=520).pack(anchor=tk.W)
        rr = ttk.Frame(r)
        rr.pack(anchor=tk.W)
        ttk.Label(rr, text="宿主: ", foreground="#666").pack(side=tk.LEFT)
        ttk.Label(rr, text="全版本", foreground="#1565c0").pack(side=tk.LEFT)
        ttk.Label(rr, text="    状态: ", foreground="#666").pack(side=tk.LEFT)
        ttk.Label(rr, text="已实现 · 见『复杂性分析』页",
                  foreground="#1b5e20").pack(side=tk.LEFT)

    def run(self):
        """B7 同宿/异宿轨检测：解析系统后启后台线程"""
        if not self.app._require_idle():
            return
        system = self.app.on_parse()
        if system is None:
            return
        try:
            t_max = float(self.hc_tmax_var.get().strip() or "3000")
            tol = float(self.hc_tol_var.get().strip() or "0.2")
            eps_list = [float(s) for s in
                        self.hc_eps_var.get().replace(";", ",").split(",")
                        if s.strip()]
            if not eps_list:
                raise ValueError("eps 序列不能为空")
            if any(e <= 0 for e in eps_list):
                raise ValueError("eps 必须为正数")
            if tol <= 0:
                raise ValueError("判据阈值必须为正")
        except ValueError as exc:
            messagebox.showwarning("同宿 / 异宿轨检测", str(exc))
            return
        cfg = {"t_max": t_max, "tol": tol, "eps": eps_list,
               "n": system.dim}
        self.app._set_running(True)
        self.hc_run_btn.configure(state=tk.DISABLED)
        self.app._log("=" * 60)
        self.app._log("[同宿/异宿轨检测] 开始探测 …")
        self.app.worker = threading.Thread(target=self._run,
                                       args=(system, cfg), daemon=True)
        self.app.worker.start()

    def _run(self, system, cfg):
        """后台线程：B7 检测"""
        try:
            from dynanasys import homoclinic as _hc
            from dynanasys import floquet
            f, jac = floquet.system_fjac(system)
            # 不动点初值: 用初值与原点作种子
            seeds = [np.zeros(system.dim)]
            try:
                for ic in self.app._get_ic_list()[:3]:
                    seeds.append(np.asarray(ic, float))
            except Exception:
                pass
            recs, saddles, eqs = _hc.detect_connections(
                f, jac, seeds, eps_list=cfg["eps"], t_max=cfg["t_max"],
                tol_ratio=cfg["tol"])
            txt = _hc.format_report(recs, saddles, eqs, tol_ratio=cfg["tol"])
            self.put(("homoclinic", [], txt))
        except Exception as exc:
            import traceback
            self.put(("homoclinic", [],
                           "[错误] " + traceback.format_exc(limit=4)))

    def set_result(self, txt):
        self.hc_result.configure(state=tk.NORMAL)
        self.hc_result.delete("1.0", tk.END)
        self.hc_result.insert("1.0", txt)
        self.hc_result.configure(state=tk.DISABLED)

    # ==================================================================
    # B5 · DDE 时滞模块（dynsys80 4.0 专属）
    # ==================================================================
    def set_dde_result(self, txt):
        self.dde_result.configure(state=tk.NORMAL)
        self.dde_result.delete("1.0", tk.END)
        self.dde_result.insert("1.0", txt)
        self.dde_result.configure(state=tk.DISABLED)

    def _read_dde_sys(self):
        """解析 B5 规格文本框; 失败弹警告并返回 None"""
        from dynanasys import dde as _dde
        try:
            return _dde.DDESystem(text=self.dde_spec.get("1.0", tk.END))
        except EquationParseError as exc:
            messagebox.showwarning("B5 · DDE", f"规格解析失败: {exc}")
            return None

    def _dde_common(self):
        """读取并校验延拓共用输入; 返回 (sys, cfg) 或 None"""
        sys_dde = self._read_dde_sys()
        if sys_dde is None:
            return None
        pname = self.dde_pname_var.get().strip()
        if pname not in sys_dde.eq_system.param_names:
            messagebox.showwarning(
                "B5 · DDE",
                f"参数 '{pname}' 不在参数表 {sys_dde.eq_system.param_names}")
            return None
        try:
            mu0 = float(self.dde_mu0_var.get())
            mu1 = float(self.dde_mu1_var.get())
            ds0 = float(self.dde_ds_var.get() or "0.05")
        except ValueError as exc:
            messagebox.showwarning("B5 · DDE", f"数值格式错: {exc}")
            return None
        if ds0 <= 0:
            messagebox.showwarning("B5 · DDE", "步长 ds0 必须为正")
            return None
        guess = [float(s) for s in
                 self.dde_guess_var.get().replace(";", ",").split(",")
                 if s.strip()]
        if not guess:
            guess = [sys_dde.hist[v] for v in sys_dde.variables]
        if len(guess) != sys_dde.dim:
            messagebox.showwarning(
                "B5 · DDE",
                f"初值个数({len(guess)})与系统维度({sys_dde.dim})不符")
            return None
        return sys_dde, {"pname": pname, "mu0": mu0, "mu1": mu1,
                         "ds0": ds0, "guess": guess}

    def _start_panel_run(self, btns, log_head):
        """B5/B6 面板共用的起跑动作: 建 token, 禁按钮, 进度归零"""
        self.app.token = CancelToken()
        self.app._set_running(True)
        for b in btns:
            btn = getattr(self, b, None)
            if btn is not None:
                btn.configure(state=tk.DISABLED)
        self.app.prog["value"] = 0
        self.app.prog_lbl.configure(text="计算中…")
        self.app._log(log_head)

    def on_dde_cont(self):
        """B5 平衡点分支延拓(复用 A1 伪弧长延拓器 + 时滞 Hopf 后处理)"""
        if not self.app._require_idle():
            return
        got = self._dde_common()
        if got is None:
            return
        sys_dde, cfg = got
        self._start_panel_run(
            ("dde_cont_btn", "dde_int_btn", "dde_roots_btn"),
            f"[B5 DDE] 延拓 {cfg['pname']} ∈ "
            f"[{cfg['mu0']:g}, {cfg['mu1']:g}], τ = {sys_dde.tau:g} …")
        self.app.worker = threading.Thread(target=self._run_dde_cont,
                                            args=(sys_dde, cfg), daemon=True)
        self.app.worker.start()

    def _run_dde_cont(self, sys_dde, cfg):
        try:
            from dynanasys import dde as _dde
            res = _dde.continue_dde(
                sys_dde, cfg["pname"], cfg["mu0"], cfg["mu1"],
                cfg["guess"], ds0=cfg["ds0"],
                should_stop=(lambda: bool(self.token.cancelled)))
            self.put(("dde", [], _dde.report(res, sys_dde)))
        except EquationParseError as exc:
            self.put(("dde", [], f"[错误] {exc}"))
        except Exception:
            import traceback
            self.put(("dde", [],
                           "[错误] " + traceback.format_exc(limit=4)))

    def on_dde_integrate(self):
        """B5 方法步积分(RK4 + 时滞项三次 Hermite 插值, 整体四阶)"""
        if not self.app._require_idle():
            return
        sys_dde = self._read_dde_sys()
        if sys_dde is None:
            return
        try:
            t_end = float(self.dde_tend_var.get() or "50")
            h = float(self.dde_h_var.get() or "0.01")
        except ValueError as exc:
            messagebox.showwarning("B5 · DDE", f"数值格式错: {exc}")
            return
        if t_end <= 0 or h <= 0:
            messagebox.showwarning("B5 · DDE", "T 与 h 必须为正")
            return
        h = min(h, sys_dde.tau / 10.0)      # 时滞采样须落在已算区间
        n_step = int(round(t_end / h))
        if n_step > 400000:
            messagebox.showwarning(
                "B5 · DDE",
                f"步数过多({n_step}): 请减小 T 或增大 h(当前 h = {h:g})")
            return
        guess = [float(s) for s in
                 self.dde_guess_var.get().replace(";", ",").split(",")
                 if s.strip()]
        x0 = guess if guess and len(guess) == sys_dde.dim else None
        cfg = {"t_end": t_end, "h": h, "x0": x0}
        self._start_panel_run(
            ("dde_cont_btn", "dde_int_btn", "dde_roots_btn"),
            f"[B5 DDE] 时滞积分 τ = {sys_dde.tau:g}, h = {h:g}, "
            f"T = {t_end:g} …")
        self.app.worker = threading.Thread(target=self._run_dde_integrate,
                                            args=(sys_dde, cfg), daemon=True)
        self.app.worker.start()

    def _run_dde_integrate(self, sys_dde, cfg):
        try:
            from dynanasys import dde as _dde
            ts, X = sys_dde.integrate(cfg["t_end"], x0=cfg["x0"],
                                      h=cfg["h"])
            X = np.atleast_2d(np.asarray(X, dtype=float))
            x0v = (np.asarray(cfg["x0"], float) if cfg["x0"] is not None
                   else np.asarray([sys_dde.hist[v]
                                    for v in sys_dde.variables], float))
            figs = _dde.dde_figures(ts, X, sys_dde.variables)
            head = (f"时滞积分: τ = {sys_dde.tau:g}, h = {cfg['h']:g}, "
                    f"T = {cfg['t_end']:g}, {len(ts)} 个网格点\n"
                    f"x(0) = "
                    + np.array2string(x0v, precision=6, suppress_small=True)
                    + "\nx(T) = "
                    + np.array2string(X[-1], precision=6,
                                      suppress_small=True))
            self.put(("dde", figs, head))
        except Exception:
            import traceback
            self.put(("dde", [],
                           "[错误] " + traceback.format_exc(limit=4)))

    def on_dde_roots(self):
        """B5 特征根表 + 稳定判据(闭合围线辐角原理, 计数精确)"""
        if not self.app._require_idle():
            return
        got = self._dde_common()
        if got is None:
            return
        sys_dde, cfg = got
        self._start_panel_run(
            ("dde_cont_btn", "dde_int_btn", "dde_roots_btn"),
            f"[B5 DDE] 特征根 / 稳定性(@ {cfg['pname']} = 规格值) …")
        self.app.worker = threading.Thread(target=self._run_dde_roots,
                                            args=(sys_dde, cfg), daemon=True)
        self.app.worker.start()

    def _run_dde_roots(self, sys_dde, cfg):
        try:
            from dynanasys import dde as _dde
            from dynanasys.normalform import find_equilibrium_at, \
                find_equilibrium
            from dynanasys import floquet
            names = sys_dde.eq_system.param_names
            x = np.asarray(cfg["guess"], float)
            ok = False
            if cfg["pname"] in names:
                xr, ok = find_equilibrium_at(
                    sys_dde.eq_system, cfg["pname"],
                    sys_dde.eq_system.params[cfg["pname"]], x)
                if ok:
                    x = np.asarray(xr, float)
            if not ok:
                P = [sys_dde.eq_system.params[p] for p in names]
                f, jac = floquet.system_fjac(sys_dde.eq_system, P)
                xr = find_equilibrium(f, jac, x)
                if xr is not None:
                    x, ok = np.asarray(xr, float), True
            txt = _dde.stability_report(sys_dde, x)
            head = ("平衡点(规格参数值下牛顿精解): "
                    + np.array2string(x, precision=8, suppress_small=True)
                    + ("  [已收敛]" if ok else "  [未收敛, 按给定初值计算]"))
            self.put(("dde", [], head + "\n\n" + txt))
        except Exception:
            import traceback
            self.put(("dde", [],
                           "[错误] " + traceback.format_exc(limit=4)))

    # ==================================================================
    # B6 · PDE-lite 线法（dynsys80 4.0 专属）
    # ==================================================================
    def set_pde_result(self, txt):
        self.pde_result.configure(state=tk.NORMAL)
        self.pde_result.delete("1.0", tk.END)
        self.pde_result.insert("1.0", txt)
        self.pde_result.configure(state=tk.DISABLED)

    def _read_pde_sys(self):
        """解析 B6 规格文本框; 失败弹警告并返回 None"""
        from dynanasys import pdelite as _pl
        try:
            return _pl.MOLSystem(text=self.pde_spec.get("1.0", tk.END))
        except EquationParseError as exc:
            messagebox.showwarning("B6 · PDE-lite", f"规格解析失败: {exc}")
            return None

    def _pde_common(self):
        """读取并校验延拓共用输入; 返回 (sys, cfg) 或 None"""
        sys_pde = self._read_pde_sys()
        if sys_pde is None:
            return None
        pname = self.pde_pname_var.get().strip()
        if pname not in sys_pde.param_names:
            messagebox.showwarning(
                "B6 · PDE-lite",
                f"参数 '{pname}' 不在参数表 {sys_pde.param_names}")
            return None
        try:
            mu0 = float(self.pde_mu0_var.get())
            mu1 = float(self.pde_mu1_var.get())
            ds0 = float(self.pde_ds_var.get() or "0.05")
        except ValueError as exc:
            messagebox.showwarning("B6 · PDE-lite", f"数值格式错: {exc}")
            return None
        if ds0 <= 0:
            messagebox.showwarning("B6 · PDE-lite", "步长 ds0 必须为正")
            return None
        return sys_pde, {"pname": pname, "mu0": mu0, "mu1": mu1,
                         "ds0": ds0}

    @staticmethod
    def _pde_stable_dt(sys_pde):
        """显式 RK4 稳定步长: dt = 0.35·h²/D(D 取扩散类参数)"""
        names = [p for p in sys_pde.param_names
                 if p.strip().lower() in ("d", "nu", "kappa", "k", "diff",
                                          "diffusivity", "epsilon")]
        vals = [abs(float(sys_pde.params[p])) for p in names
                if p in sys_pde.params]
        if not vals:
            vals = [abs(float(v)) for v in sys_pde.params.values()] or [1.0]
        return 0.35 * sys_pde.h ** 2 / max(max(vals), 1e-12)

    def on_pde_eq(self):
        """B6 平衡点(阻尼牛顿 + PDE 流预热兜底) + 线法 Jacobian 稳定性"""
        if not self.app._require_idle():
            return
        sys_pde = self._read_pde_sys()
        if sys_pde is None:
            return
        self._start_panel_run(("pde_eq_btn", "pde_cont_btn", "pde_ts_btn"),
                              "[B6 PDE] 平衡点 / 稳定性 …")
        self.app.worker = threading.Thread(target=self._run_pde_eq,
                                            args=(sys_pde,), daemon=True)
        self.app.worker.start()

    def _run_pde_eq(self, sys_pde):
        try:
            from dynanasys import pdelite as _pl
            x = _pl.equilibrium_newton(sys_pde)
            if x is None:
                self.put(("pde", [],
                               "[未收敛] 阻尼牛顿 + PDE 流预热均未达到容差; "
                               "可尝试调整初值或参数"))
                return
            txt, _ev = _pl.equilibrium_report(sys_pde, x)
            prof = sys_pde.profile(x)[0]
            head = (f"平衡点(牛顿收敛, 残差 "
                    f"{float(np.abs(sys_pde.f(0.0, x)).max()):.2e})\n"
                    f"  剖面 min/max = {prof.min():.6g} / {prof.max():.6g}")
            self.put(("pde", [], head + "\n\n" + txt))
        except Exception:
            import traceback
            self.put(("pde", [],
                           "[错误] " + traceback.format_exc(limit=4)))

    def on_pde_cont(self):
        """B6 平凡分支延拓(直接用 A1 伪弧长延拓器)"""
        if not self.app._require_idle():
            return
        got = self._pde_common()
        if got is None:
            return
        sys_pde, cfg = got
        cfg["guess"] = np.zeros(sys_pde.dim)     # 平凡分支(零剖面)
        self._start_panel_run(
            ("pde_eq_btn", "pde_cont_btn", "pde_ts_btn"),
            f"[B6 PDE] 延拓 {cfg['pname']} ∈ "
            f"[{cfg['mu0']:g}, {cfg['mu1']:g}] …")
        self.app.worker = threading.Thread(target=self._run_pde_cont,
                                            args=(sys_pde, cfg), daemon=True)
        self.app.worker.start()

    def _run_pde_cont(self, sys_pde, cfg):
        try:
            from dynanasys import pdelite as _pl
            res = _pl.continue_branch(
                sys_pde, cfg["pname"], cfg["mu0"], cfg["mu1"],
                cfg["guess"], ds0=cfg["ds0"],
                should_stop=(lambda: bool(self.token.cancelled)))
            self.put(("pde", [], _pl.report(res)))
        except EquationParseError as exc:
            self.put(("pde", [], f"[错误] {exc}"))
        except Exception:
            import traceback
            self.put(("pde", [],
                           "[错误] " + traceback.format_exc(limit=4)))

    def on_pde_ts(self):
        """B6 时间序列(显式 RK4, 稳定步长自动取) + 剖面图"""
        if not self.app._require_idle():
            return
        sys_pde = self._read_pde_sys()
        if sys_pde is None:
            return
        try:
            t_end = float(self.pde_tend_var.get() or "20")
        except ValueError as exc:
            messagebox.showwarning("B6 · PDE-lite", f"数值格式错: {exc}")
            return
        if t_end <= 0:
            messagebox.showwarning("B6 · PDE-lite", "T 必须为正")
            return
        dt = self._pde_stable_dt(sys_pde)
        n_step = int(round(t_end / dt))
        if n_step > 300000:
            messagebox.showwarning(
                "B6 · PDE-lite",
                f"步数过多({n_step}, dt = {dt:g}): 请减小 T")
            return
        cfg = {"t_end": t_end, "dt": dt}
        self._start_panel_run(
            ("pde_eq_btn", "pde_cont_btn", "pde_ts_btn"),
            f"[B6 PDE] 时间序列 T = {t_end:g}, dt = {dt:g} …")
        self.app.worker = threading.Thread(target=self._run_pde_ts,
                                            args=(sys_pde, cfg), daemon=True)
        self.app.worker.start()

    def _run_pde_ts(self, sys_pde, cfg):
        try:
            from dynanasys import pdelite as _pl
            from dynanasys import engine as _eng
            ic = sys_pde.initial_state()
            ts, tr = _eng.simulate(sys_pde, ic, t_end=cfg["t_end"],
                                   n_points=600, dt=cfg["dt"])
            tr = np.asarray(tr)
            if tr.shape[0] != sys_pde.dim:      # 容错朝向
                tr = tr.T
            figs = _pl.figures(sys_pde, ts, tr, n_show=5)
            p0 = sys_pde.profile(ic)[0]
            p1 = sys_pde.profile(tr[:, -1])[0]
            head = (f"时间序列: T = {cfg['t_end']:g}, dt = {cfg['dt']:g}, "
                    f"{len(ts)} 个输出点\n"
                    f"  初值剖面 min/max = {p0.min():.6g} / {p0.max():.6g}\n"
                    f"  末态剖面 min/max = {p1.min():.6g} / {p1.max():.6g}")
            self.put(("pde", figs, head))
        except Exception:
            import traceback
            self.put(("pde", [],
                           "[错误] " + traceback.format_exc(limit=4)))
