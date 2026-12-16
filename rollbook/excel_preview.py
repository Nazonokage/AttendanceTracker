"""Interactive in-app Excel Workbook Preview dialog using openpyxl output."""

from __future__ import annotations

import tkinter as tk
from datetime import date, datetime
from tkinter import ttk
from typing import Callable, Dict, List, Optional, Tuple

from openpyxl.utils import get_column_letter

from .excel_export import build_workbook
from .models import AttendanceProject
from .ui_kit import Btn, C, Pill, font, label


def _excel_hex(color_obj, default: Optional[str] = None) -> Optional[str]:
    if not color_obj:
        return default
    rgb = getattr(color_obj, "rgb", None)
    if not isinstance(rgb, str):
        return default
    rgb = rgb.strip()
    if len(rgb) == 8:
        if rgb.startswith("00") and rgb == "00000000":
            return default
        rgb = rgb[2:]
    if len(rgb) == 6 and all(ch in "0123456789ABCDEFabcdef" for ch in rgb):
        return f"#{rgb.upper()}"
    return default


def _format_cell_value(val, number_format: str) -> str:
    if val is None or val == "":
        return ""
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d %H:%M")
    if isinstance(val, date):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, (int, float)) and number_format:
        if isinstance(val, int) and len(number_format) > 1 and set(number_format) == {"0"}:
            return str(val).zfill(len(number_format))
        if "%" in number_format:
            decimals = 1 if ".0" in number_format else 0
            return f"{val * 100:.{decimals}f}%"
        if "0.00" in number_format:
            return f"{val:.2f}"
    return str(val)


class ExcelPreviewDialog(tk.Toplevel):
    """Render all sheets of the generated Excel workbook in a scrollable preview."""

    ROW_HEIGHT = 24
    GUTTER_W = 42
    COL_HEADER_H = 24

    def __init__(
        self,
        parent: tk.Misc,
        project: AttendanceProject,
        on_export: Optional[Callable[[], None]] = None,
    ):
        super().__init__(parent)
        self.withdraw()
        self.title("Excel Preview · Attendance_Performance.xlsx")
        self.configure(bg=C["bg"])
        self.transient(parent.winfo_toplevel())
        self.geometry("1120x700")
        self.minsize(820, 520)

        self._project = project
        self._on_export = on_export
        self._wb = build_workbook(project, use_formulas=False)
        self._tab_buttons: Dict[str, tk.Label] = {}
        self._current_sheet: str = self._wb.sheetnames[0] if self._wb.sheetnames else ""
        self._cell_rects: List[Tuple[int, int, int, int, int, int, str, str]] = []
        self._sel_box_id: Optional[int] = None

        self._build_ui()
        if self._current_sheet:
            self.select_sheet(self._current_sheet)

        self.bind("<Escape>", lambda _e: self.destroy())
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        self.update_idletasks()
        p = parent.winfo_toplevel()
        x = p.winfo_rootx() + max(20, (p.winfo_width() - 1120) // 2)
        y = p.winfo_rooty() + max(20, (p.winfo_height() - 700) // 2)
        self.geometry(f"1120x700+{max(x, 0)}+{max(y, 0)}")
        self.deiconify()
        self.focus_set()

    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        # Header bar
        top = tk.Frame(self, bg=C["surface"], highlightthickness=1, highlightbackground=C["border"])
        top.grid(row=0, column=0, sticky="ew")
        inner_top = tk.Frame(top, bg=C["surface"])
        inner_top.pack(fill="x", padx=20, pady=12)

        left = tk.Frame(inner_top, bg=C["surface"])
        left.pack(side="left")
        label(left, "Excel Workbook Preview", 15, True).pack(anchor="w")
        self.meta_lbl = label(left, "", 9, fg=C["muted"])
        self.meta_lbl.pack(anchor="w", pady=(2, 0))

        Btn(inner_top, "Close", self.destroy, "secondary", small=True).pack(side="right")
        if self._on_export:
            Btn(inner_top, "Export Excel…", self._export_now, "primary", small=True).pack(side="right", padx=(0, 8))
        Btn(inner_top, "Refresh", self.refresh_workbook, "ghost", small=True).pack(side="right", padx=(0, 8))

        # Sheet tabs + formula/inspector bar
        tabs_wrap = tk.Frame(self, bg=C["bg"])
        tabs_wrap.grid(row=1, column=0, sticky="ew", padx=16, pady=(10, 6))

        tabs_nav = tk.Frame(tabs_wrap, bg=C["field"], padx=4, pady=4)
        tabs_nav.pack(fill="x")
        Btn(tabs_nav, "◀", lambda: self._scroll_tabs(-1), "ghost", small=True).pack(side="left", padx=(0, 4))
        self.tabs_canvas = tk.Canvas(tabs_nav, bg=C["field"], height=30, highlightthickness=0, bd=0)
        self.tabs_canvas.pack(side="left", fill="x", expand=True)
        Btn(tabs_nav, "▶", lambda: self._scroll_tabs(1), "ghost", small=True).pack(side="right", padx=(4, 0))
        self.tabs_bar = tk.Frame(self.tabs_canvas, bg=C["field"])
        self._tabs_win_id = self.tabs_canvas.create_window((0, 0), window=self.tabs_bar, anchor="nw")
        self.tabs_bar.bind(
            "<Configure>",
            lambda _e: self.tabs_canvas.configure(scrollregion=self.tabs_canvas.bbox("all")),
        )
        self.tabs_canvas.bind("<MouseWheel>", lambda e: self._scroll_tabs(-1 if e.delta > 0 else 1))
        self._rebuild_tabs()

        insp = tk.Frame(tabs_wrap, bg=C["surface"], highlightthickness=1, highlightbackground=C["border"])
        insp.pack(fill="x", pady=(8, 0))
        self.cell_coord_pill = Pill(insp, "A1", "none", width=7)
        self.cell_coord_pill.pack(side="left", padx=8, pady=5)
        self.cell_val_lbl = label(insp, "Click any cell to inspect its formatted value", 9, fg=C["muted"])
        self.cell_val_lbl.pack(side="left", fill="x", expand=True, padx=(4, 10))

        # Canvas grid + scrollbars
        grid_host = tk.Frame(self, bg=C["surface"], highlightthickness=1, highlightbackground=C["border"])
        grid_host.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 14))
        grid_host.columnconfigure(0, weight=1)
        grid_host.rowconfigure(0, weight=1)

        self.canvas = tk.Canvas(grid_host, bg="white", highlightthickness=0, bd=0)
        vsb = ttk.Scrollbar(grid_host, orient="vertical", command=self.canvas.yview)
        hsb = ttk.Scrollbar(grid_host, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        self.canvas.bind("<Button-1>", self._on_canvas_click)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind(seq, self._on_wheel)
            self.canvas.bind(f"<Shift-{seq[1:]}", self._on_hwheel)

    def _rebuild_tabs(self):
        for w in self.tabs_bar.winfo_children():
            w.destroy()
        self._tab_buttons.clear()
        for name in self._wb.sheetnames:
            lbl = tk.Label(
                self.tabs_bar,
                text=name,
                font=font(9, True),
                padx=12,
                pady=5,
                cursor="hand2",
                bg=C["field"],
                fg=C["muted"],
            )
            lbl.pack(side="left", padx=(0, 4))
            lbl.bind("<Button-1>", lambda _e, s=name: self.select_sheet(s))
            lbl.bind("<MouseWheel>", lambda e: self._scroll_tabs(-1 if e.delta > 0 else 1))
            self._tab_buttons[name] = lbl
        self.tabs_bar.update_idletasks()
        self.tabs_canvas.configure(scrollregion=self.tabs_canvas.bbox("all"))

    def _scroll_tabs(self, direction: int):
        self.tabs_canvas.xview_scroll(direction * 3, "units")

    def _ensure_tab_visible(self, name: str):
        lbl = self._tab_buttons.get(name)
        if not lbl:
            return
        self.tabs_canvas.update_idletasks()
        bbox = self.tabs_canvas.bbox("all")
        if not bbox:
            return
        total_w = max(1, bbox[2] - bbox[0])
        view_w = max(1, self.tabs_canvas.winfo_width())
        if total_w <= view_w:
            self.tabs_canvas.xview_moveto(0)
            return
        x0 = lbl.winfo_x()
        x1 = x0 + lbl.winfo_width()
        cur_left = self.tabs_canvas.xview()[0] * total_w
        cur_right = cur_left + view_w
        if x0 < cur_left:
            self.tabs_canvas.xview_moveto(max(0.0, x0 / total_w))
        elif x1 > cur_right:
            self.tabs_canvas.xview_moveto(min(1.0, (x1 - view_w) / total_w))

    def refresh_workbook(self):
        self._wb = build_workbook(self._project, use_formulas=False)
        self._rebuild_tabs()
        if self._current_sheet not in self._wb.sheetnames:
            self._current_sheet = self._wb.sheetnames[0] if self._wb.sheetnames else ""
        if self._current_sheet:
            self.select_sheet(self._current_sheet)

    def _export_now(self):
        if self._on_export:
            self._on_export()

    def select_sheet(self, name: str):
        if name not in self._wb.sheetnames:
            return
        self._current_sheet = name
        for sname, lbl in self._tab_buttons.items():
            active = sname == name
            lbl.configure(
                bg="white" if active else C["field"],
                fg=C["primary"] if active else C["muted"],
            )
        self._ensure_tab_visible(name)
        self._render_sheet(self._wb[name])

    def _render_sheet(self, ws):
        self.canvas.delete("all")
        self._cell_rects = []
        self._sel_box_id = None

        max_row = max(ws.max_row or 1, 1)
        max_col = max(ws.max_column or 1, 1)

        frozen = f" · Freeze: {ws.freeze_panes}" if ws.freeze_panes else ""
        self.meta_lbl.configure(
            text=f"Sheet: {ws.title}   ·   {max_row} rows × {max_col} columns{frozen}"
        )
        self.cell_coord_pill.set("A1", "none")
        self.cell_val_lbl.configure(text="Click any cell to inspect its formatted value", fg=C["muted"])

        # Compute column widths in pixels
        col_widths: List[int] = []
        for c in range(1, max_col + 1):
            letter = get_column_letter(c)
            dim = ws.column_dimensions.get(letter)
            w_chars = dim.width if (dim and dim.width) else 11
            px = max(48, min(260, int(w_chars * 7.6)))
            col_widths.append(px)

        x_offsets = [self.GUTTER_W]
        for w in col_widths:
            x_offsets.append(x_offsets[-1] + w)
        total_w = x_offsets[-1]
        total_h = self.COL_HEADER_H + max_row * self.ROW_HEIGHT

        # Track merged ranges: top-left -> (r1, c1, r2, c2), plus covered non-origin cells
        merged_origins: Dict[Tuple[int, int], Tuple[int, int, int, int]] = {}
        merged_covered: set[Tuple[int, int]] = set()
        for mrange in ws.merged_cells.ranges:
            r1, c1, r2, c2 = mrange.min_row, mrange.min_col, mrange.max_row, mrange.max_col
            merged_origins[(r1, c1)] = (r1, c1, r2, c2)
            for rr in range(r1, r2 + 1):
                for cc in range(c1, c2 + 1):
                    if (rr, cc) != (r1, c1):
                        merged_covered.add((rr, cc))

        # Top-left corner header
        self.canvas.create_rectangle(
            0, 0, self.GUTTER_W, self.COL_HEADER_H,
            fill="#E5E7EB", outline="#D1D5DB",
        )

        # Column headers (A, B, C...)
        for c in range(1, max_col + 1):
            x0, x1 = x_offsets[c - 1], x_offsets[c]
            self.canvas.create_rectangle(x0, 0, x1, self.COL_HEADER_H, fill="#F3F4F6", outline="#D1D5DB")
            self.canvas.create_text(
                (x0 + x1) / 2, self.COL_HEADER_H / 2,
                text=get_column_letter(c), font=font(8, True), fill=C["muted"],
            )

        # Row gutter numbers
        for r in range(1, max_row + 1):
            y0 = self.COL_HEADER_H + (r - 1) * self.ROW_HEIGHT
            y1 = y0 + self.ROW_HEIGHT
            self.canvas.create_rectangle(0, y0, self.GUTTER_W, y1, fill="#F3F4F6", outline="#D1D5DB")
            self.canvas.create_text(
                self.GUTTER_W / 2, (y0 + y1) / 2,
                text=str(r), font=font(8), fill=C["muted"],
            )

        # Data cells
        for r in range(1, max_row + 1):
            y0 = self.COL_HEADER_H + (r - 1) * self.ROW_HEIGHT
            for c in range(1, max_col + 1):
                if (r, c) in merged_covered:
                    continue
                if (r, c) in merged_origins:
                    r1, c1, r2, c2 = merged_origins[(r, c)]
                    x0, x1 = x_offsets[c1 - 1], x_offsets[c2]
                    y1 = self.COL_HEADER_H + r2 * self.ROW_HEIGHT
                else:
                    x0, x1 = x_offsets[c - 1], x_offsets[c]
                    y1 = y0 + self.ROW_HEIGHT

                cell = ws.cell(r, c)
                fill_hex = None
                if cell.fill and cell.fill.fill_type == "solid":
                    fill_hex = _excel_hex(cell.fill.fgColor)
                bg = fill_hex or "#FFFFFF"

                fg = _excel_hex(cell.font.color if cell.font else None, "#111827") or "#111827"
                if fill_hex == "#1F4E79" and fg == "#000000":
                    fg = "#FFFFFF"
                is_bold = bool(cell.font and cell.font.bold)
                fsize = 10 if (cell.font and (cell.font.size or 10) >= 12) else 9
                has_border = bool(cell.border and any(
                    getattr(cell.border, side, None) and getattr(cell.border, side).style
                    for side in ("left", "right", "top", "bottom")
                ))
                outline = "#9CA3AF" if has_border else "#E5E7EB"

                self.canvas.create_rectangle(x0, y0, x1, y1, fill=bg, outline=outline)

                txt = _format_cell_value(cell.value, cell.number_format or "")
                coord = f"{get_column_letter(c)}{r}"
                self._cell_rects.append((x0, y0, x1, y1, r, c, coord, txt))

                if txt:
                    horiz = (cell.alignment.horizontal if cell.alignment else None) or "left"
                    box_w = max(12, x1 - x0 - 8)
                    if horiz == "center":
                        tx, anchor = (x0 + x1) / 2, "center"
                    elif horiz == "right":
                        tx, anchor = x1 - 5, "e"
                    else:
                        tx, anchor = x0 + 5, "w"
                    # Allow left-aligned unmerged text to spill across empty adjacent cells like Excel
                    avail_w = box_w
                    if horiz == "left" and (r, c) not in merged_origins:
                        cc = c + 1
                        while cc <= max_col and (r, cc) not in merged_covered and ws.cell(r, cc).value in (None, ""):
                            avail_w += col_widths[cc - 1]
                            cc += 1
                    display = txt
                    approx_chars = max(3, int(avail_w / 6.2))
                    if len(display) > approx_chars and (r, c) not in merged_origins:
                        display = display[: approx_chars - 1] + "…"
                    self.canvas.create_text(
                        tx, (y0 + y1) / 2,
                        text=display,
                        font=font(fsize, is_bold),
                        fill=fg,
                        anchor=anchor,
                    )

        self.canvas.configure(scrollregion=(0, 0, total_w + 12, total_h + 12))
        self.canvas.xview_moveto(0.0)
        self.canvas.yview_moveto(0.0)

    def _on_canvas_click(self, e):
        cx = self.canvas.canvasx(e.x)
        cy = self.canvas.canvasy(e.y)
        for x0, y0, x1, y1, _r, _c, coord, txt in self._cell_rects:
            if x0 <= cx <= x1 and y0 <= cy <= y1:
                if self._sel_box_id is not None:
                    self.canvas.delete(self._sel_box_id)
                self._sel_box_id = self.canvas.create_rectangle(
                    x0, y0, x1, y1, outline=C["primary"], width=2
                )
                self.cell_coord_pill.set(coord, "none")
                self.cell_val_lbl.configure(
                    text=txt if txt else "(empty cell)",
                    fg=C["text"] if txt else C["muted"],
                )
                break

    def _on_wheel(self, e):
        if getattr(e, "num", 0) == 4:
            d = -1
        elif getattr(e, "num", 0) == 5:
            d = 1
        else:
            d = -1 if e.delta > 0 else 1
        self.canvas.yview_scroll(d * 3, "units")

    def _on_hwheel(self, e):
        if getattr(e, "num", 0) == 4:
            d = -1
        elif getattr(e, "num", 0) == 5:
            d = 1
        else:
            d = -1 if e.delta > 0 else 1
        self.canvas.xview_scroll(d * 3, "units")
