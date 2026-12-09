# College Attendance & Performance Tracker

Flexible desktop attendance system focused on **term-based performance percentages**.

## Why this exists

The spreadsheet you shared calculates:

- Attendance **% per term** (PRELIM / MIDTERM / PREFINAL / FINAL …)
- **Semester %**
- **Status bands** (Excellent / Satisfactory / At Risk)
- Attendance **grade** (semester % × weight, default 10%)

This app keeps that model but makes the terms, holidays, subjects, and thresholds fully editable, then exports a clean multi-sheet Excel workbook.

## Features

| Feature | Description |
|---------|-------------|
| **Flexible terms** | Add / rename / re-date any number of terms. Sessions auto-assign to the first term whose end date is ≥ session date. |
| **No-class dates** | Holidays / suspensions / breaks – skipped when schedules are generated. |
| **Subjects & students** | Multiple subjects, fixed year-level choices, individually timed weekly meetings, student lists, bulk import from `.txt`. |
| **Attendance grid** | Auto-selects today's session (`datetime.now()`), manual `◀`/`▶` or `Today` navigation, one-click Present (`1`) / Late (`0.5`) / Absent (`0`) / blank, live semester %. |
| **Seating randomizer** | Custom seat groups and row sizes (for example `3+3, 5+4, 4+4, 5+5`), saved per subject, plus **Randomize seats**, **Pin**, **Swap seats**, **Auto-fill**, **Flip view**, unseated roster, and activity log. |
| **User guide (`F1`)** | Press `F1` anywhere (or click **User Guide** in the sidebar / Help menu) for context-sensitive guides and shortcuts. |
| **Overview / Preview** | Class averages per term, status counts, per-student breakdown. |
| **Excel preview & export** | In-app multi-sheet **Excel Preview** before exporting Overview + Settings + No-Class Dates + one sheet per subject. |
| **JSON save/load** | Keep working projects between sessions. |

## Run

```bash
pip install -r requirements.txt
python app.py
```

(Requires Python 3.9+ with Tkinter – on Debian/Ubuntu: `sudo apt install python3-tk`)

## Typical workflow

1. **Settings** – set program, instructor, semester, classes-start date, terms & end dates, thresholds, attendance weight. Click **Apply Settings**.
2. **Subjects & Students** – add subjects, then add one weekly meeting row per class time using the day and time dropdowns; paste a newline-separated roster or add/import students afterward. Edit any student's name or ID from the roster.
3. **No-Class Dates** – enter holidays / breaks, then **Apply & Regenerate Schedules**.
4. **Attendance** – pick subject + session, mark present/absent. Status and % update automatically.
5. **Seating** (optional) – assign seats manually, pin specific seats you want fixed, and click **Randomize seats** (or **Randomize empty**) to shuffle the rest.
6. **Overview** – review class averages and per-student term performance.
7. **Preview & Export Excel** – click **Preview Excel** (or **File → Preview Excel…**) to inspect every sheet in-app, then **Export Excel** to save the `.xlsx` file.
8. **Need help?** – press `F1` anytime to open the built-in User Guide.

## How term % is calculated

```
Term %     = earned_in_term / sessions_held_in_term   (Present=1, Late=0.5, Absent=0)
Semester % = total_earned   / total_sessions_held
Status     = Excellent if Sem% ≥ excellent_threshold
             Satisfactory if Sem% ≥ satisfactory_threshold
             else At Risk
Attendance grade = Semester % × attendance_weight
```

A session counts as “held” once at least one student has a 1 or 0 recorded for it.

## Interface

- Sidebar navigation, one global **Class** picker in the header, flat card layout, colour-coded status pills.
- Attendance is one-click **Present / Late (0.5) / Absent** buttons per student (click again to clear), with a live progress bar.
- Every "add" / "edit" action (subject, student, term, no-class date) opens **one modal with all its fields together** – subject forms can add multiple weekly meeting rows with dropdown time choices, and student forms accept names pasted one per line; validation errors show inline, Enter saves, Esc cancels.
- Changes are saved to `rollbook.db` immediately.

## Files

- `app.py` – Tkinter GUI (pages)
- `guide.py` – F1 interactive User Guide dialog
- `excel_preview.py` – in-app multi-sheet Excel workbook preview
- `ui_kit.py` – theme, widgets and the combined-field modal form
- `models.py` – data model + performance math
- `excel_export.py` – openpyxl exporter
- `requirements.txt` – openpyxl
