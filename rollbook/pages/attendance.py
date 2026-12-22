"""Attendance roll grid, sessions, recitation picker, groupings modal, and daily view."""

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
    blend_hex,
    font,
    label,
)


class AttendancePageMixin:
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
            base_bg = C["surface"]
            hover_bg = C["row_hover"]
            row = tk.Frame(inner, bg=base_bg)
            row.pack(fill="x")
            self._att_columns(row)
            hover_targets = [row]
            num_lbl = label(row, str(display_i + 1), 10, fg=C["muted"], anchor="center", bg=base_bg)
            num_lbl.grid(row=0, column=0, sticky="ew", pady=9)
            hover_targets.append(num_lbl)
            first, last = self._student_name_parts(st)
            name_parts = {"first_name": first, "last_name": last}
            tip_text = (
                f"{st.highlight}: {st.note}"
                if (st.highlight and st.note)
                else (st.highlight or st.note)
            )
            for idx, key in enumerate(self._attendance_name_order):
                col = 1 if idx == 0 else 3
                name_box = tk.Frame(row, bg=base_bg)
                name_box.grid(row=0, column=col, sticky="w", padx=6)
                name_lbl = label(name_box, name_parts[key], 11, bg=base_bg)
                name_lbl.pack(side="left")
                hover_targets.extend((name_box, name_lbl))
                if tip_text:
                    self._attach_tooltip(name_lbl, tip_text)
            seg = tk.Frame(row, bg=base_bg)
            seg.grid(row=0, column=4, sticky="w", padx=6)
            tp = Toggle(seg, "Present", lambda i=i: self._toggle(i, 1), "ok", width=7)
            tl = Toggle(seg, "Late", lambda i=i: self._toggle(i, 0.5), "mid", width=6)
            ta = Toggle(seg, "Absent", lambda i=i: self._toggle(i, 0), "risk", width=7)
            tp.pack(side="left")
            tl.pack(side="left", padx=(5, 0))
            ta.pack(side="left", padx=(5, 0))
            pct = label(row, "—", 10, True, anchor="e", bg=base_bg)
            pct.grid(row=0, column=5, sticky="e", padx=(10, 6))
            meter = Meter(row, width=100)
            meter.grid(row=0, column=6, sticky="w", padx=6)
            pill = Pill(row)
            pill.grid(row=0, column=7, sticky="w", padx=6)
            hover_targets.extend((seg, pct, meter))
            self._bind_att_row_hover(row, hover_targets, base_bg, hover_bg)
            self._bind_att_row_context_menu(row, i)
            tk.Frame(inner, bg=C["border"], height=1).pack(fill="x")
            self._att_rows.append(dict(student_idx=i, tp=tp, tl=tl, ta=ta, pct=pct, meter=meter, pill=pill))
        self._paint_att()

    def _bind_att_row_context_menu(self, widget, student_idx: int):
        widget.bind(
            "<Button-3>",
            lambda e, i=student_idx: self._open_student_context_menu(i, e.x_root, e.y_root),
            add="+",
        )
        for child in widget.winfo_children():
            self._bind_att_row_context_menu(child, student_idx)

    def _bind_att_row_hover(self, row: tk.Frame, targets: list, base_bg: str, hover_bg: str):
        """Smoothly animate row background on hover across child widgets."""
        state = {"t": 0.0, "target": 0.0, "job": None}

        def is_inside(widget) -> bool:
            while widget is not None:
                if widget is row:
                    return True
                widget = getattr(widget, "master", None)
            return False

        def step_anim():
            state["job"] = None
            if not row.winfo_exists():
                return
            t, target = state["t"], state["target"]
            delta = 0.2 if target > t else -0.2
            next_t = max(0.0, min(1.0, t + delta))
            if abs(target - next_t) < 0.05:
                next_t = target
            state["t"] = next_t
            color = blend_hex(base_bg, hover_bg, next_t)
            for w in targets:
                if w.winfo_exists() and not getattr(w, "_over", False):
                    w.configure(bg=color)
            if next_t != target:
                state["job"] = self.after(16, step_anim)

        def set_target(val: float):
            if state["target"] == val:
                return
            state["target"] = val
            if state["job"] is None:
                state["job"] = self.after(1, step_anim)

        def on_enter(_e):
            set_target(1.0)

        def on_leave(e):
            try:
                under = row.winfo_containing(e.x_root, e.y_root)
            except tk.TclError:
                under = None
            if not is_inside(under):
                set_target(0.0)

        def bind_tree(widget):
            widget.bind("<Enter>", on_enter, add="+")
            widget.bind("<Leave>", on_leave, add="+")
            for child in widget.winfo_children():
                bind_tree(child)

        bind_tree(row)

    def _threshold_meter_frac(self, pct: Optional[float]) -> float:
        if pct is None:
            return 0.0
        s = self.project.settings
        low = min(s.satisfactory_threshold, s.excellent_threshold)
        high = max(s.satisfactory_threshold, s.excellent_threshold)
        if high <= low:
            frac = max(0.0, min(1.0, pct))
        else:
            frac = max(0.0, min(1.0, (pct - low) / (high - low)))
        return max(0.08, frac)

    def _display_pct(self, pct: Optional[float]) -> Optional[float]:
        return self.project.settings.clamp_pct(pct)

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
        if any(s.students for s in self.project.subjects):
            self.show_page("attendance")
            self.status.set("Roster loaded. Mark today's meeting.")
        else:
            self.show_page("classlist")
            self.status.set("No class records yet. Add a class and students here to get started.")
        if self._first_run or not self.project.subjects:
            self.after(120, lambda: self._open_guide("quickstart"))

    # ================================================================ OVERVIEW
