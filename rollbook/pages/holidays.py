"""No-class dates / holidays management page."""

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


class HolidaysPageMixin:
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
