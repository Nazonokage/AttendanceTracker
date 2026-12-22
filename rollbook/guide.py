"""Interactive F1 User Guide dialog for Rollbook."""

from __future__ import annotations

import tkinter as tk
from typing import Dict, List, Optional, Tuple

from .ui_kit import Btn, Card, Pill, ScrollFrame, C, TONES, font, label

# (topic_key, sidebar_title, badge_or_icon, subtitle, sections)
# Each section: (heading, [(kind, text), ...]) where kind in ("p", "bullet", "tip", "code")
GUIDE_TOPICS: List[Tuple[str, str, str, str, List[Tuple[str, List[Tuple[str, str]]]]]] = [
    (
        "quickstart",
        "Quick Start",
        "★",
        "Get a class set up and ready in a few minutes",
        [
            (
                "Recommended workflow",
                [
                    ("bullet", "1. Settings — Set Program, Instructor, Semester, Classes start date, and your Terms with end dates. Click Apply settings."),
                    ("bullet", "2. Class list — Create each Subject with one weekly meeting row per class time, then add students manually or import a .txt list."),
                    ("bullet", "3. Holidays — Add school breaks or suspended class dates, then click Apply & regenerate schedules."),
                    ("bullet", "4. Attendance — Pick a session and mark students Present or Absent."),
                    ("bullet", "5. Seating — Arrange seats manually or click Randomize seats (pin any seats you want to keep fixed)."),
                    ("bullet", "6. Overview & Export — Review class averages, spot At Risk students, and click Export Excel."),
                ],
            ),
            (
                "Auto-save & files",
                [
                    ("p", "Every change you make (marks, rosters, seating, settings) is automatically saved to rollbook.db in the app folder."),
                    ("tip", "Use File → Save JSON As… to keep portable backups per semester or share a class file."),
                ],
            ),
        ],
    ),
    (
        "attendance",
        "Attendance",
        "✓",
        "Mark daily roll and watch semester standing update live",
        [
            (
                "Taking attendance",
                [
                    ("bullet", "Use the global Class picker in the top-right header to switch subjects anytime."),
                    ("bullet", "Rollbook automatically selects today's session (or nearest upcoming date) on load. Use ◀, ▶, the Session dropdown, or Today to move manually or snap back to today."),
                    ("bullet", "Choose the session's term from the Term dropdown beside the Session picker. The list follows your configured Terms; the date-based term can be changed for a session."),
                    ("bullet", "The subject's class time schedule appears below the Session picker."),
                    ("bullet", "Click Present (1), Late (0.5), or Absent (0) for each student. Click the active button again to clear it back to blank."),
                    ("bullet", "Use Mark all present for quick entry, then tap Absent only for missing students."),
                    ("bullet", "Recitation picker draws only from students marked Present in the selected class and session. It avoids repeats until you reset the round."),
                ],
            ),
            (
                "How 'held' sessions work",
                [
                    ("p", "A scheduled meeting counts as held once at least one student has a Present or Absent mark for that date."),
                    ("tip", "Blank marks in a held session count as 0 toward attendance until marked. Future unheld sessions do not penalize students."),
                ],
            ),
        ],
    ),
    (
        "seating",
        "Seating Randomizer",
        "▦",
        "Randomize, pin, swap, and arrange classroom seats",
        [
            (
                "Randomizing seats",
                [
                    ("bullet", "Randomize seats — Shuffles all unpinned students randomly across the grid. Any seats you pinned stay right where they are."),
                    ("bullet", "Shuffle unseated — Keeps everyone already seated in place and randomly assigns only unseated students into open seats."),
                    ("bullet", "Auto-fill — Places unseated students in roster order into empty seats."),
                    ("bullet", "Clear — Clears unpinned seats (or clears all seats if none are pinned, with confirmation)."),
                ],
            ),
            (
                "Pinning, manual picks & swapping",
                [
                    ("bullet", "Pin a seat — Click Pin on any occupied seat card to lock that student in place so Randomize seats will not move them."),
                    ("bullet", "Manual assignment — Use any seat's dropdown to pick a student (moving them automatically if seated elsewhere), or click × to unassign."),
                    ("bullet", "Quick place — Click an Unseated student in the right Roster panel, then click any empty seat (or double-click to auto-place)."),
                    ("bullet", "Swap seats — Click Swap seats, click the first seat, then click the second seat to trade places (Esc cancels)."),
                ],
            ),
            (
                "Layout, search & history",
                [
                    ("bullet", "Seating layout — The default is 5 rows × 6 seats. Click Adjust layout to customize rows and aisle groups; use Reset to default to return to 5 × 6. Layouts save per subject and assignments are kept where possible."),
                    ("bullet", "Flip view — Flips FRONT OF CLASS between top and bottom to match your view from the podium or back of the room."),
                    ("bullet", "Find & History Log — Type in Find to highlight a student's seat, or open the History Log tab to review past randomizations and swaps."),
                ],
            ),
        ],
    ),
    (
        "overview",
        "Overview & Grades",
        "◐",
        "Term breakdowns, status bands, and attendance grade math",
        [
            (
                "Formulas used across Rollbook",
                [
                    ("code", "Term %           = earned_in_term / sessions_held_in_term   (Present=1, Late=0.5, Absent=0)\nSemester %       = total_earned / total_sessions_held\nAttendance Grade = Semester % × attendance_weight (default 0.10)"),
                    ("p", "A session defaults to the first Term whose 'Ends on' date is on or after its date. Choose another configured Term from the Attendance page's Term dropdown. Add or remove Terms in Settings to match your school's term count."),
                ],
            ),
            (
                "Status bands",
                [
                    ("bullet", "Excellent (green) — Semester % ≥ Excellent threshold (default 90%)."),
                    ("bullet", "Satisfactory (amber) — Semester % ≥ Satisfactory threshold (default 60%)."),
                    ("bullet", "At Risk (red) — Below Satisfactory threshold; rows highlight in red on Overview."),
                    ("bullet", "When multiple subjects are configured, drag the divider between the two Overview tables to adjust their heights."),
                ],
            ),
        ],
    ),
    (
        "classlist",
        "Class List",
        "≡",
        "Manage subjects, meeting schedules, and student rosters",
        [
            (
                "Subjects & meeting days",
                [
                    ("bullet", "Click + New subject to create a class with its name, a year-level dropdown (Elementary Grades 1–6, Junior High Grades 7–10, Senior High Grades 11–12, or College Years 1–5), an optional section, and one or more weekly meeting rows. Choosing a start time suggests an end time one hour later; you can change the end time."),
                    ("bullet", "Delete a class subject anytime with Delete class in the top header, Delete subject in Class list, or pressing Delete on a selected subject."),
                    ("bullet", "Double-click any subject or student row to edit it in place. Subjects and students automatically record the date they were added."),
                    ("tip", "Editing meeting days or times regenerates sessions while preserving existing attendance marks on matching dates. Attendance is tracked by date, so two meetings on the same weekday share one session."),
                ],
            ),
            (
                "Adding & importing students",
                [
                    ("bullet", "Click + Add student to enter a name and optional student ID."),
                    ("bullet", "Click Paste names to paste a column of names. Each nonblank line becomes its own student, and you can edit each student's name or ID later."),
                    ("bullet", "Click Import names from .txt… to load a plain text file with one student name per line."),
                ],
            ),
        ],
    ),
    (
        "holidays",
        "Holidays",
        "★",
        "Skip holidays, breaks, and class suspensions automatically",
        [
            (
                "Managing no-class dates",
                [
                    ("bullet", "Click + Add no-class date to choose one date. Turn on Add an end date for a multi-day break."),
                    ("bullet", "Use the Calendar button beside date fields to pick a day, or type a date as YYYY-MM-DD."),
                    ("bullet", "After adding, editing, or removing dates, click Apply & regenerate schedules."),
                    ("tip", "Skipped dates shift later sessions forward without erasing marks already recorded on other dates."),
                ],
            ),
        ],
    ),
    (
        "settings",
        "Settings & Export",
        "⚙",
        "Configure terms, grading rules, and Excel workbook export",
        [
            (
                "Terms & thresholds",
                [
                    ("bullet", "Edit Program, Instructor, Semester, and Classes start date on the left card."),
                    ("bullet", "Use the Dark appearance switch in the left sidebar from any screen, or toggle it in General here. Your choice is saved with this project."),
                    ("bullet", "Thresholds are decimals between 0 and 1 (for example, 0.90 = 90%, 0.10 = 10% weight)."),
                    ("bullet", "Add, edit, or remove Terms on the right, then click Apply settings to save and rebuild schedules."),
                ],
            ),
            (
                "Excel preview & export",
                [
                    ("bullet", "Click Preview Excel in the top bar (or File → Preview Excel…) to inspect every generated sheet (Overview, Settings, No-Class Dates, and each Subject) before saving."),
                    ("bullet", "Click Export Excel in the top bar (or inside the preview window) to save the formatted .xlsx workbook."),
                ],
            ),
        ],
    ),
    (
        "shortcuts",
        "Shortcuts",
        "⌘",
        "Keyboard and mouse shortcuts to move faster",
        [
            (
                "Global & navigation",
                [
                    ("bullet", "F1 — Open this User Guide to the section matching your current page (press F1 or Esc again to close)."),
                    ("bullet", "Enter — Submit and save inside any add/edit modal form."),
                    ("bullet", "Esc — Cancel and close dialogs or exit Swap mode in Seating."),
                ],
            ),
            (
                "Tables & grids",
                [
                    ("bullet", "Double-click — Edit the selected Subject, Student, Holiday, or Term row; or auto-place an Unseated student in Seating."),
                    ("bullet", "Click active Present/Absent button — Clears the mark back to blank."),
                    ("bullet", "Mouse wheel — Scrolls rosters, seating grids, and guide pages smoothly."),
                ],
            ),
        ],
    ),
]


class GuideDialog(tk.Toplevel):
    """Non-blocking themed User Guide window with context-sensitive topic selection."""

    def __init__(self, parent: tk.Misc, initial_topic: str = "quickstart"):
        super().__init__(parent)
        self.withdraw()
        self.title("Rollbook User Guide  ·  F1")
        self.configure(bg=C["bg"])
        self.transient(parent.winfo_toplevel())
        self.geometry("880x600")
        self.minsize(720, 480)

        self._nav_widgets: Dict[str, dict] = {}
        self._topic_map = {t[0]: t for t in GUIDE_TOPICS}
        self.current_topic = initial_topic if initial_topic in self._topic_map else "quickstart"

        self._build_ui()
        self.select_topic(self.current_topic)

        self.bind("<Escape>", self._close_break)
        self.bind("<F1>", self._close_break)
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        self.update_idletasks()
        p = parent.winfo_toplevel()
        x = p.winfo_rootx() + max(20, (p.winfo_width() - 880) // 2)
        y = p.winfo_rooty() + max(20, (p.winfo_height() - 600) // 2)
        self.geometry(f"880x600+{max(x, 0)}+{max(y, 0)}")
        self.deiconify()
        self.focus_set()

    def _close_break(self, _e=None):
        self.destroy()
        return "break"

    def _build_ui(self):
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        # Left topic rail
        rail = tk.Frame(self, bg=C["side"], width=220)
        rail.grid(row=0, column=0, sticky="ns")
        rail.pack_propagate(False)

        head = tk.Frame(rail, bg=C["side"])
        head.pack(fill="x", padx=20, pady=(22, 16))
        label(head, "User Guide", 16, True, fg="white").pack(anchor="w")
        label(head, "Press F1 anytime for help", 9, fg=C["side_text"]).pack(anchor="w", pady=(2, 0))

        for key, title, icon, _sub, _secs in GUIDE_TOPICS:
            row = tk.Frame(rail, bg=C["side"], cursor="hand2")
            row.pack(fill="x", padx=10, pady=1)
            bar = tk.Frame(row, bg=C["side"], width=3)
            bar.pack(side="left", fill="y")
            ic = label(row, icon, 10, fg=C["side_text"], width=3, anchor="center", cursor="hand2")
            ic.pack(side="left", pady=9)
            tx = label(row, title, 10, True, fg=C["side_text"], cursor="hand2")
            tx.pack(side="left", fill="x", expand=True)
            for w in (row, bar, ic, tx):
                w.bind("<Button-1>", lambda _e, k=key: self.select_topic(k))
                w.bind("<Enter>", lambda _e, k=key: self._paint_nav(hover=k))
                w.bind("<Leave>", lambda _e: self._paint_nav())
            self._nav_widgets[key] = dict(row=row, bar=bar, ic=ic, tx=tx)

        foot_rail = tk.Frame(rail, bg=C["side"])
        foot_rail.pack(side="bottom", fill="x", padx=20, pady=18)
        tk.Frame(rail, bg="#233047", height=1).pack(side="bottom", fill="x", padx=20)
        label(foot_rail, "Esc or F1 to close", 9, fg=C["side_text"]).pack(anchor="w")

        # Right content area
        right = tk.Frame(self, bg=C["bg"])
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)

        top = tk.Frame(right, bg=C["bg"])
        top.grid(row=0, column=0, sticky="ew", padx=26, pady=(22, 12))
        titles = tk.Frame(top, bg=C["bg"])
        titles.pack(side="left", fill="x", expand=True)
        self.title_lbl = label(titles, "", 18, True)
        self.title_lbl.pack(anchor="w")
        self.sub_lbl = label(titles, "", 10, fg=C["muted"])
        self.sub_lbl.pack(anchor="w", pady=(2, 0))
        Pill(top, "F1 Help", "none", width=8).pack(side="right", padx=(0, 8))
        Btn(top, "Close", self.destroy, "secondary", small=True).pack(side="right")

        self.scroll = ScrollFrame(right, bg=C["bg"])
        self.scroll.grid(row=1, column=0, sticky="nsew", padx=26, pady=(0, 20))

    def _paint_nav(self, hover: Optional[str] = None):
        for key, w in self._nav_widgets.items():
            active = key == self.current_topic
            bg = C["side_active"] if active else (C["side_hover"] if key == hover else C["side"])
            fg = "white" if active else C["side_text"]
            w["row"].configure(bg=bg)
            w["ic"].configure(bg=bg, fg=C["primary_soft"] if active else fg)
            w["tx"].configure(bg=bg, fg=fg)
            w["bar"].configure(bg="#818CF8" if active else bg)

    def select_topic(self, key: str):
        if key not in self._topic_map:
            key = "quickstart"
        self.current_topic = key
        self._paint_nav()
        _k, title, _icon, subtitle, sections = self._topic_map[key]
        self.title_lbl.configure(text=title)
        self.sub_lbl.configure(text=subtitle)

        host = self.scroll.inner
        for w in host.winfo_children():
            w.destroy()

        for heading, items in sections:
            card = Card(host, padx=18, pady=14)
            card.pack(fill="x", pady=(0, 12))
            label(card.body, heading, 12, True).pack(anchor="w", pady=(0, 8))
            for kind, text in items:
                if kind == "p":
                    label(card.body, text, 10, wraplength=540, justify="left").pack(anchor="w", pady=(0, 6))
                elif kind == "bullet":
                    row = tk.Frame(card.body, bg=C["surface"])
                    row.pack(fill="x", pady=(0, 5))
                    label(row, "•", 10, True, fg=C["primary"]).pack(side="left", anchor="n", padx=(2, 8))
                    label(row, text, 10, wraplength=520, justify="left").pack(side="left", fill="x", expand=True)
                elif kind == "tip":
                    bg, fg = TONES["ok"]
                    box = tk.Frame(card.body, bg=bg, highlightthickness=1, highlightbackground="#BBF7D0")
                    box.pack(fill="x", pady=(6, 2))
                    tk.Label(
                        box, text=f"Tip: {text}", font=font(9), bg=bg, fg=fg,
                        wraplength=520, justify="left", anchor="w", padx=10, pady=8,
                    ).pack(fill="x")
                elif kind == "code":
                    box = tk.Frame(card.body, bg=C["field"], highlightthickness=1, highlightbackground=C["border"])
                    box.pack(fill="x", pady=(4, 6))
                    tk.Label(
                        box, text=text, font=("Consolas", 9), bg=C["field"], fg=C["text"],
                        justify="left", anchor="w", padx=12, pady=8,
                    ).pack(fill="x")

        self.scroll.canvas.yview_moveto(0.0)
