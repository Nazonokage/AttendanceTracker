"""Shared Treeview, sorting, header, and tooltip helpers."""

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


DEFAULT_STUDENT_COLUMN_ORDERS = {
    "classlist": ["#", "ID / Number", "Last name", "First name", "Added"],
    "overview": ["#", "Last name", "First name"],
    "seating": ["Last name", "First name", "Seat", "Lock"],
}


class SharedHelpersMixin:
    @staticmethod
    def _tree_display_columns(tree: ttk.Treeview) -> List[str]:
        all_cols = list(getattr(tree, "_all_columns", tree["columns"]))
        current = list(tree["displaycolumns"])
        return all_cols if current == ["#all"] else current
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
        self._bind_tree_row_hover(tree)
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
        current = self._tree_display_columns(tree)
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

    def _open_table_columns_menu(self, tree: ttk.Treeview, x_root: int, y_root: int):
        all_cols = list(getattr(tree, "_all_columns", tree["columns"]))
        current = self._tree_display_columns(tree)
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
        if view and view in DEFAULT_STUDENT_COLUMN_ORDERS:
            self._student_column_orders[view] = list(DEFAULT_STUDENT_COLUMN_ORDERS[view])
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
                display = self._tree_display_columns(tree)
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
            display = self._tree_display_columns(tree)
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
        first, last = SharedHelpersMixin._student_name_parts(student)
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

    def _bind_tree_row_hover(self, tree: ttk.Treeview):
        """Smoothly highlight Treeview rows on hover and show optional row tooltips."""
        tree.tag_configure("_hover", background=C["row_hover"])
        state = {"hovered": None, "anim_job": None, "tip_job": None, "tip_win": None}

        def hide_tip():
            if state["tip_job"] is not None:
                try:
                    self.after_cancel(state["tip_job"])
                except tk.TclError:
                    pass
                state["tip_job"] = None
            if state["tip_win"] is not None:
                try:
                    state["tip_win"].destroy()
                except tk.TclError:
                    pass
                state["tip_win"] = None

        def cancel_anim():
            if state["anim_job"] is not None:
                try:
                    self.after_cancel(state["anim_job"])
                except tk.TclError:
                    pass
                state["anim_job"] = None

        def set_row_hover_tag(iid: Optional[str], on: bool):
            if not iid or not tree.winfo_exists() or not tree.exists(iid):
                return
            tags = [t for t in tree.item(iid, "tags") if t != "_hover"]
            if on:
                tags.append("_hover")
            tree.item(iid, tags=tuple(tags))

        def animate_hover(step: int = 1, steps: int = 5):
            state["anim_job"] = None
            if not tree.winfo_exists() or not state["hovered"]:
                return
            color = blend_hex(C["surface"], C["row_hover"], step / steps)
            tree.tag_configure("_hover", background=color)
            if step < steps:
                state["anim_job"] = self.after(16, lambda s=step + 1: animate_hover(s, steps))

        def show_tip(iid: str, x_root: int, y_root: int):
            state["tip_job"] = None
            if not tree.winfo_exists() or state["hovered"] != iid:
                return
            tips = getattr(tree, "_row_tooltips", None)
            text = tips.get(iid) if tips else None
            if not text:
                return
            tip = tk.Toplevel(self)
            tip.wm_overrideredirect(True)
            tip.wm_geometry(f"+{x_root + 12}+{y_root + 14}")
            tk.Label(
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
            ).pack()
            state["tip_win"] = tip

        def on_motion(event):
            region = tree.identify_region(event.x, event.y)
            iid = tree.identify_row(event.y) if region in ("cell", "tree") else ""
            if iid == (state["hovered"] or ""):
                return
            hide_tip()
            cancel_anim()
            if state["hovered"]:
                set_row_hover_tag(state["hovered"], False)
            state["hovered"] = iid or None
            if iid:
                tree.tag_configure("_hover", background=C["surface"])
                set_row_hover_tag(iid, True)
                animate_hover(1, 5)
                tips = getattr(tree, "_row_tooltips", None)
                if tips and iid in tips:
                    self.status.set(tips[iid])
                    state["tip_job"] = self.after(
                        320, lambda r=iid, xr=event.x_root, yr=event.y_root: show_tip(r, xr, yr)
                    )

        def on_leave(_event):
            hide_tip()
            cancel_anim()
            if state["hovered"]:
                set_row_hover_tag(state["hovered"], False)
                state["hovered"] = None

        tree.bind("<Motion>", on_motion, add="+")
        tree.bind("<Leave>", on_leave, add="+")
        tree.bind("<ButtonPress-1>", lambda _e: hide_tip(), add="+")

    def _student_tree_hover(self, tree: ttk.Treeview, event):
        if tree.identify_region(event.x, event.y) != "heading":
            return
        col_idx = int(tree.identify_column(event.x).lstrip("#") or 0) - 1
        display = self._tree_display_columns(tree)
        if 0 <= col_idx < len(display) and display[col_idx] in ("First name", "Last name", "ID / Number"):
            self.status.set("Click First name, Last name, or ID to sort · Drag any header to swap · Right-click for columns")

    def _bind_tree_column_drag(self, tree: ttk.Treeview):
        """Allow dragging any column header onto another column header to swap them."""
        drag = {"source": None}

        def _display_list() -> List[str]:
            return self._tree_display_columns(tree)

        def press(event):
            if tree.identify_region(event.x, event.y) == "heading":
                display = _display_list()
                idx = int(tree.identify_column(event.x).lstrip("#") or 0) - 1
                if 0 <= idx < len(display):
                    drag["source"] = idx

        def motion(event):
            if drag.get("source") is not None:
                tree.configure(cursor="exchange")
                return "break"

        def release(event):
            source = drag.get("source")
            drag["source"] = None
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

