# -*- coding: utf-8 -*-
"""系统定义页面板 —— dynsys60（2.0 分数阶）

从 `run_gui.py` 搬出 `_build_system_tab` 135 行 + 16 个控件。**代码逐行原样搬迁**。

本页是**全局配置的源头**：积分时长 T / 采样点数 / 方程 / 初值 / 参数 /
图片尺寸 / 输出目录都被别的页读。

⚠️ 与 dynsys50 的差异（**不要照抄 1.0 的面板**）：
  · 有 `alpha_var`（分数阶阶次，1.0 无此控件）
  · `plot_t0_var` / `plot_t1_var` / `ts_ypad_var`（时序图显示参数）
    **仍在本页** —— dynsys50 已归位到基础分析页，dynsys60 未做。
    这是版本差异，不在搬迁范围内。

共用依赖（`_grid_row` 等）本页**不用**；`on_parse` / `on_identify` 是
全局动作（多页共用），故经 `self.app.` 调用。
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from dynanasys.gui_panel import Panel


class SystemPanel(Panel):
    # 系统定义页

    tag = "sys"
    prefix = "sys_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)
        self.on_sys_kind()          # 初始化 α 输入框的禁用态与随机面板隐藏

        # _example_dir 是 run_gui 的顶层函数, 惰性 import 避免循环依赖
        from run_gui import _example_dir
    def build(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="系统定义")

        ttk.Label(f, text="微分方程 (每行一个):").pack(anchor=tk.W)
        self.eq_text = tk.Text(f, height=6, font=("Consolas", 11), wrap=tk.NONE)
        self.eq_text.pack(fill=tk.X, pady=(0, 6))

        row = ttk.Frame(f)
        row.pack(fill=tk.X, pady=2)
        ttk.Label(row, text="变量:").pack(side=tk.LEFT)
        self.var_var = tk.StringVar(value="x, y, z")
        ttk.Entry(row, textvariable=self.var_var, width=22).pack(side=tk.LEFT, padx=4)
        ttk.Button(row, text="识别参数",
                   command=self.app.on_identify).pack(side=tk.LEFT, padx=10)
        ttk.Button(row, text="解析并校验",
                   command=self.app.on_parse).pack(side=tk.LEFT)

        arow = ttk.Frame(f)
        arow.pack(fill=tk.X, pady=(2, 0))
        ttk.Label(arow, text="阶数 α:").pack(side=tk.LEFT)
        self.alpha_var = tk.StringVar(value="1")
        self.alpha_entry = ttk.Entry(arow, textvariable=self.alpha_var, width=10)
        self.alpha_entry.pack(side=tk.LEFT, padx=4)
        self.alpha_hint = ttk.Label(
            arow,
            text="(1 = 整数阶; 0<α<1 为分数阶 Caputo 系统。也可直接在方程"
                 "左端写 D^0.9 x = ... / dx/dt^0.9 = ...)",
            foreground="#666")
        self.alpha_hint.pack(side=tk.LEFT)

        # ---- 系统类型(整数阶 / 分数阶 / 随机系统) ----
        # 三个互斥选项用 Radiobutton 表达; 默认整数阶。
        # 选中"分数阶"才启用阶数 α 输入框; 选中"随机系统"展开随机专属设置。
        trow = ttk.Frame(f)
        trow.pack(fill=tk.X, pady=(8, 0))
        ttk.Label(trow, text="系统类型:").pack(side=tk.LEFT)
        # 初值必须是 Radiobutton 的 value("int"), 否则三个按钮都处于
        # 未选中态(视觉上空白), 虽然走 else 分支行为碰巧正确。
        self.sys_kind = tk.StringVar(value="int")
        kinds = [("整数阶", "int"), ("分数阶", "frac"), ("随机系统", "sde")]
        for text, val in kinds:
            ttk.Radiobutton(trow, text=text, value=val,
                            variable=self.sys_kind,
                            command=self.on_sys_kind).pack(side=tk.LEFT,
                                                           padx=(6, 0))

        # ---- 随机系统专属设置(默认隐藏) ----
        self.sde_frame = ttk.LabelFrame(f, text="随机系统设置 (SDE)")
        self.sde_frame.pack(fill=tk.X, pady=(8, 0))
        self.sde_frame.pack_forget()          # 初始隐藏

        r1 = ttk.Frame(self.sde_frame)
        r1.pack(fill=tk.X, pady=2)
        ttk.Label(r1, text="积分方法:").pack(side=tk.LEFT)
        self.sd_method_var = tk.StringVar(value="em")
        self.sd_method_cb = ttk.Combobox(
            r1, textvariable=self.sd_method_var, width=16, state="readonly",
            values=("em", "milstein"))
        self.sd_method_cb.pack(side=tk.LEFT, padx=4)
        ttk.Label(r1, text="(em=Euler-Maruyama 强阶0.5; "
                           "milstein=对角乘法噪声 强阶1.0)").pack(side=tk.LEFT)

        r2 = ttk.Frame(self.sde_frame)
        r2.pack(fill=tk.X, pady=2)
        ttk.Label(r2, text="MC 轨道数:").pack(side=tk.LEFT)
        self.sd_nmc_var = tk.StringVar(value="20")
        ttk.Entry(r2, textvariable=self.sd_nmc_var, width=8).pack(
            side=tk.LEFT, padx=4)
        ttk.Label(r2, text="步长 dt:").pack(side=tk.LEFT, padx=(12, 0))
        self.sd_dt_var = tk.StringVar(value="0.005")
        ttk.Entry(r2, textvariable=self.sd_dt_var, width=8).pack(
            side=tk.LEFT, padx=4)
        ttk.Label(r2, text="随机种子:").pack(side=tk.LEFT, padx=(12, 0))
        self.sd_seed_var = tk.StringVar(value="20260101")
        ttk.Entry(r2, textvariable=self.sd_seed_var, width=10).pack(
            side=tk.LEFT, padx=4)

        ttk.Label(
            self.sde_frame,
            text="噪声写在方程右端:  + sigma*dW (加性) / + sigma*x*dW (乘性) / "
                 "+ s1*dW1 + s2*dW2 (多通道); 圆圈记号 o 或 ∘ 表示 "
                 "Stratonovich。参数表里的 sigma 即噪声强度。",
            foreground="#666", wraplength=540, justify=tk.LEFT
        ).pack(anchor=tk.W, pady=(4, 2))

        ttk.Label(f, text="参数取值:").pack(anchor=tk.W, pady=(8, 0))
        self.param_frame = ttk.Frame(f)
        self.param_frame.pack(fill=tk.X)

        icf = ttk.Frame(f)
        icf.pack(fill=tk.X, pady=(8, 0))
        ttk.Label(icf, text="初值 (每行一组, 多组则画在一起):").pack(anchor=tk.W)
        self.ic_text = tk.Text(icf, height=3, font=("Consolas", 11))
        self.ic_text.pack(fill=tk.X)

        tf = ttk.Frame(f)
        tf.pack(fill=tk.X, pady=(8, 0))
        ttk.Label(tf, text="积分时长 T:").pack(side=tk.LEFT)
        self.t_end_var = tk.StringVar(value="300")
        ttk.Entry(tf, textvariable=self.t_end_var, width=8).pack(side=tk.LEFT, padx=4)
        ttk.Label(tf, text="采样点数:").pack(side=tk.LEFT, padx=(12, 0))
        self.npts_var = tk.StringVar(value="14000")
        ttk.Entry(tf, textvariable=self.npts_var, width=8).pack(side=tk.LEFT, padx=4)
        ttk.Label(tf, text="只画时间区间:").pack(side=tk.LEFT, padx=(12, 0))
        self.plot_t0_var = tk.StringVar(value="")
        ttk.Entry(tf, textvariable=self.plot_t0_var, width=8).pack(side=tk.LEFT, padx=4)
        ttk.Label(tf, text="~").pack(side=tk.LEFT)
        # 结束时间默认跟随积分时长(轨迹的最后一个时间点);
        # 用户一旦手动改过, 就不再被T 的后续改动覆盖。
        self.plot_t1_var = tk.StringVar(value=self.t_end_var.get())
        self._plot_t1_manual = False
        self._t1_syncing = False          # 程序化回填标记, 防止被当成用户编辑
        ttk.Entry(tf, textvariable=self.plot_t1_var, width=8).pack(side=tk.LEFT, padx=4)
        # 时序图纵轴上下留白(比例系数 k, 留白=k*(变量振幅); 默认0=现行方案)
        yf = ttk.Frame(f)
        yf.pack(fill=tk.X, pady=(2, 0))
        ttk.Label(yf, text="时序图上下留白:").pack(side=tk.LEFT)
        self.ts_ypad_var = tk.StringVar(value="0")
        ttk.Entry(yf, textvariable=self.ts_ypad_var, width=8).pack(
            side=tk.LEFT, padx=4)
        ttk.Label(yf, text="(×振幅, 默认0=现行; 负=裁切)").pack(side=tk.LEFT)

        def _t1_edited(*_a):
            if not self._t1_syncing:
                self._plot_t1_manual = True

        def _t_changed(*_a):
            if not self._plot_t1_manual:
                self._t1_syncing = True
                try:
                    self.plot_t1_var.set(self.t_end_var.get().strip())
                finally:
                    self._t1_syncing = False

        self.plot_t1_var.trace_add("write", _t1_edited)
        self.t_end_var.trace_add("write", _t_changed)

 # ---------- 图片尺寸: 长度 / 宽度 / DPI ----------
        sf = ttk.LabelFrame(f, text="图片尺寸")
        sf.pack(fill=tk.X, pady=(8, 0))
        ttk.Label(sf, text="长度:").grid(row=0, column=0, sticky=tk.W, pady=2)
        self.fig_w_var = tk.StringVar(value="500")
        ttk.Entry(sf, textvariable=self.fig_w_var, width=7).grid(
            row=0, column=1, sticky=tk.W, padx=4)
        ttk.Label(sf, text="宽度:").grid(row=0, column=2, sticky=tk.W,
                                         padx=(10, 0))
        self.fig_h_var = tk.StringVar(value="400")
        ttk.Entry(sf, textvariable=self.fig_h_var, width=7).grid(
            row=0, column=3, sticky=tk.W, padx=4)
        ttk.Label(sf, text="DPI:").grid(row=0, column=4, sticky=tk.W,
                                        padx=(10, 0))
        self.dpi_var = tk.StringVar(value="300")
        ttk.Combobox(sf, textvariable=self.dpi_var, width=6,
                     values=["100", "200", "300", "600"]).grid(
            row=0, column=5, sticky=tk.W, padx=4)
        ttk.Label(sf, text="长度/宽度: 版面尺寸(对应 Maple size=[500,400]);\n"
                           "导出像素 = 尺寸×DPI/100, 如 500×400 @300dpi "
                           "= 1500×1200 像素",
                  foreground="#666", justify=tk.LEFT).grid(
            row=1, column=0, columnspan=6, sticky=tk.W, pady=(2, 0))


        nf = ttk.Frame(f)
        nf.pack(fill=tk.X, pady=(8, 0))
        ttk.Label(nf, text="模型简介 (保存到模型列表时一并记录, 可选):").pack(
            anchor=tk.W)
        self.note_text = tk.Text(nf, height=2, font=("Microsoft YaHei", 10),
                                 wrap=tk.WORD)
        self.note_text.pack(fill=tk.X)

        # 底部信息行: 紧跟在「模型简介」下方、高度收窄, 不挤占上方输入区
        info_row = ttk.Frame(f)
        info_row.pack(fill=tk.X, pady=(8, 0))

        info_l = ttk.Frame(info_row)
        info_l.pack(side=tk.LEFT, fill=tk.X)
        ttk.Label(info_l, text="系统信息:", foreground="#555").pack(anchor=tk.W)
        self.sys_info = tk.Text(info_l, height=8, width=40,
                                font=("Consolas", 10),
                                relief=tk.FLAT, bg="#f6f6f6")
        self.sys_info.pack(fill=tk.X)
        self.sys_info.configure(state=tk.DISABLED)

        info_r = ttk.Frame(info_row)
        info_r.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 0))
        ttk.Label(info_r, text="分析结果 (解析后自动计算):",
                  foreground="#555").pack(anchor=tk.W)
        self.eq_info = tk.Text(info_r, height=8, width=46, font=("Consolas", 10),
                               relief=tk.FLAT, bg="#f6f6f6", fg="#8a1f1f")
        self.eq_info.pack(anchor=tk.W)   # 宽度随内容自适应, 不再横向撑满
        self.eq_info.configure(state=tk.DISABLED)

    def on_sys_kind(self):
        """系统类型切换: 分数阶才启用 α 输入框; 随机系统展开随机设置"""
        kind = self.sys_kind.get()
        if kind == "frac":
            self.alpha_entry.config(state="normal")
            self.alpha_entry.configure(foreground="#000")
            self.alpha_hint.config(
                text="(分数阶: 0<α<1, Caputo 导数 + PECE 积分。"
                     "也可直接在方程左端写 D^0.9 x = ...)")
        else:
            # 整数阶/随机系统都把 α 固定为 1 并置灰, 避免误填
            self.alpha_var.set("1")
            self.alpha_entry.config(state="disabled")
            if kind == "int":
                self.alpha_hint.config(
                    text="(整数阶。当前系统类型为整数阶, α 固定为 1。"
                         "要分数阶请选上面的「分数阶」)")
            else:
                self.alpha_hint.config(
                    text="(随机系统: 不确定性来自噪声, 阶数固定为 1。"
                         "要分数阶随机系统请用方程左端 D^0.9 x = ...")
        if kind == "sde":
            self.sde_frame.pack(fill=tk.X, pady=(8, 0),
                                after=self.alpha_hint.master)
        else:
            self.sde_frame.pack_forget()
