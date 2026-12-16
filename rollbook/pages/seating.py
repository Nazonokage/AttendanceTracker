"""Seating chart, layout editor, pin/swap/randomize, and roster/activity log."""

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


class SeatingPageMixin:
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
