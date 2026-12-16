"""Settings page: terms, thresholds, grading weight, and appearance."""

from __future__ import annotations

import math
import random
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import filedialog, font as tkfont, messagebox, ttk
from typing import Dict, List, Optional, Tuple

from ..models import (
    NoClassRange,
    Student,
    Subject,
    Term,
    capitalize_name,
    parse_student_name,
)
from ..ui_kit import (
    C,
    DAYS,
    TONES,
    YEAR_LEVEL_CHOICES,
    Btn,
    Card,
    Meter,
    Pill,
    ScrollFrame,
    Toggle,
    ask_form,
    font,
    label,
)


class SettingsPageMixin:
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
