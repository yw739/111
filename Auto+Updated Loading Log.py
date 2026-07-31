#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Fri Jul 31 12:58:29 2026

@author: wangyuxi
"""

import os
import numpy as np
import pandas as pd
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import datetime


USEFUL_COLUMN_INDEXES = [0, 2, 12, 13, 14, 15, 16]


def linearize(delta):
    return 1000 * np.log1p(delta / 1000)

class CalibrationGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("GOPTICAS Data Processing")
        self.geometry("1100x780")
        self.minsize(900, 620)

        self.raw_df = None
        self.result_df = None
        self.calibration_time = None   

        self.input_path = tk.StringVar()
        self.output_dir = tk.StringVar()
        self.var_a = tk.StringVar(value="1.1526")
        self.var_b = tk.StringVar(value="-0.8716")
        self.var_c = tk.StringVar(value="1.1662")
        self.var_d = tk.StringVar(value="-0.3895")
        self.var_lambda = tk.StringVar(value="0.528")
        self.var_n_minutes = tk.StringVar(value="5")
        self.upload_time_var = tk.StringVar(value="Uploaded at: --")

        self.var_avg_window = tk.StringVar(value="30")

       
        self.auto_refresh_var = tk.BooleanVar(value=False)
        self.refresh_interval_var = tk.StringVar(value="5")   
        self._auto_job = None       
        self._last_mtime = None     

        self._build_ui()

    def _build_ui(self):
        file_frame = ttk.LabelFrame(self, text="Data file/output Settings")
        file_frame.pack(fill="x", padx=10, pady=(10, 5))

        ttk.Label(file_frame, text="Source file").grid(
            row=0, column=0, sticky="w", padx=5, pady=4
        )
        ttk.Entry(file_frame, textvariable=self.input_path, width=65).grid(
            row=0, column=1, padx=5, pady=4, sticky="we"
        )
        ttk.Button(file_frame, text="Choose File", command=self.browse_file).grid(
            row=0, column=2, padx=5, pady=4
        )
        ttk.Button(file_frame, text="Load", command=self.load_file).grid(
            row=0, column=3, padx=5, pady=4
        )

        ttk.Label(file_frame, text="Output folder").grid(
            row=1, column=0, sticky="w", padx=5, pady=4
        )
        ttk.Entry(file_frame, textvariable=self.output_dir, width=65).grid(
            row=1, column=1, padx=5, pady=4, sticky="we"
        )
        ttk.Button(
            file_frame, text="Select folder", command=self.browse_output
        ).grid(row=1, column=2, padx=5, pady=4, columnspan=2, sticky="w")

        file_frame.columnconfigure(1, weight=1)

        ttk.Label(
            file_frame,
            textvariable=self.upload_time_var
        ).grid(
            row=2, column=0, columnspan=4,
            sticky="w", padx=5, pady=(0, 4)
        )

        coef_frame = ttk.LabelFrame(self, text="Calibration coefficients")
        coef_frame.pack(fill="x", padx=10, pady=5)

        labels_row0 = [
            ("delta'17O slope", self.var_a),
            ("delta'17O intercept", self.var_b),
            ("delta'18O slope", self.var_c),
            ("delta'18O intercept", self.var_d),
            ("lambda (λ)", self.var_lambda),
            ("Last n minutes", self.var_n_minutes),
        ]

        for i, (lab, var) in enumerate(labels_row0):
            ttk.Label(coef_frame, text=lab + " :").grid(
                row=0, column=2 * i, padx=6, pady=8, sticky="e"
            )
            ttk.Entry(coef_frame, textvariable=var, width=8).grid(
                row=0, column=2 * i + 1, padx=6, pady=8
            )

        label_row1 = ("Average interval(min)", self.var_avg_window)
        ttk.Label(coef_frame, text=label_row1[0] + " :").grid(
            row=1, column=0, padx=6, pady=8, sticky="e"
        )
        ttk.Entry(coef_frame, textvariable=label_row1[1], width=8).grid(
            row=1, column=1, padx=6, pady=8
        )

        button_frame = ttk.Frame(self)
        button_frame.pack(pady=6)

        ttk.Button(
            button_frame, text="Calibrate", command=self.run_calibration
        ).pack(fill="x", pady=(0, 4))
        ttk.Button(
            button_frame,
            text="Save",
            command=self.save_results,
        ).pack(fill="x")

       
        auto_frame = ttk.Frame(self)
        auto_frame.pack(pady=(0, 6))
        ttk.Checkbutton(
            auto_frame, text="Auto refresh & calibrate every",
            variable=self.auto_refresh_var,
            command=self.toggle_auto_refresh
        ).pack(side="left", padx=(0, 4))
        ttk.Entry(auto_frame, textvariable=self.refresh_interval_var, width=5).pack(side="left")
        ttk.Label(auto_frame, text="seconds").pack(side="left", padx=(4, 0))

        self.auto_status_var = tk.StringVar(value="Auto refresh: OFF")
        ttk.Label(auto_frame, textvariable=self.auto_status_var, foreground="gray").pack(
            side="left", padx=(10, 0)
        )

        
        log_frame = ttk.Frame(self)
        log_frame.pack(fill="x", padx=10, pady=(0, 6))
        ttk.Label(log_frame, text="Loading log").pack(anchor="w")

        log_inner = ttk.Frame(log_frame)
        log_inner.pack(fill="x")
        self.update_log = tk.Listbox(log_inner, height=4)
        log_scroll = ttk.Scrollbar(log_inner, orient="vertical", command=self.update_log.yview)
        self.update_log.configure(yscrollcommand=log_scroll.set)
        self.update_log.pack(side="left", fill="x", expand=True)
        log_scroll.pack(side="right", fill="y")

        table_frame = ttk.LabelFrame(self, text="Last n minutes of data")
        table_frame.pack(fill="both", expand=True, padx=10, pady=5)

        self.tree = ttk.Treeview(table_frame, show="headings")
        vsb = ttk.Scrollbar(
            table_frame, orient="vertical", command=self.tree.yview
        )
        hsb = ttk.Scrollbar(
            table_frame, orient="horizontal", command=self.tree.xview
        )
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)

        self.bottom_frame = ttk.LabelFrame(
            self, text="Average of the last n minutes"
        )
        self.bottom_frame.pack(fill="x", padx=10, pady=(5, 10))

        self.result_labels = {}
        result_keys = ["d'17O ave", "d'18O ave", "D'17O_cal ave"]

        for i, key in enumerate(result_keys):
            ttk.Label(
                self.bottom_frame,
                text=key + " :",
                font=("Arial", 11, "bold")
            ).grid(row=0, column=2 * i, padx=15, pady=10, sticky="e")

            lbl = ttk.Label(self.bottom_frame, text="--", font=("Arial", 13))
            lbl.grid(row=0, column=2 * i + 1, padx=15, pady=10, sticky="w")
            self.result_labels[key] = lbl

        for i in range(6):
            self.bottom_frame.columnconfigure(i, weight=1)

        self.clock_label = ttk.Label(
            self,
            text="",
            font=("Arial", 11),
            anchor="center"
        )
        self.clock_label.pack(pady=(0, 8))

        self.update_clock()

    def update_clock(self):
        current_time = datetime.now().strftime("%Y-%m-%d  %H:%M:%S")
        self.clock_label.config(text=current_time)
        self.after(1000, self.update_clock)

    
    def toggle_auto_refresh(self):
        if self.auto_refresh_var.get():
            try:
                interval = float(self.refresh_interval_var.get())
                if interval <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Error", "Refresh interval must be a positive number.")
                self.auto_refresh_var.set(False)
                return
            self._last_mtime = None   
            self.auto_status_var.set("Auto refresh: ON")
            self._schedule_auto_tick()
        else:
            if self._auto_job is not None:
                self.after_cancel(self._auto_job)
                self._auto_job = None
            # Clear the loading log when auto-refresh is turned off
            self.update_log.delete(0, tk.END)
            self.auto_status_var.set("Auto refresh: OFF")

    def _schedule_auto_tick(self):
        interval_ms = int(float(self.refresh_interval_var.get()) * 1000)
        self._auto_job = self.after(interval_ms, self.auto_tick)

    def auto_tick(self):
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        path = self.input_path.get().strip()
        log_msg = ""
        if path and os.path.exists(path):
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                mtime = None

            if mtime != self._last_mtime:
                self._last_mtime = mtime
                load_ok = self.load_file(silent=True)
                if load_ok:
                    cal_ok = self.run_calibration(silent=True)
                    if cal_ok:
                        n_rows = len(self.raw_df) if self.raw_df is not None else 0
                        log_msg = f"{now_str}   (Updated, {n_rows} rows loaded and calibrated)"
                    else:
                        log_msg = f"{now_str}   (Loaded but calibration failed)"
                else:
                    log_msg = f"{now_str}   (File changed but load failed)"
            else:
                log_msg = f"{now_str}   (No change)"
        else:
            log_msg = f"{now_str}   (File not found or invalid path)"

        self.update_log.insert(0, log_msg)
        if self.update_log.size() > 50:
            self.update_log.delete(50, tk.END)

        if self.auto_refresh_var.get():
            self._schedule_auto_tick()

    def browse_file(self):
        path = filedialog.askopenfilename(
            title="Select the experimental data file",
            filetypes=[
                ("CSV files", "*.csv"),
                ("Excel files", "*.xlsx *.xls"),
                ("All files", "*.*")
            ],
        )
        if path:
            self.input_path.set(path)

    def browse_output(self):
        path = filedialog.askdirectory(title="Select the output folder")
        if path:
            self.output_dir.set(path)

    def read_csv_file(self, path):

        encodings = ["utf-8-sig", "utf-8", "gbk", "gb18030"]

        for encoding in encodings:
            try:
                return pd.read_csv(path, encoding=encoding)
            except UnicodeDecodeError:
                continue

        raise ValueError("The CSV file encoding cannot be recognized. Please save the file as UTF-8 or GBK encoding and try again.")

    def load_file(self, silent=False):
        path = self.input_path.get().strip()

        if not path or not os.path.exists(path):
            if not silent:
                messagebox.showerror("Error", "Please select a valid data file first.")
            return False

        try:
            extension = os.path.splitext(path)[1].lower()

            if extension == ".csv":
                df = self.read_csv_file(path)
            elif extension in [".xlsx", ".xls"]:
                df = pd.read_excel(path)
            else:
                if not silent:
                    messagebox.showerror(
                        "Load failed",
                        "Only CSV, XLSX, and XLS files are supported."
                    )
                return False

            if df.shape[1] <= max(USEFUL_COLUMN_INDEXES):
                if not silent:
                    messagebox.showerror(
                        "Load failed",
                        "The file does not contain enough required columns."
                    )
                return False

            df = df.iloc[:, USEFUL_COLUMN_INDEXES].copy()

            df.dropna(axis=1, how="all", inplace=True)
            df.dropna(axis=0, how="all", inplace=True)

            df.columns = df.columns.astype(str).str.strip()

            try:
                n_minutes = float(self.var_n_minutes.get())

                if n_minutes <= 0:
                    raise ValueError
            except ValueError:
                if not silent:
                    messagebox.showerror(
                        "Error",
                        "Last n minutes must be greater than 0."
                    )
                return False

            self.raw_df = df
            self.result_df = None

            preview_df = self.get_last_n_minutes_data(df, n_minutes)
            self.populate_table(preview_df)

            self.upload_time_var.set(
                f"Uploaded at: {datetime.now().strftime('%m/%d/%Y %H:%M:%S')}"
            )
            return True

        except Exception as e:
            if silent:
                self.upload_time_var.set(f"Auto-load failed: {e}")
            else:
                messagebox.showerror("Load failed", f"Unable to read file:\n{e}")
            return False

    def get_last_n_minutes_data(self, df, n_minutes):

        time_col = "Time Code"

        if time_col not in df.columns:
            return df.tail(max(1, int(round(n_minutes))))

        time_data = df[time_col]
        numeric_time = pd.to_numeric(time_data, errors="coerce")

        if numeric_time.notna().all():
            cutoff = numeric_time.max() - n_minutes * 60
            return df.loc[numeric_time >= cutoff].copy()

        datetime_time = pd.to_datetime(time_data, errors="coerce")

        if datetime_time.notna().all():
            cutoff = datetime_time.max() - pd.Timedelta(minutes=n_minutes)
            return df.loc[datetime_time >= cutoff].copy()

        return df.tail(max(1, int(round(n_minutes))))

    def populate_table(self, df):
        self.tree.delete(*self.tree.get_children())

        columns = list(df.columns)
        self.tree["columns"] = columns

        for col in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=130, anchor="center")

        for _, row in df.iterrows():
            values = []
            for v in row:
                if isinstance(v, (float, np.floating)):
                    values.append(f"{v:.4f}")
                else:
                    values.append(v)

            self.tree.insert("", "end", values=values)

    def run_calibration(self, silent=False):
        if self.raw_df is None:
            if not silent:
                messagebox.showerror(
                    "Error",
                    "Please select and upload the data file first."
                )
            return False

        try:
            a = float(self.var_a.get())
            b = float(self.var_b.get())
            c = float(self.var_c.get())
            d = float(self.var_d.get())
            lam = float(self.var_lambda.get())
            n_minutes = float(self.var_n_minutes.get())
        except ValueError:
            if not silent:
                messagebox.showerror(
                    "Error",
                    "Coefficients a, b, c, d, lambda and n must be numbers."
                )
            return False

        required_cols = ["Vapor d(17_16)", "Vapor d(18_16)"]

        for col in required_cols:
            if col not in self.raw_df.columns:
                if not silent:
                    messagebox.showerror(
                        "Error",
                        f"The necessary column is missing: {col}"
                    )
                return False

        df = self.raw_df.copy()

        df["Vapor d(17_16)"] = pd.to_numeric(
            df["Vapor d(17_16)"], errors="coerce"
        )
        df["Vapor d(18_16)"] = pd.to_numeric(
            df["Vapor d(18_16)"], errors="coerce"
        )

        d17_raw = linearize(df["Vapor d(17_16)"])
        d18_raw = linearize(df["Vapor d(18_16)"])

        df["d'17O_cal"] = a * d17_raw + b
        df["d'18O_cal"] = c * d18_raw + d
        df["D'17O_cal"] = (
            df["d'17O_cal"] - lam * df["d'18O_cal"]
        ) * 1000

        self.result_df = df
        self.populate_table(
            self.get_last_n_minutes_data(df, n_minutes)
        )

        avg17, avg18, avgD = self.compute_last_n_minutes(df, n_minutes)

        self.result_labels["d'17O ave"].config(text=f"{avg17:.4f}")
        self.result_labels["d'18O ave"].config(text=f"{avg18:.4f}")
        self.result_labels["D'17O_cal ave"].config(text=f"{avgD:.4f}")

        self.calibration_time = datetime.now()
        return True

    def compute_last_n_minutes(self, df, n_minutes):
        time_col = "Time Code"
        sub = None

        if time_col in df.columns:
            col_data = df[time_col]

            try:
                t = pd.to_datetime(col_data)
                cutoff = t.max() - pd.Timedelta(minutes=n_minutes)
                mask = t >= cutoff

                if mask.any():
                    sub = df[mask]
            except Exception:
                pass

            if sub is None:
                try:
                    t_num = pd.to_numeric(col_data)
                    cutoff = t_num.max() - n_minutes * 60
                    mask = t_num >= cutoff

                    if mask.any():
                        sub = df[mask]
                except Exception:
                    pass

        if sub is None or len(sub) == 0:
            n_rows = max(1, int(round(n_minutes)))
            sub = df.tail(n_rows)

        return (
            sub["d'17O_cal"].mean(),
            sub["d'18O_cal"].mean(),
            sub["D'17O_cal"].mean(),
        )

    def group_data_by_window(self, df, window_minutes):
        time_col = "Time Code"
        df_copy = df.copy()

        try:
            df_copy["_time_dt"] = pd.to_datetime(df_copy[time_col])
        except Exception:
            df_copy["_time_num"] = pd.to_numeric(df_copy[time_col], errors="coerce")
            base_time = pd.Timestamp.now()
            df_copy["_time_dt"] = base_time + pd.to_timedelta(df_copy["_time_num"], unit="s")

        freq_str = f"{window_minutes}min"

        columns_to_average = [
            col for col in df_copy.columns
            if col not in ["Time Code", "_time_dt", "_time_num"]
        ]
        for col in columns_to_average:
            df_copy[col] = pd.to_numeric(df_copy[col], errors="coerce")

        grouped = df_copy.groupby(
            pd.Grouper(key="_time_dt", freq=freq_str)
        )

        agg_result = grouped[columns_to_average].mean().reset_index()

        agg_result.rename(columns={"_time_dt": "Time_Window_Start"}, inplace=True)
        return agg_result

    def save_results(self):
        if self.result_df is None:
            messagebox.showerror(
                "No results",
                "Please run calibration before saving the results."
            )
            return

        outdir = self.output_dir.get().strip()
        if not outdir or not os.path.isdir(outdir):
            messagebox.showerror(
                "Error",
                "Please select a valid output folder before saving."
            )
            return

        try:
            window_min = float(self.var_avg_window.get())
        except ValueError:
            messagebox.showerror("Parameter error", "The segmented average window must be a number.")
            return

        avg_summary_df = self.group_data_by_window(self.result_df, window_min)

        base = os.path.splitext(os.path.basename(self.input_path.get()))[0]

       
        cal_time_str = (
            self.calibration_time.strftime("%Y%m%d_%H%M%S")
            if self.calibration_time is not None
            else datetime.now().strftime("%Y%m%d_%H%M%S")
        )

        outpath = os.path.join(
            outdir,
            f"{base}_calibrated_{cal_time_str}_avg_{int(window_min)}min.csv",
        )

        try:
            avg_summary_df.to_csv(outpath, index=False, encoding="utf-8-sig")
            messagebox.showinfo(
                "Saved",
                f"The segmented mean data has been saved（every {int(window_min)} minutes a line）:\n{outpath}"
            )
        except Exception as e:
            messagebox.showerror(
                "Saving failed",
                f"The file cannot be saved:\n{e}"
            )


if __name__ == "__main__":
    app = CalibrationGUI()
    app.mainloop()