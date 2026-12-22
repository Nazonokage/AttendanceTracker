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
        Btn(r1, "Shuffle unseated", self._randomize_empty_seating, "secondary", small=True).pack(side="left", padx=(0, 6))
        Btn(r1, "Auto-fill", self._autofill_seating, "secondary", small=True).pack(side="left", padx=(0, 6))
        Btn(r1, "Alphabetical", self._alphabetical_seating, "secondary", small=True).pack(side="left", padx=(0, 6))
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
        self.seat_desk_top = tk.Label(
            self.seat_front_top, text="▣  TEACHER'S DESK", font=font(8, True),
            bg=TONES["mid"][0], fg=TONES["mid"][1], padx=12, pady=3,
        )
        self.seat_desk_top.place(relx=0.5, rely=0.5, anchor="center")
        Btn(self.seat_front_top, "Flip view", self._flip_seating_view, "ghost", small=True).pack(side="right", padx=6, pady=2)
        self.seat_desk_btn_top = Btn(self.seat_front_top, "Desk: On", self._toggle_teacher_desk, "ghost", small=True)
        self.seat_desk_btn_top.pack(side="right", padx=(0, 2), pady=2)

        self.seat_scroll = ScrollFrame(wrap.body, horizontal=True, center=True)
        self.seat_scroll.grid(row=1, column=0, sticky="nsew")

        self.seat_front_bot = tk.Frame(wrap.body, bg=C["field"])
        tk.Label(
            self.seat_front_bot, text="FRONT OF CLASS (Flipped)", font=font(8, True),
            fg=C["muted"], bg=C["field"], pady=6,
        ).pack(side="left", padx=12)
        self.seat_desk_bot = tk.Label(
            self.seat_front_bot, text="▣  TEACHER'S DESK", font=font(8, True),
            bg=TONES["mid"][0], fg=TONES["mid"][1], padx=12, pady=3,
        )
        self.seat_desk_bot.place(relx=0.5, rely=0.5, anchor="center")
        Btn(self.seat_front_bot, "Flip view", self._flip_seating_view, "ghost", small=True).pack(side="right", padx=6, pady=2)
        self.seat_desk_btn_bot = Btn(self.seat_front_bot, "Desk: On", self._toggle_teacher_desk, "ghost", small=True)
        self.seat_desk_btn_bot.pack(side="right", padx=(0, 2), pady=2)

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
        self._bind_roster_drag()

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

    def _toggle_teacher_desk(self):
        sub = self._current_subject()
        if not sub:
            return
        sub.ensure_seating()
        cur = bool(sub.seating_config.get("teacher_desk", True))
        sub.seating_config["teacher_desk"] = not cur
        sub.record_seating_event("Showed teacher's desk at front" if not cur else "Hid teacher's desk")
        self._refresh_seating_view()
        self._persist()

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
        desk_on = bool(sub.seating_config.get("teacher_desk", True))
        for desk_lbl, desk_btn in (
            (self.seat_desk_top, self.seat_desk_btn_top),
            (self.seat_desk_bot, self.seat_desk_btn_bot),
        ):
            if desk_on:
                desk_lbl.place(relx=0.5, rely=0.5, anchor="center")
                desk_btn.configure(text="Desk: On")
            else:
                desk_lbl.place_forget()
                desk_btn.configure(text="Desk: Off")
        grid, row_nums, seat_nums = Subject.compile_seating_axes(sub.seating_config)
        query = self.seat_search_var.get().strip().lower()
        student_choices = self._student_indices(sub)
        names = ["— empty —"] + [sub.students[i].name for i in student_choices]

        self._seat_combos = [[None] * len(row) for row in sub.seating]
        self._seat_student_choices = [[list(student_choices) for _ in row] for row in sub.seating]
        self._seat_frames = [[None] * len(row) for row in sub.seating]

        row_order = list(reversed(range(len(grid)))) if self._seat_flipped else list(range(len(grid)))
        col_order = (
            list(reversed(range(len(grid[0])))) if (grid and self._seat_flipped)
            else list(range(len(grid[0])) if grid else [])
        )

        for grid_r, r in enumerate(row_order):
            host.rowconfigure(grid_r, weight=1)
            if row_nums[r] is None and all(cell == "aisle" for cell in grid[r]):
                row_aisle_w = max(220, sum(44 if seat_nums[c] is None else 134 for c in col_order))
                ra_cv = tk.Canvas(
                    host, width=row_aisle_w, height=26, bg=C["field"],
                    highlightthickness=0, bd=0,
                )
                ra_cv.grid(row=grid_r, column=0, pady=6)
                ra_cv.create_rectangle(
                    2, 2, row_aisle_w - 2, 24, outline=C["border_strong"], dash=(4, 4), width=1
                )
                ra_cv.create_text(
                    row_aisle_w // 2, 13, text="R O W   A I S L E",
                    fill=C["muted"], font=font(7, True),
                )
                continue
            row_frame = tk.Frame(host, bg=C["surface"])
            row_frame.grid(row=grid_r, column=0, sticky="ew", pady=4)
            row_host = tk.Frame(row_frame, bg=C["surface"])
            row_host.pack(anchor="center")
            for grid_c, c in enumerate(col_order):
                cell_type = grid[r][c]
                if cell_type == "aisle":
                    aisle_cv = tk.Canvas(
                        row_host, width=28, height=76, bg=C["field"],
                        highlightthickness=0, bd=0,
                    )
                    aisle_cv.pack(side="left", padx=8, pady=4)
                    aisle_cv.create_rectangle(
                        2, 2, 26, 74, outline=C["border_strong"], dash=(4, 4), width=1
                    )
                    aisle_cv.create_text(
                        14, 38, text="AISLE", angle=90,
                        fill=C["muted"], font=font(7, True),
                    )
                    aisle_cv.bind("<Enter>", lambda _e: self.status.set("Aisle gap"))
                    aisle_cv.bind("<Leave>", lambda _e: self.status.set(""))
                elif cell_type == "blocked":
                    bf = self._build_non_seat_cell(row_host, "BLOCKED", "✕", muted=True)
                    bf.pack(side="left", padx=4, pady=4)
                    self._seat_frames[r][c] = bf
                elif cell_type == "teacher_desk":
                    df = self._build_non_seat_cell(row_host, "TEACHER DESK", "▣", muted=False)
                    df.pack(side="left", padx=4, pady=4)
                    self._seat_frames[r][c] = df
                else:
                    idx = sub.seating[r][c]
                    valid = idx is not None and 0 <= idx < len(sub.students)
                    row_num = row_nums[r] if row_nums[r] is not None else (r + 1)
                    col_num = seat_nums[c] if seat_nums[c] is not None else (c + 1)
                    f = self._build_seat_cell(
                        row_host, sub, r, c, row_num, col_num, idx if valid else None, names, query
                    )
                    f.configure(width=126, height=76)
                    f.pack_propagate(False)
                    f.pack(side="left", padx=4, pady=4)
                    self._seat_frames[r][c] = f

        self._update_seat_pills(sub)

    def _build_non_seat_cell(self, host, title: str, icon: str, muted: bool = True) -> tk.Frame:
        bg = C["field"] if muted else TONES["mid"][0]
        edge = C["border"] if muted else ("#A88432" if C["bg"] == "#111722" else "#F59E0B")
        fg = C["muted"] if muted else TONES["mid"][1]
        f = tk.Frame(
            host, bg=bg, width=126, height=76,
            highlightthickness=1, highlightbackground=edge, highlightcolor=edge,
        )
        f.pack_propagate(False)
        box = tk.Frame(f, bg=bg)
        box.place(relx=0.5, rely=0.5, anchor="center")
        tk.Label(box, text=title, font=font(7, True), bg=bg, fg=fg).pack()
        tk.Label(box, text=icon, font=font(12, True), bg=bg, fg=fg).pack(pady=(2, 0))
        return f

    def _build_seat_cell(self, host, sub: Subject, r: int, c: int, row_num: int, col_num: int,
                         student_idx: Optional[int], _names: List[str], query: str) -> tk.Frame:
        is_swap_src = self._swap_active and self._swap_source == (r, c)
        is_hi = self._highlighted_seat == (r, c)
        seat_lbl_txt = f"R{row_num}·C{col_num}"

        if student_idx is None:
            can_place = self._pending_student_idx is not None
            bg = C["primary_soft"] if can_place else C["surface"]
            edge = C["primary"] if is_swap_src else ("#A5B4FC" if can_place else C["border"])
            thick = 2 if (is_swap_src or can_place) else 1
            f = tk.Frame(host, bg=bg, highlightthickness=thick, highlightbackground=edge, highlightcolor=edge)
            head = tk.Frame(f, bg=bg)
            head.pack(fill="x", padx=8, pady=(6, 2))
            tk.Label(head, text=seat_lbl_txt, font=font(8, True), bg=bg, fg=C["muted"]).pack(side="left")

            if self._swap_active or can_place:
                hint = "+ Place here" if can_place else ("Selected" if is_swap_src else "Click to swap")
                lbl = tk.Label(f, text=hint, font=font(8, True if can_place else False), bg=bg,
                               fg=C["primary"] if can_place else C["muted"], pady=10, cursor="hand2")
                lbl.pack(fill="both", expand=True)
                for w in (f, head, lbl):
                    w.configure(cursor="hand2")
                    w.bind("<Button-1>", lambda _e, rr=r, cc=c: self._on_seat_click(rr, cc))
            else:
                lbl = tk.Label(f, text="— empty —", font=font(8), bg=bg, fg=C["muted"], pady=10)
                lbl.pack(fill="both", expand=True)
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
        coord_lbl = tk.Label(head, text=seat_lbl_txt, font=font(8, True), bg=bg, fg=accent)
        coord_lbl.pack(side="left")

        if self._swap_active:
            nm = tk.Label(f, text=st.name, font=font(9, True), bg=bg, fg=C["text"],
                          wraplength=108, justify="center")
            nm.pack(padx=6, pady=(2, 2))
            tag = "Selected" if is_swap_src else "Click to swap"
            sw = tk.Label(f, text=tag, font=font(8), bg=bg, fg=C["primary"])
            sw.pack(pady=(0, 7))
            for w in (f, head, coord_lbl, nm, sw):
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

        nm = tk.Label(
            f, text=st.name, font=font(9, True), bg=bg, fg=C["text"],
            wraplength=110, justify="center", cursor="fleur",
        )
        nm.pack(fill="both", expand=True, padx=6, pady=(2, 8))
        self._bind_seat_drag(f, (head, coord_lbl, nm), r, c, st.name)
        return f

    def _seat_at_root(self, xr: int, yr: int) -> Optional[Tuple[int, int]]:
        try:
            w = self.winfo_containing(xr, yr)
        except tk.TclError:
            return None
        while w is not None:
            for rr, row_frames in enumerate(self._seat_frames):
                for cc, sf in enumerate(row_frames):
                    if sf is w:
                        return (rr, cc)
            w = getattr(w, "master", None)
        return None

    def _bind_roster_drag(self):
        state = {"idx": None, "active": False, "start": (0, 0), "ghost": None}

        def hide_ghost():
            if state["ghost"] is not None:
                try:
                    state["ghost"].destroy()
                except tk.TclError:
                    pass
                state["ghost"] = None

        def on_press(e):
            state["active"] = False
            state["idx"] = None
            if self.seat_roster_tree.identify_region(e.x, e.y) not in ("cell", "tree"):
                return
            iid = self.seat_roster_tree.identify_row(e.y)
            if iid:
                state["idx"] = int(iid)
                state["start"] = (e.x_root, e.y_root)

        def on_motion(e):
            idx = state["idx"]
            if idx is None:
                return
            dx = abs(e.x_root - state["start"][0])
            dy = abs(e.y_root - state["start"][1])
            if not state["active"] and (dx >= 6 or dy >= 6):
                sub = self._current_subject()
                if not sub or not (0 <= idx < len(sub.students)):
                    return
                state["active"] = True
                ghost = tk.Toplevel(self)
                ghost.wm_overrideredirect(True)
                tk.Label(
                    ghost, text=f"⇄ {sub.students[idx].name}", font=font(9, True),
                    bg=C["primary"], fg="white", padx=10, pady=4,
                ).pack()
                state["ghost"] = ghost
            if state["active"] and state["ghost"] is not None:
                state["ghost"].wm_geometry(f"+{e.x_root + 12}+{e.y_root + 12}")

        def on_release(e):
            was_dragging = state["active"]
            idx = state["idx"]
            state["active"] = False
            state["idx"] = None
            hide_ghost()
            if not was_dragging or idx is None:
                return
            target = self._seat_at_root(e.x_root, e.y_root)
            if target is not None:
                self._place_or_move_student_to_seat(idx, target[0], target[1])

        self.seat_roster_tree.bind("<ButtonPress-1>", on_press, add="+")
        self.seat_roster_tree.bind("<B1-Motion>", on_motion, add="+")
        self.seat_roster_tree.bind("<ButtonRelease-1>", on_release, add="+")

    def _place_or_move_student_to_seat(self, student_idx: int, r1: int, c1: int):
        sub = self._current_subject()
        if not sub or not (0 <= student_idx < len(sub.students)):
            return
        sub.ensure_seating()
        if not sub.is_active_seat(r1, c1):
            return
        cur_pos = sub.seat_for_student(student_idx)
        if cur_pos == (r1, c1):
            return
        if cur_pos is not None:
            self._swap_or_move_seat(cur_pos[0], cur_pos[1], r1, c1)
            return
        prev_idx = sub.seating[r1][c1]
        sub.seating[r1][c1] = student_idx
        sub.seating_pinned[r1][c1] = False
        lbl = sub.seat_label(r1, c1)
        if prev_idx is not None and 0 <= prev_idx < len(sub.students):
            sub.record_seating_event(f"Placed {sub.students[student_idx].name} in {lbl} (replaced {sub.students[prev_idx].name})")
        else:
            sub.record_seating_event(f"Placed {sub.students[student_idx].name} in {lbl}")
        self._pending_student_idx = None
        self._highlighted_seat = (r1, c1)
        self._refresh_seating_view()
        self._persist()
        self.status.set(f"Placed {sub.students[student_idx].name} at {lbl}.")

    def _bind_seat_drag(self, frame: tk.Frame, drag_widgets: tuple, r: int, c: int, student_name: str):
        state = {"active": False, "start": (0, 0), "ghost": None, "target": None}

        def hide_ghost():
            if state["ghost"] is not None:
                try:
                    state["ghost"].destroy()
                except tk.TclError:
                    pass
                state["ghost"] = None

        def on_press(e):
            state["active"] = False
            state["start"] = (e.x_root, e.y_root)
            state["target"] = None

        def on_motion(e):
            dx = abs(e.x_root - state["start"][0])
            dy = abs(e.y_root - state["start"][1])
            if not state["active"] and (dx >= 6 or dy >= 6):
                state["active"] = True
                ghost = tk.Toplevel(self)
                ghost.wm_overrideredirect(True)
                tk.Label(
                    ghost, text=f"⇄ {student_name}", font=font(9, True),
                    bg=C["primary"], fg="white", padx=10, pady=4,
                ).pack()
                state["ghost"] = ghost
            if state["active"] and state["ghost"] is not None:
                state["ghost"].wm_geometry(f"+{e.x_root + 12}+{e.y_root + 12}")
                pos = self._seat_at_root(e.x_root, e.y_root)
                state["target"] = pos

        def on_release(e):
            was_dragging = state["active"]
            state["active"] = False
            hide_ghost()
            if not was_dragging:
                return
            target = self._seat_at_root(e.x_root, e.y_root)
            if target is None or target == (r, c):
                return
            self._swap_or_move_seat(r, c, target[0], target[1])

        for w in (frame,) + drag_widgets:
            w.configure(cursor="fleur")
            w.bind("<ButtonPress-1>", on_press, add="+")
            w.bind("<B1-Motion>", on_motion, add="+")
            w.bind("<ButtonRelease-1>", on_release, add="+")

    def _swap_or_move_seat(self, r0: int, c0: int, r1: int, c1: int):
        sub = self._current_subject()
        if not sub:
            return
        sub.ensure_seating()
        if not sub.is_active_seat(r0, c0) or not sub.is_active_seat(r1, c1):
            return
        a, b = sub.seating[r0][c0], sub.seating[r1][c1]
        pa, pb = sub.seating_pinned[r0][c0], sub.seating_pinned[r1][c1]
        sub.seating[r0][c0], sub.seating[r1][c1] = b, a
        sub.seating_pinned[r0][c0], sub.seating_pinned[r1][c1] = pb, pa
        lbl0, lbl1 = sub.seat_label(r0, c0), sub.seat_label(r1, c1)
        n_a = sub.students[a].name if a is not None and a < len(sub.students) else "Empty"
        n_b = sub.students[b].name if b is not None and b < len(sub.students) else "Empty"
        if b is None:
            sub.record_seating_event(f"Moved {n_a} from {lbl0} to {lbl1}")
            self.status.set(f"Moved {n_a} to {lbl1}.")
        else:
            sub.record_seating_event(f"Swapped {lbl0} ({n_a}) ↔ {lbl1} ({n_b})")
            self.status.set(f"Swapped {lbl0} and {lbl1}.")
        self._highlighted_seat = (r1, c1)
        self._refresh_seating_view()
        self._persist()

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
        grid = sub.compiled_seating_grid()
        capacity = sum(1 for row in grid for cell in row if cell == "seat")
        pinned_count = sum(
            1 for r, row in enumerate(sub.seating_pinned)
            for c, flag in enumerate(row)
            if flag and r < len(grid) and c < len(grid[r]) and grid[r][c] == "seat"
        )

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
            seat_txt = sub.seat_label(pos[0], pos[1]) if pos else "Unseated"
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
        grid = sub.compiled_seating_grid()
        for r, row in enumerate(sub.seating):
            for c in range(len(row)):
                if grid[r][c] == "seat" and sub.seating[r][c] is None:
                    sub.seating[r][c] = student_idx
                    lbl = sub.seat_label(r, c)
                    sub.record_seating_event(f"Placed {sub.students[student_idx].name} in {lbl}")
                    self._pending_student_idx = None
                    self._highlighted_seat = (r, c)
                    self._refresh_seating_view()
                    self._persist()
                    self.status.set(f"Placed {sub.students[student_idx].name} at {lbl}.")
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
        default_cfg = Subject.default_seating_config(5, 6)
        if Subject.normalize_seating_config(sub.seating_config) == default_cfg:
            self.status.set("This subject already uses the default 5 rows × 6 seats layout.")
            return
        seated = sum(1 for row in sub.seating for seat in row if seat is not None)
        detail = "Seats will be rearranged into five rows of six."
        if seated > 30:
            detail += f" {seated - 30} assigned seat(s) may be cleared because the default holds 30."
        if not messagebox.askyesno("Reset seating layout", f"Reset {sub.name} to the default 5 × 6 arrangement?\n\n{detail}"):
            return
        sub.seating_config = default_cfg
        sub.ensure_seating()
        sub.record_seating_event("Reset seating layout to the default 5×6 arrangement")
        self._refresh_seating_view()
        self._persist()
        self.status.set(f"{sub.name}: seating layout reset to 5 rows × 6 seats.")

    def _edit_seating_layout(self):
        sub = self._current_subject()
        if not sub:
            return
        sub.ensure_seating()
        draft = {
            "rows": sub.seating_config.get("rows", 5),
            "row_sections": [dict(sec) for sec in sub.seating_config.get("row_sections", [])],
            "sections": [dict(sec) for sec in sub.seating_config.get("sections", [])],
            "pattern": sub.seating_config.get("pattern", "grid"),
            "overrides": dict(sub.seating_config.get("overrides", {})),
            "teacher_desk": bool(sub.seating_config.get("teacher_desk", True)),
        }
        draft = Subject.normalize_seating_config(draft)
        brush_var = tk.StringVar(value="seat")
        selected = {"col": 0, "row": 0}

        dialog = tk.Toplevel(self)
        dialog.title("Adjust seating layout")
        dialog.configure(bg=C["surface"])
        dialog.transient(self)
        dialog.resizable(False, False)

        body = tk.Frame(dialog, bg=C["surface"])
        body.pack(fill="both", expand=True, padx=22, pady=(18, 10))
        label(body, "Adjust seating layout", 15, True).pack(anchor="w")
        label(
            body,
            "Configure rows, column sections, aisles, patterns, and per-cell overrides",
            9,
            fg=C["muted"],
        ).pack(anchor="w", pady=(2, 12))

        # 1. Pattern Presets
        label(body, "PATTERN PRESETS", 8, True, fg=C["muted"]).pack(anchor="w", pady=(0, 6))
        presets_row = tk.Frame(body, bg=C["surface"])
        presets_row.pack(fill="x", pady=(0, 12))
        preset_cards: Dict[str, tk.Frame] = {}

        def draw_preset_icon(cv: tk.Canvas, pkey: str, active: bool):
            cv.delete("all")
            fill_on = C["primary"] if active else C["muted"]
            fill_off = C["border_strong"]
            for rr in range(3):
                for cc in range(3):
                    x0 = 4 + cc * 9
                    y0 = 3 + rr * 7
                    if pkey == "checkerboard" and (rr + cc) % 2 == 1:
                        col = fill_off
                    elif pkey == "staggered" and ((rr % 2 == 1 and cc == 0) or (rr % 2 == 0 and cc == 2)):
                        col = fill_off
                    else:
                        col = fill_on
                    cv.create_rectangle(x0, y0, x0 + 7, y0 + 5, fill=col, outline="")

        def select_preset(pkey: str):
            default_two_sec = [
                {"type": "seats", "cols": 3},
                {"type": "aisle", "width": 1},
                {"type": "seats", "cols": 3},
            ]
            single_six = [{"type": "seats", "cols": 6}]
            if pkey == "checkerboard" and draft["pattern"] != "checkerboard" and draft["sections"] == default_two_sec:
                draft["sections"] = [dict(s) for s in single_six]
            elif pkey == "grid" and draft["pattern"] == "checkerboard" and draft["sections"] == single_six:
                draft["sections"] = [dict(s) for s in default_two_sec]
            draft["pattern"] = pkey
            refresh_all()

        for idx, (pkey, title) in enumerate((("grid", "Grid"), ("checkerboard", "Checkerboard"), ("staggered", "Staggered"))):
            presets_row.columnconfigure(idx, weight=1, uniform="preset")
            card = tk.Frame(
                presets_row, bg=C["field"], highlightthickness=1,
                highlightbackground=C["border_strong"], cursor="hand2", padx=10, pady=8,
            )
            card.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 8, 0))
            cv = tk.Canvas(card, width=34, height=26, bg=C["field"], highlightthickness=0, bd=0, cursor="hand2")
            cv.pack()
            lbl = tk.Label(card, text=title, font=font(9, True), bg=C["field"], fg=C["text"], cursor="hand2")
            lbl.pack(pady=(3, 0))
            check_lbl = tk.Label(card, text="", font=font(8, True), bg=C["field"], fg=C["primary"], cursor="hand2")
            check_lbl.place(relx=1.0, rely=0.0, anchor="ne")
            card._cv = cv
            card._lbl = lbl
            card._chk = check_lbl
            for w in (card, cv, lbl, check_lbl):
                w.bind("<Button-1>", lambda _e, k=pkey: select_preset(k))
            preset_cards[pkey] = card

        # 2. Column & Row Rail Builders
        rail_head = tk.Frame(body, bg=C["surface"])
        rail_head.pack(fill="x", pady=(0, 6))
        label(rail_head, "COLUMN & ROW SECTIONS", 8, True, fg=C["muted"]).pack(side="left")

        rows_ctrl = tk.Frame(rail_head, bg=C["surface"])
        rows_ctrl.pack(side="right")
        desk_toggle_lbl = tk.Label(
            rows_ctrl, text="Desk: On", font=font(8, True),
            padx=8, pady=2, cursor="hand2",
        )
        desk_toggle_lbl.pack(side="left", padx=(0, 6))

        def toggle_draft_desk(_e=None):
            draft["teacher_desk"] = not draft.get("teacher_desk", True)
            refresh_all()

        desk_toggle_lbl.bind("<Button-1>", toggle_draft_desk)
        reset_ov_btn = Btn(rows_ctrl, "Clear overrides", lambda: (draft["overrides"].clear(), refresh_all()), "ghost", small=True)
        reset_ov_btn.pack(side="left")

        col_rail_box = tk.Frame(
            body, bg=C["field"], highlightthickness=1, highlightbackground=C["border"], padx=10, pady=6
        )
        col_rail_box.pack(fill="x", pady=(0, 4))
        col_rail_inner = tk.Frame(col_rail_box, bg=C["field"])
        col_rail_inner.pack(anchor="center")

        col_btns = tk.Frame(body, bg=C["surface"])
        col_btns.pack(fill="x", pady=(0, 8))

        row_rail_box = tk.Frame(
            body, bg=C["field"], highlightthickness=1, highlightbackground=C["border"], padx=10, pady=6
        )
        row_rail_box.pack(fill="x", pady=(0, 4))
        row_rail_inner = tk.Frame(row_rail_box, bg=C["field"])
        row_rail_inner.pack(anchor="center")

        row_btns = tk.Frame(body, bg=C["surface"])
        row_btns.pack(fill="x", pady=(0, 10))

        def total_for(axis_key: str, count_key: str) -> int:
            return sum(s[count_key] for s in draft[axis_key] if s["type"] == "seats")

        def step_axis(axis_key: str, count_key: str, max_total: int, sec_idx: int, delta: int):
            sec = draft[axis_key][sec_idx]
            new_cnt = sec[count_key] + delta
            if new_cnt < 1 or new_cnt > 12:
                return
            if delta > 0 and total_for(axis_key, count_key) + delta > max_total:
                return
            sec[count_key] = new_cnt
            refresh_all()

        def remove_axis_section(axis_key: str, sel_key: str, sec_idx: int):
            if sum(1 for s in draft[axis_key] if s["type"] == "seats") <= 1:
                return
            draft[axis_key].pop(sec_idx)
            draft.update(Subject.normalize_seating_config(draft))
            selected[sel_key] = 0
            refresh_all()

        def remove_aisle_and_merge(axis_key: str, sel_key: str, aisle_idx: int):
            if 0 <= aisle_idx < len(draft[axis_key]) and draft[axis_key][aisle_idx]["type"] == "aisle":
                draft[axis_key].pop(aisle_idx)
                draft.update(Subject.normalize_seating_config(draft))
                selected[sel_key] = max(0, min(selected[sel_key], len(draft[axis_key]) - 1))
                refresh_all()

        def add_axis_section(axis_key: str, count_key: str, max_total: int, sel_key: str):
            if total_for(axis_key, count_key) + 2 > max_total:
                return
            draft[axis_key].append({"type": "aisle", "width": 1})
            draft[axis_key].append({"type": "seats", count_key: 2})
            draft.update(Subject.normalize_seating_config(draft))
            selected[sel_key] = len(draft[axis_key]) - 1
            refresh_all()

        def split_selected_with_aisle(axis_key: str, count_key: str, max_total: int, sel_key: str):
            secs = draft[axis_key]
            idx = selected[sel_key]
            if not (0 <= idx < len(secs)) or secs[idx]["type"] != "seats":
                idx = next((i for i, s in enumerate(secs) if s["type"] == "seats"), 0)
            cur = secs[idx][count_key]
            if cur >= 2:
                first_half = cur // 2
                second_half = cur - first_half
                secs[idx:idx + 1] = [
                    {"type": "seats", count_key: first_half},
                    {"type": "aisle", "width": 1},
                    {"type": "seats", count_key: second_half},
                ]
            elif total_for(axis_key, count_key) + 1 <= max_total:
                secs[idx + 1:idx + 1] = [
                    {"type": "aisle", "width": 1},
                    {"type": "seats", count_key: 1},
                ]
            draft.update(Subject.normalize_seating_config(draft))
            selected[sel_key] = min(idx, len(draft[axis_key]) - 1)
            refresh_all()

        Btn(col_btns, "+ Add Col Section", lambda: add_axis_section("sections", "cols", 14, "col"), "secondary", small=True).pack(side="left", padx=(0, 6))
        Btn(col_btns, "Split Col Aisle (Selected)", lambda: split_selected_with_aisle("sections", "cols", 14, "col"), "secondary", small=True).pack(side="left")

        Btn(row_btns, "+ Add Row Section", lambda: add_axis_section("row_sections", "rows", 12, "row"), "secondary", small=True).pack(side="left", padx=(0, 6))
        Btn(row_btns, "Split Row Aisle (Selected)", lambda: split_selected_with_aisle("row_sections", "rows", 12, "row"), "secondary", small=True).pack(side="left")

        # 3. Paint Mode Brush Strip
        label(body, "PAINT MODE BRUSH", 8, True, fg=C["muted"]).pack(anchor="w", pady=(0, 6))
        brush_row = tk.Frame(body, bg=C["surface"])
        brush_row.pack(fill="x", pady=(0, 4))
        brush_btns: Dict[str, tk.Label] = {}

        def select_brush(bkey: str):
            brush_var.set(bkey)
            paint_brushes()

        for bkey, blabel in (
            ("seat", "✎ Seat"),
            ("aisle", "┆ Aisle"),
            ("blocked", "✕ Blocked"),
            ("teacher_desk", "▣ Teacher Desk"),
        ):
            b = tk.Label(
                brush_row, text=blabel, font=font(9, True), padx=10, pady=5,
                cursor="hand2", highlightthickness=1,
            )
            b.pack(side="left", padx=(0, 6))
            b.bind("<Button-1>", lambda _e, k=bkey: select_brush(k))
            brush_btns[bkey] = b

        label(body, "Click or drag on preview grid to override specific cells", 8, fg=C["muted"]).pack(anchor="w", pady=(0, 10))

        # 4. Compact Interactive Mini Grid Preview
        label(body, "COMPACT INTERACTIVE MINI GRID PREVIEW", 8, True, fg=C["muted"]).pack(anchor="w", pady=(0, 6))
        preview_wrap = tk.Frame(
            body, bg=C["field"], highlightthickness=1, highlightbackground=C["border"], padx=10, pady=10
        )
        preview_wrap.pack(fill="x")
        preview_cv = tk.Canvas(preview_wrap, width=520, height=168, bg=C["field"], highlightthickness=0, bd=0, cursor="hand2")
        preview_cv.pack()
        preview_meta = label(body, "", 8, fg=C["muted"])
        preview_meta.pack(anchor="w", pady=(4, 10))

        # 5. Live Capacity Readout
        cap_box = tk.Frame(
            body, bg=C["field"], highlightthickness=1, highlightbackground=C["border"], padx=10, pady=7
        )
        cap_box.pack(fill="x")
        cap_lbl = label(cap_box, "", 9, True, bg=C["field"])
        cap_lbl.pack(anchor="w")

        cell_hitboxes: List[Tuple[int, int, int, int, int, int]] = []
        last_painted = {"rc": None}

        def paint_brushes():
            cur = brush_var.get()
            for k, lbl in brush_btns.items():
                active = k == cur
                lbl.configure(
                    bg=C["primary_soft"] if active else C["surface"],
                    fg=C["primary"] if active else C["text"],
                    highlightbackground=C["primary"] if active else C["border_strong"],
                )

        def rebuild_rail_axis(host_frame, axis_key: str, count_key: str, max_total: int, sel_key: str, prefix: str, aisle_lbl: str):
            for ch in host_frame.winfo_children():
                ch.destroy()
            secs = draft[axis_key]
            if not (0 <= selected[sel_key] < len(secs)) or secs[selected[sel_key]]["type"] != "seats":
                selected[sel_key] = next((i for i, s in enumerate(secs) if s["type"] == "seats"), 0)
            can_remove_sec = sum(1 for s in secs if s["type"] == "seats") > 1
            label(host_frame, prefix, 8, True, fg=C["muted"], bg=C["field"], width=5).pack(side="left", padx=(0, 6))
            for idx, sec in enumerate(secs):
                if sec["type"] == "seats":
                    is_sel = idx == selected[sel_key]
                    sf = tk.Frame(
                        host_frame,
                        bg=C["primary_soft"] if is_sel else C["surface"],
                        highlightthickness=2 if is_sel else 1,
                        highlightbackground=C["primary"] if is_sel else C["border_strong"],
                        padx=5, pady=3, cursor="hand2",
                    )
                    sf.pack(side="left", padx=2)
                    sf.bind("<Button-1>", lambda _e, i=idx, sk=sel_key: (selected.update({sk: i}), refresh_all()))
                    Btn(sf, "−", lambda i=idx, ak=axis_key, ck=count_key, mt=max_total: step_axis(ak, ck, mt, i, -1), "ghost", small=True).pack(side="left")
                    num_l = label(sf, str(sec[count_key]), 9, True, width=2, anchor="center", bg=C["primary_soft"] if is_sel else C["surface"])
                    num_l.pack(side="left", padx=2)
                    num_l.bind("<Button-1>", lambda _e, i=idx, sk=sel_key: (selected.update({sk: i}), refresh_all()))
                    Btn(sf, "+", lambda i=idx, ak=axis_key, ck=count_key, mt=max_total: step_axis(ak, ck, mt, i, 1), "ghost", small=True).pack(side="left")
                    if can_remove_sec:
                        rm = tk.Label(sf, text="×", font=font(9, True), bg=C["primary_soft"] if is_sel else C["surface"], fg=C["muted"], cursor="hand2", padx=3)
                        rm.pack(side="left", padx=(2, 0))
                        rm.bind("<Button-1>", lambda _e, i=idx, ak=axis_key, sk=sel_key: remove_axis_section(ak, sk, i))
                else:
                    rm_aisle = tk.Label(
                        host_frame,
                        text=f"× {aisle_lbl}",
                        font=font(7, True),
                        bg=C["primary"],
                        fg="white",
                        padx=7, pady=3, cursor="hand2",
                    )
                    rm_aisle.pack(side="left", padx=4)
                    rm_aisle.bind("<Button-1>", lambda _e, i=idx, ak=axis_key, sk=sel_key: remove_aisle_and_merge(ak, sk, i))

        def draw_preview():
            preview_cv.delete("all")
            cell_hitboxes.clear()
            grid, row_nums, seat_nums = Subject.compile_seating_axes(draft)
            rows = len(grid)
            cols = len(grid[0]) if rows else 0
            if not rows or not cols:
                return
            cw, ch = 520, 168
            pad_x, pad_y = 8, 6
            top_offset = 0
            if draft.get("teacher_desk", True):
                top_offset = 18
                preview_cv.create_rectangle(
                    cw // 2 - 52, 4, cw // 2 + 52, 18,
                    fill=TONES["mid"][0], outline=TONES["mid"][1], width=1,
                )
                preview_cv.create_text(
                    cw // 2, 11, text="TEACHER'S DESK",
                    fill=TONES["mid"][1], font=font(6, True),
                )
            gap = 4
            col_widths = [16 if seat_nums[c] is None else 1.0 for c in range(cols)]
            fixed_w = sum(w for w in col_widths if isinstance(w, int))
            flex_count = sum(1 for w in col_widths if not isinstance(w, int))
            avail_w = cw - 2 * pad_x - gap * (cols - 1) - fixed_w
            flex_w = max(18, min(64, avail_w // max(1, flex_count)))
            widths = [w if isinstance(w, int) else flex_w for w in col_widths]
            total_w = sum(widths) + gap * (cols - 1)
            start_x = max(pad_x, (cw - total_w) // 2)

            row_heights = [10 if row_nums[r] is None else 1.0 for r in range(rows)]
            fixed_h = sum(h for h in row_heights if isinstance(h, int))
            flex_r_count = sum(1 for h in row_heights if not isinstance(h, int))
            usable_h = ch - top_offset - 2 * pad_y - gap * (rows - 1) - fixed_h
            flex_h = max(12, min(26, usable_h // max(1, flex_r_count)))
            heights = [h if isinstance(h, int) else flex_h for h in row_heights]
            total_h = sum(heights) + gap * (rows - 1)
            start_y = top_offset + max(pad_y, (ch - top_offset - 2 * pad_y - total_h) // 2)

            active_cnt = blocked_cnt = 0
            y = start_y
            for r in range(rows):
                x = start_x
                cell_h = heights[r]
                y0, y1 = y, y + cell_h
                for c in range(cols):
                    w = widths[c]
                    x0, x1 = x, x + w
                    ctype = grid[r][c]
                    if ctype == "seat":
                        active_cnt += 1
                        preview_cv.create_rectangle(x0, y0, x1, y1, fill=C["primary_soft"], outline=C["primary"], width=1)
                    elif ctype == "aisle":
                        preview_cv.create_rectangle(x0, y0, x1, y1, fill=C["surface"], outline=C["border_strong"], dash=(3, 2), width=1)
                    elif ctype == "blocked":
                        blocked_cnt += 1
                        preview_cv.create_rectangle(x0, y0, x1, y1, fill=C["surface"], outline=C["border_strong"], width=1)
                        preview_cv.create_line(x0 + 3, y0 + 3, x1 - 3, y1 - 3, fill=C["muted"], width=1)
                        preview_cv.create_line(x0 + 3, y1 - 3, x1 - 3, y0 + 3, fill=C["muted"], width=1)
                    elif ctype == "teacher_desk":
                        preview_cv.create_rectangle(x0, y0, x1, y1, fill=TONES["mid"][0], outline=TONES["mid"][1], width=1)
                        preview_cv.create_text((x0 + x1) // 2, (y0 + y1) // 2, text="DESK", fill=TONES["mid"][1], font=font(6, True))
                    cell_hitboxes.append((r, c, x0, y0, x1, y1))
                    x += w + gap
                y += cell_h + gap

            seat_row_total = sum(1 for n in row_nums if n is not None)
            seat_col_total = sum(1 for n in seat_nums if n is not None)
            col_aisles = sum(1 for n in seat_nums if n is None)
            row_aisles = sum(1 for n in row_nums if n is None)
            aisle_parts = []
            if col_aisles:
                aisle_parts.append(f"{col_aisles} col aisle{'s' if col_aisles != 1 else ''}")
            if row_aisles:
                aisle_parts.append(f"{row_aisles} row aisle{'s' if row_aisles != 1 else ''}")
            aisle_txt = f" (+ {', '.join(aisle_parts)})" if aisle_parts else ""
            preview_meta.configure(text=f"Click cells to override · {seat_row_total} rows × {seat_col_total} cols{aisle_txt}")

            retained_pinned = 0
            for pr, prow in enumerate(sub.seating_pinned):
                for pc, flag in enumerate(prow):
                    if flag and pr < rows and pc < cols and grid[pr][pc] == "seat":
                        retained_pinned += 1
            total_cells = active_cnt + blocked_cnt
            cap_lbl.configure(
                text=f"Capacity: {active_cnt} Active / {blocked_cnt} Blocked ({total_cells} Total) · {retained_pinned} Pinned seats retained"
            )

        def paint_at(event, allow_repeat: bool = True):
            for r, c, x0, y0, x1, y1 in cell_hitboxes:
                if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                    if not allow_repeat and last_painted["rc"] == (r, c):
                        return
                    last_painted["rc"] = (r, c)
                    draft["overrides"][f"{r}-{c}"] = brush_var.get()
                    draw_preview()
                    return

        preview_cv.bind("<Button-1>", lambda e: (last_painted.update(rc=None), paint_at(e, allow_repeat=True)))
        preview_cv.bind("<B1-Motion>", lambda e: paint_at(e, allow_repeat=False))

        def refresh_all():
            desk_on = bool(draft.get("teacher_desk", True))
            desk_toggle_lbl.configure(
                text="Desk: On" if desk_on else "Desk: Off",
                bg=TONES["mid"][0] if desk_on else C["field"],
                fg=TONES["mid"][1] if desk_on else C["muted"],
            )
            for pkey, card in preset_cards.items():
                active = draft["pattern"] == pkey
                bg = C["primary_soft"] if active else C["field"]
                edge = C["primary"] if active else C["border_strong"]
                card.configure(bg=bg, highlightbackground=edge, highlightthickness=2 if active else 1)
                card._cv.configure(bg=bg)
                card._lbl.configure(bg=bg, fg=C["primary"] if active else C["text"])
                card._chk.configure(bg=bg, text="✓" if active else "")
                draw_preset_icon(card._cv, pkey, active)
            rebuild_rail_axis(col_rail_inner, "sections", "cols", 14, "col", "Cols", "Aisle")
            rebuild_rail_axis(row_rail_inner, "row_sections", "rows", 12, "row", "Rows", "Row Aisle")
            paint_brushes()
            draw_preview()
            if draft["overrides"]:
                reset_ov_btn.pack(side="left")
            else:
                reset_ov_btn.pack_forget()

        refresh_all()

        footer = tk.Frame(dialog, bg=C["bg"])
        footer.pack(fill="x")
        buttons = tk.Frame(footer, bg=C["bg"])
        buttons.pack(fill="x", padx=22, pady=12)

        def save_layout():
            compiled_cfg = Subject.normalize_seating_config(draft)
            grid, _ = Subject.compile_seating_config(compiled_cfg)
            active_seats = sum(1 for row in grid for cell in row if cell == "seat")
            if active_seats == 0:
                messagebox.showerror(
                    "Invalid seating layout",
                    "Keep at least 1 active seat in the layout.",
                    parent=dialog,
                )
                return
            sub.seating_config = compiled_cfg
            sub.ensure_seating()
            sec_desc = " | ".join(
                f"{s['cols']}" if s["type"] == "seats" else "aisle"
                for s in compiled_cfg["sections"]
            )
            sub.record_seating_event(
                f"Updated seating layout ({compiled_cfg['rows']} rows, {sec_desc}, {compiled_cfg['pattern']})"
            )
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

    @staticmethod
    def _pick_spaced_seat(
        seating: List[List[Optional[int]]],
        open_coords: List[Tuple[int, int]],
        prefer_random: bool = True,
    ) -> Optional[Tuple[int, int]]:
        """Pick an open seat avoiding side-by-side neighbors (left/right) first, then front/back."""
        if not open_coords:
            return None
        rows = len(seating)
        cols = len(seating[0]) if rows else 0

        def score(coord: Tuple[int, int]) -> Tuple[int, int]:
            r, c = coord
            side = 0
            if c > 0 and seating[r][c - 1] is not None:
                side += 1
            if c + 1 < cols and seating[r][c + 1] is not None:
                side += 1
            vert = 0
            if r > 0 and c < len(seating[r - 1]) and seating[r - 1][c] is not None:
                vert += 1
            if r + 1 < rows and c < len(seating[r + 1]) and seating[r + 1][c] is not None:
                vert += 1
            return (side, vert)

        best_score = min(score(coord) for coord in open_coords)
        candidates = [coord for coord in open_coords if score(coord) == best_score]
        return random.choice(candidates) if prefer_random else candidates[0]

    def _autofill_seating(self):
        sub = self._current_subject()
        if not sub:
            return
        sub.ensure_seating()
        grid = sub.compiled_seating_grid()
        free = sub.unassigned_students()
        open_coords = [
            (r, c)
            for r, row in enumerate(sub.seating)
            for c in range(len(row))
            if grid[r][c] == "seat" and sub.seating[r][c] is None
        ]
        placed = 0
        if len(free) >= len(open_coords):
            for (r, c), student_idx in zip(open_coords, free):
                sub.seating[r][c] = student_idx
                placed += 1
        else:
            while free and open_coords:
                pick = self._pick_spaced_seat(sub.seating, open_coords, prefer_random=False)
                if pick is None:
                    break
                open_coords.remove(pick)
                r, c = pick
                sub.seating[r][c] = free.pop(0)
                placed += 1
        if placed:
            sub.record_seating_event(f"Auto-filled {placed} student(s) into empty seats")
        self._refresh_seating_view()
        self._persist()

    def _alphabetical_seating(self):
        sub = self._current_subject()
        if not sub or not sub.students:
            return
        sub.ensure_seating()
        grid = sub.compiled_seating_grid()
        pinned_students = set()
        open_coords: List[Tuple[int, int]] = []
        pinned_count = 0
        for r, row in enumerate(sub.seating):
            for c in range(len(row)):
                if grid[r][c] != "seat":
                    continue
                val = sub.seating[r][c]
                if sub.seating_pinned[r][c] and val is not None and 0 <= val < len(sub.students):
                    pinned_students.add(val)
                    pinned_count += 1
                else:
                    sub.seating[r][c] = None
                    sub.seating_pinned[r][c] = False
                    open_coords.append((r, c))

        pool = sorted(
            (i for i in range(len(sub.students)) if i not in pinned_students),
            key=lambda i: (sub.students[i].last_first_name.casefold(), (sub.students[i].id or "").casefold()),
        )
        placed = 0
        for (r, c), student_idx in zip(open_coords, pool):
            sub.seating[r][c] = student_idx
            placed += 1

        note = f" ({pinned_count} pinned kept)" if pinned_count else ""
        sub.record_seating_event(f"Arranged {placed} student(s) alphabetically{note}")
        self._refresh_seating_view()
        self._persist()
        self.status.set(f"Arranged {placed} seat(s) alphabetically{note}.")

    def _randomize_all_seating(self):
        sub = self._current_subject()
        if not sub or not sub.students:
            return
        sub.ensure_seating()
        grid = sub.compiled_seating_grid()
        pinned_students = set()
        open_coords: List[Tuple[int, int]] = []
        pinned_count = 0
        for r, row in enumerate(sub.seating):
            for c in range(len(row)):
                if grid[r][c] != "seat":
                    continue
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
        placed = 0
        if len(pool) >= len(open_coords):
            random.shuffle(open_coords)
            for (r, c), student_idx in zip(open_coords, pool):
                sub.seating[r][c] = student_idx
                placed += 1
        else:
            for student_idx in pool:
                pick = self._pick_spaced_seat(sub.seating, open_coords, prefer_random=True)
                if pick is None:
                    break
                open_coords.remove(pick)
                r, c = pick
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
        grid = sub.compiled_seating_grid()
        free = sub.unassigned_students()
        if not free:
            self.status.set("All students are already seated.")
            return
        open_coords = [
            (r, c)
            for r, row in enumerate(sub.seating)
            for c in range(len(row))
            if grid[r][c] == "seat" and sub.seating[r][c] is None
        ]
        if not open_coords:
            messagebox.showinfo("Seating plan full", "There are no empty seats. Increase the row capacity or use Randomize seats.")
            return
        random.shuffle(free)
        placed = 0
        if len(free) >= len(open_coords):
            random.shuffle(open_coords)
            for (r, c), student_idx in zip(open_coords, free):
                sub.seating[r][c] = student_idx
                placed += 1
        else:
            for student_idx in free:
                pick = self._pick_spaced_seat(sub.seating, open_coords, prefer_random=True)
                if pick is None:
                    break
                open_coords.remove(pick)
                r, c = pick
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
        grid = sub.compiled_seating_grid()
        pinned_count = sum(
            1 for r, row in enumerate(sub.seating_pinned)
            for c, flag in enumerate(row)
            if flag and grid[r][c] == "seat"
        )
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
