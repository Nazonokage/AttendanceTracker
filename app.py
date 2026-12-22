#!/usr/bin/env python3
"""
Rollbook – College Attendance & Performance Tracker
Configurable terms -> per-term % -> semester % -> status bands.
"""

from __future__ import annotations

import sys
import tkinter as tk
import traceback
from tkinter import filedialog, messagebox, ttk
from typing import Dict, List, Optional, Tuple

from rollbook.excel_export import export_to_excel, import_from_excel
from rollbook.excel_preview import ExcelPreviewDialog
from rollbook.guide import GuideDialog
from rollbook.models import AttendanceProject, Subject, default_project, sample_project
from rollbook.pages import (
    AttendancePageMixin,
    ClasslistPageMixin,
    GroupingsPageMixin,
    HolidaysPageMixin,
    OverviewPageMixin,
    SeatingPageMixin,
    SettingsPageMixin,
    SharedHelpersMixin,
)
from rollbook.pages.shared import DEFAULT_STUDENT_COLUMN_ORDERS
from rollbook.storage import has_saved_project, load_project, save_project
from rollbook.ui_kit import Btn, C, apply_theme, font, label

NAV = [
    ("attendance", "Attendance", "✓", "Mark today's roll"),
    ("overview", "Overview", "◐", "Class averages and student standing"),
    ("classlist", "Class list", "≡", "Subjects and their students"),
    ("holidays", "Holidays", "★", "Dates skipped when scheduling"),
    ("seating", "Seating", "▦", "Seating arrangement & randomizer"),
    ("groupings", "Groupings", "⬡", "Visual random group generator"),
    ("settings", "Settings", "⚙", "Terms, thresholds and grading"),
]


class AttendanceApp(
    SharedHelpersMixin,
    AttendancePageMixin,
    OverviewPageMixin,
    ClasslistPageMixin,
    HolidaysPageMixin,
    SeatingPageMixin,
    GroupingsPageMixin,
    SettingsPageMixin,
    tk.Tk,
):
    def __init__(self):
        super().__init__()
        self.project = load_project()
        self._dark_mode = self.project.settings.dark_mode
        apply_theme(self, dark=self._dark_mode)
        ttk.Style(self).configure("ClassPicker.TCombobox", font=font(11, True), padding=(8, 6))
        self.title("Rollbook · Attendance & Performance")
        self.geometry("1280x800")
        self.minsize(1060, 660)

        self._first_run = not has_saved_project()
        self.current_subject_idx = 0
        self.json_path: Optional[str] = None
        self._loading = True
        self._prefer_open = True
        self._att_rows: List[dict] = []
        self.current_page = "attendance"
        self._guide_win: Optional[GuideDialog] = None
        self._preview_win: Optional[ExcelPreviewDialog] = None
        self._seat_flipped = False
        self._swap_active = False
        self._swap_source: Optional[Tuple[int, int]] = None
        self._pending_student_idx: Optional[int] = None
        self._highlighted_seat: Optional[Tuple[int, int]] = None
        self._seat_side_tab = "roster"
        self._student_sort_by: Optional[str] = "last_name"
        self._student_sort_reverse = False
        self._student_column_orders = {k: list(v) for k, v in DEFAULT_STUDENT_COLUMN_ORDERS.items()}
        self._attendance_name_order = ["last_name", "first_name"]

        self.status = tk.StringVar(value="Ready")
        self._initialize_interface()

    def _initialize_interface(self):
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._build_menu()
        self._build_shell()
        self._build_pages()
        self.unbind("<F1>")
        self.unbind("<Escape>")
        self.bind("<F1>", self._on_f1)
        self.bind("<Escape>", self._on_escape_main)
        self._refresh_all()
        self._loading = False
        self._persist()
        if not getattr(self, "_has_opened_daily", False):
            self._open_daily_view()
            self._has_opened_daily = True
        if not getattr(self, "_auto_class_timer_started", False):
            self._auto_class_timer_started = True
            self._last_auto_class_idx = object()
            self._apply_auto_class_selection(force=True)
            self.after(30000, self._auto_select_class_by_time)

    def _rebuild_for_theme(self):
        """Recreate app widgets using the newly selected saved palette."""
        page = self.current_page
        for win in (self._guide_win, self._preview_win):
            if win is not None and win.winfo_exists():
                win.destroy()
        self._guide_win = self._preview_win = None
        for child in self.winfo_children():
            child.destroy()
        apply_theme(self, dark=self._dark_mode)
        ttk.Style(self).configure("ClassPicker.TCombobox", font=font(11, True), padding=(8, 6))
        self.status = tk.StringVar(value="Dark appearance enabled." if self._dark_mode else "Light appearance enabled.")
        self._loading = True
        self.current_page = page
        self._initialize_interface()
        self.show_page(page)

    # ================================================================ shell
    def _build_menu(self):
        menubar = tk.Menu(self)
        file_m = tk.Menu(menubar, tearoff=0)
        file_m.add_command(label="New Project", command=self._new_project)
        file_m.add_command(label="Open JSON…", command=self._open_json)
        file_m.add_command(label="Save JSON", command=self._save_json)
        file_m.add_command(label="Save JSON As…", command=self._save_json_as)
        file_m.add_separator()
        file_m.add_command(label="Import Excel…", command=self._import_excel)
        file_m.add_command(label="Preview Excel…", command=self._preview_excel)
        file_m.add_command(label="Export Excel…", command=self._export_excel)
        file_m.add_separator()
        file_m.add_command(label="Quit", command=self._on_close)
        menubar.add_cascade(label="File", menu=file_m)
        tools_m = tk.Menu(menubar, tearoff=0)
        tools_m.add_command(label="Regenerate all schedules", command=self._regen_schedules)
        tools_m.add_command(label="Load sample class…", command=self._load_sample_project)
        tools_m.add_command(label="Trash bin…", command=self._open_trash_bin)
        menubar.add_cascade(label="Tools", menu=tools_m)
        help_m = tk.Menu(menubar, tearoff=0)
        help_m.add_command(label="User Guide (F1)", command=lambda: self._open_guide(self.current_page))
        help_m.add_command(label="Seating Randomizer Guide", command=lambda: self._open_guide("seating"))
        help_m.add_command(label="Keyboard Shortcuts", command=lambda: self._open_guide("shortcuts"))
        help_m.add_separator()
        help_m.add_command(label="How terms work", command=self._show_about)
        menubar.add_cascade(label="Help", menu=help_m)
        self.config(menu=menubar)

    def _build_shell(self):
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        # ---- sidebar
        side = tk.Frame(self, bg=C["side"], width=232)
        side.grid(row=0, column=0, sticky="ns")
        side.pack_propagate(False)
        brand = tk.Frame(side, bg=C["side"])
        brand.pack(fill="x", padx=22, pady=(26, 22))
        label(brand, "Rollbook", 18, True, fg="white").pack(anchor="w")
        label(brand, "Attendance & performance", 9, fg=C["side_text"]).pack(anchor="w", pady=(2, 0))

        self._nav: Dict[str, dict] = {}
        for key, text, icon, _sub in NAV:
            row = tk.Frame(side, bg=C["side"], cursor="hand2")
            row.pack(fill="x", padx=12, pady=1)
            bar = tk.Frame(row, bg=C["side"], width=3)
            bar.pack(side="left", fill="y")
            ic = label(row, icon, 11, fg=C["side_text"], width=3, anchor="center", cursor="hand2")
            ic.pack(side="left", pady=10)
            tx = label(row, text, 10, True, fg=C["side_text"], cursor="hand2")
            tx.pack(side="left", fill="x", expand=True)
            for w in (row, ic, tx, bar):
                w.bind("<Button-1>", lambda _e, k=key: self.show_page(k))
                w.bind("<Enter>", lambda _e, k=key: self._paint_nav(hover=k))
                w.bind("<Leave>", lambda _e: self._paint_nav())
            self._nav[key] = dict(row=row, bar=bar, ic=ic, tx=tx)

        theme_row = tk.Frame(side, bg=C["side_hover"], cursor="hand2")
        theme_row.pack(side="bottom", fill="x", padx=14, pady=(0, 10))
        theme_icon = label(theme_row, "◐", 11, True, fg=C["primary"], width=3, anchor="center", cursor="hand2")
        theme_icon.pack(side="left", pady=8)
        theme_text = label(theme_row, "Dark mode", 9, True, fg="white", cursor="hand2")
        theme_text.pack(side="left", fill="x", expand=True)
        self.theme_state_lbl = label(
            theme_row,
            "ON" if self._dark_mode else "OFF",
            8,
            True,
            fg=C["primary"] if self._dark_mode else C["side_text"],
            width=4,
            anchor="center",
            cursor="hand2",
        )
        self.theme_state_lbl.pack(side="right", padx=(6, 8))
        self.theme_row = theme_row
        for widget in (theme_row, theme_icon, theme_text, self.theme_state_lbl):
            widget.bind("<Button-1>", lambda _e: self._toggle_theme())

        self.side_info = label(side, "", 9, fg=C["side_text"], justify="left", wraplength=190)
        self.side_info.pack(side="bottom", fill="x", padx=22, pady=(10, 20))
        guide_row = tk.Frame(side, bg=C["side_hover"], cursor="hand2")
        guide_row.pack(side="bottom", fill="x", padx=14, pady=(0, 12))
        g_ic = label(guide_row, "?", 10, True, fg="#A5B4FC", width=3, anchor="center", cursor="hand2")
        g_ic.pack(side="left", pady=8)
        g_tx = label(guide_row, "User Guide", 10, True, fg="white", cursor="hand2")
        g_tx.pack(side="left", fill="x", expand=True)
        g_key = label(guide_row, "F1", 8, True, fg=C["side_text"], cursor="hand2")
        g_key.pack(side="right", padx=10)
        for w in (guide_row, g_ic, g_tx, g_key):
            w.bind("<Button-1>", lambda _e: self._open_guide(self.current_page))
        tk.Frame(side, bg="#233047", height=1).pack(side="bottom", fill="x", padx=22, pady=(0, 10))

        # ---- main column
        main = tk.Frame(self, bg=C["bg"])
        main.grid(row=0, column=1, sticky="nsew")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(2, weight=1)

        top = tk.Frame(main, bg=C["bg"])
        top.grid(row=0, column=0, sticky="ew", padx=32, pady=(26, 14))
        titles = tk.Frame(top, bg=C["bg"])
        titles.pack(side="left")
        self.page_title = label(titles, "", 21, True)
        self.page_title.pack(anchor="w")
        self.page_sub = label(titles, "", 10, fg=C["muted"])
        self.page_sub.pack(anchor="w", pady=(2, 0))

        Btn(top, "Export Excel", self._export_excel, "primary").pack(side="right")
        Btn(top, "Preview Excel", self._preview_excel, "secondary").pack(side="right", padx=(0, 8))

        class_bar = tk.Frame(main, bg=C["bg"])
        class_bar.grid(row=1, column=0, sticky="ew", padx=32, pady=(0, 12))
        self.subject_var = tk.StringVar()
        self.subject_combo = ttk.Combobox(
            class_bar, textvariable=self.subject_var, state="readonly", width=44, style="ClassPicker.TCombobox"
        )
        self.subject_combo.pack(side="right", padx=(0, 8))
        self.subject_combo.bind("<<ComboboxSelected>>", lambda _e: self._set_subject(self.subject_combo.current()))
        label(class_bar, "CURRENT CLASS", 9, True, fg=C["primary"]).pack(side="right", padx=(0, 8))

        self.pages_host = tk.Frame(main, bg=C["bg"])
        self.pages_host.grid(row=2, column=0, sticky="nsew", padx=32)
        self.pages_host.rowconfigure(0, weight=1)
        self.pages_host.columnconfigure(0, weight=1)

        foot = tk.Frame(main, bg=C["bg"])
        foot.grid(row=3, column=0, sticky="ew", padx=32, pady=(8, 12))
        tk.Label(foot, text="●", fg="#22C55E", bg=C["bg"], font=font(8)).pack(side="left")
        tk.Label(foot, textvariable=self.status, fg=C["muted"], bg=C["bg"], font=font(9)).pack(side="left", padx=6)
        f1_hint = tk.Label(foot, text="F1 · User Guide", fg=C["primary"], bg=C["bg"],
                           font=font(9, True), cursor="hand2")
        f1_hint.pack(side="right")
        f1_hint.bind("<Button-1>", lambda _e: self._open_guide(self.current_page))

    def _paint_nav(self, hover: Optional[str] = None):
        for key, w in self._nav.items():
            active = key == self.current_page
            bg = C["side_active"] if active else (C["side_hover"] if key == hover else C["side"])
            fg = "white" if active else C["side_text"]
            w["row"].configure(bg=bg)
            w["ic"].configure(bg=bg, fg=C["primary_soft"] if active else fg)
            w["tx"].configure(bg=bg, fg=fg)
            w["bar"].configure(bg="#818CF8" if active else bg)

    def _toggle_theme(self):
        self._dark_mode = not self._dark_mode
        self.project.settings.dark_mode = self._dark_mode
        self._persist()
        self._rebuild_for_theme()

    def _build_pages(self):
        self.pages: Dict[str, tk.Frame] = {}
        for key, *_ in NAV:
            f = tk.Frame(self.pages_host, bg=C["bg"])
            f.grid(row=0, column=0, sticky="nsew")
            self.pages[key] = f
        self._build_attendance_page(self.pages["attendance"])
        self._build_overview_page(self.pages["overview"])
        self._build_classlist_page(self.pages["classlist"])
        self._build_holidays_page(self.pages["holidays"])
        self._build_seating_page(self.pages["seating"])
        self._build_groupings_page(self.pages["groupings"])
        self._build_settings_page(self.pages["settings"])

    def show_page(self, key: str):
        self.current_page = key
        self.pages[key].tkraise()
        meta = next(n for n in NAV if n[0] == key)
        self.page_title.configure(text=meta[1])
        self.page_sub.configure(text=meta[3])
        self._paint_nav()
        if key == "attendance":
            self._apply_auto_class_selection(force=True)
        elif key == "overview":
            self._refresh_overview()
        elif key == "seating":
            self._refresh_seating()
        elif key == "groupings":
            self._refresh_groupings()

    # ---------------------------------------------------------------- helpers
    def _tone(self, status: str) -> str:
        s = self.project.settings
        if status == s.excellent_label:
            return "ok"
        if status == s.satisfactory_label:
            return "mid"
        if status == s.atrisk_label:
            return "risk"
        return "none"

    def _current_subject(self) -> Optional[Subject]:
        if not self.project.subjects:
            return None
        idx = min(self.current_subject_idx, len(self.project.subjects) - 1)
        return self.project.subjects[idx]

    def _persist(self) -> None:
        if not getattr(self, "_loading", False):
            save_project(self.project)

    def _on_close(self) -> None:
        if getattr(self, "_closing", False):
            return
        self._closing = True
        try:
            self._persist()
        except Exception:
            pass
        try:
            for job_id in self.tk.splitlist(self.tk.call("after", "info")):
                try:
                    self.after_cancel(job_id)
                except tk.TclError:
                    pass
        except tk.TclError:
            pass
        for child in list(self.winfo_children()):
            if isinstance(child, tk.Toplevel):
                try:
                    child.destroy()
                except tk.TclError:
                    pass
        try:
            self.withdraw()
            self.quit()
        except tk.TclError:
            pass
        try:
            self.destroy()
        except tk.TclError:
            pass

    # ================================================================ FILE / GLOBAL
    def _refresh_all(self):
        self._load_settings_into_ui()
        self._refresh_subject_combo()
        self._refresh_subject_tree()
        self._load_students_for_current()
        self._refresh_holidays()
        self._refresh_attendance()
        self._refresh_seating()
        self._refresh_overview()
        self._persist()

    def _new_project(self):
        if messagebox.askyesno("New", "Start a new project? Unsaved changes will be lost."):
            self.project = default_project()
            self.json_path = None
            self.current_subject_idx = 0
            self._prefer_open = True
            self._refresh_all()
            self.status.set("New project created.")

    def _open_json(self):
        path = filedialog.askopenfilename(title="Open project JSON",
                                          filetypes=[("JSON", "*.json"), ("All", "*.*")])
        if not path:
            return
        try:
            self.project = AttendanceProject.load_json(path)
            self.json_path = path
            self.current_subject_idx = 0
            self._prefer_open = True
            self._refresh_all()
            self.status.set(f"Opened {path}")
        except Exception as e:
            messagebox.showerror("Open failed", str(e))

    def _save_json(self):
        if not self.json_path:
            return self._save_json_as()
        try:
            self.project.save_json(self.json_path)
            self.status.set(f"Saved {self.json_path}")
        except Exception as e:
            messagebox.showerror("Save failed", str(e))

    def _save_json_as(self):
        path = filedialog.asksaveasfilename(title="Save project JSON", defaultextension=".json",
                                            filetypes=[("JSON", "*.json")])
        if path:
            self.json_path = path
            self._save_json()

    def _preview_excel(self):
        try:
            for sub in self.project.subjects:
                if not sub.sessions:
                    self.project.generate_sessions_for(sub, force=True)
            if self._preview_win is not None and self._preview_win.winfo_exists():
                self._preview_win.refresh_workbook()
                self._preview_win.lift()
                self._preview_win.focus_force()
                return
            self._preview_win = ExcelPreviewDialog(self, self.project, on_export=self._export_excel)
            self.status.set("Opened Excel workbook preview.")
        except Exception as e:
            traceback.print_exc()
            messagebox.showerror("Preview failed", str(e))

    def _import_excel(self):
        path = filedialog.askopenfilename(
            title="Import Rollbook Excel (.xlsx)",
            filetypes=[("Excel workbook", "*.xlsx"), ("All", "*.*")],
        )
        if not path:
            return
        if self.project.subjects and not messagebox.askyesno(
            "Import Excel",
            "Replace the current Rollbook project with the classes, students, and marks from this Excel file?",
        ):
            return
        try:
            imported = import_from_excel(path)
            imported.settings.dark_mode = self._dark_mode
            self.project = imported
            self.json_path = None
            self.current_subject_idx = 0
            self._prefer_open = True
            self._refresh_all()
            self._persist()
            self.status.set(f"Imported {len(imported.subjects)} class(es) from {path}")
        except Exception as e:
            traceback.print_exc()
            messagebox.showerror("Import failed", str(e))

    def _export_excel(self):
        path = filedialog.asksaveasfilename(
            title="Export Excel spreadsheet", defaultextension=".xlsx",
            filetypes=[("Excel", "*.xlsx")], initialfile="Attendance_Performance.xlsx")
        if not path:
            return
        try:
            for sub in self.project.subjects:
                if not sub.sessions:
                    self.project.generate_sessions_for(sub, force=True)
            export_to_excel(self.project, path)
            self.status.set(f"Exported {path}")
            messagebox.showinfo("Export", f"Spreadsheet saved to:\n{path}")
        except Exception as e:
            traceback.print_exc()
            messagebox.showerror("Export failed", str(e))

    def _regen_schedules(self):
        self.project.regenerate_all_schedules(force=True)
        self._refresh_attendance()
        self._refresh_overview()
        self._persist()
        self.status.set("All schedules regenerated.")

    def _load_sample_project(self):
        if self.project.subjects and not messagebox.askyesno(
            "Load sample class",
            "Replace current classes with a sample class? Unsaved changes will be overwritten.",
        ):
            return
        self.project = sample_project()
        self.json_path = None
        self.current_subject_idx = 0
        self._prefer_open = True
        self._refresh_all()
        self._open_daily_view()
        self.status.set("Loaded sample class.")

    def _on_f1(self, _e=None):
        self._open_guide(self.current_page)
        return "break"

    def _on_escape_main(self, _e=None):
        if self._swap_active or self._pending_student_idx is not None or self._highlighted_seat is not None:
            self._swap_active = False
            self._swap_source = None
            self._pending_student_idx = None
            self._highlighted_seat = None
            if self.current_page == "seating":
                self._refresh_seating_view()

    def _open_guide(self, topic: Optional[str] = None):
        target = topic or self.current_page or "quickstart"
        if self._guide_win is not None and self._guide_win.winfo_exists():
            self._guide_win.select_topic(target)
            self._guide_win.lift()
            self._guide_win.focus_force()
            return
        self._guide_win = GuideDialog(self, initial_topic=target)

    def _show_about(self):
        messagebox.showinfo(
            "How terms & performance work",
            "1. Define any number of terms with end dates in Settings.\n"
            "2. Each session is assigned to the first term whose end date is on or after it.\n"
            "3. Term % = present marks / sessions held in that term.\n"
            "4. Semester % = total present / total held sessions.\n"
            "5. Status bands use your thresholds.\n"
            "6. Attendance grade = Semester % × weight (default 10%).\n\n"
            "No-class dates are skipped; later sessions shift forward.\n\n"
            "Tip: Press F1 anywhere for the full Rollbook User Guide.",
        )


def main():
    if sys.platform == "win32":  # crisp text on high-DPI Windows displays
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    AttendanceApp().mainloop()


if __name__ == "__main__":
    main()
