# -*- coding: utf-8 -*-
"""余维分岔页面板 —— dynsys60（2.0 分数阶）

从 `run_gui.py` 搬出 9 个方法（358 行）+ 21 个控件。**代码逐行原样搬迁**。

本页含**两块功能**：
  ① 余维分岔（A3 计算最大 Lyapunov 指数 / A4 余维-2 扫描）
  ② 分数阶 FDE 严格延续（A1）—— 2.0/3.0/4.0 专属，1.0 无此功能

两块的控件都由 `_build_codim_tab` 创建，故**同在本面板**。
（`cont_*` 那一组将来可再拆成独立子面板，与 dynsys50 的 `OcontPanel` 对称。）

本页**不用** `_grid_row`（21 个控件全部直接创建）。

## 与 dynsys50 的差异
⚠️ 多了 `cont_*` 六个控件（分数阶延拓）——
`cont_alpha_var` / `cont_ds_var` / `cont_guess_var` / `cont_p_cb` /
`cont_p_var` / `cont_r_var` / `cont_run_btn`
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np

from dynanasys import codim2 as _cd2
from dynanasys import plotting
from dynanasys.engine import CancelToken
from dynanasys.gui_panel import Panel


class CodimPanel(Panel):
    # 余维分岔

    tag = "codim"
    prefix = "codim_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

    def on_result(self, text, status="ok", figs=None):
        """收到 worker 结果后在主线程更新界面

        ⚠️ 按钮复原**必须**放在面板里做: 本页三个按钮 (计算 l1 / 余维-2 扫描 /
        开始延拓) 都属于面板, 宿主 run_gui.py 里那句
        ``getattr(self, "codim_run_btn", None)`` 在面板化之后是死代码 ——
        App 上根本没有这个属性, 取到 None, 按钮就永久卡在灰色不可用。
        """
        # 逐个保护: 某个控件缺失时不能连累其它按钮的复原
        for _b in ("codim_run_btn", "codim_run2_btn", "cont_run_btn"):
            _btn = getattr(self, _b, None)
            if _btn is not None:
                _btn.configure(state=tk.NORMAL)
        self.set_result(text)
        if figs:
            self.app._append_cx_figs(figs)

    def build(self, nb):
        """余维分岔页签 (Tier A)

        A1 FDE 严格延续（Keller 伪弧长 + 牛顿校正, α 分岔曲线）、
        A3 正规型系数（Hopf 一阶 Lyapunov 系数 l1）与
        A4 余维-2 分岔检测（cusp / Takens–Bogdanov / 广义 Hopf）为**已实现**的可算功能；
        A2（随机分岔 P/D）仍为路线图，占位说明见页底。
        """
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="余维分岔")
        ttk.Label(
            f,
            text="Tier A 增强。A1 沿参数严格延拓平衡点分支并定位折点 / 分支点 / "
                 "Hopf 点 / α 分岔点；A3 计算 Hopf 点的一阶 Lyapunov 系数 l1 并自动判定"
                 "超/亚临界；A4 在双参数平面网格扫描 cusp / Takens–Bogdanov /"
                 "广义 Hopf 余维-2 分岔点。请先在『建模』页解析系统，再回到本页"
                 "选择分岔参数并计算。",
            foreground="#555", justify=tk.LEFT, wraplength=620
        ).pack(anchor=tk.W, pady=(0, 8))

        # ---------------- A1 · FDE 严格延续 ----------------
        a1 = ttk.LabelFrame(f, text="A1 · FDE 严格延续（α 分岔预测–校正延续）"
                                    "（分数阶微分方程 · 已实现）")
        a1.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(
            a1,
            text="Caputo 平衡点条件 f(x*,μ)=0 与 α 无关，故用 Keller 伪弧长延拓"
                 "沿 (μ,x) 严格追踪分支（可越过折点），逐点按 Matignon 判据"
                 "|arg λ| > απ/2 算临界阶数 α*(μ) = min 2|arg λ|/π。"
                 "折点 / 分支点 / Hopf 点(α*=1) / α 分岔点(α*(μ)=α) 均用 Illinois "
                 "假位法在弧长上精确定位，替代几何采样式 α 扫描。",
            foreground="#333", justify=tk.LEFT, wraplength=600
        ).pack(anchor=tk.W, padx=6, pady=(3, 0))
        self.cont_p_var = tk.StringVar()
        self.cont_r_var = tk.StringVar()
        self.cont_guess_var = tk.StringVar()
        self.cont_ds_var = tk.StringVar(value="0.05")
        self.cont_dsmax_var = tk.StringVar(value="0.01")
        self.cont_alpha_var = tk.StringVar()
        r1 = ttk.Frame(a1)
        r1.pack(anchor=tk.W, padx=6, pady=6)
        ttk.Label(r1, text="延续参数:").pack(side=tk.LEFT)
        self.cont_p_cb = ttk.Combobox(r1, textvariable=self.cont_p_var,
                                      width=12, state="readonly")
        self.cont_p_cb.pack(side=tk.LEFT, padx=(2, 10))
        ttk.Label(r1, text="范围(起,终):").pack(side=tk.LEFT)
        ttk.Entry(r1, textvariable=self.cont_r_var, width=14).pack(
            side=tk.LEFT, padx=(2, 10))
        ttk.Label(r1, text="弧长步长 ds:").pack(side=tk.LEFT)
        ttk.Entry(r1, textvariable=self.cont_ds_var, width=7).pack(
            side=tk.LEFT, padx=(2, 10))
        ttk.Label(r1, text="最大步长 ds_max(空=不限):").pack(side=tk.LEFT)
        ttk.Entry(r1, textvariable=self.cont_dsmax_var, width=7).pack(
            side=tk.LEFT, padx=(2, 10))
        ttk.Label(r1, text="阶数 α(空=系统):").pack(side=tk.LEFT)
        ttk.Entry(r1, textvariable=self.cont_alpha_var, width=6).pack(
            side=tk.LEFT, padx=(2, 10))
        r2 = ttk.Frame(a1)
        r2.pack(anchor=tk.W, padx=6, pady=(0, 6))
        ttk.Label(r2, text="平衡点初值(可空):").pack(side=tk.LEFT)
        ttk.Entry(r2, textvariable=self.cont_guess_var, width=22).pack(
            side=tk.LEFT, padx=(2, 10))
        self.cont_run_btn = ttk.Button(r2, text="开始延拓", width=11,
                                       command=self.on_cont_run)
        self.cont_run_btn.pack(side=tk.LEFT, padx=(4, 0))
        ttk.Label(a1, text="提示：终点要设在折点的**另一侧**，否则会在到达折点前"
                           "就停下；分支折返后 μ 会重复取值，稳定段按延拓顺序给出。\n"
                           "「最大步长 ds_max」用来限制延拓步长的增长（步长每步放大 "
                           "1.6 倍）：留空则只有十几点、α*(μ) 曲线呈折线；"
                           "填 0.001 可得数百点，曲线光滑。",
                  foreground="#888").pack(anchor=tk.W, padx=6, pady=(0, 6))

        # ---------------- A3 · 正规型系数 ----------------
        a3 = ttk.LabelFrame(f, text="A3 · 正规型系数 + 分支自动分类（全版本 · 已实现）")
        a3.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(
            a3,
            text="在 Hopf 点的参数取值处用牛顿法求平衡点，再由 Kuznetsov 中心流形"
                 "公式算 l1：l1 < 0 为超临界（稳定极限环），l1 > 0 为亚临界。"
                 "『平衡点初值』可留空（默认取原点）。",
            foreground="#333", justify=tk.LEFT, wraplength=600
        ).pack(anchor=tk.W, padx=6, pady=(3, 0))
        self.codim_p_var = tk.StringVar()
        self.codim_val_var = tk.StringVar()
        self.codim_guess_var = tk.StringVar()
        row = ttk.Frame(a3)
        row.pack(anchor=tk.W, padx=6, pady=6)
        ttk.Label(row, text="分岔参数:").pack(side=tk.LEFT)
        self.codim_param_cb = ttk.Combobox(row, textvariable=self.codim_p_var,
                                           width=12, state="readonly")
        self.codim_param_cb.pack(side=tk.LEFT, padx=(2, 10))
        ttk.Label(row, text="参数值:").pack(side=tk.LEFT)
        ttk.Entry(row, textvariable=self.codim_val_var, width=10).pack(
            side=tk.LEFT, padx=(2, 10))
        ttk.Label(row, text="平衡点初值(可空):").pack(side=tk.LEFT)
        ttk.Entry(row, textvariable=self.codim_guess_var, width=16).pack(
            side=tk.LEFT, padx=(2, 10))
        self.codim_run_btn = ttk.Button(row, text="计算 l1",
                                        command=lambda: self.run("l1"))
        self.codim_run_btn.pack(side=tk.LEFT, padx=(4, 0))

        # ---------------- A4 · 余维-2 检测 ----------------
        a4 = ttk.LabelFrame(f, text="A4 · 余维-2 分岔（cusp / BT / 广义 Hopf）（全版本 · 已实现）")
        a4.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(
            a4,
            text="在 (参数1 × 参数2) 平面网格扫描，每个格点求平衡点并按特征值分类："
                 "cusp = 折点且折叠二次系数 a ≈ 0；Takens–Bogdanov = 二重零特征值"
                 "带 Jordan 块；广义 Hopf(Bautin) = Hopf 点且 l1 ≈ 0。"
                 "范围格式『起点, 终点, 点数』。",
            foreground="#333", justify=tk.LEFT, wraplength=600
        ).pack(anchor=tk.W, padx=6, pady=(3, 0))
        self.codim2_p1_var = tk.StringVar()
        self.codim2_r1_var = tk.StringVar()
        self.codim2_p2_var = tk.StringVar()
        self.codim2_r2_var = tk.StringVar()
        self.codim2_guess_var = tk.StringVar()
        g1 = ttk.Frame(a4)
        g1.pack(anchor=tk.W, padx=6, pady=(4, 0))
        ttk.Label(g1, text="参数1:").pack(side=tk.LEFT)
        self.codim2_p1_cb = ttk.Combobox(g1, textvariable=self.codim2_p1_var,
                                          width=12, state="readonly")
        self.codim2_p1_cb.pack(side=tk.LEFT, padx=(2, 6))
        ttk.Label(g1, text="范围:").pack(side=tk.LEFT)
        ttk.Entry(g1, textvariable=self.codim2_r1_var, width=18).pack(
            side=tk.LEFT, padx=(2, 14))
        ttk.Label(g1, text="参数2:").pack(side=tk.LEFT)
        self.codim2_p2_cb = ttk.Combobox(g1, textvariable=self.codim2_p2_var,
                                          width=12, state="readonly")
        self.codim2_p2_cb.pack(side=tk.LEFT, padx=(2, 6))
        ttk.Label(g1, text="范围:").pack(side=tk.LEFT)
        ttk.Entry(g1, textvariable=self.codim2_r2_var, width=18).pack(side=tk.LEFT, padx=(2, 14))
        g2 = ttk.Frame(a4)
        g2.pack(anchor=tk.W, padx=6, pady=(2, 6))
        ttk.Label(g2, text="平衡点初值(可空):").pack(side=tk.LEFT)
        ttk.Entry(g2, textvariable=self.codim2_guess_var, width=16).pack(
            side=tk.LEFT, padx=(2, 14))
        self.codim_run2_btn = ttk.Button(g2, text="余维-2 扫描",
                                         command=lambda: self.run("scan"))
        self.codim_run2_btn.pack(side=tk.LEFT, padx=(4, 0))

        # ---------------- 结果区 ----------------
        ttk.Label(f, text="计算结果:").pack(anchor=tk.W)
        wrap = tk.Frame(f)
        wrap.pack(fill=tk.BOTH, expand=True, pady=(2, 0))
        sb = ttk.Scrollbar(wrap, orient=tk.VERTICAL)
        self.codim_result = tk.Text(wrap, height=16, wrap=tk.NONE,
                                    font=("Consolas", 9), yscrollcommand=sb.set)
        sb.configure(command=self.codim_result.yview)
        self.codim_result.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.codim_result.configure(state=tk.DISABLED)

        # ---------------- A2 · 随机分岔（已实现） ----------------
        a2 = ttk.LabelFrame(
            f, text="A2 · 随机分岔（P / D-bifurcation）（随机主线 · 已实现）")
        a2.pack(fill=tk.X, pady=(8, 0))
        ttk.Label(
            a2,
            text="D-bifurcation：最大 Lyapunov 指数 λ₁ 随参数变号的位置"
                 "（Illinois 假位法精确定位 λ₁(p*)=0）；P-bifurcation：不变测度"
                 "形状突变（Monte Carlo 系综直方图 + 双峰指示）。需在『建模』页"
                 "解析含噪声的随机系统（dynsys12 / 13）。",
            foreground="#333", justify=tk.LEFT, wraplength=600
        ).pack(anchor=tk.W, padx=6, pady=(3, 0))

        # 模式选择
        self.a2_mode_var = tk.StringVar(value="D")
        mfr = ttk.Frame(a2)
        mfr.pack(anchor=tk.W, padx=6, pady=(2, 0))
        ttk.Label(mfr, text="模式:").pack(side=tk.LEFT)
        ttk.Radiobutton(mfr, text="D-bifurcation (λ₁ 变号)",
                        variable=self.a2_mode_var, value="D").pack(
            side=tk.LEFT, padx=(2, 8))
        ttk.Radiobutton(mfr, text="P-bifurcation (测度突变)",
                        variable=self.a2_mode_var, value="P").pack(
            side=tk.LEFT, padx=(2, 8))

        # 第一行: 参数 / 范围 / 初值
        self.a2_param_var = tk.StringVar()
        self.a2_range_var = tk.StringVar(value="0,6")
        self.a2_ic_var = tk.StringVar()
        a2r1 = ttk.Frame(a2)
        a2r1.pack(anchor=tk.W, padx=6, pady=4)
        ttk.Label(a2r1, text="分岔参数:").pack(side=tk.LEFT)
        self.a2_param_cb = ttk.Combobox(a2r1, textvariable=self.a2_param_var,
                                        width=12, state="readonly")
        self.a2_param_cb.pack(side=tk.LEFT, padx=(2, 10))
        ttk.Label(a2r1, text="范围(起,终):").pack(side=tk.LEFT)
        ttk.Entry(a2r1, textvariable=self.a2_range_var, width=14).pack(
            side=tk.LEFT, padx=(2, 10))
        ttk.Label(a2r1, text="初值 IC(可空):").pack(side=tk.LEFT)
        ttk.Entry(a2r1, textvariable=self.a2_ic_var, width=16).pack(
            side=tk.LEFT, padx=(2, 10))

        # 第二行: 扫描点数 / t_trans / t_win / dt
        self.a2_n_var = tk.StringVar(value="20")
        self.a2_tt_var = tk.StringVar(value="150")
        self.a2_tw_var = tk.StringVar(value="250")
        self.a2_dt_var = tk.StringVar(value="0.02")
        a2r2 = ttk.Frame(a2)
        a2r2.pack(anchor=tk.W, padx=6, pady=2)
        ttk.Label(a2r2, text="扫描点数 N:").pack(side=tk.LEFT)
        ttk.Entry(a2r2, textvariable=self.a2_n_var, width=6).pack(
            side=tk.LEFT, padx=(2, 8))
        ttk.Label(a2r2, text="t_trans:").pack(side=tk.LEFT)
        ttk.Entry(a2r2, textvariable=self.a2_tt_var, width=6).pack(
            side=tk.LEFT, padx=(2, 8))
        ttk.Label(a2r2, text="t_win:").pack(side=tk.LEFT)
        ttk.Entry(a2r2, textvariable=self.a2_tw_var, width=6).pack(
            side=tk.LEFT, padx=(2, 8))
        ttk.Label(a2r2, text="dt:").pack(side=tk.LEFT)
        ttk.Entry(a2r2, textvariable=self.a2_dt_var, width=6).pack(
            side=tk.LEFT, padx=(2, 8))

        # 第三行: P 专用（统计量 / 记录变量 / MC 数 / 双峰阈值）
        self.a2_stat_var = tk.StringVar(value="bimodal")
        self.a2_rec_var = tk.StringVar(value="0")
        self.a2_nmc_var = tk.StringVar(value="2500")
        self.a2_thr_var = tk.StringVar(value="0.15")
        a2r3 = ttk.Frame(a2)
        a2r3.pack(anchor=tk.W, padx=6, pady=2)
        ttk.Label(a2r3, text="P·统计量:").pack(side=tk.LEFT)
        self.a2_stat_cb = ttk.Combobox(a2r3, textvariable=self.a2_stat_var,
                                       width=9, state="readonly",
                                       values=("bimodal", "var", "mean",
                                               "skew", "kurt"))
        self.a2_stat_cb.pack(side=tk.LEFT, padx=(2, 8))
        ttk.Label(a2r3, text="P·记录变量:").pack(side=tk.LEFT)
        ttk.Entry(a2r3, textvariable=self.a2_rec_var, width=8).pack(
            side=tk.LEFT, padx=(2, 8))
        ttk.Label(a2r3, text="P·MC 数:").pack(side=tk.LEFT)
        ttk.Entry(a2r3, textvariable=self.a2_nmc_var, width=7).pack(
            side=tk.LEFT, padx=(2, 8))
        ttk.Label(a2r3, text="P·双峰阈值:").pack(side=tk.LEFT)
        ttk.Entry(a2r3, textvariable=self.a2_thr_var, width=6).pack(
            side=tk.LEFT, padx=(2, 8))

        self.a2_run_btn = ttk.Button(
            a2, text="运行 A2 随机分岔", command=self.on_a2_run)
        self.a2_run_btn.pack(anchor=tk.W, padx=6, pady=(2, 6))
        ttk.Label(
            a2, text="提示：P-bifurcation 为 Monte Carlo 系综，耗时随 MC 数 /"
                     "维数上升；D-bifurcation 为单条 λ₁ 曲线，轻量。",
            foreground="#666", justify=tk.LEFT, wraplength=600
        ).pack(anchor=tk.W, padx=6, pady=(0, 6))

    # ------------------------------------------------------------------
    # A2 · 随机分岔（P / D-bifurcation，GUI 接线）
    # ------------------------------------------------------------------
    def on_a2_run(self):
        """A2 随机分岔：解析系统后启后台线程（D / P 两种模式）。"""
        if not self.app._require_idle():
            return
        system = self.app.on_parse()
        if system is None:
            return
        try:
            mode = self.a2_mode_var.get()
            pname = self.a2_param_cb.get().strip()
            if not pname or pname not in system.params:
                raise ValueError("请先在『建模』页解析系统并选择分岔参数")
            lo, hi = self._cont_parse_range(self.a2_range_var.get())
            ic_txt = self.a2_ic_var.get().strip()
            ic = self.parse_guess(ic_txt, system.dim) if ic_txt \
                else [0.0] * system.dim
            n = int(round(float(self.a2_n_var.get())))
            if n < 2:
                raise ValueError("扫描点数 N 至少为 2")
            if n > 200:
                raise ValueError("扫描点数 N 过大(>200)，耗时过长")
            tt = float(self.a2_tt_var.get())
            tw = float(self.a2_tw_var.get())
            dt = float(self.a2_dt_var.get())
            if not (dt > 0):
                raise ValueError("dt 必须为正")
            if mode == "D":
                cfg = {"mode": "D", "param": pname, "lo": lo, "hi": hi,
                       "ic": ic, "n_scan": n, "t_trans": tt,
                       "t_win": tw, "dt": dt}
            else:
                stat = self.a2_stat_var.get()
                rec = self.a2_rec_var.get().strip()
                try:
                    rv = int(rec) if str(rec).lstrip("-").isdigit() \
                        else system.variables.index(rec)
                except ValueError:
                    # ⚠️ 原来这里静默取 rv=0 ⇒ 统计了**另一个**变量,
                    #    结论是错的但界面显示"完成"。上层已有
                    #    `except ValueError → 弹窗`, 抛出来让用户看到。
                    raise ValueError(
                        f"记录变量 {rec!r} 不在系统变量 "
                        f"{list(system.variables)} 中")
                nmc = int(round(float(self.a2_nmc_var.get())))
                if nmc < 100:
                    raise ValueError("P·MC 数至少为 100")
                if nmc > 20000:
                    raise ValueError("P·MC 数过大(>20000)")
                thr = float(self.a2_thr_var.get())
                cfg = {"mode": "P", "param": pname, "lo": lo, "hi": hi,
                       "ic": ic, "stat": stat, "record_var": rv, "n": n,
                       "n_mc": nmc, "t_trans": tt, "t_win": tw, "dt": dt,
                       "bimodal_thresh": thr}
        except ValueError as exc:
            messagebox.showwarning("A2 随机分岔", str(exc))
            return

        self.app.token = CancelToken()          # 供顶部『停止』按钮中止
        cfg["token"] = self.token
        self.app._set_running(True)
        self.a2_run_btn.configure(state=tk.DISABLED)
        self.app._log("=" * 60)
        self.app._log(f"[A2 随机分岔] 模式={mode}，扫描 {pname} ∈ "
                      f"[{lo:g},{hi:g}] …")
        self.app.worker = threading.Thread(target=self._run_a2,
                                           args=(system, cfg), daemon=True)
        self.app.worker.start()

    def _run_a2(self, system, cfg):
        """后台线程: 调用 sbifur 引擎，结果回传 msgq（复用 codim 显示通道）。"""
        try:
            from dynanasys import sbifur as _sb
            if cfg["mode"] == "D":
                res = _sb.D_bifurcation(
                    system, cfg["param"], cfg["lo"], cfg["hi"], ic=cfg["ic"],
                    n_scan=cfg["n_scan"], t_trans=cfg["t_trans"],
                    t_win=cfg["t_win"], dt=cfg["dt"])
                txt = _sb.format_report(system, d_res=res)
                figs = self._a2_d_figs(res)
            else:
                res = _sb.P_bifurcation(
                    system, cfg["param"], cfg["lo"], cfg["hi"], n=cfg["n"],
                    stat=cfg["stat"], ic=cfg["ic"], n_mc=cfg["n_mc"],
                    t_trans=cfg["t_trans"], t_win=cfg["t_win"],
                    dt=cfg["dt"], record_var=cfg["record_var"],
                    bimodal_thresh=cfg["bimodal_thresh"])
                txt = _sb.format_report(system, p_res=res)
                figs = self._a2_p_figs(res, cfg["bimodal_thresh"])
            self.put(("codim", figs, txt))
        except ValueError as exc:
            self.put(("codim", [], f"[错误] {exc}"))
        except Exception as exc:
            import traceback
            self.put(("codim", [],
                      "[错误] " + traceback.format_exc(limit=4)))

    def _a2_d_figs(self, res):
        """A2 D-bifurcation: λ₁ 扫描曲线 + 变号区间/根标注。"""
        p = np.asarray(res["scan_p"], float)
        lam = np.asarray(res["scan_lam"], float)
        fig, ax = plotting.new_fig()
        ax.axhline(0.0, color="#888888", lw=0.8)
        ax.plot(p, lam, "-o", ms=3, color="#1f77b4",
                label=r"$\lambda_1(p)$")
        if res["found"] and res["bracket"] is not None:
            b = res["bracket"]
            ax.axvspan(b[0], b[1], color="#ffd54f", alpha=0.35,
                       label="变号区间")
            if res["p_star"] is not None:
                ax.axvline(res["p_star"], color="#d62728", ls="--", lw=1.2,
                           label=f"$p^*={res['p_star']:.4g}$")
        ax.set_xlabel(rf"Parameter ${res['param']}$")
        ax.set_ylabel(r"$\lambda_1$")
        ax.set_title(r"A2 · D-bifurcation ($\lambda_1$ vs $p$)", fontsize=11)
        plotting.top_legend(ax, ncol=3, fontsize=8)
        return [("A2 D-bifurcation λ₁", fig)]

    def _a2_p_figs(self, res, thr):
        """A2 P-bifurcation: 不变测度统计量曲线 + 阈值/候选标注。"""
        p = np.asarray(res["p"], float)
        s = np.asarray(res["stat_vals"], float)
        stat = res["stat"]
        fig, ax = plotting.new_fig()
        ax.plot(p, s, "-o", ms=3, color="#2ca02c",
                label=f"{stat}({res['record']})")
        if stat == "bimodal":
            ax.axhline(thr, color="#d62728", ls="--", lw=1.0,
                       label="双峰阈值")
        for c in res.get("candidates", []):
            ax.axvline(float(c), color="#d62728", lw=1.0)
        ax.set_xlabel(rf"Parameter ${res['param']}$")
        ax.set_ylabel(stat)
        ax.set_title("A2 · P-bifurcation (invariant measure statistic)",
                     fontsize=11)
        plotting.top_legend(ax, ncol=3, fontsize=8)
        return [("A2 P-bifurcation", fig)]

    def run(self, kind):
        """A3 计算 l1 / A4 余维-2 扫描：解析系统后启后台线程"""
        if not self.app._require_idle():
            return
        system = self.app.on_parse()
        if system is None:
            return
        try:
            if kind == "l1":
                pname = self.codim_p_var.get().strip()
                if pname not in system.params:
                    raise ValueError("请先在『建模』页解析系统并选择分岔参数")
                pval = float(self.codim_val_var.get().strip() or "0")
                guess = self.parse_guess(self.codim_guess_var.get(), system.dim)
                cfg = {"kind": "l1", "pname": pname, "pval": pval, "guess": guess}
                btn = self.codim_run_btn
            else:
                p1 = self.codim2_p1_var.get().strip()
                p2 = self.codim2_p2_var.get().strip()
                if p1 not in system.params or p2 not in system.params:
                    raise ValueError("请先在『建模』页解析系统并选择两个扫描参数")
                if p1 == p2:
                    raise ValueError("参数1 与参数2 不能相同")
                r1 = self.parse_range(self.codim2_r1_var.get(), "参数1")
                r2 = self.parse_range(self.codim2_r2_var.get(), "参数2")
                guess = self.parse_guess(self.codim2_guess_var.get(), system.dim)
                cfg = {"kind": "scan", "p1": p1, "p2": p2,
                       "r1": r1, "r2": r2, "guess": guess}
                btn = self.codim_run2_btn
        except ValueError as exc:
            messagebox.showwarning("余维分岔", str(exc))
            return

        self.app._set_running(True)
        btn.configure(state=tk.DISABLED)
        # 线程若起不来, 必须把按钮与运行态复原 ——
        # 否则「计算 l1 / 余维-2 扫描」会永久卡在灰色不可用
        try:
            self.app._log("=" * 60)
            self.app._log("[余维分岔] " + ("计算 Hopf l1 …" if kind == "l1"
                                      else f"扫描 {p1}×{p2} …"))
            self.app.worker = threading.Thread(target=self._run,
                                           args=(system, cfg), daemon=True)
            self.app.worker.start()
        except Exception:
            btn.configure(state=tk.NORMAL)
            self.app._set_running(False)
            raise

    def _run(self, system, cfg):
        """后台线程: A3 算 l1 / A4 网格扫描余维-2 分岔"""
        try:
            if cfg["kind"] == "l1":
                self.put(("codim", [], self.report_l1(system, cfg)))
            else:
                txt, figs = self.run_scan(system, cfg)
                self.put(("codim", figs, txt))
        except ValueError as exc:
            self.put(("codim", [], f"[错误] {exc}"))
        except Exception as exc:
            import traceback
            self.put(("codim", [],
                           "[错误] " + traceback.format_exc(limit=4)))

    def parse_range(self, s, tag):
        """解析『起点,终点,点数』；返回 np.ndarray 或 raise ValueError"""
        parts = [p.strip() for p in str(s).replace(";", ",").split(",")]
        parts = [p for p in parts if p]
        if len(parts) != 3:
            raise ValueError(f"{tag} 范围格式应为『起点,终点,点数』，例如 0,6,25")
        try:
            a, b = float(parts[0]), float(parts[1])
            n = int(round(float(parts[2])))
        except ValueError:
            raise ValueError(f"{tag} 范围含非法数值: '{s}'")
        if n < 2:
            raise ValueError(f"{tag} 点数至少为 2")
        if n > 400:
            raise ValueError(f"{tag} 点数过大(>400)，扫描耗时过长")
        if a == b:
            raise ValueError(f"{tag} 起点与终点不能相同")
        return np.linspace(a, b, n)

    def parse_guess(self, s, dim):
        """解析平衡点初值；空串 → 原点"""
        s = str(s).strip()
        if not s:
            return [0.0] * dim
        vals = [float(x) for x in s.replace(";", ",").split(",") if x.strip()]
        if len(vals) != dim:
            raise ValueError(f"平衡点初值应有 {dim} 个分量（系统维数），当前 {len(vals)} 个")
        return vals

    def report_l1(self, system, cfg):
        """A3: 求平衡点 → 算 l1 → 输出报告文本"""
        from dynanasys import normalform as _nf
        from dynanasys import floquet
        pname, pval, guess = cfg["pname"], cfg["pval"], cfg["guess"]
        P = [system.params[p] for p in system.param_names]
        P[system.param_names.index(pname)] = float(pval)
        f, jac = floquet.system_fjac(system, P)
        x0 = _nf.find_equilibrium(f, jac, guess)
        if x0 is None:
            raise ValueError("牛顿法未收敛到平衡点，请调整『平衡点初值』后重试")
        f0 = np.asarray(f(0.0, x0), dtype=float)
        J = np.asarray(jac(0.0, x0), dtype=float)
        ev = np.linalg.eigvals(J)
        l1, crit = _nf.hopf_l1_from_system(system, x0, pname, pval)

        lines = ["=== A3 · Hopf 一阶 Lyapunov 系数 l1 (Kuznetsov 中心流形) ===",
                 f"系统: {system.dim} 维, 变量 {list(system.variables)}",
                 f"分岔参数: {pname} = {pval:g}", "-" * 56,
                 f"平衡点 x* = ({', '.join(f'{v:.8g}' for v in x0)})",
                 f"残差 ||f(x*)||∞ = {np.linalg.norm(f0, np.inf):.3e}",
                 f"Jacobian 特征值: " +
                 ", ".join(f"{v.real:+.6f}{v.imag:+.6f}j" for v in ev),
                 "-" * 56]
        if l1 is None:
            lines += ["l1 = None",
                      "该点不存在纯虚特征值对（或 <p,q> 退化），不是 Hopf 点。"]
        else:
            tag = "超临界（稳定极限环）" if crit == "supercritical" \
                else "亚临界（不稳定极限环）"
            lines += [f"l1 = {l1:+.8f}", f"临界性: {tag}",
                      "-" * 56,
                      "注: l1 依赖右特征向量的归一化, 此处采用 Kuznetsov 约定",
                      "    <q,q>=1; l1 的**符号**与临界性对应, 量值随归一化变化。"]
        return "\n".join(lines)

    def run_scan(self, system, cfg):
        """A4: 双参数网格扫描 → 报告文本 + 分类图/l1 图"""
        from dynanasys import codim2 as _cd2
        from dynanasys import plotting
        p1, p2 = cfg["p1"], cfg["p2"]
        scan = _cd2.scan_codim2(system, p1, p2, cfg["r1"], cfg["r2"], cfg["guess"])
        txt = _cd2.report(scan)
        figs = self.scan_figs(scan)
        return txt, figs

    def scan_figs(self, scan):
        """把扫描结果画成两张图: 分类图 + l1 / 折叠系数图

        用 dynanasys.plotting 的 Figure(非 pyplot), 与本项目其余绘图一致,
        可在后台线程安全创建, 之后由 TkAgg 画布挂到界面。
        """
        from matplotlib.colors import ListedColormap, BoundaryNorm
        p1v = np.asarray(scan["p1_vals"], float)
        p2v = np.asarray(scan["p2_vals"], float)
        cls = np.asarray(scan["cls"], dtype=object)
        codes = np.full(cls.shape, np.nan)
        code_map = {"none": 0, "eq": 1, "fold": 2, "bt": 3, "hopf": 4}
        for i in range(cls.shape[0]):
            for j in range(cls.shape[1]):
                codes[i, j] = code_map.get(str(cls[i, j]), 0)
        grid_ok = p1v.size >= 2 and p2v.size >= 2

        def axes_label(ax, title):
            ax.set_xlabel(rf"Parameter ${scan['p1']}$")
            ax.set_ylabel(rf"Parameter ${scan['p2']}$")
            ax.set_title(title, fontsize=11)

        figs = []
        # --- 图1: 余维-1 分类图 ---
        fig, ax = plotting.new_fig()
        cmap = ListedColormap(["#e0e0e0", "#ffffff", "#1f77b4", "#9467bd", "#2ca02c"])
        norm = BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5, 4.5], cmap.N)
        if grid_ok:
            ax.pcolormesh(p1v, p2v, np.ma.masked_invalid(codes),
                          cmap=cmap, norm=norm, shading="nearest")
        axes_label(ax, "Codim-1 classification map")
        ax.plot([], [], "s", color="#e0e0e0", label="no equilibrium")
        ax.plot([], [], "s", color="#ffffff", label="regular (eq)")
        ax.plot([], [], "s", color="#1f77b4", label="fold")
        ax.plot([], [], "s", color="#9467bd", label="Takens-Bogdanov")
        ax.plot([], [], "s", color="#2ca02c", label="Hopf")
        for cand, mk, lb in ((scan["cusp"], "o", "cusp"),
                             (scan["bt"], "s", "BT"),
                             (scan["gh"], "^", "generalized Hopf")):
            if len(cand):
                ax.scatter([c[0] for c in cand], [c[1] for c in cand],
                           s=70, facecolors="none", edgecolors="#d62728",
                           marker=mk, linewidths=1.6, label=lb, zorder=5)
        plotting.top_legend(ax, ncol=3, fontsize=7)
        figs.append(("余维-2 分类图", fig))

        # --- 图2: l1 / 折叠系数 ---
        l1g = np.asarray(scan["l1"], float)
        ag = np.asarray(scan["a"], float)
        Z = np.where(np.isfinite(l1g), l1g, ag)
        fig2, ax2 = plotting.new_fig()
        if grid_ok and np.any(np.isfinite(Z)):
            v = float(np.nanmax(np.abs(Z[np.isfinite(Z)]))) or 1.0
            im = ax2.pcolormesh(p1v, p2v, np.ma.masked_invalid(Z),
                                cmap="RdBu_r", vmin=-v, vmax=v, shading="nearest")
            fig2.colorbar(im, ax=ax2, fraction=0.046, pad=0.04,
                          label=r"$l_1$ (Hopf)  /  fold coeff $a$")
        else:
            ax2.text(0.5, 0.5, "no Hopf / fold point in this grid",
                     ha="center", va="center", transform=ax2.transAxes)
        axes_label(ax2, r"$l_1$ (Hopf)  /  fold coefficient $a$")
        figs.append(("余维-2 l1 / 折叠系数图", fig2))
        return figs

    def set_result(self, txt):
        self.codim_result.configure(state=tk.NORMAL)
        self.codim_result.delete("1.0", tk.END)
        self.codim_result.insert("1.0", txt)
        self.codim_result.configure(state=tk.DISABLED)

    def _cont_parse_range(self, s, tag="参数范围"):
        """解析『起点,终点』；返回 (float, float) 或 raise ValueError"""
        parts = [p.strip() for p in str(s).replace(";", ",").split(",")]
        parts = [p for p in parts if p]
        if len(parts) != 2:
            raise ValueError(f"{tag} 格式应为『起点,终点』，例如 0,6")
        try:
            a, b = float(parts[0]), float(parts[1])
        except ValueError:
            raise ValueError(f"{tag} 含非法数值: '{s}'")
        if not (np.isfinite(a) and np.isfinite(b)):
            raise ValueError(f"{tag} 必须有限")
        return a, b

    def on_cont_run(self):
        """A1 FDE 严格延续：解析系统后启后台线程"""
        if not self.app._require_idle():
            return
        system = self.app.on_parse()
        if system is None:
            return
        try:
            pname = self.cont_p_var.get().strip()
            if pname not in system.params:
                raise ValueError("请先在『建模』页解析系统并选择延续参数")
            mu_start, mu_end = self._cont_parse_range(self.cont_r_var.get())
            guess = self.parse_guess(self.cont_guess_var.get(), system.dim)
            ds_txt = self.cont_ds_var.get().strip() or "0.05"
            try:
                ds0 = float(ds_txt)
            except ValueError:
                raise ValueError(f"弧长步长 ds 含非法数值: '{ds_txt}'")
            if not (ds0 > 0):
                raise ValueError("弧长步长 ds 必须为正")
            if ds0 > 0.5:
                raise ValueError("弧长步长 ds 过大(>0.5)，建议 0.01~0.1")
            # 最大弧长步长 ds_max(留空 = 不限): 延拓时步长每步放大 1.6 倍,
            # 不设上限时点数很少(十几点), α*(μ) 曲线会有明显折线感;
            # 设一个上限(如 0.001)可拿到数百点, 曲线光滑。
            dsmax_txt = self.cont_dsmax_var.get().strip()
            ds_max = None
            if dsmax_txt:
                try:
                    ds_max = float(dsmax_txt)
                except ValueError:
                    raise ValueError(f"最大步长 ds_max 含非法数值: '{dsmax_txt}'")
                if not (ds_max > 0):
                    raise ValueError("最大步长 ds_max 必须为正")
                if ds_max > ds0:
                    raise ValueError(
                        f"最大步长 ds_max({ds_max:g}) 不应大于弧长步长 ds({ds0:g})")
            a_txt = self.cont_alpha_var.get().strip()
            alpha = None
            if a_txt:
                try:
                    alpha = float(a_txt)
                except ValueError:
                    raise ValueError(f"阶数 α 含非法数值: '{a_txt}'")
                if not (0.0 < alpha <= 1.5):
                    raise ValueError("阶数 α 应在 (0, 1.5] 内")
            cfg = {"kind": "cont", "pname": pname,
                   "mu_start": mu_start, "mu_end": mu_end,
                   "guess": guess, "ds0": ds0, "ds_max": ds_max,
                   "alpha": alpha}
        except ValueError as exc:
            messagebox.showwarning("FDE 严格延续", str(exc))
            return

        self.app.token = CancelToken()          # 供顶部『停止』按钮中止延拓
        cfg["token"] = self.token
        self.app._set_running(True)
        self.cont_run_btn.configure(state=tk.DISABLED)
        self.app._log("=" * 60)
        self.app._log(f"[A1 延拓] {pname} ∈ [{mu_start:g}, {mu_end:g}] …")
        self.app.worker = threading.Thread(target=self._run_cont,
                                       args=(system, cfg), daemon=True)
        self.app.worker.start()

    def _run_cont(self, system, cfg):
        """后台线程: A1 伪弧长延拓 + 分岔点定位"""
        try:
            from dynanasys import fdecont as _fc
            token = cfg.get("token")
            res = _fc.continue_branch(
                system, cfg["pname"], cfg["mu_start"], cfg["mu_end"],
                cfg["guess"], alpha=cfg["alpha"], ds0=cfg["ds0"],
                ds_max=cfg.get("ds_max") or 0.5,
                max_points=3000,
                should_stop=(lambda: bool(token.cancelled)) if token else None)
            txt = _fc.report(res, system)
            figs = _fc.branch_figures(res)
            self.put(("codim", figs, txt))
        except ValueError as exc:
            self.put(("codim", [], f"[错误] {exc}"))
        except Exception as exc:
            import traceback
            self.put(("codim", [],
                           "[错误] " + traceback.format_exc(limit=4)))
