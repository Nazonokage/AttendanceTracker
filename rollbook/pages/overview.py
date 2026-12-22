"""Overview KPI cards and term performance table."""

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


class OverviewPageMixin:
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
        tree._row_tooltips = {}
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
            if st.highlight and st.note:
                tree._row_tooltips[str(i)] = f"{st.highlight}: {st.note}"
            elif st.highlight or st.note:
                tree._row_tooltips[str(i)] = st.highlight or st.note
            tree.insert(
                "",
                tk.END,
                iid=str(i),
                values=row,
                tags=("risk",) if self._tone(stats["status"]) == "risk" else (),
            )

        def on_ov_right_click(event, tv=tree):
            if tv.identify_region(event.x, event.y) not in ("cell", "tree"):
                return
            iid = tv.identify_row(event.y)
            if not iid:
                return
            tv.selection_set(iid)
            tv.focus(iid)
            self._open_student_context_menu(int(iid), event.x_root, event.y_root)

        tree.bind("<Button-3>", on_ov_right_click, add="+")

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
