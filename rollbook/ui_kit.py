"""Flat, modern theme + a small widget kit for the Tkinter UI (no extra dependencies)."""

from __future__ import annotations

import tkinter as tk
import calendar as calendar_module
from datetime import date, datetime, timedelta
from tkinter import font as tkfont
from tkinter import ttk
from typing import Callable, Dict, List, Optional

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
YEAR_LEVEL_CHOICES = [""] + [
    "College · Year 1", "College · Year 2", "College · Year 3",
    "College · Year 4", "College · Year 5",
    "Senior High · Grade 11", "Senior High · Grade 12",
    "Junior High · Grade 7", "Junior High · Grade 8", "Junior High · Grade 9",
    "Junior High · Grade 10",
    "Elementary · Grade 1", "Elementary · Grade 2", "Elementary · Grade 3",
    "Elementary · Grade 4", "Elementary · Grade 5", "Elementary · Grade 6",
]
START_TIME_CHOICES = [""] + [
    (datetime(2000, 1, 1, 6) + timedelta(minutes=minutes)).strftime("%I:%M %p")
    for minutes in range(0, 16 * 60 + 1, 15)
]
END_TIME_CHOICES = [""] + [
    (datetime(2000, 1, 1, 6) + timedelta(minutes=minutes)).strftime("%I:%M %p")
    for minutes in range(0, 17 * 60 + 1, 15)
]
TIME_CHOICES = END_TIME_CHOICES

C = {
    "bg": "#F5F7FB",
    "surface": "#FFFFFF",
    "border": "#E5E9F2",
    "border_strong": "#D5DBE7",
    "text": "#1B2433",
    "muted": "#6B778C",
    "primary": "#4F46E5",
    "primary_hover": "#4338CA",
    "primary_soft": "#EEF0FF",
    "side": "#101828",
    "side_hover": "#1B2536",
    "side_active": "#1F2A44",
    "side_text": "#B8C2D3",
    "danger": "#DC2626",
    "field": "#F1F4F9",
    "row_hover": "#F1F4FA",
    "row_flagged": "#FFFBEB",
    "row_flagged_hover": "#FEF3C7",
}
_LIGHT = dict(C)
_DARK = {
    "bg": "#111722", "surface": "#192231", "border": "#293548",
    "border_strong": "#39475D", "text": "#E7ECF4", "muted": "#A4B0C2",
    "primary": "#818CF8", "primary_hover": "#6D79EC", "primary_soft": "#30375A",
    "side": "#0B111B", "side_hover": "#172131", "side_active": "#222D43",
    "side_text": "#C0CAD9", "danger": "#F87171", "field": "#202B3B",
    "row_hover": "#222D3F", "row_flagged": "#282315", "row_flagged_hover": "#332C1A",
}
IS_DARK = False

# tone -> (background, foreground)
TONES = {
    "ok": ("#DCFCE7", "#166534"),
    "mid": ("#FEF3C7", "#92400E"),
    "risk": ("#FEE2E2", "#991B1B"),
    "none": ("#EEF1F6", "#6B778C"),
}
METER = {"ok": "#22C55E", "mid": "#F59E0B", "risk": "#EF4444", "none": "#CBD2E0", "primary": "#6366F1"}

_FAMILY = "TkDefaultFont"


def font(size: int = 10, bold: bool = False):
    return (_FAMILY, size, "bold" if bold else "normal")


def blend_hex(c1: str, c2: str, t: float) -> str:
    """Linearly interpolate between two #RRGGBB hex colors for t in [0, 1]."""
    t = max(0.0, min(1.0, float(t)))
    h1, h2 = c1.lstrip("#"), c2.lstrip("#")
    if len(h1) != 6 or len(h2) != 6:
        return c2 if t >= 0.5 else c1
    r1, g1, b1 = int(h1[0:2], 16), int(h1[2:4], 16), int(h1[4:6], 16)
    r2, g2, b2 = int(h2[0:2], 16), int(h2[2:4], 16), int(h2[4:6], 16)
    r = round(r1 + (r2 - r1) * t)
    g = round(g1 + (g2 - g1) * t)
    b = round(b1 + (b2 - b1) * t)
    return f"#{r:02X}{g:02X}{b:02X}"


def apply_theme(root: tk.Tk, dark: bool = False) -> None:
    global _FAMILY, IS_DARK, TONES, METER, _BTN
    IS_DARK = bool(dark)
    C.clear()
    C.update(_DARK if IS_DARK else _LIGHT)
    if IS_DARK:
        TONES.clear()
        TONES.update({"ok": ("#183A30", "#86EFAC"), "mid": ("#40351C", "#FCD34D"),
                      "risk": ("#43262C", "#FDA4AF"), "none": (C["field"], C["muted"])})
        METER.clear()
        METER.update({"ok": "#4ADE80", "mid": "#FBBF24", "risk": "#FB7185", "none": C["border_strong"], "primary": C["primary"]})
    else:
        TONES.clear()
        TONES.update({"ok": ("#DCFCE7", "#166534"), "mid": ("#FEF3C7", "#92400E"),
                      "risk": ("#FEE2E2", "#991B1B"), "none": ("#EEF1F6", "#6B778C")})
        METER.clear()
        METER.update({"ok": "#22C55E", "mid": "#F59E0B", "risk": "#EF4444", "none": "#CBD2E0", "primary": "#6366F1"})
    avail = set(tkfont.families(root))
    for fam in ("Segoe UI Variable Text", "Segoe UI", "SF Pro Text", "Helvetica Neue",
                "Inter", "Noto Sans", "DejaVu Sans"):
        if fam in avail:
            _FAMILY = fam
            break
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        try:
            tkfont.nametofont(name).configure(family=_FAMILY, size=10)
        except tk.TclError:
            pass

    root.configure(bg=C["bg"])
    root.option_add("*TCombobox*Listbox.font", font(10))
    root.option_add("*TCombobox*Listbox.background", C["surface"])
    root.option_add("*TCombobox*Listbox.foreground", C["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", C["primary"])
    root.option_add("*TCombobox*Listbox.selectForeground", "white")
    root.option_add("*Menu.background", C["surface"])
    root.option_add("*Menu.foreground", C["text"])
    root.option_add("*Menu.activeBackground", C["primary"])
    root.option_add("*Menu.activeForeground", "white")

    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", font=font(10), background=C["bg"], foreground=C["text"])

    field = dict(
        fieldbackground=C["surface"], foreground=C["text"], bordercolor=C["border_strong"],
        lightcolor=C["border_strong"], darkcolor=C["border_strong"], padding=(8, 6),
        insertcolor=C["text"], relief="flat",
    )
    focus = dict(
        bordercolor=[("focus", C["primary"])],
        lightcolor=[("focus", C["primary"])],
        darkcolor=[("focus", C["primary"])],
    )
    s.configure("TEntry", **field)
    s.map("TEntry", **focus)
    s.configure("TSpinbox", arrowsize=12, **field)
    s.map("TSpinbox", **focus)
    s.configure("TCheckbutton", background=C["surface"], foreground=C["text"], font=font(10))
    s.map("TCheckbutton", background=[("active", C["surface"])], foreground=[("disabled", C["muted"])])
    s.configure("TCombobox", arrowsize=14, arrowcolor=C["muted"], background=C["surface"], **field)
    s.map(
        "TCombobox",
        fieldbackground=[("readonly", C["surface"])],
        selectbackground=[("readonly", C["surface"])],
        selectforeground=[("readonly", C["text"])],
        **focus,
    )

    s.configure("Treeview", background=C["surface"], fieldbackground=C["surface"], foreground=C["text"],
                rowheight=34, borderwidth=0, font=font(10))
    s.configure("Treeview.Heading", background=C["field"], foreground=C["muted"], font=font(9, True),
                relief="flat", padding=(6, 8), borderwidth=0)
    s.map("Treeview", background=[("selected", C["primary_soft"])], foreground=[("selected", C["text"])])
    s.map("Treeview.Heading", background=[("active", C["border"])])
    s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

    for o in ("Vertical", "Horizontal"):
        s.configure(f"{o}.TScrollbar", background=C["border_strong"], troughcolor=C["surface"],
                    bordercolor=C["surface"], lightcolor=C["border_strong"], darkcolor=C["border_strong"],
                    arrowcolor=C["surface"], relief="flat", arrowsize=10, gripcount=0)
        s.map(f"{o}.TScrollbar", background=[("active", C["muted"])])

    _BTN.clear()
    _BTN.update({
        "primary": dict(bg=C["primary"], hover=C["primary_hover"], fg="white", border=C["primary"]),
        "secondary": dict(bg=C["surface"], hover=C["field"], fg=C["text"], border=C["border_strong"]),
        "ghost": dict(bg=None, hover=C["field"], fg=C["muted"], border=None),
        "danger": dict(bg=C["surface"], hover="#43262C" if IS_DARK else "#FEF2F2", fg=C["danger"], border=C["border_strong"] if IS_DARK else "#F2C6C6"),
    })


# ------------------------------------------------------------------ widgets
def label(parent, text="", size=10, bold=False, fg=None, **kw) -> tk.Label:
    kw.setdefault("bg", parent.cget("bg"))
    kw.setdefault("anchor", "w")
    return tk.Label(parent, text=text, font=font(size, bold), fg=fg or C["text"], **kw)


class Card(tk.Frame):
    """Themed surface with a hairline border. Put children in `.body`."""

    def __init__(self, parent, padx=18, pady=16, **kw):
        super().__init__(parent, bg=C["surface"], highlightthickness=1,
                         highlightbackground=C["border"], highlightcolor=C["border"], **kw)
        self.body = tk.Frame(self, bg=C["surface"])
        self.body.pack(fill="both", expand=True, padx=padx, pady=pady)


_BTN = {
    "primary": dict(bg=C["primary"], hover=C["primary_hover"], fg="white", border=C["primary"]),
    "secondary": dict(bg=C["surface"], hover=C["field"], fg=C["text"], border=C["border_strong"]),
    "ghost": dict(bg=None, hover="#EAEEF6", fg=C["muted"], border=None),
    "danger": dict(bg=C["surface"], hover="#FEF2F2", fg=C["danger"], border="#F2C6C6"),
}


class Btn(tk.Label):
    def __init__(self, parent, text, command: Optional[Callable] = None, kind="secondary", small=False):
        k = _BTN[kind]
        base = k["bg"] or parent.cget("bg")
        border = k["border"] or base
        super().__init__(
            parent, text=text, bg=base, fg=k["fg"], font=font(9 if small else 10, True),
            padx=10 if small else 16, pady=4 if small else 7, cursor="hand2",
            highlightthickness=1, highlightbackground=border, highlightcolor=border,
        )
        self._base, self._hover, self._cmd = base, k["hover"], command
        self.bind("<Enter>", lambda _e: self.configure(bg=self._hover))
        self.bind("<Leave>", lambda _e: self.configure(bg=self._base))
        self.bind("<Button-1>", self._click)

    def _click(self, _e):
        if self._cmd:
            self._cmd()


class Toggle(tk.Label):
    """Present / Late / Absent segmented button."""

    ON = {"ok": ("#16A34A", "white"), "mid": ("#D97706", "white"), "risk": ("#DC2626", "white")}

    def __init__(self, parent, text, command: Callable, tone="ok", width: int = 8):
        super().__init__(parent, text=text, font=font(9, True), width=width, pady=5,
                         cursor="hand2", bg=C["field"], fg=C["muted"])
        self.tone, self.on, self._over = tone, False, False
        self.bind("<Enter>", lambda _e: self._set_over(True))
        self.bind("<Leave>", lambda _e: self._set_over(False))
        self.bind("<Button-1>", lambda _e: command())

    def _set_over(self, v):
        self._over = v
        self._paint()

    def set_active(self, on: bool):
        self.on = on
        self._paint()

    def _paint(self):
        if self.on:
            bg, fg = self.ON[self.tone]
        else:
            bg, fg = ((C["border"] if IS_DARK else "#E3E8F1") if self._over else C["field"]), C["muted"]
        self.configure(bg=bg, fg=fg)


class Pill(tk.Label):
    def __init__(self, parent, text="", tone="none", width=12):
        super().__init__(parent, font=font(9, True), padx=8, pady=3, width=width)
        self.set(text, tone)

    def set(self, text: str, tone: str = "none"):
        bg, fg = TONES.get(tone, TONES["none"])
        self.configure(text=text, bg=bg, fg=fg)


class Meter(tk.Canvas):
    def __init__(self, parent, width=100, height=8):
        super().__init__(parent, width=width, height=height, bg=parent.cget("bg"),
                         highlightthickness=0, bd=0)
        self._mw, self._mh = width, height
        self.set(0, "none")

    def set(self, frac: float, tone: str = "none"):
        self.delete("all")
        r = self._mh / 2
        y = self._mh / 2
        self.create_line(r, y, self._mw - r, y, width=self._mh, capstyle="round", fill=C["border"])
        if frac > 0:
            end = r + (self._mw - 2 * r) * min(frac, 1.0)
            self.create_line(r, y, max(end, r + 0.1), y, width=self._mh, capstyle="round",
                             fill=METER.get(tone, METER["none"]))


class ScrollFrame(tk.Frame):
    def __init__(self, parent, bg=None, horizontal=False, center: bool = False):
        bg = bg or C["surface"]
        super().__init__(parent, bg=bg)
        self.horizontal = horizontal
        self.center = center
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.vsb.set)
        if horizontal:
            self.hsb = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
            self.canvas.configure(xscrollcommand=self.hsb.set)
            self.vsb.pack(side="right", fill="y")
            self.hsb.pack(side="bottom", fill="x")
            self.canvas.pack(side="left", fill="both", expand=True)
        else:
            self.vsb.pack(side="right", fill="y")
            self.canvas.pack(side="left", fill="both", expand=True)
        self.inner.bind("<Configure>", lambda _e: self._sync_scroll_layout())
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        if center:
            self.canvas.bind("<ButtonPress-1>", lambda e: self.canvas.scan_mark(e.x, e.y))
            self.canvas.bind("<B1-Motion>", lambda e: self.canvas.scan_dragto(e.x, e.y, gain=1))
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind_all(seq, self._on_wheel, add="+")

    def _inside(self, e) -> bool:
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except (KeyError, tk.TclError):
            return False
        while w is not None:
            if w is self:
                return True
            w = w.master
        return False

    def _on_wheel(self, e):
        if not self._inside(e):
            return
        if getattr(e, "num", 0) == 4:
            d = -1
        elif getattr(e, "num", 0) == 5:
            d = 1
        else:
            d = -1 if e.delta > 0 else 1
        shift = bool(getattr(e, "state", 0) & 0x1)
        can_v = self.inner.winfo_reqheight() > self.canvas.winfo_height()
        can_h = self.horizontal and self.inner.winfo_reqwidth() > self.canvas.winfo_width()
        if (shift and can_h) or (can_h and not can_v):
            self.canvas.xview_scroll(d * 2, "units")
        elif can_v:
            self.canvas.yview_scroll(d * 2, "units")

    def _sync_scroll_layout(self):
        if not self.canvas.winfo_exists():
            return
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        iw = max(1, self.inner.winfo_reqwidth())
        ih = max(1, self.inner.winfo_reqheight())
        if self.center:
            x = max(0, (cw - iw) // 2)
            y = max(0, (ch - ih) // 2)
            self.canvas.coords(self._win, x, y)
            self.canvas.configure(scrollregion=(0, 0, max(cw, iw), max(ch, ih)))
        else:
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        if not self.center:
            width = max(event.width, self.inner.winfo_reqwidth()) if self.horizontal else event.width
            self.canvas.itemconfigure(self._win, width=width)
        self._sync_scroll_layout()


# ------------------------------------------------------------------ modal form
class _DayChip(tk.Label):
    def __init__(self, parent, day: str, var: tk.BooleanVar):
        super().__init__(parent, text=day, font=font(9, True), width=5, pady=6, cursor="hand2")
        self.var = var
        self.bind("<Button-1>", lambda _e: (self.var.set(not self.var.get()), self._paint()))
        self._paint()

    def _paint(self):
        if self.var.get():
            self.configure(bg=C["primary"], fg="white")
        else:
            self.configure(bg=C["field"], fg=C["muted"])


def _to_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (date, datetime)):
        return v.strftime("%Y-%m-%d")
    return str(v)


class FormDialog(tk.Toplevel):
    """
    One modal with every field of a record together.

    Field spec keys: key, label, kind ('text'|'date'|'days'), value, required, hint, group.
    Consecutive fields sharing the same `group` are laid out side by side.
    """

    def __init__(self, parent, title: str, fields: List[dict], subtitle: str = "",
                 submit: str = "Save", validate: Optional[Callable[[dict], Optional[str]]] = None):
        super().__init__(parent)
        self.withdraw()
        self.configure(bg=C["surface"])
        self.title(title)
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.result: Optional[dict] = None
        self._fields, self._validate = fields, validate
        self._vars: Dict[str, object] = {}
        self._meeting_rows = []
        self._first: Optional[tk.Widget] = None

        body = tk.Frame(self, bg=C["surface"])
        body.pack(fill="both", expand=True, padx=28, pady=(24, 8))
        label(body, title, 15, True).pack(anchor="w")
        if subtitle:
            label(body, subtitle, 9, fg=C["muted"], wraplength=440, justify="left").pack(anchor="w", pady=(3, 0))

        form = tk.Frame(body, bg=C["surface"])
        form.pack(fill="x", pady=(16, 0))
        groups: List[List[dict]] = []
        last = object()
        for f in fields:
            g = f.get("group")
            if g is not None and g == last:
                groups[-1].append(f)
            else:
                groups.append([f])
            last = g
        for items in groups:
            row = tk.Frame(form, bg=C["surface"])
            row.pack(fill="x", pady=(0, 14))
            for n, f in enumerate(items):
                row.columnconfigure(n, weight=1, uniform="cols")
                cell = tk.Frame(row, bg=C["surface"])
                cell.grid(row=0, column=n, sticky="new", padx=(0 if n == 0 else 14, 0))
                self._add_field(cell, f)

        self.error = label(body, "", 9, fg=C["danger"], wraplength=440, justify="left")
        self.error.pack(anchor="w", pady=(0, 6))

        footer = tk.Frame(self, bg=C["bg"])
        footer.pack(fill="x")
        bar = tk.Frame(footer, bg=C["bg"])
        bar.pack(fill="x", padx=28, pady=14)
        Btn(bar, submit, self._submit, "primary").pack(side="right")
        Btn(bar, "Cancel", self.destroy, "secondary").pack(side="right", padx=(0, 8))

        self.bind("<Return>", lambda _e: self._submit())
        self.bind("<Escape>", lambda _e: self.destroy())
        self.protocol("WM_DELETE_WINDOW", self.destroy)

    def _add_field(self, parent, f: dict):
        key = f["key"]
        kind = f.get("kind", "text")
        star = "  *" if f.get("required") else ""
        label(parent, f["label"] + star, 9, True, fg=C["muted"]).pack(anchor="w", pady=(0, 5))
        if kind == "date":
            var = tk.StringVar(value=_to_text(f.get("value")))
            wrap = tk.Frame(parent, bg=C["surface"])
            wrap.pack(fill="x")
            entry = ttk.Entry(wrap, textvariable=var, width=f.get("width", 20))
            entry.pack(side="left", fill="x", expand=True)
            Btn(wrap, "Calendar", lambda v=var: self._open_calendar(v), "secondary", small=True).pack(side="left", padx=(6, 0))
            self._vars[key] = var
            if self._first is None:
                self._first = entry
        elif kind == "optional_date":
            value = _to_text(f.get("value"))
            enabled = tk.BooleanVar(value=bool(value))
            var = tk.StringVar(value=value)
            check = ttk.Checkbutton(parent, text="Add an end date for a multi-day break", variable=enabled)
            check.pack(anchor="w")
            wrap = tk.Frame(parent, bg=C["surface"])
            entry = ttk.Entry(wrap, textvariable=var, width=f.get("width", 20))
            entry.pack(side="left", fill="x", expand=True)
            Btn(wrap, "Calendar", lambda v=var: self._open_calendar(v), "secondary", small=True).pack(side="left", padx=(6, 0))

            def toggle_end_date(*_args):
                if enabled.get():
                    wrap.pack(fill="x", pady=(5, 0))
                else:
                    wrap.pack_forget()

            enabled.trace_add("write", toggle_end_date)
            if enabled.get():
                wrap.pack(fill="x", pady=(5, 0))
            self._vars[key] = (var, enabled)
        elif kind == "days":
            vars_ = {d: tk.BooleanVar(value=d in (f.get("value") or [])) for d in DAYS}
            wrap = tk.Frame(parent, bg=C["surface"])
            wrap.pack(anchor="w")
            for d in DAYS:
                _DayChip(wrap, d, vars_[d]).pack(side="left", padx=(0, 6))
            self._vars[key] = vars_
        elif kind == "meetings":
            host = tk.Frame(parent, bg=C["surface"])
            host.pack(fill="x")
            headings = tk.Frame(host, bg=C["surface"])
            headings.pack(fill="x", pady=(0, 4))
            for title, width in (("Day", 9), ("Start time", 14), ("End time", 14)):
                label(headings, title, 8, fg=C["muted"], width=width).pack(side="left", padx=(0, 4))
            self._meeting_rows = []
            for meeting in (f.get("value") or [{"day": "Mon"}]):
                self._add_meeting_row(host, meeting)
            Btn(parent, "+ Add meeting time", lambda: self._add_meeting_row(host, {}), "ghost", small=True).pack(anchor="w", pady=(6, 0))
        elif kind == "multiline":
            text = tk.Text(parent, height=f.get("height", 7), width=f.get("width", 44),
                           wrap="word", font=font(10), bg=C["surface"], fg=C["text"],
                           relief="flat", highlightthickness=1,
                           highlightbackground=C["border_strong"], highlightcolor=C["primary"],
                           padx=8, pady=7)
            text.pack(fill="x")
            if f.get("value"):
                text.insert("1.0", f["value"])
            self._vars[key] = text
            if self._first is None:
                self._first = text
        elif kind == "time":
            value = _to_text(f.get("value"))
            choices = TIME_CHOICES
            var = tk.StringVar(value=value)
            field = ttk.Combobox(parent, textvariable=var, values=choices, state="readonly", width=12)
            field.pack(anchor="w")
            self._vars[key] = var
            if self._first is None:
                self._first = field
        elif kind == "choice":
            choices = f.get("choices", [])
            value = _to_text(f.get("value"))
            if value and value not in choices:
                choices = [value] + list(choices)
            var = tk.StringVar(value=value)
            field = ttk.Combobox(parent, textvariable=var, values=choices, state="readonly",
                                 width=f.get("width", 28))
            field.pack(fill="x")
            self._vars[key] = var
            if self._first is None:
                self._first = field
        else:
            var = tk.StringVar(value=_to_text(f.get("value")))
            e = ttk.Entry(parent, textvariable=var, width=f.get("width", 26))
            e.pack(fill="x")
            self._vars[key] = var
            if self._first is None:
                self._first = e
        hint = f.get("hint") or ("YYYY-MM-DD" if kind == "date" else "")
        if hint:
            label(parent, hint, 8, fg="#98A2B3").pack(anchor="w", pady=(3, 0))

    def _open_calendar(self, var):
        try:
            selected = datetime.strptime(var.get().strip(), "%Y-%m-%d").date()
        except ValueError:
            selected = date.today()
        month_state = [selected.year, selected.month]
        pop = tk.Toplevel(self)
        pop.title("Choose date")
        pop.configure(bg=C["surface"])
        pop.transient(self)
        pop.resizable(False, False)
        head = tk.Frame(pop, bg=C["surface"])
        head.pack(fill="x", padx=14, pady=(12, 8))
        Btn(head, "‹", lambda: move_month(-1), "ghost", small=True).pack(side="left")
        month_title = label(head, "", 10, True, anchor="center")
        month_title.pack(side="left", fill="x", expand=True)
        Btn(head, "›", lambda: move_month(1), "ghost", small=True).pack(side="right")
        days_host = tk.Frame(pop, bg=C["surface"])
        days_host.pack(padx=12, pady=(0, 12))

        def move_month(delta):
            month_state[1] += delta
            if month_state[1] < 1:
                month_state[1], month_state[0] = 12, month_state[0] - 1
            elif month_state[1] > 12:
                month_state[1], month_state[0] = 1, month_state[0] + 1
            render_days()

        for col, day_name in enumerate(("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")):
            label(days_host, day_name, 8, True, fg=C["muted"], anchor="center", width=4).grid(row=0, column=col, padx=1, pady=(0, 4))

        def render_days():
            year, month = month_state
            month_title.configure(text=f"{calendar_module.month_name[month]} {year}")
            for child in days_host.grid_slaves():
                if int(child.grid_info().get("row", 0)) > 0:
                    child.destroy()
            weeks = calendar_module.Calendar(firstweekday=0).monthdatescalendar(year, month)
            for week_idx, week in enumerate(weeks, start=1):
                for col, day_date in enumerate(week):
                    is_selected = day_date == selected
                    is_today = day_date == date.today()
                    bg = C["primary"] if is_selected else (C["primary_soft"] if is_today else C["surface"])
                    fg = "white" if is_selected else (C["muted"] if day_date.month != month else C["text"])
                    tk.Button(
                        days_host, text=str(day_date.day), command=lambda d=day_date: choose_date(d),
                        font=font(9, is_selected or is_today), width=3, padx=2, pady=4,
                        relief="flat", bd=0, bg=bg, fg=fg, activebackground=C["primary_soft"],
                        activeforeground=C["text"], cursor="hand2",
                    ).grid(row=week_idx, column=col, padx=1, pady=1)

        def choose_date(day_date):
            var.set(day_date.isoformat())
            pop.destroy()

        pop.bind("<Escape>", lambda _e: pop.destroy())
        pop.update_idletasks()
        x = self.winfo_rootx() + 30
        y = self.winfo_rooty() + 40
        pop.geometry(f"+{max(0, x)}+{max(0, y)}")
        render_days()
        pop.grab_set()

    def _fail(self, msg: str):
        self.error.configure(text=msg)

    def _submit(self):
        out: dict = {}
        for f in self._fields:
            key, kind, name = f["key"], f.get("kind", "text"), f["label"]
            if kind == "days":
                picked = [d for d in DAYS if self._vars[key][d].get()]
                if f.get("required") and not picked:
                    return self._fail(f"Pick at least one day for “{name}”.")
                out[key] = picked
                continue
            if kind == "meetings":
                meetings = []
                for day_var, start_var, end_var, _row in self._meeting_rows:
                    day, start, end = day_var.get().strip(), start_var.get().strip(), end_var.get().strip()
                    if day:
                        if bool(start) != bool(end):
                            return self._fail("Enter both a start and end time for each meeting, or leave both blank.")
                        if start and end:
                            try:
                                start_at = datetime.strptime(start, "%I:%M %p")
                                end_at = datetime.strptime(end, "%I:%M %p")
                                if end_at <= start_at:
                                    return self._fail(f"The end time must be after the start time for {day}.")
                            except ValueError:
                                pass  # Preserve older saved time formats while they are being edited.
                        meetings.append({"day": day, "start_time": start, "end_time": end})
                if f.get("required") and not meetings:
                    return self._fail("Add at least one weekly meeting.")
                out[key] = meetings
                continue
            if kind == "multiline":
                raw = self._vars[key].get("1.0", "end-1c")
                lines = [line.strip() for line in raw.splitlines() if line.strip()]
                if f.get("required") and not lines:
                    return self._fail(f"Enter at least one name for “{name}”.")
                out[key] = lines
                continue
            if kind == "optional_date":
                var, enabled = self._vars[key]
                raw = var.get().strip()
                if not enabled.get():
                    out[key] = None
                    continue
                if not raw:
                    return self._fail("Choose an end date for the multi-day break.")
                try:
                    out[key] = datetime.strptime(raw, "%Y-%m-%d").date()
                except ValueError:
                    return self._fail("The end date must be a date like 2025-09-02.")
                continue
            if kind == "time":
                value = self._vars[key].get().strip()
                if f.get("required") and not value:
                    return self._fail(f"Choose a time for “{name}”.")
                out[key] = value
                continue
            if kind == "choice":
                value = self._vars[key].get().strip()
                if f.get("required") and not value:
                    return self._fail(f"Choose a value for “{name}”.")
                out[key] = value
                continue
            raw = self._vars[key].get().strip()
            if not raw:
                if f.get("required"):
                    return self._fail(f"“{name}” is required.")
                out[key] = None if kind == "date" else ""
                continue
            if kind == "date":
                try:
                    out[key] = datetime.strptime(raw, "%Y-%m-%d").date()
                except ValueError:
                    return self._fail(f"“{name}” must be a date like 2025-09-02.")
            else:
                out[key] = raw
        if self._validate:
            problem = self._validate(out)
            if problem:
                return self._fail(problem)
        self.result = out
        self.destroy()

    def show(self) -> Optional[dict]:
        self.update_idletasks()
        p = self.master.winfo_toplevel()
        x = p.winfo_rootx() + (p.winfo_width() - self.winfo_reqwidth()) // 2
        y = p.winfo_rooty() + (p.winfo_height() - self.winfo_reqheight()) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.deiconify()
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass
        if self._first is not None:
            self._first.focus_set()
        self.wait_window(self)
        return self.result

    def _add_meeting_row(self, host, meeting):
        row = tk.Frame(host, bg=C["surface"])
        row.pack(fill="x", pady=(0, 5))
        day = tk.StringVar(value=meeting.get("day", "Mon"))
        start_value = meeting.get("start_time", "")
        end_value = meeting.get("end_time", "")
        start = tk.StringVar(value=start_value)
        end = tk.StringVar(value=end_value)
        ttk.Combobox(row, textvariable=day, values=DAYS, state="readonly", width=6).pack(side="left", padx=(0, 6))
        start_box = ttk.Combobox(row, textvariable=start, values=START_TIME_CHOICES, state="readonly", width=10)
        start_box.pack(side="left", padx=(0, 5))
        end_box = ttk.Combobox(row, textvariable=end, values=END_TIME_CHOICES, state="readonly", width=10)
        end_box.pack(side="left", padx=(0, 5))

        def suggest_end(_event=None):
            if not start.get():
                return
            try:
                suggested = (datetime.strptime(start.get(), "%I:%M %p") + timedelta(hours=1)).strftime("%I:%M %p")
            except ValueError:
                return
            if suggested in END_TIME_CHOICES:
                end.set(suggested)

        start_box.bind("<<ComboboxSelected>>", suggest_end)
        remove = Btn(row, "×", lambda: self._remove_meeting_row(row), "ghost", small=True)
        remove.pack(side="left")
        self._meeting_rows.append((day, start, end, row))

    def _remove_meeting_row(self, row):
        self._meeting_rows = [item for item in self._meeting_rows if item[3] is not row]
        row.destroy()


def ask_form(parent, title: str, fields: List[dict], **kw) -> Optional[dict]:
    return FormDialog(parent, title, fields, **kw).show()
