#!/usr/bin/env python3
"""
Rollbook – College Attendance & Performance Tracker
Configurable terms -> per-term % -> semester % -> status bands.
"""

from __future__ import annotations

import math
import random
import sys
import tkinter as tk
import traceback
from datetime import datetime, timedelta
from tkinter import ttk, messagebox, filedialog, font as tkfont
from typing import Dict, List, Optional, Tuple

from excel_export import export_to_excel, import_from_excel
from excel_preview import ExcelPreviewDialog
from guide import GuideDialog
from models import (
    AttendanceProject, NoClassRange, Student, Subject, Term,
    capitalize_name, default_project, parse_student_name, sample_project,
)
from storage import has_saved_project, load_project, save_project
from ui_kit import (
    C, DAYS, TONES, YEAR_LEVEL_CHOICES, Btn, Card, Meter, Pill, ScrollFrame, Toggle,
    apply_theme, ask_form, font, label,
)

NAV = [
    ("attendance", "Attendance", "✓", "Mark today's roll"),
    ("overview", "Overview", "◐", "Class averages and student standing"),
    ("classlist", "Class list", "≡", "Subjects and their students"),
    ("holidays", "Holidays", "★", "Dates skipped when scheduling"),
    ("seating", "Seating", "▦", "Seating arrangement & randomizer"),
    ("groupings", "Groupings", "⬡", "Visual random group generator"),
    ("settings", "Settings", "⚙", "Terms, thresholds and grading"),
]


class AttendanceApp(tk.Tk):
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
        self._student_column_orders = {
            "classlist": ["#", "ID / Number", "Last name", "First name", "Added"],
            "overview": ["#", "Last name", "First name"],
            "seating": ["Last name", "First name", "Seat", "Lock"],
        }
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
        self.theme_state_lbl = label(theme_row, "ON" if self._dark_mode else "OFF", 8, True,
                                     fg=C["primary"] if self._dark_mode else C["side_text"],
                                     width=4, anchor="center", cursor="hand2")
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
        self._persist()
        self.destroy()

    def _tree(
        self,
        parent,
        columns,
        widths,
        height=None,
        name_col=1,
        table_key: Optional[str] = None,
        default_columns: Optional[List[str]] = None,
    ):
        """Styled Treeview + scrollbar inside `parent`; returns the tree."""
        wrap = tk.Frame(parent, bg=C["surface"])
        wrap.pack(fill="both", expand=True)
        kw = {"height": height} if height else {}
        tree = ttk.Treeview(wrap, columns=columns, show="headings", selectmode="browse", **kw)
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        name_cols = set(name_col if isinstance(name_col, (tuple, list, set)) else (name_col,))
        for i, col in enumerate(columns):
            tree.heading(col, text=col, anchor="w" if i in name_cols else "center")
            tree.column(col, width=widths[i], anchor="w" if i in name_cols else "center",
                        stretch=(i in name_cols), minwidth=44)
        tree._table_key = table_key
        tree._all_columns = list(columns)
        tree._default_columns = list(default_columns or columns)
        self._apply_table_column_visibility(tree)
        self._bind_tree_column_resize(tree)
        self._bind_tree_column_drag(tree)
        vsb.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        return tree

    def _visible_table_columns(self, tree: ttk.Treeview) -> List[str]:
        all_cols = list(getattr(tree, "_all_columns", tree["columns"]))
        defaults = [c for c in getattr(tree, "_default_columns", all_cols) if c in all_cols] or all_cols
        key = getattr(tree, "_table_key", None)
        if not key:
            return defaults
        saved = self.project.settings.table_columns.get(key)
        if not saved:
            return defaults
        filtered = [c for c in saved if c in all_cols]
        return filtered or defaults

    def _apply_table_column_visibility(self, tree: ttk.Treeview):
        visible = self._visible_table_columns(tree)
        tree["displaycolumns"] = visible

    def _set_table_column_visible(self, tree: ttk.Treeview, col: str, show: bool):
        all_cols = list(getattr(tree, "_all_columns", tree["columns"]))
        current = list(tree["displaycolumns"])
        if current == ["#all"]:
            current = list(all_cols)
        if show:
            if col not in current:
                # Insert near its canonical position in all_cols
                target_pos = all_cols.index(col)
                inserted = False
                for idx, existing in enumerate(current):
                    if existing in all_cols and all_cols.index(existing) > target_pos:
                        current.insert(idx, col)
                        inserted = True
                        break
                if not inserted:
                    current.append(col)
        else:
            if col in current and len(current) > 1:
                current.remove(col)
        tree["displaycolumns"] = current
        key = getattr(tree, "_table_key", None)
        if key:
            self.project.settings.table_columns[key] = list(current)
            self._persist()

    def _reset_table_columns(self, tree: ttk.Treeview):
        defaults = list(getattr(tree, "_default_columns", getattr(tree, "_all_columns", tree["columns"])))
        key = getattr(tree, "_table_key", None)
        if key and key in self.project.settings.table_columns:
            del self.project.settings.table_columns[key]
            self._persist()
        tree["displaycolumns"] = defaults

    def _open_table_columns_menu(self, tree: ttk.Treeview, x_root: int, y_root: int):
        all_cols = list(getattr(tree, "_all_columns", tree["columns"]))
        current = list(tree["displaycolumns"])
        if current == ["#all"]:
            current = list(all_cols)
        menu = tk.Menu(
            self,
            tearoff=0,
            bg=C["surface"],
            fg=C["text"],
            activebackground=C["primary_soft"],
            activeforeground=C["text"],
            font=font(9),
        )
        for col in all_cols:
            var = tk.BooleanVar(value=(col in current))
            menu.add_checkbutton(
                label=col,
                variable=var,
                command=lambda c=col, v=var: self._set_table_column_visible(tree, c, v.get()),
            )
        menu.add_separator()
        menu.add_command(label="Restore default", command=lambda: self._reset_table_columns(tree))
        try:
            menu.tk_popup(x_root, y_root)
        finally:
            menu.grab_release()

    def _reset_table_columns(self, tree: ttk.Treeview):
        defaults = list(getattr(tree, "_default_columns", getattr(tree, "_all_columns", tree["columns"])))
        key = getattr(tree, "_table_key", None)
        if key and key in self.project.settings.table_columns:
            del self.project.settings.table_columns[key]
            self._persist()
        view = getattr(tree, "_student_view", None)
        if view:
            default_orders = {
                "classlist": ["#", "ID / Number", "Last name", "First name", "Added"],
                "overview": ["#", "Last name", "First name"],
                "seating": ["Last name", "First name", "Seat", "Lock"],
            }
            if view in default_orders:
                self._student_column_orders[view] = list(default_orders[view])
        tree["displaycolumns"] = defaults

    def _open_table_columns_from_button(self, tree: ttk.Treeview, widget):
        x = widget.winfo_rootx()
        y = widget.winfo_rooty() + widget.winfo_height() + 2
        self._open_table_columns_menu(tree, x, y)

    def _pack_table_controls(self, parent, get_tree, side: str = "right"):
        """Pack compact 'Restore default' and 'Columns ▾' buttons for a table."""
        reset_btn = Btn(parent, "Restore default", lambda: self._reset_table_columns(get_tree()), "ghost", small=True)
        cols_btn = Btn(
            parent,
            "Columns ▾",
            lambda: self._open_table_columns_from_button(get_tree(), cols_btn),
            "ghost",
            small=True,
        )
        if side == "right":
            reset_btn.pack(side="right")
            cols_btn.pack(side="right", padx=(0, 4))
        else:
            cols_btn.pack(side="left", padx=(0, 4))
            reset_btn.pack(side="left")
        return cols_btn, reset_btn

    def _bind_tree_column_resize(self, tree: ttk.Treeview):
        """Show ↔ cursor on column dividers, auto-fit on divider double-click, and right-click header for Columns."""
        def on_motion(event):
            region = tree.identify_region(event.x, event.y)
            if region == "separator":
                tree.configure(cursor="sb_h_double_arrow")
                self.status.set("Drag ↔ to resize column · Double-click divider to auto-fit · Right-click header for columns")
            elif region == "heading":
                display = list(tree["displaycolumns"])
                if display == ["#all"]:
                    display = list(tree["columns"])
                idx = int(tree.identify_column(event.x).lstrip("#") or 0) - 1
                sortable = ("First name", "Last name", "ID / Number")
                if 0 <= idx < len(display) and display[idx] in sortable:
                    tree.configure(cursor="hand2")
                else:
                    tree.configure(cursor="")
            else:
                tree.configure(cursor="")

        def on_double_click(event):
            if tree.identify_region(event.x, event.y) != "separator":
                return
            col_ref = tree.identify_column(event.x)
            if not col_ref:
                return
            idx = int(col_ref.lstrip("#") or 0) - 1
            display = list(tree["displaycolumns"])
            if display == ["#all"]:
                display = list(tree["columns"])
            if not (0 <= idx < len(display)):
                return
            col_id = display[idx]
            h_font = tkfont.Font(font=font(9, True))
            c_font = tkfont.Font(font=font(10))
            best = h_font.measure(str(tree.heading(col_id, "text"))) + 18
            for iid in tree.get_children():
                val = tree.set(iid, col_id)
                if val:
                    best = max(best, c_font.measure(str(val)) + 18)
            tree.column(col_id, width=max(44, min(best, 420)))
            return "break"

        def on_right_click(event):
            if tree.identify_region(event.x, event.y) in ("heading", "separator"):
                self._open_table_columns_menu(tree, event.x_root, event.y_root)
                return "break"

        tree.bind("<Motion>", on_motion, add="+")
        tree.bind("<Leave>", lambda _e: tree.configure(cursor=""), add="+")
        tree.bind("<Double-1>", on_double_click, add="+")
        tree.bind("<Button-3>", on_right_click, add="+")

    @staticmethod
    def _student_sort_value(student: Student, key: str):
        first, last = AttendanceApp._student_name_parts(student)
        if key == "id":
            return (not bool(student.id), (student.id or "").casefold(), last.casefold(), first.casefold())
        if key == "first_name":
            return (first.casefold(), last.casefold(), (student.id or "").casefold())
        return (last.casefold(), first.casefold(), (student.id or "").casefold())

    @staticmethod
    def _student_name_parts(student: Student) -> Tuple[str, str]:
        first = capitalize_name(student.first_name)
        last = capitalize_name(student.last_name)
        if not first and not last and student.name:
            return parse_student_name(student.name)
        if not first and student.name:
            parsed_first, parsed_last = parse_student_name(student.name)
            return parsed_first or capitalize_name(student.name), last or parsed_last
        if not last and student.name:
            parsed_first, parsed_last = parse_student_name(student.name)
            if parsed_last and capitalize_name(student.name) != first:
                last = parsed_last
        return first, last

    def _student_indices(self, sub: Subject) -> List[int]:
        indices = list(range(len(sub.students)))
        if self._student_sort_by in ("last_name", "first_name", "id"):
            indices.sort(key=lambda i: self._student_sort_value(sub.students[i], self._student_sort_by),
                         reverse=self._student_sort_reverse)
        return indices

    def _sort_students_by(self, key: str):
        if self._student_sort_by == key:
            self._student_sort_reverse = not self._student_sort_reverse
        else:
            self._student_sort_by = key
            self._student_sort_reverse = False
        session_idx = self.session_combo.current() if hasattr(self, "session_combo") else -1
        self._refresh_attendance()
        if session_idx >= 0 and self.session_combo["values"]:
            self.session_combo.current(min(session_idx, len(self.session_combo["values"]) - 1))
            self._sync_session_term()
            self._paint_att()
        self._load_students_for_current()
        self._refresh_overview()
        self._refresh_seating()
    def _sort_heading(self, key: str, title: str) -> str:
        if self._student_sort_by != key:
            return title
        return f"{title} {'↓' if self._student_sort_reverse else '↑'}"

    def _bind_student_table(self, tree: ttk.Treeview, view: str):
        tree._student_view = view
        key = getattr(tree, "_table_key", None)
        has_saved = bool(key and self.project.settings.table_columns.get(key))
        visible = self._visible_table_columns(tree)
        if has_saved:
            tree["displaycolumns"] = visible
        elif view in ("classlist", "seating"):
            cols = [c for c in self._student_column_orders[view] if c in visible]
            tree["displaycolumns"] = cols or visible
        elif view == "overview":
            ordered = [c for c in self._student_column_orders[view] if c in visible]
            tree["displaycolumns"] = ordered + [c for c in visible if c not in ordered]

        if view == "classlist":
            keys = {"First name": "first_name", "Last name": "last_name", "ID / Number": "id"}
            for col, skey in keys.items():
                tree.heading(col, text=self._sort_heading(skey, col), command=lambda k=skey: self._sort_students_by(k))
        elif view in ("seating", "overview"):
            for col, skey in (("First name", "first_name"), ("Last name", "last_name")):
                tree.heading(col, text=self._sort_heading(skey, col), command=lambda k=skey: self._sort_students_by(k))
        tree.bind("<Motion>", lambda e: self._student_tree_hover(tree, e), add="+")

    def _student_tree_hover(self, tree: ttk.Treeview, event):
        if tree.identify_region(event.x, event.y) != "heading":
            return
        col_idx = int(tree.identify_column(event.x).lstrip("#") or 0) - 1
        display = list(tree["displaycolumns"])
        if display == ["#all"]:
            display = list(tree["columns"])
        if 0 <= col_idx < len(display) and display[col_idx] in ("First name", "Last name", "ID / Number"):
            self.status.set("Click First name, Last name, or ID to sort · Drag any header to swap · Right-click for columns")

    def _bind_tree_column_drag(self, tree: ttk.Treeview):
        """Allow dragging any column header onto another column header to swap them."""
        drag = {"source": None}

        def _display_list() -> List[str]:
            disp = list(tree["displaycolumns"])
            return list(tree["columns"]) if disp == ["#all"] else disp

        def press(event):
            if tree.identify_region(event.x, event.y) == "heading":
                display = _display_list()
                idx = int(tree.identify_column(event.x).lstrip("#") or 0) - 1
                if 0 <= idx < len(display):
                    drag["source"] = idx

        def motion(event):
            if drag["source"] is not None:
                tree.configure(cursor="exchange")
                return "break"

        def release(event):
            source = drag.pop("source", None)
            if source is None:
                return
            tree.configure(cursor="")
            if not (0 <= event.x <= max(1, tree.winfo_width()) and -40 <= event.y <= max(40, tree.winfo_height())):
                return
            col_ref = tree.identify_column(event.x)
            if not col_ref:
                return
            display = _display_list()
            target = int(col_ref.lstrip("#") or 0) - 1
            if 0 <= target < len(display) and target != source:
                display[source], display[target] = display[target], display[source]
                tree["displaycolumns"] = display
                view = getattr(tree, "_student_view", None)
                if view:
                    self._student_column_orders[view] = list(display)
                key = getattr(tree, "_table_key", None)
                if key:
                    self.project.settings.table_columns[key] = list(display)
                    self._persist()
                return "break"

        tree.bind("<ButtonPress-1>", press, add="+")
        tree.bind("<B1-Motion>", motion, add="+")
        tree.bind("<ButtonRelease-1>", release, add="+")

    def _att_drag_target(self, x_root: int) -> Optional[str]:
        for k, lbl in self.att_name_headings.items():
            x0 = lbl.winfo_rootx()
            if x0 <= x_root <= x0 + lbl.winfo_width():
                return k
        return None

    def _bind_attendance_name_heading(self, widget, key: str):
        widget.configure(cursor="hand2", bg=C["field"], padx=6, pady=9)
        def enter(_event=None):
            self.status.set("Click First name or Last name to sort ascending / descending · Drag headers to swap")
        widget.bind("<Enter>", enter)

        def press(event):
            self._attendance_drag_source = key
            self._attendance_drag_start_x = event.x_root
            self._attendance_dragging = False
            self._attendance_drag_ghost = None

        def motion(event):
            source = getattr(self, "_attendance_drag_source", None)
            if source != key:
                return
            if not getattr(self, "_attendance_dragging", False):
                if abs(event.x_root - getattr(self, "_attendance_drag_start_x", event.x_root)) < 5:
                    return
                self._attendance_dragging = True
                widget.configure(cursor="fleur", bg=C["surface"], fg=C["muted"])
                ghost = tk.Toplevel(self)
                ghost.overrideredirect(True)
                ghost.attributes("-topmost", True)
                try:
                    ghost.attributes("-alpha", 0.92)
                except tk.TclError:
                    pass
                ghost.configure(bg=C["primary"])
                title = "First name" if key == "first_name" else "Last name"
                tk.Label(
                    ghost, text=f"⇄  {title}", bg=C["primary"], fg="#FFFFFF",
                    font=font(9, True), padx=10, pady=4,
                ).pack()
                self._attendance_drag_ghost = ghost
            ghost = getattr(self, "_attendance_drag_ghost", None)
            if ghost is not None and ghost.winfo_exists():
                ghost.geometry(f"+{event.x_root + 16}+{event.y_root + 14}")
            target_key = self._att_drag_target(event.x_root)
            for k, lbl in self.att_name_headings.items():
                if k == source:
                    continue
                if target_key == k:
                    lbl.configure(bg=C["primary_soft"], fg=C["primary"])
                else:
                    lbl.configure(bg=C["field"], fg=C["muted"])

        def release(event):
            source = getattr(self, "_attendance_drag_source", None)
            dragging = getattr(self, "_attendance_dragging", False)
            ghost = getattr(self, "_attendance_drag_ghost", None)
            self._attendance_drag_source = None
            self._attendance_dragging = False
            self._attendance_drag_ghost = None
            if ghost is not None and ghost.winfo_exists():
                ghost.destroy()
            for lbl in self.att_name_headings.values():
                lbl.configure(cursor="hand2", bg=C["field"], fg=C["muted"])
            target_key = self._att_drag_target(event.x_root)
            if dragging and source and target_key and source != target_key:
                self._swap_attendance_name_order()
                return "break"
            if not dragging and source == key:
                self._sort_students_by(key)

        widget.bind("<ButtonPress-1>", press)
        widget.bind("<B1-Motion>", motion)
        widget.bind("<ButtonRelease-1>", release)

    def _swap_attendance_name_order(self):
        self._attendance_name_order = [self._attendance_name_order[1], self._attendance_name_order[0]]
        self._render_att_name_headings()
        self._build_att_rows()
        for lbl in self.att_name_headings.values():
            lbl.configure(bg=C["primary_soft"], fg=C["primary"])
        def step2():
            for lbl in self.att_name_headings.values():
                if lbl.winfo_exists():
                    lbl.configure(bg=C["surface"], fg=C["muted"])
        def step3():
            for lbl in self.att_name_headings.values():
                if lbl.winfo_exists():
                    lbl.configure(bg=C["field"], fg=C["muted"])
        self.after(110, step2)
        self.after(220, step3)

    def _render_att_name_headings(self):
        if not hasattr(self, "att_name_headings"):
            return
        for idx, key in enumerate(self._attendance_name_order):
            col = 1 if idx == 0 else 3
            title = "First name" if key == "first_name" else "Last name"
            heading = self.att_name_headings[key]
            heading.configure(text=self._sort_heading(key, title))
            heading.grid(row=0, column=col, sticky="nsew")

    def _section_head(self, parent, title, sub="", right=None):
        row = tk.Frame(parent, bg=parent.cget("bg"))
        row.pack(fill="x", pady=(0, 12))
        box = tk.Frame(row, bg=parent.cget("bg"))
        box.pack(side="left")
        label(box, title, 12, True).pack(anchor="w")
        sub_lbl = None
        if sub:
            sub_lbl = label(box, sub, 9, fg=C["muted"])
            sub_lbl.pack(anchor="w")
        if right:
            right(row)
        return sub_lbl

    def _empty(self, parent, text, action_text=None, action=None):
        box = tk.Frame(parent, bg=C["surface"])
        box.pack(expand=True, pady=60)
        label(box, text, 11, fg=C["muted"], anchor="center").pack()
        if action:
            Btn(box, action_text, action, "primary").pack(pady=(14, 0))

    # ================================================================ ATTENDANCE
    def _attach_tooltip(self, widget, text: str):
        """Show a subtle floating tooltip and status-bar hint on hover."""
        state = {"win": None, "job": None}

        def hide(_e=None):
            if state["job"] is not None:
                try:
                    self.after_cancel(state["job"])
                except tk.TclError:
                    pass
                state["job"] = None
            if state["win"] is not None:
                try:
                    state["win"].destroy()
                except tk.TclError:
                    pass
                state["win"] = None

        def show_tip():
            state["job"] = None
            if not widget.winfo_exists():
                return
            tip = tk.Toplevel(self)
            tip.wm_overrideredirect(True)
            x = widget.winfo_rootx() + 4
            y = widget.winfo_rooty() + widget.winfo_height() + 6
            tip.wm_geometry(f"+{x}+{y}")
            lbl = tk.Label(
                tip,
                text=text,
                bg=C["side"],
                fg="white",
                font=font(8),
                padx=8,
                pady=4,
                relief="solid",
                bd=1,
                highlightthickness=0,
            )
            lbl.pack()
            state["win"] = tip

        def enter(_e):
            self.status.set(text)
            hide()
            state["job"] = self.after(300, show_tip)

        widget.bind("<Enter>", enter, add="+")
        widget.bind("<Leave>", hide, add="+")
        widget.bind("<ButtonPress-1>", hide, add="+")

    def _build_attendance_page(self, page):
        bar = Card(page, pady=14)
        bar.pack(fill="x", pady=(0, 14))
        row = tk.Frame(bar.body, bg=C["surface"])
        row.pack(fill="x")
        label(row, "Session", 9, True, fg=C["muted"]).pack(side="left", padx=(0, 10))
        Btn(row, "◀", self._prev_session, "ghost", small=True).pack(side="left")
        self.session_var = tk.StringVar()
        self.session_combo = ttk.Combobox(row, textvariable=self.session_var, state="readonly", width=48)
        self.session_combo.pack(side="left", padx=6)
        self.session_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_session_selected())
        self.session_combo.bind("<MouseWheel>", lambda _e: "break")
        Btn(row, "▶", self._next_session, "ghost", small=True).pack(side="left")
        Btn(row, "Today", self._jump_to_today, "secondary", small=True).pack(side="left", padx=(6, 0))
        Btn(row, "+ Date", self._add_custom_session_date, "ghost", small=True).pack(side="left", padx=(4, 0))

        controls = tk.Frame(bar.body, bg=C["surface"])
        controls.pack(fill="x", pady=(10, 0))
        label(controls, "Term", 9, True, fg=C["muted"]).pack(side="left", padx=(0, 6))
        self.session_term_var = tk.StringVar()
        self.session_term_combo = ttk.Combobox(controls, textvariable=self.session_term_var, state="readonly", width=16)
        self.session_term_combo.pack(side="left")
        self.session_term_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_session_term_selected())
        b_clear = Btn(controls, "Clear", self._clear_session, "danger", small=True)
        b_clear.pack(side="right")
        b_recit = Btn(controls, "Recitation", self._open_recitation_picker, "primary", small=True)
        b_recit.pack(side="right", padx=8)
        b_rest_abs = Btn(controls, "Rest absent", self._mark_leftovers_absent, "secondary", small=True)
        b_rest_abs.pack(side="right", padx=(8, 0))
        b_rest_late = Btn(controls, "Rest late", self._mark_leftovers_late, "secondary", small=True)
        b_rest_late.pack(side="right", padx=(8, 0))
        b_all_pres = Btn(controls, "All present", self._mark_all_present, "secondary", small=True)
        b_all_pres.pack(side="right", padx=8)
        self._attach_tooltip(b_all_pres, "Mark all students in this session as Present")
        self._attach_tooltip(b_rest_late, "Mark all unmarked students as Late")
        self._attach_tooltip(b_rest_abs, "Mark all unmarked students as Absent")
        self._attach_tooltip(b_recit, "Open random recitation picker")
        self._attach_tooltip(b_clear, "Clear all marks for this session")

        tk.Frame(bar.body, bg=C["border"], height=1).pack(fill="x", pady=(12, 10))

        stats = tk.Frame(bar.body, bg=C["surface"])
        stats.pack(fill="x")
        info_row = tk.Frame(stats, bg=C["surface"])
        info_row.pack(fill="x", pady=(0, 10))
        date_box = tk.Frame(info_row, bg=C["surface"])
        date_box.pack(side="left")
        self.att_date_lbl = label(date_box, "", 11, True)
        self.att_date_lbl.pack(side="left")
        self.att_today_pill = Pill(date_box, "Today", "ok", width=7)
        self.att_sched_lbl = label(info_row, "", 9, fg=C["muted"], anchor="e")
        self.att_sched_lbl.pack(side="right")

        summary = tk.Frame(stats, bg=C["surface"])
        summary.pack(fill="x")

        search_wrap = tk.Frame(summary, bg=C["surface"])
        search_wrap.pack(side="left")
        label(search_wrap, "Search", 9, True, fg=C["muted"]).pack(side="left", padx=(0, 6))
        self.att_search_var = tk.StringVar()
        self.att_search_var.trace_add("write", lambda *_a: self._build_att_rows())
        ttk.Entry(search_wrap, textvariable=self.att_search_var, width=26).pack(side="left")
        Btn(search_wrap, "×", lambda: self.att_search_var.set(""), "ghost", small=True).pack(side="left", padx=(4, 0))

        self.pill_blank = Pill(summary, width=9)
        self.pill_absent = Pill(summary, width=9)
        self.pill_late = Pill(summary, width=9)
        self.pill_present = Pill(summary, width=10)
        for p in (self.pill_blank, self.pill_absent, self.pill_late, self.pill_present):
            p.pack(side="right", padx=(6, 0))

        roster = Card(page, padx=0, pady=0)
        roster.pack(fill="both", expand=True)
        head = tk.Frame(roster.body, bg=C["field"])
        head.pack(fill="x")
        self._att_columns(head)
        label(head, "#", 8, True, fg=C["muted"], anchor="center").grid(row=0, column=0, sticky="ew", padx=6, pady=9)
        self.att_name_headings = {}
        for idx, key in enumerate(self._attendance_name_order):
            col = 1 if idx == 0 else 3
            title = "First name" if key == "first_name" else "Last name"
            heading = label(head, self._sort_heading(key, title), 8, True, fg=C["muted"], anchor="w")
            heading.grid(row=0, column=col, sticky="nsew")
            self._bind_attendance_name_heading(heading, key)
            self.att_name_headings[key] = heading
        swap_btn = tk.Label(
            head, text="⇄", bg=C["field"], fg=C["muted"],
            font=font(10, True), cursor="hand2", anchor="center", padx=4,
        )
        swap_btn.grid(row=0, column=2, sticky="ns")
        swap_btn.bind("<Enter>", lambda _e: (
            swap_btn.configure(bg=C["primary_soft"], fg=C["primary"]),
            self.status.set("Click ⇄ to swap Last name and First name columns"),
        ))
        swap_btn.bind("<Leave>", lambda _e: swap_btn.configure(bg=C["field"], fg=C["muted"]))
        swap_btn.bind("<Button-1>", lambda _e: self._swap_attendance_name_order())
        for col, (txt, anchor) in enumerate(
            [("MARK", "w"), ("SEM %", "e"), ("PROGRESS", "w"), ("STATUS", "w")], start=4
        ):
            label(head, txt, 8, True, fg=C["muted"], anchor=anchor).grid(
                row=0, column=col, sticky="ew", padx=(10 if col == 5 else 6, 6), pady=9)
        self.att_scroll = ScrollFrame(roster.body)
        self.att_scroll.pack(fill="both", expand=True)

    @staticmethod
    def _att_columns(frame):
        frame.columnconfigure(0, minsize=56)
        frame.columnconfigure(1, weight=1, minsize=95)
        frame.columnconfigure(2, minsize=30)
        frame.columnconfigure(3, weight=1, minsize=95)
        frame.columnconfigure(4, minsize=250)
        frame.columnconfigure(5, minsize=70)
        frame.columnconfigure(6, minsize=125)
        frame.columnconfigure(7, minsize=125)

    def _refresh_attendance(self):
        prefer, self._prefer_open = self._prefer_open, False
        self._populate_sessions(prefer_open=prefer)
        self._render_att_name_headings()
        self._build_att_rows()

    def _session_labels(self, sub: Subject) -> List[str]:
        out = []
        for i, sess in enumerate(sub.sessions):
            held = "✓" if (sess.held or any(v is not None for v in sess.marks.values())) else "·"
            out.append(f"{i+1:02d}   {sess.date.isoformat()}   {sess.day_name}   {held}")
        return out

    def _default_session_idx(self, sub: Subject) -> int:
        """Pick today's session (from datetime.now()), else nearest upcoming, else latest."""
        if not sub.sessions:
            return 0
        today = datetime.now().date()
        for i, sess in enumerate(sub.sessions):
            if sess.date == today:
                return i
        for i, sess in enumerate(sub.sessions):
            if sess.date > today:
                return i
        return len(sub.sessions) - 1

    def _populate_sessions(self, prefer_open: bool = False):
        sub = self._current_subject()
        prev_idx = self.session_combo.current()
        self.session_combo["values"] = []
        self.session_var.set("")
        if not sub:
            return
        today = datetime.now().date()
        custom_dates = getattr(self, "_custom_session_dates", set())
        day_map = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}
        wanted = {day_map[d] for d in sub.meeting_days if d in day_map}
        sub.sessions = [
            s for s in sub.sessions
            if s.date is not None and (
                s.held or any(v is not None for v in s.marks.values()) or s.date == today or s.date in custom_dates
                or (s.date < today and s.date.weekday() in wanted and not self.project.is_no_class(s.date))
            )
        ]
        # Backfill any missed past scheduled dates between classes_start and today
        existing_dates = {s.date for s in sub.sessions}
        cur = self.project.settings.classes_start
        while cur < today:
            if cur not in existing_dates and cur.weekday() in wanted and not self.project.is_no_class(cur):
                self.project.ensure_session_for_date(sub, cur)
            cur += timedelta(days=1)
        if prefer_open and not self.project.is_no_class(today):
            self.project.ensure_session_for_date(sub, today)
        labels = self._session_labels(sub)
        self.session_combo["values"] = labels
        if not labels:
            return
        if prefer_open or prev_idx < 0:
            pick = self._default_session_idx(sub)
        else:
            pick = min(prev_idx, len(labels) - 1)
        self.session_combo.current(pick)
        self._sync_session_term()

    def _sync_session_term(self):
        terms = [term.name for term in self.project.settings.terms]
        self.session_term_combo["values"] = terms
        sess = self._current_session()
        if sess and not sess.term_name and terms:
            active = self.project.settings.active_term
            sess.term_name = active if active in terms else terms[0]
        if sess and sess.term_name in terms:
            self.session_term_combo.current(terms.index(sess.term_name))
        else:
            self.session_term_combo.set("")

    def _on_session_selected(self):
        self._sync_session_term()
        self._paint_att()

    def _on_session_term_selected(self):
        sess = self._current_session()
        if not sess:
            return
        sess.term_name = self.session_term_combo.get()
        self.project.settings.active_term = sess.term_name
        self._paint_att()
        self._refresh_overview()
        self._persist()

    def _jump_to_today(self):
        sub = self._current_subject()
        if not sub:
            return
        today = datetime.now().date()
        had_today = any(s.date == today for s in sub.sessions)
        idx, sess = self.project.ensure_session_for_date(sub, today)
        self.session_combo["values"] = self._session_labels(sub)
        self.session_combo.current(idx)
        self._sync_session_term()
        self._paint_att()
        if not had_today:
            self._persist()
            self.status.set(f"Added and jumped to today's session ({sess.date.isoformat()}).")
        else:
            self.status.set(f"Jumped to today's session ({sess.date.isoformat()}).")

    def _add_custom_session_date(self):
        sub = self._current_subject()
        if not sub:
            return
        res = ask_form(
            self,
            "Add session date",
            [dict(key="date", label="Session date", kind="date", required=True, value=datetime.now().date())],
            subtitle="Pick any date to record attendance.",
            submit="Open date",
        )
        if not res:
            return
        target_date = res["date"]
        if not hasattr(self, "_custom_session_dates"):
            self._custom_session_dates = set()
        self._custom_session_dates.add(target_date)
        idx, sess = self.project.ensure_session_for_date(sub, target_date)
        self.session_combo["values"] = self._session_labels(sub)
        self.session_combo.current(idx)
        self._sync_session_term()
        self._paint_att()
        self._persist()
        self.status.set(f"Opened session for {sess.date.isoformat()}.")

    def _current_session(self):
        sub = self._current_subject()
        si = self.session_combo.current()
        if not sub or si < 0 or si >= len(sub.sessions):
            return None
        return sub.sessions[si]

    def _step_session(self, delta: int):
        n = len(self.session_combo["values"])
        if not n:
            return
        self.session_combo.current(max(0, min(n - 1, self.session_combo.current() + delta)))
        self._sync_session_term()
        self._paint_att()

    def _prev_session(self):
        self._step_session(-1)

    def _next_session(self):
        self._step_session(1)

    def _build_att_rows(self):
        for w in self.att_scroll.inner.winfo_children():
            w.destroy()
        self._att_rows = []
        sub = self._current_subject()
        inner = self.att_scroll.inner
        if not sub or not sub.students:
            self._empty(inner, "No students in this class yet.", "Open Class list",
                        lambda: self.show_page("classlist"))
            self._paint_att()
            return
        query = self.att_search_var.get().strip().lower() if hasattr(self, "att_search_var") else ""
        matched_indices = []
        for i in self._student_indices(sub):
            st = sub.students[i]
            first, last = self._student_name_parts(st)
            if query and (
                query not in first.lower()
                and query not in last.lower()
                and query not in st.name.lower()
                and not (st.id and query in st.id.lower())
            ):
                continue
            matched_indices.append(i)
        if not matched_indices:
            self._empty(inner, "No students match your search.", "Clear search",
                        lambda: self.att_search_var.set(""))
            self._paint_att()
            return
        for display_i, i in enumerate(matched_indices):
            st = sub.students[i]
            row = tk.Frame(inner, bg=C["surface"])
            row.pack(fill="x")
            self._att_columns(row)
            label(row, str(display_i + 1), 10, fg=C["muted"], anchor="center").grid(row=0, column=0, sticky="ew", pady=9)
            first, last = self._student_name_parts(st)
            name_parts = {"first_name": first, "last_name": last}
            for idx, key in enumerate(self._attendance_name_order):
                col = 1 if idx == 0 else 3
                label(row, name_parts[key], 11).grid(row=0, column=col, sticky="w", padx=6)
            seg = tk.Frame(row, bg=C["surface"])
            seg.grid(row=0, column=4, sticky="w", padx=6)
            tp = Toggle(seg, "Present", lambda i=i: self._toggle(i, 1), "ok", width=7)
            tl = Toggle(seg, "Late", lambda i=i: self._toggle(i, 0.5), "mid", width=6)
            ta = Toggle(seg, "Absent", lambda i=i: self._toggle(i, 0), "risk", width=7)
            tp.pack(side="left")
            tl.pack(side="left", padx=(5, 0))
            ta.pack(side="left", padx=(5, 0))
            pct = label(row, "—", 10, True, anchor="e")
            pct.grid(row=0, column=5, sticky="e", padx=(10, 6))
            meter = Meter(row, width=100)
            meter.grid(row=0, column=6, sticky="w", padx=6)
            pill = Pill(row)
            pill.grid(row=0, column=7, sticky="w", padx=6)
            tk.Frame(inner, bg=C["border"], height=1).pack(fill="x")
            self._att_rows.append(dict(student_idx=i, tp=tp, tl=tl, ta=ta, pct=pct, meter=meter, pill=pill))
        self._paint_att()

    def _threshold_meter_frac(self, pct: Optional[float]) -> float:
        if pct is None:
            return 0.0
        s = self.project.settings
        low = min(s.satisfactory_threshold, s.excellent_threshold)
        high = max(s.satisfactory_threshold, s.excellent_threshold)
        if high <= low:
            return max(0.0, min(1.0, pct))
        return max(0.0, min(1.0, (pct - low) / (high - low)))

    def _display_pct(self, pct: Optional[float]) -> Optional[float]:
        if pct is None:
            return None
        return min(pct, self.project.settings.excellent_threshold)

    def _paint_att(self):
        sub, sess = self._current_subject(), self._current_session()
        self._sync_session_term()
        present = late = absent = blank = 0
        if sub:
            for i in range(len(sub.students)):
                mark = sess.marks.get(i) if sess else None
                present += mark == 1
                late += mark == 0.5
                absent += mark == 0
                blank += mark is None
        for r in self._att_rows:
            i = r["student_idx"]
            mark = sess.marks.get(i) if sess else None
            r["tp"].set_active(mark == 1)
            r["tl"].set_active(mark == 0.5)
            r["ta"].set_active(mark == 0)
            stats = self.project.student_term_stats(sub, i)
            pct = stats["semester_pct"]
            shown_pct = self._display_pct(pct)
            tone = self._tone(stats["status"]) if pct is not None else "none"
            r["pct"].configure(text=f"{shown_pct*100:.1f}%" if shown_pct is not None else "—")
            r["meter"].set(self._threshold_meter_frac(pct), tone)
            r["pill"].set(stats["status"] or "No data", tone)
        if sess:
            self.att_date_lbl.configure(text=sess.date.strftime("%A, %b %d, %Y"))
            if sess.date == datetime.now().date():
                if not self.att_today_pill.winfo_manager():
                    self.att_today_pill.pack(side="left", padx=(8, 0))
            elif self.att_today_pill.winfo_manager():
                self.att_today_pill.pack_forget()
            sched = sub.time_schedule if (sub and sub.time_schedule) else ""
            self.att_sched_lbl.configure(text=f"Schedule: {sched}" if sched else "")
        else:
            self.att_date_lbl.configure(text="No session selected")
            if self.att_today_pill.winfo_manager():
                self.att_today_pill.pack_forget()
            self.att_sched_lbl.configure(text="")
        self.pill_present.set(f"{present} present", "ok" if present else "none")
        self.pill_late.set(f"{late} late", "mid" if late else "none")
        self.pill_absent.set(f"{absent} absent", "risk" if absent else "none")
        self.pill_blank.set(f"{blank} blank", "none")

    def _refresh_session_labels(self):
        sub, idx = self._current_subject(), self.session_combo.current()
        if sub and idx >= 0:
            self.session_combo["values"] = self._session_labels(sub)
            self.session_combo.current(idx)

    def _after_mark_change(self):
        self._paint_att()
        self._refresh_session_labels()
        self._persist()

    def _toggle(self, student_idx: int, value: int):
        sess = self._current_session()
        if not sess:
            return
        if sess.marks.get(student_idx) == value:
            sess.marks.pop(student_idx, None)
        else:
            sess.marks[student_idx] = value
        sess.held = any(v is not None for v in sess.marks.values())
        self._after_mark_change()

    def _open_recitation_picker(self):
        sub, sess = self._current_subject(), self._current_session()
        if not sub or not sess:
            messagebox.showinfo("Recitation picker", "Choose a class and attendance session first.", parent=self)
            return
        present = [st.name for i, st in enumerate(sub.students) if sess.marks.get(i) == 1]
        if not present:
            messagebox.showinfo(
                "Recitation picker", "No students are marked Present in this attendance session yet.", parent=self
            )
            return

        remaining = list(present)
        random.shuffle(remaining)
        called: List[str] = []
        dialog = tk.Toplevel(self)
        dialog.title("Recitation picker")
        dialog.configure(bg=C["surface"])
        dialog.transient(self)
        dialog.resizable(False, False)
        body = tk.Frame(dialog, bg=C["surface"])
        body.pack(fill="both", expand=True, padx=28, pady=(24, 16))
        label(body, "Recitation picker", 17, True).pack(anchor="center")
        label(body, f"{sub.name}  ·  {sess.date.strftime('%b %d, %Y')}", 9, fg=C["muted"]).pack(anchor="center", pady=(4, 18))

        result = tk.Frame(body, bg=C["primary_soft"], highlightthickness=1, highlightbackground=C["border"])
        result.pack(fill="x")
        name_label = label(result, "Ready to draw", 22, True, fg=C["primary"], anchor="center", justify="center", wraplength=440)
        name_label.pack(fill="x", padx=20, pady=(20, 8))
        count_label = label(result, f"{len(remaining)} present students remaining", 9, fg=C["muted"], anchor="center")
        count_label.pack(fill="x", padx=16, pady=(0, 18))

        history = label(body, "No picks yet", 9, fg=C["muted"], anchor="center", justify="center", wraplength=440)
        history.pack(fill="x", pady=(12, 0))
        draw_status = label(body, "", 8, True, fg=C["primary"], anchor="center")
        draw_status.pack(fill="x", pady=(8, 0))
        actions = tk.Frame(body, bg=C["surface"])
        actions.pack(fill="x", pady=(20, 0))
        animation = {"after_id": None, "active": False}

        def update_round():
            count = len(remaining)
            count_label.configure(text=f"{count} present student{'s' if count != 1 else ''} remaining")
            if called:
                recent = called[-5:]
                prefix = "… " if len(called) > 5 else ""
                history.configure(text=f"Called {len(called)} of {len(present)}: {prefix}" + ", ".join(recent))
            else:
                history.configure(text="No picks yet")

        def pick_next():
            if animation["active"]:
                return
            if not remaining:
                name_label.configure(text="Everyone present has had a turn")
                count_label.configure(text="Reset the round to draw again")
                return
            animation["active"] = True
            pick_button.configure(text="Drawing…")
            name_label.configure(fg=C["primary"])
            delays = (55, 65, 80, 100, 130, 165, 210, 260)

            def spin(step=0):
                if not dialog.winfo_exists() or not animation["active"]:
                    return
                if step < len(delays):
                    name_label.configure(text=random.choice(remaining))
                    draw_status.configure(text="DRAWING" + " ·" * (1 + step % 3))
                    animation["after_id"] = dialog.after(delays[step], lambda: spin(step + 1))
                    return
                name = remaining.pop()
                called.append(name)
                name_label.configure(text=name, fg=TONES["ok"][1])
                draw_status.configure(text="SELECTED")
                animation["active"] = False
                animation["after_id"] = None
                pick_button.configure(text="Pick next")
                update_round()

            spin()

        def reset_round():
            if animation["after_id"] is not None:
                try:
                    dialog.after_cancel(animation["after_id"])
                except tk.TclError:
                    pass
            animation["active"] = False
            animation["after_id"] = None
            remaining[:] = present
            random.shuffle(remaining)
            called.clear()
            name_label.configure(text="Ready to draw", fg=C["primary"])
            draw_status.configure(text="")
            pick_button.configure(text="Pick next")
            update_round()

        pick_button = Btn(actions, "Pick next", pick_next, "primary")
        pick_button.pack(side="left")
        Btn(actions, "Reset round", reset_round, "secondary").pack(side="left", padx=8)
        def close_picker():
            if animation["after_id"] is not None:
                try:
                    dialog.after_cancel(animation["after_id"])
                except tk.TclError:
                    pass
            dialog.destroy()

        Btn(actions, "Close", close_picker, "ghost").pack(side="right")
        dialog.bind("<Return>", lambda _e: pick_next())
        dialog.bind("<Escape>", lambda _e: close_picker())
        dialog.protocol("WM_DELETE_WINDOW", close_picker)
        dialog.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - dialog.winfo_reqwidth()) // 2
        y = self.winfo_rooty() + (self.winfo_height() - dialog.winfo_reqheight()) // 2
        dialog.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        dialog.grab_set()

    @staticmethod
    def _generate_random_groups(
        names: List[str], value: int, mode: str = "size", balance: bool = True
    ) -> List[List[str]]:
        """Split `names` randomly into groups by `size` (members/group) or `count` (# of groups)."""
        pool = list(names)
        if not pool:
            return []
        random.shuffle(pool)
        n = max(2, int(value))
        if mode == "count":
            k = min(n, len(pool))
            groups: List[List[str]] = [[] for _ in range(k)]
            for idx, name in enumerate(pool):
                groups[idx % k].append(name)
            return groups

        if len(pool) <= n:
            return [pool]
        groups = [pool[i:i + n] for i in range(0, len(pool), n)]
        if balance and len(groups) > 1 and len(groups[-1]) < n:
            leftover = groups.pop()
            for idx, name in enumerate(leftover):
                groups[idx % len(groups)].append(name)
        return groups

    def _open_groupings_generator(self):
        sub, sess = self._current_subject(), self._current_session()
        if not sub:
            messagebox.showinfo("Groupings generator", "Add or select a class first.", parent=self)
            return
        if not sub.students:
            messagebox.showinfo("Groupings generator", "No students in this class yet.", parent=self)
            return

        present_names = [st.name for i, st in enumerate(sub.students) if sess and sess.marks.get(i) == 1]
        present_late_names = [st.name for i, st in enumerate(sub.students) if sess and sess.marks.get(i) in (1, 0.5)]
        all_names = [st.name for st in sub.students]

        dialog = tk.Toplevel(self)
        dialog.title("Groupings generator")
        dialog.configure(bg=C["surface"])
        dialog.transient(self)
        dialog.minsize(560, 480)

        body = tk.Frame(dialog, bg=C["surface"])
        body.pack(fill="both", expand=True, padx=24, pady=(20, 18))

        head = tk.Frame(body, bg=C["surface"])
        head.pack(fill="x")
        label(head, "Groupings generator", 16, True).pack(anchor="w")
        sub_txt = f"{sub.name}  ·  {sess.date.strftime('%b %d, %Y')}" if sess else sub.name
        label(head, sub_txt, 9, fg=C["muted"]).pack(anchor="w", pady=(2, 12))

        opts = tk.Frame(body, bg=C["field"], highlightthickness=1, highlightbackground=C["border"])
        opts.pack(fill="x", pady=(0, 12))
        opts_in = tk.Frame(opts, bg=C["field"])
        opts_in.pack(fill="x", padx=14, pady=12)

        default_pool = "present" if present_names else "all"
        pool_var = tk.StringVar(value=default_pool)
        mode_var = tk.StringVar(value="size")
        val_var = tk.IntVar(value=2)
        balance_var = tk.BooleanVar(value=True)

        r1 = tk.Frame(opts_in, bg=C["field"])
        r1.pack(fill="x")
        label(r1, "Students", 9, True, bg=C["field"], fg=C["muted"]).pack(side="left", padx=(0, 10))
        for key, txt in (
            ("present", f"Present ({len(present_names)})"),
            ("present_late", f"Present + Late ({len(present_late_names)})"),
            ("all", f"All ({len(all_names)})"),
        ):
            ttk.Radiobutton(r1, text=txt, value=key, variable=pool_var, command=lambda: render_groups()).pack(
                side="left", padx=(0, 10)
            )

        r2 = tk.Frame(opts_in, bg=C["field"])
        r2.pack(fill="x", pady=(10, 0))
        label(r2, "Group by", 9, True, bg=C["field"], fg=C["muted"]).pack(side="left", padx=(0, 10))
        ttk.Radiobutton(r2, text="Members per group", value="size", variable=mode_var, command=lambda: render_groups()).pack(
            side="left", padx=(0, 8)
        )
        ttk.Radiobutton(r2, text="Number of groups", value="count", variable=mode_var, command=lambda: render_groups()).pack(
            side="left", padx=(0, 12)
        )
        spin = ttk.Spinbox(r2, from_=2, to=50, textvariable=val_var, width=4)
        spin.pack(side="left", padx=(0, 12))
        bal_chk = ttk.Checkbutton(r2, text="Balance leftovers", variable=balance_var, command=lambda: render_groups())
        bal_chk.pack(side="left")

        summary_lbl = label(body, "", 9, True, fg=C["primary"])
        summary_lbl.pack(anchor="w", pady=(0, 8))

        scroll = ScrollFrame(body)
        scroll.pack(fill="both", expand=True)

        current_groups: List[List[str]] = []

        def _selected_pool() -> List[str]:
            p = pool_var.get()
            if p == "present":
                return present_names
            if p == "present_late":
                return present_late_names
            return all_names

        def render_groups(*_args):
            nonlocal current_groups
            for w in scroll.inner.winfo_children():
                w.destroy()
            pool = _selected_pool()
            mode = mode_var.get()
            if mode == "count":
                bal_chk.state(["disabled"])
            else:
                bal_chk.state(["!disabled"])
            try:
                num = max(2, int(val_var.get()))
            except (tk.TclError, ValueError):
                num = 2
            if not pool:
                current_groups = []
                summary_lbl.configure(text="No students in the selected pool.")
                label(scroll.inner, "Switch to 'All' or mark students Present first.", 10, fg=C["muted"]).pack(pady=32)
                return

            current_groups = self._generate_random_groups(pool, num, mode=mode, balance=balance_var.get())
            sizes = [len(g) for g in current_groups]
            size_desc = f"{min(sizes)}" if min(sizes) == max(sizes) else f"{min(sizes)}–{max(sizes)}"
            summary_lbl.configure(
                text=f"{len(pool)} student{'s' if len(pool) != 1 else ''} → {len(current_groups)} group{'s' if len(current_groups) != 1 else ''} ({size_desc} per group)"
            )

            scroll.inner.columnconfigure(0, weight=1, uniform="grp")
            scroll.inner.columnconfigure(1, weight=1, uniform="grp")
            for idx, grp in enumerate(current_groups):
                card = tk.Frame(
                    scroll.inner,
                    bg=C["surface"],
                    highlightthickness=1,
                    highlightbackground=C["border"],
                )
                card.grid(row=idx // 2, column=idx % 2, sticky="nsew", padx=(0 if idx % 2 == 0 else 8, 0), pady=(0, 8))
                inner = tk.Frame(card, bg=C["surface"])
                inner.pack(fill="both", expand=True, padx=12, pady=10)
                hdr = tk.Frame(inner, bg=C["surface"])
                hdr.pack(fill="x", pady=(0, 6))
                label(hdr, f"Group {idx + 1}", 10, True, fg=C["primary"]).pack(side="left")
                label(hdr, f"{len(grp)}", 9, True, fg=C["muted"]).pack(side="right")
                for m_i, member in enumerate(grp, start=1):
                    label(inner, f"{m_i}. {member}", 9, fg=C["text"], anchor="w").pack(fill="x", pady=1)

        def copy_groups():
            if not current_groups:
                return
            lines = []
            for idx, grp in enumerate(current_groups, start=1):
                lines.append(f"Group {idx} ({len(grp)}):")
                for m_i, member in enumerate(grp, start=1):
                    lines.append(f"  {m_i}. {member}")
            dialog.clipboard_clear()
            dialog.clipboard_append("\n".join(lines))
            self.status.set(f"Copied {len(current_groups)} group(s) to clipboard.")

        actions = tk.Frame(body, bg=C["surface"])
        actions.pack(fill="x", pady=(12, 0))
        Btn(actions, "Shuffle & generate", render_groups, "primary").pack(side="left")
        Btn(actions, "Copy list", copy_groups, "secondary").pack(side="left", padx=8)
        Btn(actions, "Close", dialog.destroy, "ghost").pack(side="right")

        render_groups()
        dialog.update_idletasks()
        w, h = 620, 560
        x = self.winfo_rootx() + max(0, (self.winfo_width() - w) // 2)
        y = self.winfo_rooty() + max(0, (self.winfo_height() - h) // 2)
        dialog.geometry(f"{w}x{h}+{x}+{y}")

    def _mark_all_present(self):
        sub, sess = self._current_subject(), self._current_session()
        if not sub or not sess:
            return
        for i in range(len(sub.students)):
            sess.marks[i] = 1
        sess.held = bool(sub.students)
        self._after_mark_change()

    def _mark_leftovers(self, value: float, label_name: str):
        sub, sess = self._current_subject(), self._current_session()
        if not sub or not sess:
            return
        changed = 0
        for i in range(len(sub.students)):
            if sess.marks.get(i) is None:
                sess.marks[i] = value
                changed += 1
        sess.held = any(v is not None for v in sess.marks.values())
        self._after_mark_change()
        self.status.set(
            f"Marked {changed} unmarked student(s) as {label_name}."
            if changed else "No unmarked students left in this session."
        )

    def _mark_leftovers_late(self):
        self._mark_leftovers(0.5, "Late")

    def _mark_leftovers_absent(self):
        self._mark_leftovers(0, "Absent")

    def _clear_session(self):
        sess = self._current_session()
        if sess and messagebox.askyesno("Clear session", "Clear all marks for this session?"):
            sess.marks.clear()
            sess.held = False
            self._after_mark_change()

    def _open_daily_view(self) -> None:
        self.show_page("attendance")
        if any(s.students for s in self.project.subjects):
            self.status.set("Roster loaded. Mark today's meeting.")
        else:
            self.status.set("No class data yet. Add a class from Class list, then take attendance here.")
        if self._first_run or not self.project.subjects:
            self.after(120, lambda: self._open_guide("quickstart"))

    # ================================================================ OVERVIEW
    def _build_overview_page(self, page):
        self.kpi_row = tk.Frame(page, bg=C["bg"])
        self.kpi_row.pack(fill="x")
        self.term_row = tk.Frame(page, bg=C["bg"])
        self.term_row.pack(fill="x", pady=14)
        self.ov_resize_hint = label(page, "Drag the divider between tables to adjust their heights", 8, fg=C["muted"])

        self.ov_split = ttk.Panedwindow(page, orient="vertical")
        self.ov_split.pack(fill="both", expand=True)

        self.ov_card = Card(self.ov_split, padx=0, pady=0)
        self.ov_split.add(self.ov_card, weight=3)
        self.ov_students_host = tk.Frame(self.ov_card.body, bg=C["surface"])
        self.ov_students_host.pack(fill="both", expand=True)

        self.ov_subj_card = Card(self.ov_split, padx=0, pady=0)
        self.ov_subjects_host = tk.Frame(self.ov_subj_card.body, bg=C["surface"])
        self.ov_subjects_host.pack(fill="both", expand=True)

    def _kpi(self, parent, col, title, value, sub="", tone=None, cols=4):
        card = Card(parent, pady=14)
        card.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 12, 0))
        parent.columnconfigure(col, weight=1, uniform="kpi")
        label(card.body, title.upper(), 8, True, fg=C["muted"]).pack(anchor="w")
        fg = TONES.get(tone, (None, C["text"]))[1] if tone else C["text"]
        label(card.body, value, 24, True, fg=fg).pack(anchor="w", pady=(4, 0))
        if sub:
            label(card.body, sub, 9, fg=C["muted"]).pack(anchor="w")
        return card

    def _refresh_overview(self):
        s = self.project.settings
        for host in (self.kpi_row, self.term_row, self.ov_students_host, self.ov_subjects_host):
            for w in host.winfo_children():
                w.destroy()
        sub = self._current_subject()
        if not sub:
            self.ov_resize_hint.pack_forget()
            if str(self.ov_subj_card) in self.ov_split.panes():
                self.ov_split.forget(self.ov_subj_card)
            self._empty(self.ov_students_host, "Add a subject to see performance.")
            return
        avgs = self.project.class_term_averages(sub)
        counts = self.project.status_counts(sub)
        held = self.project.sessions_held_count(sub)
        fmt = lambda v: f"{self._display_pct(v)*100:.1f}%" if v is not None else "—"
        risk = counts.get(s.atrisk_label, 0)
        self._kpi(self.kpi_row, 0, "Students", str(len(sub.students)), f"{'/'.join(sub.meeting_days)} · {sub.class_info or 'no section'}")
        self._kpi(self.kpi_row, 1, "Sessions held", str(held), f"of {len(sub.sessions)} scheduled")
        self._kpi(self.kpi_row, 2, "Semester average", fmt(avgs.get("SEMESTER")), "class-wide")
        self._kpi(self.kpi_row, 3, s.atrisk_label, str(risk), "below satisfactory threshold",
                  "risk" if risk else None)

        for i, t in enumerate(s.terms):
            c = Card(self.term_row, pady=12)
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 12, 0))
            self.term_row.columnconfigure(i, weight=1, uniform="term")
            v = avgs.get(t.name)
            head = tk.Frame(c.body, bg=C["surface"])
            head.pack(fill="x")
            label(head, t.name, 9, True, fg=C["muted"]).pack(side="left")
            label(head, fmt(v), 11, True).pack(side="right")
            m = Meter(c.body, width=150)
            m.pack(anchor="w", pady=(8, 0))
            m.set(self._threshold_meter_frac(v), self._tone(s.status_for(v)) if v is not None else "none")

        # students table
        cols = ["#", "Last name", "First name"] + [t.name for t in s.terms] + ["Semester %", "Grade", "Status"]
        widths = [44, 160, 160] + [82] * len(s.terms) + [96, 76, 110]
        ov_stud_head = tk.Frame(self.ov_students_host, bg=C["surface"])
        ov_stud_head.pack(fill="x", pady=(14, 8))
        label(ov_stud_head, f"  {sub.name}", 11, True).pack(side="left")
        tree = self._tree(self.ov_students_host, cols, widths, name_col=(1, 2), table_key="overview_students")
        self._pack_table_controls(ov_stud_head, lambda t=tree: t)
        self._bind_student_table(tree, "overview")
        tree.tag_configure("risk", background=TONES["risk"][0], foreground=TONES["risk"][1])
        for display_i, i in enumerate(self._student_indices(sub)):
            st = sub.students[i]
            first, last = self._student_name_parts(st)
            stats = self.project.student_term_stats(sub, i)
            row = [display_i + 1, last, first]
            for t in s.terms:
                row.append(fmt(stats["terms"][t.name]["pct"]))
            row.append(fmt(stats["semester_pct"]))
            g = stats["attendance_grade"]
            row.append(f"{g:.3f}" if g is not None else "—")
            row.append(stats["status"] or "—")
            tree.insert("", tk.END, values=row, tags=("risk",) if self._tone(stats["status"]) == "risk" else ())

        # all-subjects table
        if len(self.project.subjects) > 1:
            if not self.ov_resize_hint.winfo_manager():
                self.ov_resize_hint.pack(fill="x", before=self.ov_split, pady=(0, 4))
            if str(self.ov_subj_card) not in self.ov_split.panes():
                self.ov_split.add(self.ov_subj_card, weight=1)
            ov_subj_head = tk.Frame(self.ov_subjects_host, bg=C["surface"])
            ov_subj_head.pack(fill="x", pady=(0, 6))
            label(ov_subj_head, "All subjects", 10, True, fg=C["muted"]).pack(side="left")
            cols = ["#", "Code", "Subject", "Meets", "Students"] + [t.name for t in s.terms] + ["Semester %", "Held"]
            widths = [44, 76, 200, 96, 78] + [86] * len(s.terms) + [96, 70]
            default_cols = (
                cols if any(sb.course_code for sb in self.project.subjects)
                else [c for c in cols if c != "Code"]
            )
            t2 = self._tree(
                self.ov_subjects_host,
                cols,
                widths,
                height=min(len(self.project.subjects), 4),
                name_col=2,
                table_key="overview_subjects",
                default_columns=default_cols,
            )
            self._pack_table_controls(ov_subj_head, lambda t=t2: t)
            for i, sb in enumerate(self.project.subjects):
                a = self.project.class_term_averages(sb)
                t2.insert("", tk.END, values=[i + 1, sb.course_code or "—", sb.name, "/".join(sb.meeting_days), len(sb.students)]
                          + [fmt(a.get(t.name)) for t in s.terms]
                          + [fmt(a.get("SEMESTER")), self.project.sessions_held_count(sb)])
        else:
            self.ov_resize_hint.pack_forget()
            if str(self.ov_subj_card) in self.ov_split.panes():
                self.ov_split.forget(self.ov_subj_card)

    # ================================================================ CLASS LIST
    def _build_classlist_page(self, page):
        page.columnconfigure(0, weight=1, uniform="cl")
        page.columnconfigure(1, weight=1, uniform="cl")
        page.rowconfigure(0, weight=1)

        left = Card(page, padx=14, pady=14)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        subj_cols = ("Code", "Subject", "Year level", "Meets", "Time", "Students", "Added")
        subj_defaults = self._default_subject_columns()
        def _build_subj_actions(r):
            Btn(r, "+ New subject", self._add_subject, "primary", small=True).pack(side="right")
            self._pack_table_controls(r, lambda: self.subj_tree)
        self._section_head(
            left.body,
            "Subjects",
            "Pick one to manage its students",
            _build_subj_actions,
        )
        self.subj_tree = self._tree(
            left.body,
            subj_cols,
            (72, 134, 90, 68, 74, 64, 78),
            name_col=1,
            table_key="classlist_subjects",
            default_columns=subj_defaults,
        )
        self.subj_tree.column("Subject", anchor="w")
        self.subj_tree.bind("<<TreeviewSelect>>", self._on_subject_tree_select)
        self.subj_tree.bind("<Double-1>", lambda _e: self._edit_subject(), add="+")
        bar = tk.Frame(left.body, bg=C["surface"])
        bar.pack(fill="x", pady=(12, 0))
        Btn(bar, "Edit", self._edit_subject).pack(side="left")

        right = Card(page, padx=14, pady=14)
        right.grid(row=0, column=1, sticky="nsew")
        head_row = tk.Frame(right.body, bg=C["surface"])
        head_row.pack(fill="x", pady=(0, 12))
        title_box = tk.Frame(head_row, bg=C["surface"])
        title_box.pack(side="left", fill="x", expand=True)
        self.stud_sub = label(title_box, "Students", 12, True)
        self.stud_sub.pack(anchor="w")
        self.stud_meta = label(title_box, " ", 9, fg=C["muted"])
        self.stud_meta.pack(anchor="w")
        Btn(head_row, "+ Add student", self._add_student, "primary", small=True).pack(side="right")
        self._pack_table_controls(head_row, lambda: self.stud_tree)

        self.stud_tree = self._tree(
            right.body,
            ("#", "ID / Number", "Last name", "First name", "Added"),
            (36, 98, 116, 116, 80),
            name_col=(2, 3),
            table_key="classlist_students",
        )
        self._bind_student_table(self.stud_tree, "classlist")
        self.stud_tree.bind("<Double-1>", lambda _e: self._edit_student(), add="+")
        bar = tk.Frame(right.body, bg=C["surface"])
        bar.pack(fill="x", pady=(12, 0))
        Btn(bar, "Edit", self._edit_student).pack(side="left")
        Btn(bar, "Remove", self._remove_student, "danger").pack(side="left", padx=8)
        Btn(bar, "Paste names", self._paste_student_names, "secondary", small=True).pack(side="right", padx=(0, 6))
        Btn(bar, "Import names from .txt…", self._import_students, "ghost").pack(side="right")

    @staticmethod
    def _compact_subject_time(sub: Subject) -> str:
        if sub.meeting_schedule:
            starts = [m.get("start_time", "").strip() for m in sub.meeting_schedule if m.get("start_time")]
            if starts:
                if len(set(starts)) == 1:
                    return starts[0]
                return f"{sub.meeting_schedule[0].get('day', '')} {starts[0]}".strip()
        return (sub.start_time or sub.time_schedule or "—").strip()

    def _default_subject_columns(self) -> List[str]:
        cols = ["Subject", "Year level", "Time", "Students", "Added"]
        if any(s.course_code for s in self.project.subjects):
            cols.insert(0, "Code")
        return cols

    def _subject_summary(self, i: int, sub: Subject) -> tuple:
        added = sub.created_on.isoformat() if sub.created_on else "—"
        return (
            sub.course_code or "—",
            sub.name,
            sub.class_info or "—",
            "/".join(sub.meeting_days) or "—",
            self._compact_subject_time(sub),
            len(sub.students),
            added,
        )

    def _refresh_subject_tree(self):
        self.subj_tree._default_columns = self._default_subject_columns()
        self._apply_table_column_visibility(self.subj_tree)
        self.subj_tree.delete(*self.subj_tree.get_children())
        for i, sub in enumerate(self.project.subjects):
            self.subj_tree.insert("", tk.END, iid=str(i), values=self._subject_summary(i, sub))
        if self.project.subjects:
            idx = min(self.current_subject_idx, len(self.project.subjects) - 1)
            self.subj_tree.selection_set(str(idx))

    def _refresh_subject_combo(self):
        names = [s.name for s in self.project.subjects]
        self.subject_combo["values"] = names
        if names:
            self.current_subject_idx = min(self.current_subject_idx, len(names) - 1)
            self.subject_combo.current(self.current_subject_idx)
        else:
            self.subject_var.set("")
        if hasattr(self, "manage_class_var"):
            current = self._current_subject()
            self.manage_class_var.set(self._selected_class_label(current))

    @staticmethod
    def _selected_class_label(sub: Optional[Subject]) -> str:
        if not sub:
            return "No class selected"
        title = f"{sub.course_code} · {sub.name}" if sub.course_code else sub.name
        return title if len(title) <= 28 else title[:27].rstrip() + "…"

    def _on_subject_tree_select(self, _e=None):
        sel = self.subj_tree.selection()
        if sel and int(sel[0]) != self.current_subject_idx:
            self._set_subject(int(sel[0]))

    def _set_subject(self, idx: int):
        if idx < 0 or idx >= len(self.project.subjects):
            return
        self.current_subject_idx = idx
        self.subject_combo.current(idx)
        if hasattr(self, "manage_class_var"):
            self.manage_class_var.set(self._selected_class_label(self.project.subjects[idx]))
        if self.subj_tree.selection() != (str(idx),):
            self.subj_tree.selection_set(str(idx))
        self._prefer_open = True
        self._load_students_for_current()
        self._refresh_attendance()
        self._refresh_seating()
        self._refresh_groupings()
        self._refresh_overview()

    def _resolve_scheduled_subject(
        self, now: Optional[datetime] = None
    ) -> Tuple[Optional[int], bool, Optional[Tuple[str, str]]]:
        """Return (subject_idx, is_current, (day_str, start_str)) for the active or next upcoming class."""
        now = now or datetime.now()
        today_idx = now.weekday()
        day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        day = day_names[today_idx]
        minute_now = now.hour * 60 + now.minute
        match = None
        upcoming = None  # (day_offset, start_min, idx, day_str, start_str)
        for idx, sub in enumerate(self.project.subjects):
            meetings = sub.meeting_schedule or [
                {"day": d, "start_time": sub.start_time, "end_time": sub.end_time}
                for d in sub.meeting_days
            ]
            for meeting in meetings:
                mday = meeting.get("day", "")
                if mday not in day_names:
                    continue
                try:
                    start = datetime.strptime(meeting.get("start_time", ""), "%I:%M %p")
                    end = datetime.strptime(meeting.get("end_time", ""), "%I:%M %p")
                except ValueError:
                    continue
                start_min = start.hour * 60 + start.minute
                end_min = end.hour * 60 + end.minute
                if mday == day and start_min <= minute_now < end_min:
                    match = idx
                    break
                offset = (day_names.index(mday) - today_idx) % 7
                if offset == 0 and start_min <= minute_now:
                    offset = 7
                cand = (offset, start_min, idx, mday, meeting.get("start_time", ""))
                if upcoming is None or cand[:2] < upcoming[:2]:
                    upcoming = cand
            if match is not None:
                break

        if match is not None:
            return match, True, None
        if upcoming is not None:
            return upcoming[2], False, (upcoming[3], upcoming[4])
        return None, False, None

    def _apply_auto_class_selection(self, force: bool = False):
        if not self.winfo_exists() or not self.project.settings.auto_select_class_by_time:
            return
        target_idx, is_current, upcoming_info = self._resolve_scheduled_subject()
        if target_idx is not None and (force or target_idx != self._last_auto_class_idx):
            self._last_auto_class_idx = target_idx
            if target_idx != self.current_subject_idx:
                self._set_subject(target_idx)
                if is_current:
                    self.status.set(f"Switched to {self.project.subjects[target_idx].name} for its scheduled class time.")
                elif upcoming_info is not None:
                    self.status.set(
                        f"Selected upcoming class: {self.project.subjects[target_idx].name} ({upcoming_info[0]} {upcoming_info[1]})."
                    )
        elif target_idx is None:
            self._last_auto_class_idx = None

    def _auto_select_class_by_time(self):
        if not self.winfo_exists():
            return
        self._apply_auto_class_selection(force=False)
        self.after(30000, self._auto_select_class_by_time)

    def _load_students_for_current(self):
        self.stud_tree.delete(*self.stud_tree.get_children())
        sub = self._current_subject()
        if self.stud_sub:
            self.stud_sub.configure(text=sub.name if sub else "Add a subject first")
        if hasattr(self, "stud_meta"):
            if sub:
                meets = "/".join(sub.meeting_days)
                time_txt = self._compact_subject_time(sub)
                n_stud = len(sub.students)
                parts = [p for p in (meets, time_txt, f"{n_stud} student{'s' if n_stud != 1 else ''}") if p and p != "—"]
                self.stud_meta.configure(text=" · ".join(parts))
            else:
                self.stud_meta.configure(text=" ")
        if not sub:
            return
        for display_i, i in enumerate(self._student_indices(sub)):
            st = sub.students[i]
            first, last = self._student_name_parts(st)
            added = st.added_on.isoformat() if st.added_on else "—"
            self.stud_tree.insert("", tk.END, iid=str(i), values=(display_i + 1, st.id or "", last, first, added))

    def _after_roster_change(self):
        self._refresh_subject_tree_counts()
        self._load_students_for_current()
        self._refresh_attendance()
        self._refresh_seating()
        self._refresh_groupings()
        self._refresh_overview()
        self._persist()

    def _refresh_subject_tree_counts(self):
        for i, sub in enumerate(self.project.subjects):
            if self.subj_tree.exists(str(i)):
                self.subj_tree.item(str(i), values=self._subject_summary(i, sub))

    # ---- subject dialogs
    def _subject_form(self, sub: Optional[Subject] = None):
        return ask_form(
            self,
            "Edit subject" if sub else "New subject",
            [
                dict(key="name", label="Subject name", required=True, value=sub.name if sub else "", width=44),
                dict(key="course_code", label="Course code", value=sub.course_code if sub else "", width=20, hint="Optional, e.g. IT 101"),
                dict(key="year_level", label="Year level", kind="choice", choices=YEAR_LEVEL_CHOICES,
                     value=sub.year_level if sub else ""),
                dict(key="section", label="Section", value=sub.section if sub else "",
                     hint="Optional, e.g. BSIT 2-A"),
                dict(key="meetings", label="Weekly meeting times", kind="meetings", required=True,
                     value=(sub.meeting_schedule or [
                         {"day": d, "start_time": sub.start_time, "end_time": sub.end_time}
                         for d in sub.meeting_days
                     ]) if sub else [{"day": "Mon"}, {"day": "Wed"}],
                     hint="Add one row per meeting. End time defaults to one hour after start and can be changed."),
            ],
            subtitle="Sessions are generated from the start date on the days you pick.",
            submit="Save changes" if sub else "Create subject",
        )

    def _add_subject(self):
        res = self._subject_form()
        if not res:
            return
        sub = Subject(
            name=res["name"],
            course_code=res["course_code"],
            section=res["section"],
            year_level=res["year_level"],
            meeting_days=list(dict.fromkeys(m["day"] for m in res["meetings"])),
            start_time=res["meetings"][0]["start_time"],
            end_time=res["meetings"][0]["end_time"],
            meeting_schedule=res["meetings"],
            created_on=datetime.now().date(),
        )
        self.project.generate_sessions_for(sub, force=True)
        today = datetime.now().date()
        for delta in range(1, 7):
            past_day = today - timedelta(days=delta)
            if past_day.strftime("%a") in sub.meeting_days and not self.project.is_no_class(past_day):
                self.project.ensure_session_for_date(sub, past_day)
                break
        self.project.subjects.append(sub)
        self.current_subject_idx = len(self.project.subjects) - 1
        self._prefer_open = True
        self._refresh_all()
        self.status.set(f"Added subject “{sub.name}”.")

    def _edit_subject(self):
        sub = self._current_subject()
        if not sub:
            return
        res = self._subject_form(sub)
        if not res:
            return
        sub.name, sub.course_code, sub.section, sub.year_level = res["name"], res["course_code"], res["section"], res["year_level"]
        sub.meeting_schedule = res["meetings"]
        sub.meeting_days = list(dict.fromkeys(m["day"] for m in res["meetings"]))
        sub.start_time = res["meetings"][0]["start_time"] if res["meetings"] else ""
        sub.end_time = res["meetings"][0]["end_time"] if res["meetings"] else ""
        self.project.generate_sessions_for(sub, force=True)
        self._prefer_open = True
        self._refresh_all()
        self.status.set(f"Updated “{sub.name}”.")

    def _remove_subject(self):
        sub = self._current_subject()
        if not sub:
            messagebox.showinfo("No class selected", "There is no class subject to delete.")
            return
        if messagebox.askyesno("Move class to trash", f"Move “{sub.name}” to the trash bin?\n\nYou can restore it for 30 days."):
            idx = min(self.current_subject_idx, len(self.project.subjects) - 1)
            self.project.deleted_subjects.append({"subject": sub.to_dict(), "deleted_on": datetime.now().date().isoformat()})
            del self.project.subjects[idx]
            self.current_subject_idx = max(0, idx - 1)
            self._prefer_open = True
            self._refresh_all()
            self.status.set(f"Moved “{sub.name}” to trash. Restore it from Tools → Trash bin within 30 days.")

    def _open_trash_bin(self):
        self.project.prune_expired_trash()
        dialog = tk.Toplevel(self)
        dialog.title("Class trash bin · 30 day recovery")
        dialog.configure(bg=C["surface"])
        dialog.transient(self)
        body = tk.Frame(dialog, bg=C["surface"])
        body.pack(fill="both", expand=True, padx=20, pady=18)
        label(body, "Deleted classes", 16, True).pack(anchor="w")
        label(body, "Classes stay here for 30 days, then are removed automatically.", 9, fg=C["muted"]).pack(anchor="w", pady=(3, 12))
        tree = self._tree(body, ("Class", "Deleted", "Expires", "Action"), (250, 110, 110, 150), height=8, table_key="trash")
        def refresh():
            tree.delete(*tree.get_children())
            for i, entry in enumerate(self.project.deleted_subjects):
                deleted = datetime.strptime(entry["deleted_on"], "%Y-%m-%d").date()
                name = entry["subject"].get("name", "Untitled class")
                tree.insert("", tk.END, iid=str(i), values=(name, deleted.isoformat(), (deleted + __import__('datetime').timedelta(days=30)).isoformat(), "Double-click to restore"))
        refresh()
        actions = tk.Frame(body, bg=C["surface"])
        actions.pack(fill="x", pady=(12, 0))
        def restore():
            sel = tree.selection()
            if not sel: return
            entry = self.project.deleted_subjects[int(sel[0])]
            class_name = entry["subject"].get("name", "this class")
            if not messagebox.askyesno(
                "Restore class", f"Restore “{class_name}” to your class list?\n\nIts students, schedule, attendance, and seating data will return.", parent=dialog
            ):
                return
            entry = self.project.deleted_subjects.pop(int(sel[0]))
            self.project.subjects.append(Subject.from_dict(entry["subject"]))
            self.current_subject_idx = len(self.project.subjects) - 1
            self._refresh_all(); self._persist(); refresh()
            self.status.set("Class restored from trash.")
        tree.bind("<Double-1>", lambda _event: restore())
        def purge():
            sel = tree.selection()
            if not sel: return
            if messagebox.askyesno("Delete permanently", "Permanently delete this class and all its data? This cannot be undone.", parent=dialog):
                del self.project.deleted_subjects[int(sel[0])]
                self._persist(); refresh()
        Btn(actions, "Restore class", restore, "primary").pack(side="left")
        Btn(actions, "Delete permanently", purge, "danger").pack(side="left", padx=8)
        Btn(actions, "Close", dialog.destroy, "ghost").pack(side="right")
        dialog.geometry("680x420")

    # ---- student dialogs
    def _student_form(self, st: Optional[Student] = None):
        first, last = self._student_name_parts(st) if st else ("", "")
        return ask_form(
            self,
            "Edit student" if st else "Add student",
            [
                dict(key="first", label="First name", required=True, value=first, group="a", width=22),
                dict(key="last", label="Last name", required=True, value=last, group="a", width=22),
                dict(key="id", label="ID / number", value=(st.id or "") if st else "", group="a", hint="Optional"),
            ],
            submit="Save changes" if st else "Add student",
        )

    def _selected_student_idx(self) -> Optional[int]:
        sel = self.stud_tree.selection()
        return int(sel[0]) if sel else None

    def _add_student(self):
        sub = self._current_subject()
        if not sub:
            messagebox.showinfo("No subject", "Add a subject first.")
            return
        res = self._student_form()
        if res:
            first = capitalize_name(res["first"])
            last = capitalize_name(res["last"])
            full_name = f"{first} {last}".strip()
            sub.students.append(Student(name=full_name, first_name=first, last_name=last, id=res["id"] or None, added_on=datetime.now().date()))
            self._after_roster_change()
            self.status.set(f"Added {full_name}.")

    def _paste_student_names(self):
        sub = self._current_subject()
        if not sub:
            messagebox.showinfo("No subject", "Add a subject first.")
            return
        res = ask_form(
            self,
            "Paste student names",
            [dict(key="names", label="Names (one per line)", kind="multiline", required=True,
                  height=8, width=48,
                  hint="Paste a column of names from Excel (First Last or Last, First). Each nonblank line becomes an editable student." )],
            subtitle="One student will be created for each nonblank line.",
            submit="Add students",
        )
        if not res:
            return
        today = datetime.now().date()
        for raw_name in res["names"]:
            first, last = parse_student_name(raw_name)
            full_name = f"{first} {last}".strip()
            sub.students.append(Student(name=full_name, first_name=first, last_name=last, added_on=today))
        self._after_roster_change()
        self.status.set(f"Added {len(res['names'])} students to {sub.name}.")

    def _edit_student(self):
        sub, idx = self._current_subject(), self._selected_student_idx()
        if not sub or idx is None:
            return
        st = sub.students[idx]
        res = self._student_form(st)
        if res:
            st.first_name = capitalize_name(res["first"])
            st.last_name = capitalize_name(res["last"])
            st.name = f"{st.first_name} {st.last_name}".strip()
            st.id = res["id"] or None
            self._after_roster_change()

    def _remove_student(self):
        sub, idx = self._current_subject(), self._selected_student_idx()
        if not sub or idx is None:
            return
        if not messagebox.askyesno("Remove student", f"Remove {sub.students[idx].name}?"):
            return
        for sess in sub.sessions:
            sess.marks = {(k - 1 if k > idx else k): v for k, v in sess.marks.items() if k != idx}
            sess.held = any(v is not None for v in sess.marks.values())
        sub.ensure_seating()
        for r in sub.seating:
            for c, v in enumerate(r):
                if v == idx:
                    r[c] = None
                elif v is not None and v > idx:
                    r[c] = v - 1
        del sub.students[idx]
        self._after_roster_change()

    def _import_students(self):
        sub = self._current_subject()
        if not sub:
            return
        path = filedialog.askopenfilename(title="Text file with one name per line",
                                          filetypes=[("Text", "*.txt"), ("All", "*.*")])
        if not path:
            return
        added = 0
        today = datetime.now().date()
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    first, last = parse_student_name(line.strip())
                    full_name = f"{first} {last}".strip()
                    sub.students.append(Student(name=full_name, first_name=first, last_name=last, added_on=today))
                    added += 1
        self._after_roster_change()
        self.status.set(f"Imported {added} students into {sub.name}.")

    # ================================================================ HOLIDAYS
    def _build_holidays_page(self, page):
        card = Card(page)
        card.pack(fill="both", expand=True)

        def right(r):
            Btn(r, "Apply & regenerate schedules", self._apply_holidays, "secondary", small=True).pack(side="right", padx=(0, 8))
            Btn(r, "+ Add no-class date", self._add_holiday, "primary", small=True).pack(side="right", padx=(0, 8))

        self._section_head(card.body, "No-class dates",
                           "Skipped when generating schedules; later sessions shift forward.", right)
        self.hol_tree = self._tree(card.body, ("From", "To", "Reason"), (130, 130, 420), table_key="holidays")
        self.hol_tree.column("Reason", anchor="w", stretch=True)
        self.hol_tree.column("From", anchor="w")
        self.hol_tree.column("To", anchor="w")
        self.hol_tree.heading("Reason", anchor="w")
        self.hol_tree.heading("From", anchor="w")
        self.hol_tree.heading("To", anchor="w")
        self.hol_tree.bind("<Double-1>", lambda _e: self._edit_holiday(), add="+")
        bar = tk.Frame(card.body, bg=C["surface"])
        bar.pack(fill="x", pady=(12, 0))
        Btn(bar, "Edit", self._edit_holiday).pack(side="left")
        Btn(bar, "Remove", self._remove_holiday, "danger").pack(side="left", padx=8)
        self._pack_table_controls(bar, lambda: self.hol_tree)

    def _refresh_holidays(self):
        self.hol_tree.delete(*self.hol_tree.get_children())
        self.project.no_class_dates = [r for r in self.project.no_class_dates if r.from_date is not None]
        for r in self.project.no_class_dates:
            self.hol_tree.insert("", tk.END, values=(
                r.from_date.isoformat(), r.to_date.isoformat() if r.to_date else "—", r.reason))

    def _holiday_form(self, r: Optional[NoClassRange] = None):
        def check(d):
            if d["to"] and d["to"] < d["from"]:
                return "The end date is before the start date."
        return ask_form(
            self,
            "Edit no-class date" if r else "Add no-class date",
            [
                dict(key="from", label="Date", kind="date", required=True,
                     value=r.from_date if r else None),
                dict(key="to", label="End date", kind="optional_date", value=r.to_date if r else None),
                dict(key="reason", label="Reason", value=r.reason if r else "", width=44,
                     hint="e.g. Founding anniversary, typhoon, semester break"),
            ],
            validate=check,
            submit="Save changes" if r else "Add date",
        )

    def _add_holiday(self):
        res = self._holiday_form()
        if res:
            self.project.no_class_dates.append(NoClassRange(res["from"], res["to"], res["reason"]))
            self._refresh_holidays()
            self._persist()
            self.status.set("Added. Click “Apply & regenerate schedules” to update class dates.")

    def _edit_holiday(self):
        sel = self.hol_tree.selection()
        if not sel:
            return
        r = self.project.no_class_dates[self.hol_tree.index(sel[0])]
        res = self._holiday_form(r)
        if res:
            r.from_date, r.to_date, r.reason = res["from"], res["to"], res["reason"]
            self._refresh_holidays()
            self._persist()

    def _remove_holiday(self):
        sel = self.hol_tree.selection()
        if sel:
            del self.project.no_class_dates[self.hol_tree.index(sel[0])]
            self._refresh_holidays()
            self._persist()

    def _apply_holidays(self):
        self.project.regenerate_all_schedules(force=True)
        self._refresh_attendance()
        self._refresh_overview()
        self._persist()
        self.status.set("Schedules regenerated with the current no-class dates.")

    # ================================================================ SEATING
    def _build_seating_page(self, page):
        bar = Card(page, pady=12)
        bar.pack(fill="x", pady=(0, 12))

        # Row 1: Randomizer & arrangement actions + search
        r1 = tk.Frame(bar.body, bg=C["surface"])
        r1.pack(fill="x")
        Btn(r1, "Randomize seats", self._randomize_all_seating, "primary", small=True).pack(side="left", padx=(0, 6))
        Btn(r1, "Randomize empty", self._randomize_empty_seating, "secondary", small=True).pack(side="left", padx=(0, 6))
        Btn(r1, "Auto-fill", self._autofill_seating, "secondary", small=True).pack(side="left", padx=(0, 6))
        self._btn_swap = Btn(r1, "Swap seats", self._toggle_swap_mode, "secondary", small=True)
        self._btn_swap.pack(side="left", padx=(0, 6))
        Btn(r1, "Clear", self._clear_seating, "danger", small=True).pack(side="left")

        Btn(r1, "Guide (F1)", lambda: self._open_guide("seating"), "ghost", small=True).pack(side="right")
        self.seat_search_var = tk.StringVar()
        self.seat_search_var.trace_add("write", lambda *_: self._refresh_seating_view())
        ttk.Entry(r1, textvariable=self.seat_search_var, width=18).pack(side="right", padx=(0, 8))
        label(r1, "Find", 9, True, fg=C["muted"]).pack(side="right", padx=(10, 6))

        # Row 2: Custom row groups + live summary pills
        r2 = tk.Frame(bar.body, bg=C["surface"])
        r2.pack(fill="x", pady=(10, 0))
        label(r2, "Rows and groups", 9, True, fg=C["muted"]).pack(side="left", padx=(0, 6))
        Btn(r2, "Adjust layout", self._edit_seating_layout, "secondary", small=True).pack(side="left", padx=(0, 12))
        Btn(r2, "Reset to default", self._reset_seating_layout, "ghost", small=True).pack(side="left", padx=(0, 10))
        r3 = tk.Frame(bar.body, bg=C["surface"])
        r3.pack(fill="x", pady=(8, 0))
        label(r3, "Default: 5 rows × 6 seats · custom layouts save per subject", 8, fg=C["muted"]).pack(side="left", padx=(0, 12))

        self.seat_pill_seated = Pill(r3, width=12)
        self.seat_pill_unseated = Pill(r3, width=13)
        self.seat_pill_cap = Pill(r3, width=12)
        self.seat_pill_pinned = Pill(r3, width=10)
        for p in (
            self.seat_pill_seated,
            self.seat_pill_unseated,
            self.seat_pill_cap,
            self.seat_pill_pinned,
        ):
            p.pack(side="left", padx=(0, 6))
        self.seat_hint_lbl = label(r3, "", 9, fg=C["muted"], anchor="e")
        self.seat_hint_lbl.pack(side="right", fill="x", expand=True)

        # Split body: floor plan (left) + roster/log sidebar (right)
        body = tk.Frame(page, bg=C["bg"])
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        wrap = Card(body, pady=12)
        wrap.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        wrap.body.rowconfigure(1, weight=1)
        wrap.body.columnconfigure(0, weight=1)

        self.seat_front_top = tk.Frame(wrap.body, bg=C["field"])
        self.seat_front_top.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        tk.Label(
            self.seat_front_top, text="FRONT OF CLASS", font=font(8, True), fg=C["muted"],
            bg=C["field"], pady=6,
        ).pack(side="left", padx=12)
        Btn(self.seat_front_top, "Flip view", self._flip_seating_view, "ghost", small=True).pack(side="right", padx=6, pady=2)

        self.seat_scroll = ScrollFrame(wrap.body, horizontal=True)
        self.seat_scroll.grid(row=1, column=0, sticky="nsew")

        self.seat_front_bot = tk.Frame(wrap.body, bg=C["field"])
        tk.Label(
            self.seat_front_bot, text="FRONT OF CLASS (Flipped)", font=font(8, True),
            fg=C["muted"], bg=C["field"], pady=6,
        ).pack(side="left", padx=12)
        Btn(self.seat_front_bot, "Flip view", self._flip_seating_view, "ghost", small=True).pack(side="right", padx=6, pady=2)

        # Right sidebar: Roster & Unseated + History Log
        side_card = Card(body, padx=14, pady=12)
        side_card.grid(row=0, column=1, sticky="ns")
        side_card.configure(width=305)
        side_card.pack_propagate(False)
        side_card.body.pack_propagate(False)

        tabs = tk.Frame(side_card.body, bg=C["field"], padx=3, pady=3)
        tabs.pack(fill="x", pady=(0, 10))
        self._tab_seat_roster = tk.Label(
            tabs, text="Roster & Unseated", font=font(9, True), pady=5, cursor="hand2"
        )
        self._tab_seat_log = tk.Label(
            tabs, text="History Log", font=font(9, True), pady=5, cursor="hand2"
        )
        self._tab_seat_roster.pack(side="left", fill="x", expand=True)
        self._tab_seat_log.pack(side="left", fill="x", expand=True, padx=(2, 0))
        self._tab_seat_roster.bind("<Button-1>", lambda _e: self._set_seat_side_tab("roster"))
        self._tab_seat_log.bind("<Button-1>", lambda _e: self._set_seat_side_tab("history"))

        self.seat_side_host = tk.Frame(side_card.body, bg=C["surface"])
        self.seat_side_host.pack(fill="both", expand=True)

        self.seat_roster_panel = tk.Frame(self.seat_side_host, bg=C["surface"])
        self.seat_roster_tree = self._tree(
            self.seat_roster_panel, ("Last name", "First name", "Seat", "Lock"), (95, 95, 65, 50), name_col=(0, 1), table_key="seating_roster"
        )
        self._bind_student_table(self.seat_roster_tree, "seating")
        self.seat_roster_tree.tag_configure("unseated", background=TONES["mid"][0], foreground=TONES["mid"][1])
        self.seat_roster_tree.tag_configure("pinned", foreground=C["primary"])
        self.seat_roster_tree.bind("<<TreeviewSelect>>", self._on_roster_tracker_select)
        self.seat_roster_tree.bind("<Double-1>", self._on_roster_tracker_double)

        r_actions = tk.Frame(self.seat_roster_panel, bg=C["surface"])
        r_actions.pack(fill="x", pady=(8, 0))
        Btn(r_actions, "Place in next empty", self._place_selected_student, "secondary", small=True).pack(side="left")
        Btn(r_actions, "Clear selection", self._clear_seat_selection, "ghost", small=True).pack(side="right")
        r_cols = tk.Frame(self.seat_roster_panel, bg=C["surface"])
        r_cols.pack(fill="x", pady=(4, 0))
        self._pack_table_controls(r_cols, lambda: self.seat_roster_tree)

        self.seat_log_panel = tk.Frame(self.seat_side_host, bg=C["surface"])
        self.seat_log_tree = self._tree(
            self.seat_log_panel, ("Time", "Activity"), (92, 170), name_col=1, table_key="seating_log"
        )
        l_actions = tk.Frame(self.seat_log_panel, bg=C["surface"])
        l_actions.pack(fill="x", pady=(8, 0))
        Btn(l_actions, "Clear log", self._clear_seating_log, "ghost", small=True).pack(side="left")
        self._pack_table_controls(l_actions, lambda: self.seat_log_tree)

        self._seat_combos: List[List[Optional[ttk.Combobox]]] = []
        self._seat_student_choices: List[List[List[int]]] = []
        self._seat_frames: List[List[Optional[tk.Frame]]] = []
        self._paint_swap_button()
        self._set_seat_side_tab("roster")

    def _paint_swap_button(self):
        if self._swap_active:
            self._btn_swap.configure(text="Cancel swap", bg=C["primary_soft"], fg=C["primary"])
        else:
            self._btn_swap.configure(text="Swap seats", bg=C["surface"], fg=C["text"])

    def _set_seat_side_tab(self, tab: str):
        self._seat_side_tab = tab
        for lbl, active in (
            (self._tab_seat_roster, tab == "roster"),
            (self._tab_seat_log, tab == "history"),
        ):
            lbl.configure(bg=C["primary_soft"] if active else C["field"],
                           fg=C["primary"] if active else C["muted"])
        self.seat_roster_panel.pack_forget()
        self.seat_log_panel.pack_forget()
        if tab == "roster":
            self.seat_roster_panel.pack(fill="both", expand=True)
        else:
            self.seat_log_panel.pack(fill="both", expand=True)

    def _flip_seating_view(self):
        self._seat_flipped = not self._seat_flipped
        if self._seat_flipped:
            self.seat_front_top.grid_remove()
            self.seat_front_bot.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        else:
            self.seat_front_bot.grid_remove()
            self.seat_front_top.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self._build_seat_grid()

    def _refresh_seating(self):
        self._pending_student_idx = None
        self._highlighted_seat = None
        self._swap_source = None
        self._refresh_seating_view()

    def _refresh_seating_view(self):
        self._paint_swap_button()
        self._build_seat_grid()
        self._refresh_seat_roster_and_log()

    def _build_seat_grid(self):
        host = self.seat_scroll.inner
        for w in host.winfo_children():
            w.destroy()
        self._seat_combos, self._seat_frames, self._seat_student_choices = [], [], []
        sub = self._current_subject()
        if not sub:
            self._empty(host, "Add a subject to set up a seating plan.")
            self._update_seat_pills(None)
            return
        sub.ensure_seating()
        query = self.seat_search_var.get().strip().lower()
        student_choices = self._student_indices(sub)
        names = ["— empty —"] + [sub.students[i].name for i in student_choices]

        self._seat_combos = [[None] * len(row) for row in sub.seating]
        self._seat_student_choices = [ [list(student_choices) for _ in row] for row in sub.seating ]
        self._seat_frames = [[None] * len(row) for row in sub.seating]

        row_order = list(reversed(range(sub.seating_rows))) if self._seat_flipped else list(range(sub.seating_rows))

        for grid_r, r in enumerate(row_order):
            host.rowconfigure(grid_r, weight=1)
            row_frame = tk.Frame(host, bg=C["surface"])
            row_frame.grid(row=grid_r, column=0, sticky="ew", pady=6)
            group_host = tk.Frame(row_frame, bg=C["surface"])
            group_host.pack(anchor="center")
            col_offset = 0
            groups = []
            for group_idx, count in enumerate(sub.seating_layout[r]):
                groups.append((group_idx, list(range(col_offset, col_offset + count))))
                col_offset += count
            if self._seat_flipped:
                groups = [(group_idx, list(reversed(cols))) for group_idx, cols in reversed(groups)]
            for group_pos, (group_idx, cols) in enumerate(groups):
                if group_pos:
                    aisle = tk.Frame(group_host, bg=C["field"], width=18, height=76,
                                     highlightthickness=1, highlightbackground=C["border_strong"])
                    aisle.configure(cursor="hand2")
                    aisle.pack(side="left", padx=(0, 14))
                    aisle.pack_propagate(False)
                    aisle.bind("<Enter>", lambda _e: self.status.set("Aisle between seat groups"))
                    aisle.bind("<Leave>", lambda _e: self.status.set(""))
                group_frame = tk.Frame(group_host, bg=C["surface"])
                group_frame.pack(side="left", padx=(0, 14 if group_pos < len(groups) - 1 else 0))
                for grid_c, c in enumerate(cols):
                    group_frame.columnconfigure(grid_c, weight=1, uniform=f"seat_{r}_{group_idx}")
                    idx = sub.seating[r][c]
                    valid = idx is not None and 0 <= idx < len(sub.students)
                    f = self._build_seat_cell(group_frame, sub, r, c, idx if valid else None, names, query)
                    f.grid(row=0, column=grid_c, padx=4, pady=4, sticky="nsew")
                    self._seat_frames[r][c] = f

        self._update_seat_pills(sub)

    def _build_seat_cell(self, host, sub: Subject, r: int, c: int,
                         student_idx: Optional[int], names: List[str], query: str) -> tk.Frame:
        is_swap_src = self._swap_active and self._swap_source == (r, c)
        is_hi = self._highlighted_seat == (r, c)

        if student_idx is None:
            can_place = self._pending_student_idx is not None
            bg = C["primary_soft"] if can_place else C["surface"]
            edge = C["primary"] if is_swap_src else ("#A5B4FC" if can_place else C["border"])
            thick = 2 if (is_swap_src or can_place) else 1
            f = tk.Frame(host, bg=bg, highlightthickness=thick, highlightbackground=edge, highlightcolor=edge)
            head = tk.Frame(f, bg=bg)
            head.pack(fill="x", padx=8, pady=(6, 2))
            tk.Label(head, text=f"R{r+1}·C{c+1}", font=font(8, True), bg=bg, fg=C["muted"]).pack(side="left")

            if self._swap_active or can_place:
                hint = "+ Place here" if can_place else ("Selected" if is_swap_src else "Click to swap")
                lbl = tk.Label(f, text=hint, font=font(8, True if can_place else False), bg=bg,
                               fg=C["primary"] if can_place else C["muted"], pady=10, cursor="hand2")
                lbl.pack(fill="both", expand=True)
                for w in (f, head, lbl):
                    w.configure(cursor="hand2")
                    w.bind("<Button-1>", lambda _e, rr=r, cc=c: self._on_seat_click(rr, cc))
            else:
                cb = ttk.Combobox(f, values=names, state="readonly", width=13)
                cb.current(0)
                cb.pack(padx=8, pady=(2, 8), fill="x")
                cb.bind("<<ComboboxSelected>>", lambda _e, rr=r, cc=c: self._on_seat_change(rr, cc))
                self._seat_combos[r][c] = cb
            return f

        # Occupied seat
        st = sub.students[student_idx]
        is_pinned = bool(sub.seating_pinned[r][c])
        search_match = bool(query and (query in st.name.lower() or (st.id and query in st.id.lower())))

        if is_pinned:
            bg, edge, accent = TONES["mid"][0], ("#A88432" if C["bg"] == "#111722" else "#F59E0B"), TONES["mid"][1]
        else:
            bg, edge, accent = C["primary_soft"], "#C7CCFA", C["primary"]

        if query and not search_match:
            bg, edge, accent = C["field"], C["border"], C["muted"]

        if is_swap_src or is_hi or search_match:
            edge = C["primary"]
        thick = 2 if (is_swap_src or is_hi or search_match) else 1

        f = tk.Frame(host, bg=bg, highlightthickness=thick, highlightbackground=edge, highlightcolor=edge)
        head = tk.Frame(f, bg=bg)
        head.pack(fill="x", padx=8, pady=(6, 2))
        tk.Label(head, text=f"R{r+1}·C{c+1}", font=font(8, True), bg=bg, fg=accent).pack(side="left")

        if self._swap_active:
            nm = tk.Label(f, text=st.name, font=font(9, True), bg=bg, fg=C["text"],
                          wraplength=108, justify="center")
            nm.pack(padx=6, pady=(2, 2))
            tag = "Selected" if is_swap_src else "Click to swap"
            sw = tk.Label(f, text=tag, font=font(8), bg=bg, fg=C["primary"])
            sw.pack(pady=(0, 7))
            for w in (f, head, nm, sw):
                w.configure(cursor="hand2")
                w.bind("<Button-1>", lambda _e, rr=r, cc=c: self._on_seat_click(rr, cc))
            return f

        rm = tk.Label(head, text="×", font=font(10, True), bg=bg, fg=C["muted"], cursor="hand2")
        rm.pack(side="right")
        rm.bind("<Button-1>", lambda _e, rr=r, cc=c: self._unassign_seat(rr, cc))

        pin_lbl = tk.Label(
            head,
            text="Pinned" if is_pinned else "Pin",
            font=font(7, True),
            bg=TONES["mid"][0] if is_pinned else C["field"],
            fg=TONES["mid"][1] if is_pinned else C["muted"],
            padx=5,
            pady=1,
            cursor="hand2",
        )
        pin_lbl.pack(side="right", padx=(0, 6))
        pin_lbl.bind("<Button-1>", lambda _e, rr=r, cc=c: self._toggle_pin_seat(rr, cc))

        cb = ttk.Combobox(f, values=names, state="readonly", width=13)
        cb.current(1 + self._seat_student_choices[r][c].index(student_idx))
        cb.pack(padx=8, pady=(2, 8), fill="x")
        cb.bind("<<ComboboxSelected>>", lambda _e, rr=r, cc=c: self._on_seat_change(rr, cc))
        self._seat_combos[r][c] = cb
        return f

    def _update_seat_pills(self, sub: Optional[Subject]):
        if not sub:
            for p, txt in (
                (self.seat_pill_seated, "0 seated"),
                (self.seat_pill_unseated, "0 unseated"),
                (self.seat_pill_cap, "0/0 seats"),
                (self.seat_pill_pinned, "0 pinned"),
            ):
                p.set(txt, "none")
            self.seat_hint_lbl.configure(text="")
            return

        seated_ids = {v for row in sub.seating for v in row if v is not None and 0 <= v < len(sub.students)}
        total_students = len(sub.students)
        seated_count = len(seated_ids)
        unseated_count = total_students - seated_count
        capacity = sum(len(row) for row in sub.seating)
        pinned_count = sum(1 for row in sub.seating_pinned for flag in row if flag)

        self.seat_pill_seated.set(
            f"{seated_count}/{total_students} seated",
            "ok" if seated_count == total_students and total_students > 0 else "none",
        )
        self.seat_pill_unseated.set(f"{unseated_count} unseated", "mid" if unseated_count > 0 else "ok")
        self.seat_pill_cap.set(f"{seated_count}/{capacity} seats", "none")
        self.seat_pill_pinned.set(f"{pinned_count} pinned", "mid" if pinned_count else "none")

        if self._swap_active:
            if self._swap_source:
                r, c = self._swap_source
                hint = f"Swap: R{r+1}·C{c+1} selected — click second seat (Esc to cancel)"
            else:
                hint = "Swap: click first seat to swap (Esc to cancel)"
        elif self._pending_student_idx is not None and 0 <= self._pending_student_idx < total_students:
            hint = f"Click any empty seat to place {sub.students[self._pending_student_idx].name}"
        else:
            hint = "Pin seats to lock them before randomizing · F1 for Guide"
        self.seat_hint_lbl.configure(text=hint)

    def _refresh_seat_roster_and_log(self):
        self.seat_roster_tree.delete(*self.seat_roster_tree.get_children())
        self.seat_log_tree.delete(*self.seat_log_tree.get_children())
        sub = self._current_subject()
        if not sub:
            return
        sub.ensure_seating()
        query = self.seat_search_var.get().strip().lower()

        seat_map: Dict[int, Tuple[int, int]] = {}
        for r, row in enumerate(sub.seating):
            for c, val in enumerate(row):
                if val is not None:
                    seat_map[val] = (r, c)

        for i in self._student_indices(sub):
            st = sub.students[i]
            if query and query not in st.name.lower() and not (st.id and query in st.id.lower()):
                continue
            pos = seat_map.get(i)
            seat_txt = f"R{pos[0]+1}·C{pos[1]+1}" if pos else "Unseated"
            locked = bool(pos and sub.seating_pinned[pos[0]][pos[1]])
            lock_txt = "Pinned" if locked else "—"
            tags = ()
            if not pos:
                tags = ("unseated",)
            elif locked:
                tags = ("pinned",)
            first, last = self._student_name_parts(st)
            self.seat_roster_tree.insert("", tk.END, iid=str(i), values=(last, first, seat_txt, lock_txt), tags=tags)

        for entry in sub.seating_history:
            self.seat_log_tree.insert("", tk.END, values=(entry.get("ts", ""), entry.get("event", "")))

    def _on_roster_tracker_select(self, _e=None):
        sel = self.seat_roster_tree.selection()
        sub = self._current_subject()
        if not sel or not sub:
            return
        idx = int(sel[0])
        pos = sub.seat_for_student(idx)
        if pos is None:
            self._pending_student_idx = idx
            self._highlighted_seat = None
        else:
            self._pending_student_idx = None
            self._highlighted_seat = pos
        self._build_seat_grid()

    def _on_roster_tracker_double(self, _e=None):
        sel = self.seat_roster_tree.selection()
        sub = self._current_subject()
        if not sel or not sub:
            return
        idx = int(sel[0])
        if sub.seat_for_student(idx) is None:
            self._place_student_in_next_empty(idx)

    def _place_selected_student(self):
        sel = self.seat_roster_tree.selection()
        if not sel:
            messagebox.showinfo("Place student", "Select an unseated student from the list first.")
            return
        self._place_student_in_next_empty(int(sel[0]))

    def _place_student_in_next_empty(self, student_idx: int):
        sub = self._current_subject()
        if not sub or not (0 <= student_idx < len(sub.students)):
            return
        sub.ensure_seating()
        pos = sub.seat_for_student(student_idx)
        if pos is not None:
            self._highlighted_seat = pos
            self._pending_student_idx = None
            self._build_seat_grid()
            return
        for r, row in enumerate(sub.seating):
            for c in range(len(row)):
                if sub.seating[r][c] is None:
                    sub.seating[r][c] = student_idx
                    sub.record_seating_event(f"Placed {sub.students[student_idx].name} in R{r+1}·C{c+1}")
                    self._pending_student_idx = None
                    self._highlighted_seat = (r, c)
                    self._refresh_seating_view()
                    self._persist()
                    self.status.set(f"Placed {sub.students[student_idx].name} at R{r+1}·C{c+1}.")
                    return
        messagebox.showinfo("Seating plan full", "The layout has no empty seats. Increase its row capacity and apply the layout.")

    def _clear_seat_selection(self):
        self._pending_student_idx = None
        self._highlighted_seat = None
        for item in self.seat_roster_tree.selection():
            self.seat_roster_tree.selection_remove(item)
        self._build_seat_grid()

    def _toggle_pin_seat(self, row: int, col: int):
        sub = self._current_subject()
        if not sub:
            return
        sub.ensure_seating()
        idx = sub.seating[row][col]
        if idx is None or not (0 <= idx < len(sub.students)):
            return
        new_state = not sub.seating_pinned[row][col]
        sub.seating_pinned[row][col] = new_state
        action = "Pinned" if new_state else "Unpinned"
        sub.record_seating_event(f"{action} {sub.students[idx].name} at R{row+1}·C{col+1}")
        self._refresh_seating_view()
        self._persist()
        self.status.set(f"{action} {sub.students[idx].name} at R{row+1}·C{col+1}.")

    def _on_seat_click(self, row: int, col: int):
        sub = self._current_subject()
        if not sub:
            return
        sub.ensure_seating()
        if self._swap_active:
            if self._swap_source is None:
                self._swap_source = (row, col)
                self._build_seat_grid()
                return
            r0, c0 = self._swap_source
            if (r0, c0) == (row, col):
                self._swap_source = None
                self._build_seat_grid()
                return
            a, b = sub.seating[r0][c0], sub.seating[row][col]
            pa, pb = sub.seating_pinned[r0][c0], sub.seating_pinned[row][col]
            sub.seating[r0][c0], sub.seating[row][col] = b, a
            sub.seating_pinned[r0][c0], sub.seating_pinned[row][col] = pb, pa
            n_a = sub.students[a].name if a is not None and a < len(sub.students) else "Empty"
            n_b = sub.students[b].name if b is not None and b < len(sub.students) else "Empty"
            sub.record_seating_event(f"Swapped R{r0+1}·C{c0+1} ({n_a}) ↔ R{row+1}·C{col+1} ({n_b})")
            self._swap_source = None
            self._swap_active = False
            self._refresh_seating_view()
            self._persist()
            self.status.set(f"Swapped R{r0+1}·C{c0+1} and R{row+1}·C{col+1}.")
            return

        if self._pending_student_idx is not None and sub.seating[row][col] is None:
            idx = self._pending_student_idx
            if 0 <= idx < len(sub.students):
                sub.seating[row][col] = idx
                sub.seating_pinned[row][col] = False
                sub.record_seating_event(f"Placed {sub.students[idx].name} in R{row+1}·C{col+1}")
                self._pending_student_idx = None
                self._highlighted_seat = (row, col)
                self._refresh_seating_view()
                self._persist()
                self.status.set(f"Placed {sub.students[idx].name} at R{row+1}·C{col+1}.")

    def _toggle_swap_mode(self):
        self._swap_active = not self._swap_active
        self._swap_source = None
        self._refresh_seating_view()

    def _unassign_seat(self, row: int, col: int):
        sub = self._current_subject()
        if not sub:
            return
        idx = sub.seating[row][col]
        if idx is not None and 0 <= idx < len(sub.students):
            sub.record_seating_event(f"Unassigned {sub.students[idx].name} from R{row+1}·C{col+1}")
        sub.seating[row][col] = None
        sub.seating_pinned[row][col] = False
        self._refresh_seating_view()
        self._persist()

    def _on_seat_change(self, row: int, col: int):
        sub = self._current_subject()
        if not sub:
            return
        sub.ensure_seating()
        cb = self._seat_combos[row][col]
        if cb is None:
            return
        pick = cb.current() - 1
        choices = self._seat_student_choices[row][col]
        value = choices[pick] if 0 <= pick < len(choices) else None
        old = sub.seating[row][col]
        if value == old:
            return
        if value is not None:  # a student sits in one seat only
            for r, seat_row in enumerate(sub.seating):
                for c in range(len(seat_row)):
                    if seat_row[c] == value:
                        sub.seating[r][c] = None
                        sub.seating_pinned[r][c] = False
            sub.record_seating_event(f"Assigned {sub.students[value].name} to R{row+1}·C{col+1}")
        elif old is not None and 0 <= old < len(sub.students):
            sub.record_seating_event(f"Unassigned {sub.students[old].name} from R{row+1}·C{col+1}")
        sub.seating[row][col] = value
        sub.seating_pinned[row][col] = False
        self._refresh_seating_view()
        self._persist()

    def _reset_seating_layout(self):
        sub = self._current_subject()
        if not sub:
            return
        default_layout = [[6] for _ in range(5)]
        if sub.seating_layout == default_layout:
            self.status.set("This subject already uses the default 5 rows × 6 seats layout.")
            return
        seated = sum(1 for row in sub.seating for seat in row if seat is not None)
        detail = "Seats will be rearranged into five rows of six."
        if seated > 30:
            detail += f" {seated - 30} assigned seat(s) may be cleared because the default holds 30."
        if not messagebox.askyesno("Reset seating layout", f"Reset {sub.name} to the default 5 × 6 arrangement?\n\n{detail}"):
            return
        sub.seating_layout = default_layout
        sub.ensure_seating()
        sub.record_seating_event("Reset seating layout to the default 5×6 arrangement")
        self._refresh_seating_view()
        self._persist()
        self.status.set(f"{sub.name}: seating layout reset to 5 rows × 6 seats.")

    def _edit_seating_layout(self):
        sub = self._current_subject()
        if not sub:
            return
        dialog = tk.Toplevel(self)
        dialog.title("Adjust seating layout")
        dialog.configure(bg=C["surface"])
        dialog.transient(self)
        dialog.resizable(False, False)
        layout = [list(groups) for groups in sub.seating_layout]
        row_vars: List[List[tk.StringVar]] = []

        body = tk.Frame(dialog, bg=C["surface"])
        body.pack(fill="both", expand=True, padx=22, pady=(20, 8))
        label(body, "Adjust seating layout", 15, True).pack(anchor="w")
        label(body, "Each group is a block of seats. A narrow shaded gap separates groups.",
              9, fg=C["muted"]).pack(anchor="w", pady=(3, 12))
        rows_host = tk.Frame(body, bg=C["surface"])
        rows_host.pack(fill="x")

        def read_rows():
            current = []
            for vars_ in row_vars:
                values = []
                for var in vars_:
                    try:
                        values.append(int(var.get()))
                    except ValueError:
                        values.append(1)
                current.append(values)
            return current

        def add_group(row_idx):
            current = read_rows()
            if len(current[row_idx]) >= 12:
                return
            current[row_idx].append(1)
            draw_rows(current)

        def remove_group(row_idx):
            current = read_rows()
            if len(current[row_idx]) > 1:
                current[row_idx].pop()
                draw_rows(current)

        def add_row():
            current = read_rows()
            if len(current) < 12:
                current.append([6])
                draw_rows(current)

        def remove_row(row_idx):
            current = read_rows()
            if len(current) > 1:
                current.pop(row_idx)
                draw_rows(current)

        def draw_rows(values):
            for child in rows_host.winfo_children():
                child.destroy()
            row_vars.clear()
            for row_idx, groups in enumerate(values):
                row_frame = tk.Frame(rows_host, bg=C["surface"])
                row_frame.pack(fill="x", pady=4)
                label(row_frame, f"Row {row_idx + 1}", 9, True, width=7).pack(side="left", padx=(0, 8))
                vars_ = []
                for group_idx, seats in enumerate(groups):
                    if group_idx:
                        label(row_frame, "│", 11, True, fg=C["primary"], width=2, anchor="center").pack(side="left", padx=4)
                    var = tk.StringVar(value=str(seats))
                    ttk.Spinbox(row_frame, from_=1, to=12, increment=1, wrap=False,
                                textvariable=var, state="readonly", width=4).pack(side="left")
                    label(row_frame, "seats", 8, fg=C["muted"]).pack(side="left", padx=(3, 5))
                    vars_.append(var)
                row_vars.append(vars_)
                Btn(row_frame, "+ Group", lambda i=row_idx: add_group(i), "ghost", small=True).pack(side="left", padx=(8, 4))
                Btn(row_frame, "Remove row", lambda i=row_idx: remove_row(i), "ghost", small=True).pack(side="right")
                if len(groups) > 1:
                    Btn(row_frame, "− Group", lambda i=row_idx: remove_group(i), "ghost", small=True).pack(side="right", padx=4)

        draw_rows(layout or [[6]])
        actions = tk.Frame(body, bg=C["surface"])
        actions.pack(fill="x", pady=(10, 0))
        Btn(actions, "+ Add row", add_row, "ghost", small=True).pack(side="left")

        footer = tk.Frame(dialog, bg=C["bg"])
        footer.pack(fill="x")
        buttons = tk.Frame(footer, bg=C["bg"])
        buttons.pack(fill="x", padx=22, pady=12)

        def save_layout():
            new_layout = read_rows()
            if not new_layout or len(new_layout) > 12 or any(
                not groups or any(seats < 1 or seats > 12 for seats in groups) or sum(groups) > 12
                for groups in new_layout
            ):
                messagebox.showerror(
                    "Invalid seating layout",
                    "Use 1–12 rows and up to 12 seats per row. Add groups to create aisle gaps.",
                    parent=dialog,
                )
                return
            sub.seating_layout = new_layout
            sub.ensure_seating()
            layout_text = ", ".join("+".join(str(n) for n in groups) for groups in new_layout)
            sub.record_seating_event(f"Changed seating layout to {layout_text}")
            self._refresh_seating_view()
            self._persist()
            dialog.destroy()

        Btn(buttons, "Apply layout", save_layout, "primary").pack(side="right")
        Btn(buttons, "Cancel", dialog.destroy, "secondary").pack(side="right", padx=(0, 8))
        dialog.bind("<Escape>", lambda _e: dialog.destroy())
        dialog.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - dialog.winfo_reqwidth()) // 2
        y = self.winfo_rooty() + (self.winfo_height() - dialog.winfo_reqheight()) // 2
        dialog.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        dialog.grab_set()

    def _autofill_seating(self):
        sub = self._current_subject()
        if not sub:
            return
        sub.ensure_seating()
        free = sub.unassigned_students()
        placed = 0
        for r, row in enumerate(sub.seating):
            for c in range(len(row)):
                if sub.seating[r][c] is None and free:
                    sub.seating[r][c] = free.pop(0)
                    placed += 1
        if placed:
            sub.record_seating_event(f"Auto-filled {placed} student(s) into empty seats")
        self._refresh_seating_view()
        self._persist()

    def _randomize_all_seating(self):
        sub = self._current_subject()
        if not sub or not sub.students:
            return
        sub.ensure_seating()
        pinned_students = set()
        open_coords: List[Tuple[int, int]] = []
        pinned_count = 0
        for r, row in enumerate(sub.seating):
            for c in range(len(row)):
                val = sub.seating[r][c]
                if sub.seating_pinned[r][c] and val is not None and 0 <= val < len(sub.students):
                    pinned_students.add(val)
                    pinned_count += 1
                else:
                    sub.seating[r][c] = None
                    sub.seating_pinned[r][c] = False
                    open_coords.append((r, c))

        pool = [i for i in range(len(sub.students)) if i not in pinned_students]
        random.shuffle(pool)
        random.shuffle(open_coords)
        placed = 0
        for (r, c), student_idx in zip(open_coords, pool):
            sub.seating[r][c] = student_idx
            placed += 1

        note = f" ({pinned_count} pinned kept)" if pinned_count else ""
        sub.record_seating_event(f"Randomized {placed} student(s){note}")
        self._refresh_seating_view()
        self._persist()
        self.status.set(f"Randomized {placed} seat(s){note}.")

    def _randomize_empty_seating(self):
        sub = self._current_subject()
        if not sub or not sub.students:
            return
        sub.ensure_seating()
        free = sub.unassigned_students()
        if not free:
            self.status.set("All students are already seated.")
            return
        open_coords = [
            (r, c)
            for r, row in enumerate(sub.seating)
            for c in range(len(row))
            if sub.seating[r][c] is None
        ]
        if not open_coords:
            messagebox.showinfo("Seating plan full", "There are no empty seats. Increase the row capacity or use Randomize seats.")
            return
        random.shuffle(free)
        random.shuffle(open_coords)
        placed = 0
        for (r, c), student_idx in zip(open_coords, free):
            sub.seating[r][c] = student_idx
            placed += 1
        sub.record_seating_event(f"Randomly placed {placed} unseated student(s) in open seats")
        self._refresh_seating_view()
        self._persist()
        self.status.set(f"Randomly placed {placed} unseated student(s).")

    def _clear_seating(self):
        sub = self._current_subject()
        if not sub:
            return
        sub.ensure_seating()
        pinned_count = sum(1 for row in sub.seating_pinned for flag in row if flag)
        if pinned_count:
            msg = f"Clear all unpinned seats? ({pinned_count} pinned seat(s) will stay locked.)"
        else:
            msg = "Clear all seat assignments for this class?"
        if messagebox.askyesno("Clear seating", msg):
            for r, row in enumerate(sub.seating):
                for c in range(len(row)):
                    if not sub.seating_pinned[r][c]:
                        sub.seating[r][c] = None
            sub.record_seating_event(
                f"Cleared unpinned seats ({pinned_count} pinned kept)" if pinned_count else "Cleared all seat assignments"
            )
            self._refresh_seating_view()
            self._persist()

    def _clear_seating_log(self):
        sub = self._current_subject()
        if sub and sub.seating_history:
            sub.seating_history.clear()
            self._refresh_seat_roster_and_log()
            self._persist()

    # ================================================================ GROUPINGS
    def _build_groupings_page(self, page):
        self._grp_groups: List[List[str]] = []
        self._grp_names: Dict[int, str] = {}
        self._grp_offsets: Dict[int, Tuple[float, float]] = {}
        self._grp_selected_idx: Optional[int] = None
        self._grp_swap_src: Optional[Tuple[int, int]] = None
        self._grp_zoom: float = 1.0
        self._grp_pan_x: float = 0.0
        self._grp_pan_y: float = 0.0
        self._grp_pan_drag: Optional[Tuple[int, int]] = None
        self._grp_drag: Optional[dict] = None
        self._grp_anim_job = None
        self._grp_float_job = None
        self._grp_card_click_job = None
        self._grp_float_phase: float = 0.0
        self._grp_anim_t: float = 1.0
        self._grp_pool_var = tk.StringVar(value="present")
        self._grp_mode_var = tk.StringVar(value="size")
        self._grp_val_var = tk.IntVar(value=3)
        self._grp_balance_var = tk.BooleanVar(value=True)
        self._grp_title_var = tk.StringVar(value="")
        self._grp_title_var.trace_add("write", lambda *_: self._draw_groupings_graph())

        bar = Card(page, pady=12)
        bar.pack(fill="x", pady=(0, 12))

        r1 = tk.Frame(bar.body, bg=C["surface"])
        r1.pack(fill="x")
        label(r1, "Students", 9, True, fg=C["muted"]).pack(side="left", padx=(0, 10))
        self._grp_rb_present = ttk.Radiobutton(
            r1, text="Present (0)", value="present", variable=self._grp_pool_var,
            command=lambda: self._generate_and_animate_groups(),
        )
        self._grp_rb_present.pack(side="left", padx=(0, 10))
        self._grp_rb_late = ttk.Radiobutton(
            r1, text="Present + Late (0)", value="present_late", variable=self._grp_pool_var,
            command=lambda: self._generate_and_animate_groups(),
        )
        self._grp_rb_late.pack(side="left", padx=(0, 10))
        self._grp_rb_all = ttk.Radiobutton(
            r1, text="All (0)", value="all", variable=self._grp_pool_var,
            command=lambda: self._generate_and_animate_groups(),
        )
        self._grp_rb_all.pack(side="left")

        Btn(r1, "Clear", self._clear_groupings, "ghost", small=True).pack(side="right")
        Btn(r1, "Copy list", self._copy_groupings, "secondary", small=True).pack(side="right", padx=(0, 6))
        Btn(r1, "Reset layout", self._reset_groupings_layout, "ghost", small=True).pack(side="right", padx=(0, 6))
        Btn(r1, "Shuffle & animate", self._generate_and_animate_groups, "primary", small=True).pack(side="right", padx=(0, 6))
        zoom_box = tk.Frame(r1, bg=C["surface"])
        zoom_box.pack(side="right", padx=(0, 10))
        Btn(zoom_box, "−", lambda: self._set_groupings_zoom(self._grp_zoom - 0.15), "ghost", small=True).pack(side="left")
        self._grp_zoom_lbl = Btn(zoom_box, "100%", lambda: self._set_groupings_zoom(1.0, reset_pan=True), "ghost", small=True)
        self._grp_zoom_lbl.pack(side="left", padx=2)
        Btn(zoom_box, "+", lambda: self._set_groupings_zoom(self._grp_zoom + 0.15), "ghost", small=True).pack(side="left")

        r2 = tk.Frame(bar.body, bg=C["surface"])
        r2.pack(fill="x", pady=(10, 0))
        label(r2, "Group by", 9, True, fg=C["muted"]).pack(side="left", padx=(0, 10))
        ttk.Radiobutton(
            r2, text="Members per group", value="size", variable=self._grp_mode_var,
            command=lambda: self._generate_and_animate_groups(),
        ).pack(side="left", padx=(0, 8))
        ttk.Radiobutton(
            r2, text="Number of groups", value="count", variable=self._grp_mode_var,
            command=lambda: self._generate_and_animate_groups(),
        ).pack(side="left", padx=(0, 10))
        ttk.Spinbox(r2, from_=2, to=20, textvariable=self._grp_val_var, width=4).pack(side="left", padx=(0, 10))
        self._grp_bal_chk = ttk.Checkbutton(
            r2, text="Balance leftovers", variable=self._grp_balance_var,
            command=lambda: self._generate_and_animate_groups(),
        )
        self._grp_bal_chk.pack(side="left", padx=(0, 12))
        label(r2, "Name", 9, True, fg=C["muted"]).pack(side="left", padx=(0, 6))
        name_ent = ttk.Entry(r2, textvariable=self._grp_title_var, width=16)
        name_ent.pack(side="left")
        self._attach_tooltip(name_ent, "Optional label shown inside the center of the shape")

        body = tk.Frame(page, bg=C["bg"])
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, minsize=280)
        body.rowconfigure(0, weight=1)

        graph_card = Card(body, padx=12, pady=12)
        graph_card.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        self.grp_canvas = tk.Canvas(graph_card.body, bg=C["surface"], highlightthickness=0)
        self.grp_canvas.pack(fill="both", expand=True)
        self.grp_canvas.bind("<Configure>", lambda _e: self._draw_groupings_graph())
        self.grp_canvas.bind("<MouseWheel>", self._on_groupings_wheel)
        self.grp_canvas.bind("<ButtonPress-1>", self._on_groupings_pan_start)
        self.grp_canvas.bind("<B1-Motion>", self._on_groupings_pan_move)
        self.grp_canvas.bind("<ButtonRelease-1>", self._on_groupings_pan_end)

        list_card = Card(body, padx=12, pady=12)
        list_card.grid(row=0, column=1, sticky="nsew")
        list_hdr = tk.Frame(list_card.body, bg=C["surface"])
        list_hdr.pack(fill="x", pady=(0, 8))
        label(list_hdr, "Groups", 11, True).pack(side="left")
        self._grp_summary_lbl = label(list_hdr, "", 9, True, fg=C["primary"])
        self._grp_summary_lbl.pack(side="right")
        self._grp_list_scroll = ScrollFrame(list_card.body)
        self._grp_list_scroll.pack(fill="both", expand=True)

    def _grouping_pools(self):
        sub, sess = self._current_subject(), self._current_session()
        if not sub:
            return [], [], []
        present = [st.name for i, st in enumerate(sub.students) if sess and sess.marks.get(i) == 1]
        present_late = [st.name for i, st in enumerate(sub.students) if sess and sess.marks.get(i) in (1, 0.5)]
        all_names = [st.name for st in sub.students]
        return present, present_late, all_names

    def _refresh_groupings(self):
        if not hasattr(self, "grp_canvas"):
            return
        present, present_late, all_names = self._grouping_pools()
        self._grp_rb_present.configure(text=f"Present ({len(present)})")
        self._grp_rb_late.configure(text=f"Present + Late ({len(present_late)})")
        self._grp_rb_all.configure(text=f"All ({len(all_names)})")
        if self._grp_pool_var.get() == "present" and not present and all_names:
            self._grp_pool_var.set("all")
        if not self._grp_groups and all_names:
            self._generate_and_animate_groups(animate=False)
        else:
            self._draw_groupings_graph()
            self._render_groupings_list()
        self._start_groupings_float()

    def _stop_groupings_timers(self):
        for attr in ("_grp_anim_job", "_grp_float_job", "_grp_card_click_job"):
            job = getattr(self, attr, None)
            if job is not None:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
                setattr(self, attr, None)

    def _start_groupings_float(self):
        if self._grp_float_job is not None:
            return

        def float_tick():
            self._grp_float_job = None
            if not self.winfo_exists() or self.current_page != "groupings":
                return
            if self._grp_groups and self._grp_anim_t >= 1.0:
                self._grp_float_phase += 0.09
                self._draw_groupings_graph()
            self._grp_float_job = self.after(35, float_tick)

        self._grp_float_job = self.after(35, float_tick)

    def _set_groupings_zoom(self, value: float, reset_pan: bool = False):
        self._grp_zoom = max(0.6, min(2.2, round(value, 2)))
        if reset_pan:
            self._grp_pan_x = 0.0
            self._grp_pan_y = 0.0
        if hasattr(self, "_grp_zoom_lbl"):
            self._grp_zoom_lbl.configure(text=f"{int(round(self._grp_zoom * 100))}%")
        self._draw_groupings_graph()

    def _on_groupings_wheel(self, event):
        delta = 0.1 if event.delta > 0 else -0.1
        self._set_groupings_zoom(self._grp_zoom + delta)
        return "break"

    def _on_groupings_pan_start(self, event):
        if self._grp_drag is None and not self.grp_canvas.find_withtag("current"):
            self._grp_pan_drag = (event.x, event.y)

    def _on_group_drag_start(self, event, idx: int):
        self._grp_pan_drag = None
        self._grp_drag = {
            "idx": idx,
            "start_x": event.x,
            "start_y": event.y,
            "last_x": event.x,
            "last_y": event.y,
            "moved": False,
        }
        return "break"

    def _on_groupings_pan_move(self, event):
        if self._grp_drag is not None:
            drag = self._grp_drag
            if not drag["moved"] and math.hypot(event.x - drag["start_x"], event.y - drag["start_y"]) >= 5:
                drag["moved"] = True
            if drag["moved"]:
                dx = event.x - drag["last_x"]
                dy = event.y - drag["last_y"]
                zoom = max(0.2, self._grp_zoom)
                idx = drag["idx"]
                ox, oy = self._grp_offsets.get(idx, (0.0, 0.0))
                self._grp_offsets[idx] = (ox + dx / zoom, oy + dy / zoom)
                drag["last_x"] = event.x
                drag["last_y"] = event.y
                self.grp_canvas.configure(cursor="fleur")
                self._draw_groupings_graph()
            return
        if self._grp_pan_drag is not None:
            dx = event.x - self._grp_pan_drag[0]
            dy = event.y - self._grp_pan_drag[1]
            self._grp_pan_x += dx
            self._grp_pan_y += dy
            self._grp_pan_drag = (event.x, event.y)
            self._draw_groupings_graph()

    def _on_groupings_pan_end(self, _event):
        if self._grp_drag is not None:
            drag = self._grp_drag
            self._grp_drag = None
            self.grp_canvas.configure(cursor="")
            if not drag["moved"]:
                self._select_group_node(drag["idx"])
            else:
                g_title = self._grp_names.get(drag["idx"], f"Group {drag['idx'] + 1}")
                self.status.set(f"Moved {g_title} · Click 'Reset layout' to snap back.")
        self._grp_pan_drag = None

    def _reset_groupings_layout(self):
        self._grp_offsets.clear()
        self._grp_drag = None
        self._grp_pan_x = 0.0
        self._grp_pan_y = 0.0
        self._draw_groupings_graph()
        self.status.set("Group layout reset.")

    def _clear_groupings(self):
        self._stop_groupings_timers()
        self._grp_groups = []
        self._grp_names = {}
        self._grp_offsets.clear()
        self._grp_drag = None
        self._grp_selected_idx = None
        self._grp_swap_src = None
        self._grp_summary_lbl.configure(text="")
        self._draw_groupings_graph()
        self._render_groupings_list()

    def _generate_and_animate_groups(self, animate: bool = True):
        present, present_late, all_names = self._grouping_pools()
        pool_key = self._grp_pool_var.get()
        pool = present if pool_key == "present" else (present_late if pool_key == "present_late" else all_names)
        mode = self._grp_mode_var.get()
        if mode == "count":
            self._grp_bal_chk.state(["disabled"])
        else:
            self._grp_bal_chk.state(["!disabled"])
        try:
            num = max(2, int(self._grp_val_var.get()))
        except (tk.TclError, ValueError):
            num = 2

        if not pool:
            self._grp_groups = []
            self._grp_selected_idx = None
            self._grp_summary_lbl.configure(text="No students in selected pool")
            self._draw_groupings_graph()
            self._render_groupings_list()
            return

        self._grp_groups = self._generate_random_groups(
            pool, num, mode=mode, balance=self._grp_balance_var.get()
        )
        self._grp_names = {}
        self._grp_offsets.clear()
        self._grp_drag = None
        self._grp_selected_idx = None
        self._grp_swap_src = None
        sizes = [len(g) for g in self._grp_groups]
        size_desc = f"{min(sizes)}" if min(sizes) == max(sizes) else f"{min(sizes)}–{max(sizes)}"
        self._grp_summary_lbl.configure(
            text=f"{len(pool)} students → {len(self._grp_groups)} shapes ({size_desc} per group)"
        )
        self._render_groupings_list()

        if self._grp_anim_job is not None:
            try:
                self.after_cancel(self._grp_anim_job)
            except tk.TclError:
                pass
            self._grp_anim_job = None

        if not animate:
            self._grp_anim_t = 1.0
            self._draw_groupings_graph()
            self._start_groupings_float()
            return

        self._grp_anim_t = 0.0
        steps = 24

        def tick(step: int):
            if not self.winfo_exists():
                return
            self._grp_anim_t = min(1.0, step / steps)
            self._draw_groupings_graph()
            if step < steps:
                self._grp_anim_job = self.after(16, lambda: tick(step + 1))
            else:
                self._grp_anim_job = None
                self._start_groupings_float()

        tick(1)

    @staticmethod
    def _short_member_label(name: str) -> str:
        parts = name.strip().split()
        if len(parts) <= 1:
            return name.strip()
        if "," in parts[0]:
            return f"{parts[0]} {parts[1][0]}." if len(parts[1]) > 1 else name.strip()
        return f"{parts[0]} {parts[-1][0]}."

    def _draw_groupings_graph(self):
        c = self.grp_canvas
        c.delete("all")
        w = max(c.winfo_width(), 360)
        h = max(c.winfo_height(), 300)
        groups = self._grp_groups
        if not groups:
            c.create_text(
                w / 2, h / 2,
                text="Click 'Shuffle & animate' to float group shapes on the board",
                fill=C["muted"], font=font(11),
            )
            return

        t = self._grp_anim_t
        ease = 1.0 - (1.0 - t) ** 3
        phase = self._grp_float_phase

        board_title = self._grp_title_var.get().strip()
        top_pad = 32 if board_title else 12
        if board_title:
            c.create_text(
                w / 2.0, 18, text=board_title,
                fill=C["primary"], font=font(11, True),
            )

        g_count = len(groups)
        cols = 1 if g_count == 1 else (2 if g_count <= 4 else (3 if g_count <= 9 else 4))
        rows = math.ceil(g_count / cols)
        usable_h = max(180.0, h - top_pad)
        zoom = self._grp_zoom
        cell_w = (w / cols) * zoom
        cell_h = (usable_h / rows) * zoom
        base_r = max(32.0, min(cell_w, cell_h) * 0.21)
        origin_x = (w - cols * cell_w) / 2.0 + self._grp_pan_x
        origin_y = top_pad + (usable_h - rows * cell_h) / 2.0 + self._grp_pan_y

        for k, grp in enumerate(groups):
            row_i, col_i = divmod(k, cols)
            items_in_row = cols if row_i < rows - 1 else (g_count - row_i * cols)
            row_offset = (cols - items_in_row) * cell_w / 2.0
            dx = 3.5 * math.sin(phase + k * 1.4) * ease
            dy = 4.5 * math.cos(phase * 0.85 + k * 1.1) * ease
            ox, oy = self._grp_offsets.get(k, (0.0, 0.0))
            cx = origin_x + row_offset + (col_i + 0.5) * cell_w + ox * zoom + dx
            cy = origin_y + (row_i + 0.5) * cell_h + oy * zoom + dy

            m = len(grp)
            r = base_r * ease
            sel = (self._grp_selected_idx == k)
            tag = f"grp_{k}"
            g_title = self._grp_names.get(k, f"Group {k + 1}")

            # Compute member corner points (1=center, 2=line, 3=triangle, 4=square, 6=hexagon, etc.)
            pts = []
            if m == 1:
                pts.append((cx, cy - r * 0.35, -math.pi / 2.0))
            elif m == 2:
                for mi in range(2):
                    theta = math.pi if mi == 0 else 0.0
                    pts.append((cx + r * math.cos(theta), cy + r * math.sin(theta), theta))
            else:
                for mi in range(m):
                    theta = -math.pi / 2.0 + (2.0 * math.pi * mi / m)
                    pts.append((cx + r * math.cos(theta), cy + r * math.sin(theta), theta))

            # Draw shape fill + outer edges
            if m >= 3 and len(pts) >= 3:
                flat = [coord for px, py, _ in pts for coord in (px, py)]
                c.create_polygon(
                    flat,
                    fill=C["primary_soft"] if sel else C["field"],
                    outline=C["primary"] if sel else C["border_strong"],
                    width=2.5 if sel else 2,
                    tags=(tag,),
                )
                # Subtle spoke lines to center
                for px, py, _ in pts:
                    c.create_line(
                        cx, cy, px, py,
                        fill=C["primary"] if sel else C["border"],
                        width=1, dash=(3, 3), tags=(tag,),
                    )
            elif m == 2:
                c.create_line(
                    pts[0][0], pts[0][1], pts[1][0], pts[1][1],
                    fill=C["primary"] if sel else C["border_strong"],
                    width=3 if sel else 2, tags=(tag,),
                )

            # Group name badge inside the center of the shape
            badge_rx = max(24, min(52, len(g_title) * 3.5 + 12))
            badge_ry = 12
            c.create_oval(
                cx - badge_rx, cy - badge_ry, cx + badge_rx, cy + badge_ry,
                fill=C["primary"] if sel else C["surface"],
                outline=C["primary"] if sel else C["border_strong"],
                width=1.5, tags=(tag,),
            )
            c.create_text(
                cx, cy,
                text=g_title if len(g_title) <= 14 else g_title[:13] + "…",
                fill="white" if sel else C["primary"],
                font=font(8, True), tags=(tag,),
            )

            # Student corner nodes & name labels (clickable to swap)
            node_r = max(6, int(7 * min(1.35, max(0.85, zoom))))
            for mi, (px, py, theta) in enumerate(pts):
                m_tag = f"mem_{k}_{mi}"
                is_swap_src = (self._grp_swap_src == (k, mi))
                if is_swap_src:
                    c.create_oval(
                        px - node_r - 4, py - node_r - 4, px + node_r + 4, py + node_r + 4,
                        outline=C["primary"], width=2, tags=(m_tag,),
                    )
                c.create_oval(
                    px - node_r, py - node_r, px + node_r, py + node_r,
                    fill=C["text"] if is_swap_src else C["primary"],
                    outline=C["primary"] if is_swap_src else C["surface"],
                    width=2 if is_swap_src else 1.5, tags=(m_tag,),
                )
                if ease > 0.35:
                    cos_t, sin_t = math.cos(theta), math.sin(theta)
                    lx = px + cos_t * (node_r + 6)
                    ly = py + sin_t * (node_r + 6)
                    if abs(cos_t) < 0.25:
                        anchor = "s" if sin_t < 0 else "n"
                    elif cos_t > 0:
                        anchor = "sw" if sin_t < -0.25 else ("nw" if sin_t > 0.25 else "w")
                    else:
                        anchor = "se" if sin_t < -0.25 else ("ne" if sin_t > 0.25 else "e")
                    c.create_text(
                        lx, ly,
                        text=self._short_member_label(grp[mi]),
                        anchor=anchor,
                        fill=C["primary"] if (sel or is_swap_src) else C["text"],
                        font=font(8, True if (sel or is_swap_src) else False),
                        tags=(m_tag,),
                    )
                c.tag_bind(m_tag, "<Button-1>", lambda _e, gk=k, gm=mi: self._click_group_member(gk, gm))

            c.tag_bind(tag, "<ButtonPress-1>", lambda e, idx=k: self._on_group_drag_start(e, idx))
            c.tag_bind(tag, "<Double-1>", lambda _e, idx=k: self._rename_group(idx))

    def _click_group_member(self, group_idx: int, member_idx: int):
        if not (0 <= group_idx < len(self._grp_groups)):
            return
        if not (0 <= member_idx < len(self._grp_groups[group_idx])):
            return
        if self._grp_swap_src is None:
            self._grp_swap_src = (group_idx, member_idx)
            name = self._grp_groups[group_idx][member_idx]
            self.status.set(f"Swap mode: click another student to swap with {name}.")
        elif self._grp_swap_src == (group_idx, member_idx):
            self._grp_swap_src = None
            self.status.set("Swap cancelled.")
        else:
            g1, m1 = self._grp_swap_src
            g2, m2 = group_idx, member_idx
            n1 = self._grp_groups[g1][m1]
            n2 = self._grp_groups[g2][m2]
            self._grp_groups[g1][m1], self._grp_groups[g2][m2] = n2, n1
            self._grp_swap_src = None
            self.status.set(f"Swapped {n1} ↔ {n2}.")
        self._draw_groupings_graph()
        self._render_groupings_list()
        return "break"

    def _select_group_node(self, idx: int):
        self._grp_selected_idx = None if self._grp_selected_idx == idx else idx
        self._draw_groupings_graph()
        self._render_groupings_list()

    def _render_groupings_list(self):
        host = self._grp_list_scroll.inner
        for w in host.winfo_children():
            w.destroy()
        if not self._grp_groups:
            label(host, "No groups generated yet.", 9, fg=C["muted"]).pack(pady=24)
            return
        for idx, grp in enumerate(self._grp_groups):
            sel = (self._grp_selected_idx == idx)
            card = tk.Frame(
                host,
                bg=C["primary_soft"] if sel else C["field"],
                highlightthickness=1,
                highlightbackground=C["primary"] if sel else C["border"],
                cursor="hand2",
            )
            card.pack(fill="x", pady=(0, 8))
            inner = tk.Frame(card, bg=card["bg"])
            inner.pack(fill="x", padx=10, pady=8)
            hdr = tk.Frame(inner, bg=card["bg"])
            hdr.pack(fill="x", pady=(0, 4))
            g_title = self._grp_names.get(idx, f"Group {idx + 1}")
            title_lbl = label(hdr, g_title, 10, True, bg=card["bg"], fg=C["primary"])
            title_lbl.pack(side="left")
            edit_btn = label(hdr, "Edit", 8, True, bg=card["bg"], fg=C["primary"], cursor="hand2")
            edit_btn.pack(side="right", padx=(6, 0))
            edit_btn.bind("<Button-1>", lambda _e, k=idx: self._edit_group_modal(k))
            cnt_lbl = label(hdr, f"{len(grp)} member{'s' if len(grp) != 1 else ''}", 8, True, bg=card["bg"], fg=C["muted"])
            cnt_lbl.pack(side="right")
            for m_i, member in enumerate(grp):
                is_src = (self._grp_swap_src == (idx, m_i))
                m_lbl = label(
                    inner,
                    f"{'⇄ ' if is_src else ''}{m_i + 1}. {member}",
                    9,
                    bold=is_src,
                    bg=card["bg"],
                    fg=C["primary"] if is_src else C["text"],
                    anchor="w",
                    cursor="hand2",
                )
                m_lbl.pack(fill="x")
                m_lbl.bind("<Button-1>", lambda _e, gk=idx, gm=m_i: self._click_group_member(gk, gm))
            for w in (card, inner, hdr, title_lbl, cnt_lbl):
                w.bind("<Button-1>", lambda _e, k=idx: self._on_group_card_click(k))
                w.bind("<Double-1>", lambda _e, k=idx: self._on_group_card_double_click(k))

    def _on_group_card_click(self, idx: int):
        if self._grp_card_click_job is not None:
            try:
                self.after_cancel(self._grp_card_click_job)
            except tk.TclError:
                pass
        self._grp_card_click_job = self.after(220, lambda: self._run_group_card_select(idx))

    def _run_group_card_select(self, idx: int):
        self._grp_card_click_job = None
        self._select_group_node(idx)

    def _on_group_card_double_click(self, idx: int):
        if self._grp_card_click_job is not None:
            try:
                self.after_cancel(self._grp_card_click_job)
            except tk.TclError:
                pass
            self._grp_card_click_job = None
        self._edit_group_modal(idx)

    def _rename_group(self, idx: int):
        self._edit_group_modal(idx)

    def _edit_group_modal(self, idx: int):
        if not (0 <= idx < len(self._grp_groups)):
            return
        grp = self._grp_groups[idx]
        current_name = self._grp_names.get(idx, f"Group {idx + 1}")

        dialog = tk.Toplevel(self)
        dialog.title(f"Edit {current_name}")
        dialog.configure(bg=C["surface"])
        dialog.transient(self)
        dialog.grab_set()
        dialog.resizable(False, False)

        body = tk.Frame(dialog, bg=C["surface"])
        body.pack(fill="both", expand=True, padx=22, pady=18)

        label(body, f"Edit {current_name}", 14, True).pack(anchor="w")
        label(body, "Rename this group or swap a member with another group.", 9, fg=C["muted"]).pack(anchor="w", pady=(2, 12))

        name_var = tk.StringVar(value=current_name)
        label(body, "Group name", 9, True, fg=C["muted"]).pack(anchor="w")
        ttk.Entry(body, textvariable=name_var, width=34).pack(fill="x", pady=(4, 12))

        # Swap member section (only if there are multiple groups and members)
        other_choices: List[Tuple[str, int, int]] = []
        for g_i, g_list in enumerate(self._grp_groups):
            if g_i == idx:
                continue
            g_lbl = self._grp_names.get(g_i, f"Group {g_i + 1}")
            for m_i, m_name in enumerate(g_list):
                other_choices.append((f"{m_name}  ({g_lbl})", g_i, m_i))

        swap_from_var = tk.StringVar(value=grp[0] if grp else "")
        swap_to_var = tk.StringVar(value=other_choices[0][0] if other_choices else "")
        if grp and other_choices:
            box = tk.Frame(body, bg=C["field"], highlightthickness=1, highlightbackground=C["border"])
            box.pack(fill="x", pady=(0, 14))
            bin_f = tk.Frame(box, bg=C["field"])
            bin_f.pack(fill="x", padx=12, pady=10)
            label(bin_f, "Swap member", 9, True, bg=C["field"], fg=C["muted"]).pack(anchor="w")
            ttk.Combobox(bin_f, textvariable=swap_from_var, values=grp, state="readonly", width=32).pack(fill="x", pady=(4, 8))
            label(bin_f, "With student from another group", 9, True, bg=C["field"], fg=C["muted"]).pack(anchor="w")
            ttk.Combobox(
                bin_f,
                textvariable=swap_to_var,
                values=[c[0] for c in other_choices],
                state="readonly",
                width=32,
            ).pack(fill="x", pady=(4, 8))

            def do_swap():
                if swap_from_var.get() not in grp:
                    return
                m1 = grp.index(swap_from_var.get())
                target = next((c for c in other_choices if c[0] == swap_to_var.get()), None)
                if not target:
                    return
                _, g2, m2 = target
                n1 = self._grp_groups[idx][m1]
                n2 = self._grp_groups[g2][m2]
                self._grp_groups[idx][m1], self._grp_groups[g2][m2] = n2, n1
                self._draw_groupings_graph()
                self._render_groupings_list()
                self.status.set(f"Swapped {n1} ↔ {n2}.")
                dialog.destroy()

            Btn(bin_f, "Swap now", do_swap, "secondary", small=True).pack(anchor="e")

        actions = tk.Frame(body, bg=C["surface"])
        actions.pack(fill="x")

        def save_name():
            new_name = name_var.get().strip()
            if new_name and new_name != f"Group {idx + 1}":
                self._grp_names[idx] = new_name
            else:
                self._grp_names.pop(idx, None)
            self._draw_groupings_graph()
            self._render_groupings_list()
            dialog.destroy()

        Btn(actions, "Save", save_name, "primary").pack(side="right")
        Btn(actions, "Cancel", dialog.destroy, "ghost").pack(side="right", padx=(0, 8))
        dialog.update_idletasks()
        w, h = dialog.winfo_reqwidth(), dialog.winfo_reqheight()
        x = self.winfo_rootx() + max(0, (self.winfo_width() - w) // 2)
        y = self.winfo_rooty() + max(0, (self.winfo_height() - h) // 2)
        dialog.geometry(f"+{x}+{y}")
        return "break"

    def _copy_groupings(self):
        if not self._grp_groups:
            return
        lines = []
        center_title = self._grp_title_var.get().strip()
        if center_title:
            lines.append(center_title)
            lines.append("-" * len(center_title))
        for idx, grp in enumerate(self._grp_groups):
            g_title = self._grp_names.get(idx, f"Group {idx + 1}")
            lines.append(f"{g_title} ({len(grp)}):")
            for m_i, member in enumerate(grp, start=1):
                lines.append(f"  {m_i}. {member}")
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        self.status.set(f"Copied {len(self._grp_groups)} group(s) to clipboard.")

    # ================================================================ SETTINGS
    def _build_settings_page(self, page):
        scroll = ScrollFrame(page, bg=C["bg"])
        scroll.pack(fill="both", expand=True)
        body = scroll.inner
        body.columnconfigure(0, weight=1, uniform="st")
        body.columnconfigure(1, weight=1, uniform="st")
        body.rowconfigure(0, weight=1)

        self.var_program, self.var_instructor = tk.StringVar(), tk.StringVar()
        self.var_semester, self.var_start = tk.StringVar(), tk.StringVar()
        self.var_exc, self.var_sat = tk.StringVar(), tk.StringVar()
        self.var_exc_lbl, self.var_sat_lbl = tk.StringVar(), tk.StringVar()
        self.var_risk_lbl, self.var_weight = tk.StringVar(), tk.StringVar()
        self.var_dark_mode = tk.BooleanVar(value=self.project.settings.dark_mode)
        self.var_auto_class = tk.BooleanVar(value=self.project.settings.auto_select_class_by_time)

        def field(parent, r, c, text, var, hint="", span=1):
            cell = tk.Frame(parent, bg=C["surface"])
            cell.grid(row=r, column=c, columnspan=span, sticky="new", padx=(0 if c == 0 else 12, 0), pady=(0, 12))
            label(cell, text, 9, True, fg=C["muted"]).pack(anchor="w", pady=(0, 4))
            ttk.Entry(cell, textvariable=var).pack(fill="x")
            if hint:
                label(cell, hint, 8, fg="#98A2B3").pack(anchor="w", pady=(3, 0))

        leftcol = tk.Frame(body, bg=C["bg"])
        leftcol.grid(row=0, column=0, sticky="nsew", padx=(0, 14), pady=(0, 14))

        gen = Card(leftcol)
        gen.pack(fill="x", pady=(0, 14))
        self._section_head(gen.body, "General")
        g = tk.Frame(gen.body, bg=C["surface"])
        g.pack(fill="x")
        g.columnconfigure(0, weight=1, uniform="g")
        g.columnconfigure(1, weight=1, uniform="g")
        field(g, 0, 0, "Program", self.var_program)
        field(g, 0, 1, "Instructor", self.var_instructor)
        field(g, 1, 0, "Semester / A.Y.", self.var_semester, span=2)
        field(g, 2, 0, "Classes start", self.var_start, "YYYY-MM-DD")
        appearance = tk.Frame(g, bg=C["surface"])
        appearance.grid(row=2, column=1, sticky="w", padx=(12, 0), pady=(0, 12))
        ttk.Checkbutton(appearance, text="Use dark appearance", variable=self.var_dark_mode).pack(anchor="w", pady=(12, 0))
        label(appearance, "Saved with this Rollbook project", 8, fg=C["muted"]).pack(anchor="w", padx=(24, 0), pady=(2, 0))
        ttk.Checkbutton(g, text="Auto-select class during its scheduled time", variable=self.var_auto_class).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(0, 8))

        grade = Card(leftcol)
        grade.pack(fill="x")
        self._section_head(grade.body, "Performance bands", "Thresholds between 0.50 (50%) and 1.00 (100%)")
        g = tk.Frame(grade.body, bg=C["surface"])
        g.pack(fill="x")
        g.columnconfigure(0, weight=1, uniform="g")
        g.columnconfigure(1, weight=1, uniform="g")
        field(g, 0, 0, "Excellent at or above", self.var_exc)
        field(g, 0, 1, "Excellent label", self.var_exc_lbl)
        field(g, 1, 0, "Satisfactory at or above", self.var_sat)
        field(g, 1, 1, "Satisfactory label", self.var_sat_lbl)
        field(g, 2, 0, "Attendance weight", self.var_weight, "Grade = semester % × weight")
        field(g, 2, 1, "Below-threshold label", self.var_risk_lbl)

        rightcol = tk.Frame(body, bg=C["bg"])
        rightcol.grid(row=0, column=1, sticky="nsew", padx=(0, 8), pady=(0, 14))
        terms = Card(rightcol)
        terms.pack(fill="both", expand=True)
        self._section_head(
            terms.body, "Terms", "Sessions join the first term ending on/after them.",
            lambda r: Btn(r, "+ Add term", self._add_term, "primary", small=True).pack(side="right"))
        self.terms_tree = self._tree(terms.body, ("#", "Term", "Ends on"), (44, 200, 140), height=6, table_key="settings_terms")
        self.terms_tree.bind("<Double-1>", lambda _e: self._edit_term(), add="+")
        bar = tk.Frame(terms.body, bg=C["surface"])
        bar.pack(fill="x", pady=(12, 0))
        Btn(bar, "Edit", self._edit_term).pack(side="left")
        Btn(bar, "Remove", self._remove_term, "danger").pack(side="left", padx=8)
        self._pack_table_controls(bar, lambda: self.terms_tree)
        label(terms.body, "Term changes take effect when you apply settings.", 9, fg=C["muted"]).pack(anchor="w", pady=(12, 0))
        class_actions = tk.Frame(terms.body, bg=C["surface"])
        class_actions.pack(fill="x", pady=(14, 0))
        class_actions.columnconfigure(0, weight=1)
        class_actions.columnconfigure(1, minsize=158)
        self.manage_class_var = tk.StringVar(value="No class selected")
        selected_box = tk.Frame(class_actions, bg=C["primary_soft"], highlightthickness=1,
                                highlightbackground=C["primary"])
        selected_box.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        tk.Label(selected_box, text="SELECTED CLASS", font=font(8, True), bg=C["primary_soft"],
                 fg=C["primary"], anchor="w").pack(anchor="w", padx=10, pady=(5, 0))
        tk.Label(selected_box, textvariable=self.manage_class_var, font=font(10, True), bg=C["primary_soft"],
                 fg=C["text"], anchor="w").pack(fill="x", padx=10, pady=(1, 5))
        Btn(class_actions, "Move class to trash", self._remove_subject, "danger", small=True).grid(row=0, column=1, sticky="e", ipadx=4)
        Btn(rightcol, "Apply settings", self._apply_settings, "primary").pack(anchor="e", pady=(14, 0))

    def _load_settings_into_ui(self):
        s = self.project.settings
        for var, val in (
            (self.var_program, s.program), (self.var_instructor, s.instructor),
            (self.var_semester, s.semester), (self.var_start, s.classes_start.isoformat()),
            (self.var_exc, s.excellent_threshold), (self.var_sat, s.satisfactory_threshold),
            (self.var_exc_lbl, s.excellent_label), (self.var_sat_lbl, s.satisfactory_label),
            (self.var_risk_lbl, s.atrisk_label), (self.var_weight, s.attendance_weight),
        ):
            var.set(val)
        self.terms_tree.delete(*self.terms_tree.get_children())
        for t in s.terms:
            self._insert_term_row(t.name, t.ends_on.isoformat() if t.ends_on else "—")
        self.side_info.configure(text=f"{s.program}\n{s.semester}\n{s.instructor}")

    def _insert_term_row(self, name, ends, iid=None):
        n = len(self.terms_tree.get_children()) + 1
        self.terms_tree.insert("", tk.END, values=(n, name, ends))

    def _renumber_terms(self):
        for n, iid in enumerate(self.terms_tree.get_children(), 1):
            vals = list(self.terms_tree.item(iid, "values"))
            vals[0] = n
            self.terms_tree.item(iid, values=vals)

    def _term_form(self, name="", ends="", editing_iid=None):
        taken = {
            self.terms_tree.item(i, "values")[1].lower()
            for i in self.terms_tree.get_children() if i != editing_iid
        }

        def check(d):
            if d["name"].lower() in taken:
                return f"A term named “{d['name']}” already exists."

        return ask_form(
            self, "Edit term" if editing_iid else "Add term",
            [
                dict(key="name", label="Term name", required=True, value=name, group="t", hint="e.g. PRELIM"),
                dict(key="ends", label="Ends on (optional)", kind="optional_date", group="t", value=None if ends in ("", "—") else ends),
            ],
            validate=check, submit="Save changes" if editing_iid else "Add term",
        )

    def _add_term(self):
        res = self._term_form()
        if res:
            self._insert_term_row(res["name"], res["ends"].isoformat() if res["ends"] else "—")

    def _edit_term(self):
        sel = self.terms_tree.selection()
        if not sel:
            return
        _n, name, ends = self.terms_tree.item(sel[0], "values")
        res = self._term_form(name, ends, editing_iid=sel[0])
        if res:
            self.terms_tree.item(sel[0], values=(_n, res["name"], res["ends"].isoformat() if res["ends"] else "—"))

    def _remove_term(self):
        sel = self.terms_tree.selection()
        if sel:
            self.terms_tree.delete(sel[0])
            self._renumber_terms()

    def _apply_settings(self):
        try:
            s = self.project.settings
            terms = []
            for i in self.terms_tree.get_children():
                tname = self.terms_tree.item(i, "values")[1]
                tends = str(self.terms_tree.item(i, "values")[2]).strip()
                ends_date = None if tends in ("", "—", "None") else datetime.strptime(tends, "%Y-%m-%d").date()
                terms.append(Term(tname, ends_date))
            if not terms:
                messagebox.showerror("Terms", "At least one term is required.")
                return
            s.program, s.instructor = self.var_program.get().strip(), self.var_instructor.get().strip()
            s.semester = self.var_semester.get().strip()
            s.classes_start = datetime.strptime(self.var_start.get().strip(), "%Y-%m-%d").date()
            exc = float(self.var_exc.get())
            sat = float(self.var_sat.get())
            if not (0.50 <= sat <= exc <= 1.00):
                messagebox.showerror(
                    "Thresholds",
                    "Thresholds must be between 0.50 (50%) and 1.00 (100%), with Satisfactory ≤ Excellent.",
                )
                return
            s.excellent_threshold = exc
            s.satisfactory_threshold = sat
            s.excellent_label = self.var_exc_lbl.get().strip() or "Excellent"
            s.satisfactory_label = self.var_sat_lbl.get().strip() or "Satisfactory"
            s.atrisk_label = self.var_risk_lbl.get().strip() or "At Risk"
            s.attendance_weight = float(self.var_weight.get())
            s.auto_select_class_by_time = bool(self.var_auto_class.get())
            theme_changed = bool(self.var_dark_mode.get()) != self._dark_mode
            s.dark_mode = bool(self.var_dark_mode.get())
            terms.sort(key=lambda t: (t.ends_on is None, t.ends_on or datetime.max.date()))
            s.terms = terms
            if s.active_term not in {t.name for t in terms}:
                s.active_term = terms[0].name
            self.project.regenerate_all_schedules(force=True)
            if theme_changed:
                self._dark_mode = s.dark_mode
                self._persist()
                self._rebuild_for_theme()
                return
            self._refresh_all()
            self.status.set("Settings applied and schedules regenerated.")
        except Exception as e:
            messagebox.showerror("Settings error", str(e))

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
