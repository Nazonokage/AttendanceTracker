"""Interactive visual groupings graph, pan/zoom/drag, and group cards."""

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


class GroupingsPageMixin:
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
