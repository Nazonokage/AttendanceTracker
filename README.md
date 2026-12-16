# Rollbook — College Attendance & Performance Tracker

A desktop attendance and classroom management app built with Python and Tkinter, focused on **term-based performance percentages**, live class tracking, and clean multi-sheet Excel reporting.

## Features

| Area | Capabilities |
|------|-------------|
| **Flexible Terms & Grading** | Configure any number of terms (`PRELIM`, `MIDTERM`, `PREFINAL`, `FINAL`, etc.) with inclusive end dates, custom status thresholds (`Excellent` / `Satisfactory` / `At Risk`), and attendance grade weight. |
| **Subjects & Roster** | Manage multiple classes with year-level choices, multiple weekly meeting times, bulk student paste/import (`.txt`), inline editing, column sorting/reordering, and a **Trash bin** for recovery. |
| **Attendance Roll** | Auto-selects the scheduled class by time and today's session, supports one-click **Present (`1`) / Late (`0.5`) / Absent (`0`)** or clear, custom session dates, daily view, and a **Recitation Picker**. |
| **Seating Chart & Randomizer** | Per-subject custom seat groups and row layouts (e.g. `3+3, 5+4`), **Pin** seats, **Swap seats**, **Auto-fill**, **Randomize all / empty**, **Flip view**, unseated roster tracker, and activity log. |
| **Visual Groupings** | Interactive random group generator with pan/zoom/drag graph view, group cards, manual member editing, and clipboard copy. |
| **No-Class Dates** | Track holidays, suspensions, and breaks so schedule generation skips them automatically. |
| **Overview & Excel** | Class KPI averages, per-student term breakdown, in-app multi-sheet **Excel Preview**, **Export Excel** (`.xlsx`), and **Import Excel** (`.xlsx`). |
| **Persistence & Theme** | Auto-saves to `rollbook.db` (SQLite), supports JSON project save/load, light/dark mode toggle, and a built-in `F1` **User Guide**. |

## Quick Start

```bash
pip install -r requirements.txt
python app.py
```

> Requires Python 3.9+ with Tkinter (on Debian/Ubuntu: `sudo apt install python3-tk`).

## Typical Workflow

```mermaid
flowchart LR
    Start(["Launch Rollbook"]) --> Load["Load rollbook.db"]
    Load --> HasData{"Has student<br/>records?"}
    HasData -- "No" --> Classlist["Class list<br/>Add subjects & students"]
    HasData -- "Yes" --> Attendance["Attendance<br/>Mark Present / Late / Absent"]
    Classlist --> Holidays["Holidays<br/>Set no-class dates"]
    Holidays --> Attendance
    Attendance --> Optional["Seating & Groupings<br/>Arrange seats & teams"]
    Attendance --> Overview["Overview<br/>KPIs & term %"]
    Optional --> Overview
    Overview --> Export["Preview & Export Excel<br/>.xlsx workbook"]
```

1. **Settings** — Set program, instructor, semester, classes-start date, terms & end dates, thresholds, and attendance weight, then click **Apply Settings**.
2. **Class list** — Add subjects with weekly meeting rows, then add, paste, or import your student roster.
3. **Holidays** — Add no-class dates or breaks, then regenerate schedules.
4. **Attendance** — Pick a class and session to mark Present / Late / Absent; term and semester percentages update live.
5. **Seating & Groupings** *(optional)* — Arrange or randomize classroom seats and generate student groups.
6. **Overview & Excel** — Review class standing, open **Preview Excel** to inspect sheets in-app, and **Export Excel** to save `.xlsx`.

## Architecture

Rollbook uses a **modular mixin + layered core** architecture so each UI page stays isolated while sharing common table, sorting, and persistence primitives:

```mermaid
flowchart TD
    Entry["app.py<br/>AttendanceApp Shell & Navigation"] --> Pages["rollbook/pages/<br/>Page Mixins"]
    Pages --> Shared["shared.py<br/>Treeview, Sorting, Headers, Tooltips"]
    Pages --> PageList["attendance · overview · classlist<br/>holidays · seating · groupings · settings"]
    Entry --> Dialogs["rollbook/excel_preview.py & guide.py<br/>Preview & F1 Help Dialogs"]
    PageList --> UIKit["rollbook/ui_kit.py<br/>Theme Tokens, Widgets, Modal Forms"]
    PageList --> Models["rollbook/models.py<br/>Data Models, Schedules, Term Math"]
    Entry --> Storage["rollbook/storage.py<br/>SQLite Persistence"]
    Storage --> DB[("rollbook.db")]
    Entry --> Excel["rollbook/excel_export.py<br/>openpyxl Import & Export"]
    Excel --> Models
    Dialogs --> Excel
    Dialogs --> UIKit
```

- **Entrypoint (`app.py`)** — Composes `AttendanceApp` from the page mixins, builds the sidebar/menu shell, handles theme switching, and routes first-run/empty projects to **Class list** or active rosters to **Attendance**.
- **Page Mixins (`rollbook/pages/`)** — Each tab is a self-contained mixin; `shared.py` centralizes Treeview setup, column visibility/drag/resize, sorting, and tooltips (DRY).
- **Domain & Persistence (`rollbook/models.py`, `rollbook/storage.py`)** — Holds `AttendanceProject`, `Settings`, `Subject`, `Student`, `Session`, schedule generation, term percentage math, and SQLite JSON storage.
- **UI & Reporting (`rollbook/ui_kit.py`, `excel_export.py`, `excel_preview.py`, `guide.py`)** — Provides light/dark theme tokens, reusable widgets, multi-sheet `.xlsx` import/export/preview, and the `F1` User Guide.

## Term Performance Math

```text
Term %           = earned_in_term / sessions_held_in_term   (Present = 1, Late = 0.5, Absent = 0)
Semester %       = total_earned / total_sessions_held
Status           = Excellent if Sem % >= excellent_threshold
                   Satisfactory if Sem % >= satisfactory_threshold
                   else At Risk
Attendance Grade = Semester % * attendance_weight
```

A session counts as held once at least one student has a mark recorded for it.

## Project Structure

```text
attendance_app/
├── app.py                     # Application entrypoint & main window shell
├── requirements.txt           # Python dependencies (openpyxl)
├── Rollbook.spec              # PyInstaller build spec
├── assets/                    # App icons and logo assets
└── rollbook/
    ├── models.py              # Data models, schedule generation, performance math
    ├── storage.py             # SQLite persistence (rollbook.db)
    ├── ui_kit.py              # Theme palette, reusable widgets, modal forms
    ├── excel_export.py        # Multi-sheet openpyxl exporter & importer
    ├── excel_preview.py       # In-app Excel workbook preview dialog
    ├── guide.py               # F1 interactive User Guide dialog
    └── pages/
        ├── shared.py          # Shared Treeview, sorting, header, & tooltip helpers
        ├── attendance.py      # Attendance roll, sessions, recitation & daily view
        ├── overview.py        # KPI cards & term performance breakdown
        ├── classlist.py       # Subjects, students, trash bin & auto-class picker
        ├── holidays.py        # No-class dates management
        ├── seating.py         # Seating grid, layout editor & randomizer
        ├── groupings.py       # Interactive visual groupings workspace
        └── settings.py        # Terms, thresholds, grading & appearance
```
