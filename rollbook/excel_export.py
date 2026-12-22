"""
Generate a full Attendance & Performance spreadsheet modeled after
College-Attendance-Sheet-ICC-Updated.xlsx with flexible terms and formulas.
"""

from __future__ import annotations
from datetime import date, datetime
from typing import Optional
from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import (
    Font, Fill, PatternFill, Alignment, Border, Side, NamedStyle, numbers
)
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import FormulaRule, CellIsRule
from openpyxl.worksheet.datavalidation import DataValidation

from .models import (
    AttendanceProject, NoClassRange, Session, Settings, Student, Subject, Term,
    _parse_date, parse_student_name,
)


# Colors
YELLOW = PatternFill("solid", fgColor="FFFF99")
HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(name="Arial", bold=True, color="FFFFFF", size=11)
TITLE_FONT = Font(name="Arial", bold=True, size=14, color="1F4E79")
SUBTITLE_FONT = Font(name="Arial", bold=True, size=11)
NORMAL = Font(name="Arial", size=10)
BLUE_INPUT = Font(name="Arial", size=10, color="0000FF")
THIN = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center")


def _pct_format(cell):
    cell.number_format = "0.0%"


def _write_settings(wb: Workbook, project: AttendanceProject):
    ws = wb.create_sheet("Settings")
    s = project.settings

    ws["A1"] = "ATTENDANCE & PERFORMANCE TRACKER - SETTINGS (shared by all subjects)"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:G1")

    ws["A2"] = "Yellow cells with blue text are yours to edit. Everything else calculates automatically."
    ws["A2"].font = Font(name="Arial", italic=True, size=9)

    # GENERAL
    ws["A4"] = "GENERAL"
    ws["A4"].font = SUBTITLE_FONT
    ws["A5"] = "Program"
    ws["B5"] = s.program
    ws["B5"].font = BLUE_INPUT
    ws["B5"].fill = YELLOW

    ws["A6"] = "Instructor"
    ws["B6"] = s.instructor
    ws["B6"].font = BLUE_INPUT
    ws["B6"].fill = YELLOW

    ws["A7"] = "Semester / School Year"
    ws["B7"] = s.semester
    ws["B7"].font = BLUE_INPUT
    ws["B7"].fill = YELLOW

    ws["A8"] = "Classes start on"
    ws["B8"] = s.classes_start
    ws["B8"].number_format = "YYYY-MM-DD"
    ws["B8"].font = BLUE_INPUT
    ws["B8"].fill = YELLOW

    # TERMS
    ws["A10"] = "TERMS (each class date goes to the first term whose end date is on or after it)"
    ws["A10"].font = SUBTITLE_FONT
    ws["A11"] = "Term name"
    ws["B11"] = "Ends on"
    ws["A11"].font = Font(name="Arial", bold=True)
    ws["B11"].font = Font(name="Arial", bold=True)

    for i, term in enumerate(s.terms):
        row = 12 + i
        ws.cell(row, 1, term.name).font = BLUE_INPUT
        ws.cell(row, 1).fill = YELLOW
        cell = ws.cell(row, 2, term.ends_on if term.ends_on else "—")
        if term.ends_on:
            cell.number_format = "YYYY-MM-DD"
            cell.font = BLUE_INPUT
            cell.fill = YELLOW
        else:
            cell.font = NORMAL
            cell.alignment = CENTER

    # THRESHOLDS
    start = 12 + len(s.terms) + 2
    ws.cell(start, 1, "PERFORMANCE THRESHOLDS").font = SUBTITLE_FONT
    ws.cell(start + 1, 1, "Excellent: at or above")
    c = ws.cell(start + 1, 2, s.excellent_threshold)
    c.font = BLUE_INPUT
    c.fill = YELLOW
    c.number_format = "0%"
    ws.cell(start + 2, 1, "Satisfactory: at or above")
    c = ws.cell(start + 2, 2, s.satisfactory_threshold)
    c.font = BLUE_INPUT
    c.fill = YELLOW
    c.number_format = "0%"
    ws.cell(start + 3, 1, "Label for top band")
    ws.cell(start + 3, 2, s.excellent_label).font = BLUE_INPUT
    ws.cell(start + 3, 2).fill = YELLOW
    ws.cell(start + 4, 1, "Label for middle band")
    ws.cell(start + 4, 2, s.satisfactory_label).font = BLUE_INPUT
    ws.cell(start + 4, 2).fill = YELLOW
    ws.cell(start + 5, 1, "Label for bottom band")
    ws.cell(start + 5, 2, s.atrisk_label).font = BLUE_INPUT
    ws.cell(start + 5, 2).fill = YELLOW

    # GRADING
    g = start + 7
    ws.cell(g, 1, "GRADING").font = SUBTITLE_FONT
    ws.cell(g + 1, 1, "Attendance weight in final grade")
    c = ws.cell(g + 1, 2, s.attendance_weight)
    c.font = BLUE_INPUT
    c.fill = YELLOW
    c.number_format = "0%"

    # SUBJECTS list
    sub_start = g + 3
    ws.cell(sub_start, 1, "SUBJECTS").font = SUBTITLE_FONT
    headers = ["#", "Subject name", "Year level / section", "Meeting day 1", "Meeting day 2", "Meeting day 3", "Class time", "Date added"]
    for col, h in enumerate(headers, 1):
        cell = ws.cell(sub_start + 1, col, h)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT

    for i, sub in enumerate(project.subjects):
        row = sub_start + 2 + i
        ws.cell(row, 1, i + 1)
        ws.cell(row, 2, sub.name).font = BLUE_INPUT
        ws.cell(row, 2).fill = YELLOW
        ws.cell(row, 3, sub.class_info).font = BLUE_INPUT
        ws.cell(row, 3).fill = YELLOW
        for j, day in enumerate(sub.meeting_days[:3]):
            ws.cell(row, 4 + j, day).font = BLUE_INPUT
            ws.cell(row, 4 + j).fill = YELLOW
        ws.cell(row, 7, sub.time_schedule).font = BLUE_INPUT
        ws.cell(row, 7).fill = YELLOW
        ws.cell(row, 7).alignment = Alignment(vertical="center", wrap_text=True)
        ws.row_dimensions[row].height = max(18, 15 * len(sub.meeting_schedule or sub.meeting_days))
        dc = ws.cell(row, 8, sub.created_on if sub.created_on else "")
        if sub.created_on:
            dc.number_format = "YYYY-MM-DD"
        dc.font = BLUE_INPUT
        dc.fill = YELLOW

    # column widths
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 36
    ws.column_dimensions["C"].width = 16
    for col in range(4, 7):
        ws.column_dimensions[get_column_letter(col)].width = 14
    ws.column_dimensions["G"].width = 36
    ws.column_dimensions["H"].width = 14


def _write_no_class(wb: Workbook, project: AttendanceProject):
    ws = wb.create_sheet("No-Class Dates")
    ws["A1"] = "NO-CLASS DATES (holidays, suspensions, breaks)"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:D1")
    ws["A2"] = "Dates listed here are skipped on every subject sheet. Use To for a range (leave blank for a single day)."
    ws["A2"].font = Font(name="Arial", italic=True, size=9)

    for col, h in enumerate(["From", "To (optional)", "Reason"], 1):
        cell = ws.cell(4, col, h)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for i, r in enumerate(project.no_class_dates):
        row = 5 + i
        c1 = ws.cell(row, 1, r.from_date)
        c1.number_format = "YYYY-MM-DD"
        c1.font = BLUE_INPUT
        c1.fill = YELLOW
        if r.to_date:
            c2 = ws.cell(row, 2, r.to_date)
            c2.number_format = "YYYY-MM-DD"
            c2.font = BLUE_INPUT
            c2.fill = YELLOW
        else:
            ws.cell(row, 2, "").fill = YELLOW
            ws.cell(row, 2).font = BLUE_INPUT
        ws.cell(row, 3, r.reason).font = BLUE_INPUT
        ws.cell(row, 3).fill = YELLOW

    # empty rows for more entries
    for i in range(len(project.no_class_dates), 20):
        row = 5 + i
        for col in range(1, 4):
            ws.cell(row, col).fill = YELLOW
            ws.cell(row, col).font = BLUE_INPUT

    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["C"].width = 45


def _write_overview(wb: Workbook, project: AttendanceProject):
    ws = wb.create_sheet("Overview")
    s = project.settings

    headers = [
        "#", "SUBJECT", "YEAR LEVEL / SECTION", "MEETS", "TIME", "ADDED ON", "STUDENTS",
    ]
    # term columns
    for t in s.terms:
        headers.append(t.name)
    headers += ["SEMESTER AVG %", s.excellent_label, s.satisfactory_label, s.atrisk_label, "SESSIONS HELD"]

    last_col_letter = get_column_letter(len(headers))
    ws["A1"] = "ATTENDANCE OVERVIEW - ALL SUBJECTS"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells(f"A1:{last_col_letter}1")

    ws["A2"] = (
        f"PROGRAM: {s.program}   |   INSTRUCTOR: {s.instructor}   |   {s.semester}"
        f"   |   GENERATED: {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    )
    ws["A2"].font = SUBTITLE_FONT
    ws.merge_cells(f"A2:{last_col_letter}2")

    for col, h in enumerate(headers, 1):
        cell = ws.cell(4, col, h)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = CENTER
        cell.border = THIN

    for i, sub in enumerate(project.subjects):
        row = 5 + i
        meets = "/".join(sub.meeting_days)
        avgs = project.class_term_averages(sub)
        counts = project.status_counts(sub)
        held = project.sessions_held_count(sub)

        values = [
            i + 1,
            sub.name,
            sub.class_info,
            meets,
            sub.time_schedule or "—",
            sub.created_on if sub.created_on else "—",
            len(sub.students),
        ]
        for t in s.terms:
            v = avgs.get(t.name)
            values.append(s.clamp_pct(v))
        sem_v = avgs.get("SEMESTER")
        values.append(s.clamp_pct(sem_v))
        values.append(counts.get(s.excellent_label, 0))
        values.append(counts.get(s.satisfactory_label, 0))
        values.append(counts.get(s.atrisk_label, 0))
        values.append(held)

        for col, val in enumerate(values, 1):
            cell = ws.cell(row, col, val if val is not None else "")
            cell.border = THIN
            cell.alignment = CENTER
            cell.font = NORMAL
            if col == 6 and isinstance(val, date):
                cell.number_format = "YYYY-MM-DD"
            # percent columns
            term_start = 8
            term_end = 7 + len(s.terms) + 1  # includes semester
            if term_start <= col <= term_end and isinstance(val, float):
                cell.number_format = "0.0%"

    # average row
    avg_row = 5 + len(project.subjects)
    ws.cell(avg_row, 1, "").border = THIN
    ws.cell(avg_row, 2, "AVERAGE OF SUBJECTS WITH RECORDS").font = Font(name="Arial", bold=True)
    ws.cell(avg_row, 2).border = THIN

    # simple averages for term columns
    for col_offset, t in enumerate(s.terms):
        col = 8 + col_offset
        vals = []
        for sub in project.subjects:
            a = project.class_term_averages(sub).get(t.name)
            if a is not None:
                vals.append(s.clamp_pct(a))
        avg = sum(vals) / len(vals) if vals else None
        cell = ws.cell(avg_row, col, avg if avg is not None else "")
        cell.border = THIN
        cell.alignment = CENTER
        if avg is not None:
            cell.number_format = "0.0%"

    # semester avg
    sem_col = 8 + len(s.terms)
    vals = []
    for sub in project.subjects:
        a = project.class_term_averages(sub).get("SEMESTER")
        if a is not None:
            vals.append(min(a, s.excellent_threshold))
    avg = sum(vals) / len(vals) if vals else None
    cell = ws.cell(avg_row, sem_col, avg if avg is not None else "")
    cell.border = THIN
    cell.alignment = CENTER
    if avg is not None:
        cell.number_format = "0.0%"

    for col in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(col)].width = 14
    ws.column_dimensions["B"].width = 38
    ws.column_dimensions["E"].width = 20


def _write_subject_sheet(wb: Workbook, project: AttendanceProject, subject: Subject, index: int, use_formulas: bool = True):
    s = project.settings
    # keep tab name short
    tab_name = subject.name[:28] if subject.name else f"Subject {index + 1}"
    # avoid duplicate names
    existing = set(wb.sheetnames)
    base = tab_name
    n = 1
    while tab_name in existing:
        tab_name = f"{base[:25]}_{n}"
        n += 1

    ws = wb.create_sheet(tab_name)

    # Header block
    ws["A1"] = "ATTENDANCE & PERFORMANCE RECORD"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:J1")

    ws["A2"] = "COURSE / SUBJECT"
    ws["B2"] = subject.name
    ws["B2"].font = BLUE_INPUT
    ws["B2"].fill = YELLOW
    ws.merge_cells("B2:D2")

    ws["A3"] = "YEAR LEVEL / SECTION"
    ws["B3"] = subject.class_info
    ws["B3"].font = BLUE_INPUT
    ws["B3"].fill = YELLOW

    ws["A4"] = "INSTRUCTOR"
    ws["B4"] = s.instructor
    ws["B4"].font = BLUE_INPUT
    ws["B4"].fill = YELLOW

    ws["A5"] = "SEMESTER"
    ws["B5"] = s.semester
    ws["B5"].font = BLUE_INPUT
    ws["B5"].fill = YELLOW

    ws["F2"] = "MEETING DAYS"
    ws["G2"] = " / ".join(subject.meeting_days)
    ws["G2"].font = BLUE_INPUT
    ws["G2"].fill = YELLOW

    ws["F3"] = "CLASS TIME"
    ws["G3"] = subject.time_schedule or "—"
    ws["G3"].font = BLUE_INPUT
    ws["G3"].fill = YELLOW
    ws["G3"].alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[3].height = 36

    ws["F4"] = "DATE ADDED"
    ws["G4"] = subject.created_on if subject.created_on else "—"
    if subject.created_on:
        ws["G4"].number_format = "YYYY-MM-DD"
    ws["G4"].font = BLUE_INPUT
    ws["G4"].fill = YELLOW

    ws["F5"] = "GENERATED ON"
    ws["G5"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    ws["G5"].font = Font(name="Arial", size=9)

    ws["I2"] = "LEGEND"
    ws["J2"] = "1 = PRESENT   0.5 = LATE   0 = ABSENT   Blank = no class"
    ws["J2"].font = Font(name="Arial", size=9)
    ws.merge_cells("J2:N2")

    # ---- Term summary header row ----
    # Columns: No | ID Number | Name (Lastname, Firstname) | term%... | TOTAL PRESENT | SESSIONS HELD | SEMESTER % | ATT GRADE | STATUS | then session columns
    term_names = [t.name for t in s.terms]
    summary_headers = ["No.", "ID NUMBER", "NAME OF STUDENTS"] + term_names + [
        "TOTAL PRESENT", "SESSIONS HELD", "SEMESTER %",
        f"ATTENDANCE GRADE (out of {s.attendance_weight*100:.0f}%)", "STATUS"
    ]
    first_session_col = len(summary_headers) + 1

    # --- Session meta rows ---
    meta_start_col = first_session_col
    active_sessions = [
        sess for sess in subject.sessions
        if sess.held or any(v is not None for v in sess.marks.values())
    ]
    total_session_cols = max(len(active_sessions), s.max_sessions)
    first_student_row = 11
    last_student_row = 10 + len(subject.students)
    sess_start_ltr = get_column_letter(first_session_col)
    sess_end_ltr = get_column_letter(first_session_col + total_session_cols - 1)
    sess_term_range = f"${sess_start_ltr}$6:${sess_end_ltr}$6"
    sess_held_range = f"${sess_start_ltr}$9:${sess_end_ltr}$9"

    for si in range(total_session_cols):
        col = meta_start_col + si
        col_ltr = get_column_letter(col)
        sess = active_sessions[si] if si < len(active_sessions) else None
        has_activity = sess is not None
        # term
        ws.cell(6, col, sess.term_name if has_activity else "").font = Font(name="Arial", bold=True, size=8)
        ws.cell(6, col).alignment = CENTER
        ws.cell(6, col).border = THIN
        # date
        c = ws.cell(7, col, sess.date if has_activity else "")
        if has_activity:
            c.number_format = "YYYY-MM-DD"
        c.font = Font(name="Arial", size=8)
        c.alignment = CENTER
        c.border = THIN
        # day
        ws.cell(8, col, sess.day_name if has_activity else "").font = Font(name="Arial", size=8)
        ws.cell(8, col).alignment = CENTER
        ws.cell(8, col).border = THIN
        # held indicator
        if use_formulas and subject.students:
            held_val = f"=IF(COUNT({col_ltr}{first_student_row}:{col_ltr}{last_student_row})>0,1,0)"
        else:
            held_val = 1 if has_activity else 0
        ws.cell(9, col, held_val).font = Font(name="Arial", size=8)
        ws.cell(9, col).alignment = CENTER
        ws.cell(9, col).border = THIN

    # Labels for meta rows
    ws.cell(6, 1, "TERM").font = Font(name="Arial", bold=True, size=9)
    ws.cell(7, 1, "DATE").font = Font(name="Arial", bold=True, size=9)
    ws.cell(8, 1, "DAY").font = Font(name="Arial", bold=True, size=9)
    ws.cell(9, 1, "CLASS HELD?").font = Font(name="Arial", bold=True, size=9)

    # Student header row
    student_header_row = 10
    for col, h in enumerate(summary_headers, 1):
        cell = ws.cell(student_header_row, col, h)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = CENTER
        cell.border = THIN

    # Session number headers
    for si in range(total_session_cols):
        col = first_session_col + si
        cell = ws.cell(student_header_row, col, si + 1)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = CENTER
        cell.border = THIN

    # Settings sheet row references for live formulas
    settings_start = 12 + len(s.terms) + 2
    exc_row = settings_start + 1
    sat_row = settings_start + 2
    exc_lbl_row = settings_start + 3
    sat_lbl_row = settings_start + 4
    risk_lbl_row = settings_start + 5
    weight_row = settings_start + 8

    sorted_students = sorted(
        enumerate(subject.students),
        key=lambda item: (item[1].last_first_name.casefold(), (item[1].id or "").casefold()),
    )

    # Student data rows
    for row_idx, (orig_idx, student) in enumerate(sorted_students):
        row = student_header_row + 1 + row_idx
        stats = project.student_term_stats(subject, orig_idx)
        row_marks_range = f"{sess_start_ltr}{row}:{sess_end_ltr}{row}"

        ws.cell(row, 1, row_idx + 1).border = THIN
        ws.cell(row, 1).alignment = CENTER

        id_val, id_fmt = _excel_id_cell_value(student.id)
        id_cell = ws.cell(row, 2, id_val)
        id_cell.border = THIN
        id_cell.alignment = CENTER
        if id_fmt:
            id_cell.number_format = id_fmt
        if student.id:
            id_cell.font = BLUE_INPUT
            id_cell.fill = YELLOW
        else:
            id_cell.font = NORMAL

        name_cell = ws.cell(row, 3, student.last_first_name)
        name_cell.border = THIN
        name_cell.font = BLUE_INPUT
        name_cell.fill = YELLOW
        if student.highlight or student.note:
            note_parts = []
            if student.highlight:
                note_parts.append(f"[{student.highlight}]")
            if student.note:
                note_parts.append(student.note)
            if student.highlight.strip().lower() == "late enrollee" and student.added_on:
                note_parts.append(f"(Enrolled: {student.added_on.isoformat()})")
            name_cell.comment = Comment(" ".join(note_parts), "Rollbook")

        # term %
        for ti, t in enumerate(s.terms):
            col = 4 + ti
            col_ltr = get_column_letter(col)
            pct = stats["terms"][t.name]["pct"]
            if use_formulas:
                val = (
                    f'=IF(COUNTIFS({sess_term_range},{col_ltr}$10,{sess_held_range},1)=0,"",'
                    f'MAX(Settings!$B${sat_row},MIN(Settings!$B${exc_row},'
                    f'SUMIF({sess_term_range},{col_ltr}$10,{row_marks_range})/'
                    f'COUNTIFS({sess_term_range},{col_ltr}$10,{sess_held_range},1))))'
                )
            else:
                val = s.clamp_pct(pct) if pct is not None else ""
            cell = ws.cell(row, col, val)
            cell.border = THIN
            cell.alignment = CENTER
            cell.number_format = "0.0%"

        # totals
        tp_col = 4 + len(s.terms)
        tp_ltr = get_column_letter(tp_col)
        th_col = tp_col + 1
        th_ltr = get_column_letter(th_col)
        sem_col = tp_col + 2
        sem_ltr = get_column_letter(sem_col)
        grade_col = tp_col + 3
        status_col = tp_col + 4

        ws.cell(row, tp_col, f"=SUM({row_marks_range})" if use_formulas else stats["total_present"]).border = THIN
        ws.cell(row, tp_col).alignment = CENTER

        ws.cell(row, th_col, f"=COUNTIF({sess_held_range},1)" if use_formulas else stats["total_held"]).border = THIN
        ws.cell(row, th_col).alignment = CENTER

        sem_val = (
            f'=IF({th_ltr}{row}=0,"",MAX(Settings!$B${sat_row},MIN(Settings!$B${exc_row},{tp_ltr}{row}/{th_ltr}{row})))'
            if use_formulas
            else (s.clamp_pct(stats["semester_pct"]) if stats["semester_pct"] is not None else "")
        )
        cell = ws.cell(row, sem_col, sem_val)
        cell.border = THIN
        cell.alignment = CENTER
        cell.number_format = "0.0%"

        grade_val = (
            f'=IF({sem_ltr}{row}="","",ROUND({sem_ltr}{row}*Settings!$B${weight_row},3))'
            if use_formulas
            else (stats["attendance_grade"] if stats["attendance_grade"] is not None else "")
        )
        cell = ws.cell(row, grade_col, grade_val)
        cell.border = THIN
        cell.alignment = CENTER
        cell.number_format = "0.00"

        status_val = (
            f'=IF({th_ltr}{row}=0,"",'
            f'IF({tp_ltr}{row}/{th_ltr}{row}>=Settings!$B${exc_row},Settings!$B${exc_lbl_row},'
            f'IF({tp_ltr}{row}/{th_ltr}{row}>=Settings!$B${sat_row},Settings!$B${sat_lbl_row},Settings!$B${risk_lbl_row})))'
            if use_formulas
            else stats["status"]
        )
        status_cell = ws.cell(row, status_col, status_val)
        status_cell.border = THIN
        status_cell.alignment = CENTER
        # color status
        if stats["status"] == s.excellent_label:
            status_cell.fill = PatternFill("solid", fgColor="C6EFCE")
        elif stats["status"] == s.atrisk_label:
            status_cell.fill = PatternFill("solid", fgColor="FFC7CE")
        elif stats["status"] == s.satisfactory_label:
            status_cell.fill = PatternFill("solid", fgColor="FFEB9C")

        # session marks
        for si in range(total_session_cols):
            col = first_session_col + si
            sess = active_sessions[si] if si < len(active_sessions) else None
            mark = sess.marks.get(orig_idx) if sess else None
            cell = ws.cell(row, col, mark if mark is not None else "")
            cell.border = THIN
            cell.alignment = CENTER
            cell.font = BLUE_INPUT
            if mark == 0.5:
                cell.number_format = "0.0"
                cell.fill = PatternFill("solid", fgColor="FFEB9C")
            elif mark is not None:
                cell.fill = YELLOW

    # Class average row
    avg_row = student_header_row + 1 + len(subject.students)
    ws.cell(avg_row, 2, "CLASS AVERAGE").font = Font(name="Arial", bold=True)
    avgs = project.class_term_averages(subject)
    for ti, t in enumerate(s.terms):
        col = 4 + ti
        col_ltr = get_column_letter(col)
        if use_formulas and subject.students:
            val = f'=IF(COUNT({col_ltr}{first_student_row}:{col_ltr}{last_student_row})=0,"",AVERAGE({col_ltr}{first_student_row}:{col_ltr}{last_student_row}))'
        else:
            pct = avgs.get(t.name)
            val = s.clamp_pct(pct) if pct is not None else ""
        cell = ws.cell(avg_row, col, val)
        cell.font = Font(name="Arial", bold=True)
        cell.border = THIN
        cell.alignment = CENTER
        cell.number_format = "0.0%"
    sem_col = 4 + len(s.terms) + 2  # SEMESTER %
    sem_ltr = get_column_letter(sem_col)
    if use_formulas and subject.students:
        sem_avg_val = f'=IF(COUNT({sem_ltr}{first_student_row}:{sem_ltr}{last_student_row})=0,"",AVERAGE({sem_ltr}{first_student_row}:{sem_ltr}{last_student_row}))'
    else:
        pct = avgs.get("SEMESTER")
        sem_avg_val = s.clamp_pct(pct) if pct is not None else ""
    cell = ws.cell(avg_row, sem_col, sem_avg_val)
    cell.font = Font(name="Arial", bold=True)
    cell.border = THIN
    cell.alignment = CENTER
    cell.number_format = "0.0%"

    if use_formulas and subject.students:
        status_col_ltr = get_column_letter(4 + len(s.terms) + 4)
        status_range = f"{status_col_ltr}{first_student_row}:{status_col_ltr}{last_student_row}"
        ws.conditional_formatting.add(
            status_range,
            CellIsRule(operator="equal", formula=[f"Settings!$B${exc_lbl_row}"], fill=PatternFill("solid", fgColor="C6EFCE")),
        )
        ws.conditional_formatting.add(
            status_range,
            CellIsRule(operator="equal", formula=[f"Settings!$B${risk_lbl_row}"], fill=PatternFill("solid", fgColor="FFC7CE")),
        )
        ws.conditional_formatting.add(
            status_range,
            CellIsRule(operator="equal", formula=[f"Settings!$B${sat_lbl_row}"], fill=PatternFill("solid", fgColor="FFEB9C")),
        )

    # Column widths
    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 15
    ws.column_dimensions["C"].width = 30
    for col in range(4, first_session_col):
        w = 19 if col == first_session_col - 2 else 14
        ws.column_dimensions[get_column_letter(col)].width = w
    for col in range(first_session_col, first_session_col + total_session_cols):
        ws.column_dimensions[get_column_letter(col)].width = 12

    # freeze panes: freeze No., ID Number, Name and header rows
    ws.freeze_panes = "D11"


def build_workbook(project: AttendanceProject, use_formulas: bool = True) -> Workbook:
    """Build and return the full openpyxl Workbook without saving to disk."""
    wb = Workbook()
    default = wb.active
    wb.remove(default)

    _write_overview(wb, project)
    _write_settings(wb, project)
    _write_no_class(wb, project)

    for i, sub in enumerate(project.subjects):
        if not sub.sessions:
            project.generate_sessions_for(sub, force=True)
        _write_subject_sheet(wb, project, sub, i, use_formulas=use_formulas)

    # Preferred order: Overview, Settings, No-Class Dates, then subjects
    preferred = ["Overview", "Settings", "No-Class Dates"]
    for i, name in enumerate(preferred):
        if name in wb.sheetnames:
            wb.move_sheet(name, offset=i - wb.sheetnames.index(name))

    return wb


def export_to_excel(project: AttendanceProject, path: str) -> str:
    """Build and save the full workbook. Returns the path."""
    wb = build_workbook(project)
    wb.save(path)
    return path


def _excel_id_cell_value(raw_id: Optional[str]):
    """Return (value, number_format) for an Excel ID cell, storing numeric IDs as ints."""
    sid = (raw_id or "").strip()
    if not sid:
        return "—", None
    if sid.isdigit():
        fmt = "0" * len(sid) if len(sid) > 1 and sid.startswith("0") else "0"
        return int(sid), fmt
    return sid, None


def _clean_cell_text(val) -> str:
    if val is None:
        return ""
    s = str(val).strip()
    return "" if s == "—" else s


def import_from_excel(path: str) -> AttendanceProject:
    """Import an AttendanceProject from a Rollbook-exported .xlsx workbook."""
    wb = load_workbook(path, data_only=True)
    settings = Settings()
    no_class_dates = []
    subjects = []

    if "Settings" in wb.sheetnames:
        ws = wb["Settings"]
        settings.program = _clean_cell_text(ws["B3"].value) or settings.program
        settings.instructor = _clean_cell_text(ws["B4"].value) or settings.instructor
        settings.semester = _clean_cell_text(ws["B5"].value) or settings.semester
        settings.classes_start = _parse_date(ws["B6"].value) or settings.classes_start
        if isinstance(ws["B7"].value, (int, float)):
            settings.max_sessions = int(ws["B7"].value)
        if isinstance(ws["B8"].value, (int, float)):
            settings.max_students = int(ws["B8"].value)

        parsed_terms = []
        row = 12
        while row <= ws.max_row:
            tname = _clean_cell_text(ws.cell(row, 1).value)
            if not tname or tname.startswith("PERFORMANCE"):
                break
            tends = _parse_date(ws.cell(row, 2).value)
            parsed_terms.append(Term(tname, tends))
            row += 1
        if parsed_terms:
            settings.terms = parsed_terms
            settings.active_term = parsed_terms[0].name

        for r in range(1, ws.max_row + 1):
            label = _clean_cell_text(ws.cell(r, 1).value)
            val = ws.cell(r, 2).value
            if label == "Excellent: at or above" and isinstance(val, (int, float)):
                settings.excellent_threshold = float(val)
            elif label == "Satisfactory: at or above" and isinstance(val, (int, float)):
                settings.satisfactory_threshold = float(val)
            elif label == "Attendance weight" and isinstance(val, (int, float)):
                settings.attendance_weight = float(val)
            elif label == "Label for top band" and _clean_cell_text(val):
                settings.excellent_label = _clean_cell_text(val)
            elif label == "Label for middle band" and _clean_cell_text(val):
                settings.satisfactory_label = _clean_cell_text(val)
            elif label == "Label for low band" and _clean_cell_text(val):
                settings.atrisk_label = _clean_cell_text(val)

    if "No-Class Dates" in wb.sheetnames:
        ws = wb["No-Class Dates"]
        for r in range(4, ws.max_row + 1):
            d_from = _parse_date(ws.cell(r, 1).value)
            if not d_from:
                continue
            d_to = _parse_date(ws.cell(r, 2).value)
            reason = _clean_cell_text(ws.cell(r, 3).value)
            no_class_dates.append(NoClassRange(d_from, d_to, reason))

    skip_sheets = {"Overview", "Settings", "No-Class Dates"}
    for title in wb.sheetnames:
        if title in skip_sheets:
            continue
        ws = wb[title]
        sub_name = _clean_cell_text(ws["B2"].value) or title
        class_info = _clean_cell_text(ws["B3"].value)
        year_level, section = "", class_info
        if "·" in class_info:
            parts = [p.strip() for p in class_info.split("·", 1)]
            year_level, section = parts[0], parts[1]
        meets_raw = _clean_cell_text(ws["B4"].value)
        meeting_days = [d.strip() for d in meets_raw.split("/") if d.strip()] or ["Mon", "Wed"]
        sched_raw = _clean_cell_text(ws["G3"].value)
        created_on = _parse_date(ws["G4"].value)

        # Locate header columns on row 10
        header_row = 10
        id_col = name_col = status_col = None
        for c in range(1, ws.max_column + 1):
            h = _clean_cell_text(ws.cell(header_row, c).value).upper()
            if h == "ID NUMBER":
                id_col = c
            elif h == "NAME OF STUDENTS":
                name_col = c
            elif h == "STATUS":
                status_col = c
        if name_col is None:
            name_col = 3 if id_col == 2 else 2
        first_session_col = (status_col + 1) if status_col else 13

        students = []
        student_rows = []
        for r in range(header_row + 1, ws.max_row + 1):
            raw_name = _clean_cell_text(ws.cell(r, name_col).value)
            if not raw_name or raw_name.upper() == "CLASS AVERAGE":
                break
            sid = ""
            if id_col:
                id_cell = ws.cell(r, id_col)
                sid = _clean_cell_text(id_cell.value)
                fmt = id_cell.number_format or ""
                if isinstance(id_cell.value, int) and len(fmt) > 1 and set(fmt) == {"0"}:
                    sid = str(id_cell.value).zfill(len(fmt))
            first, last = parse_student_name(raw_name)
            full_name = f"{first} {last}".strip() or raw_name
            students.append(Student(name=full_name, first_name=first, last_name=last, id=sid or None))
            student_rows.append(r)

        sessions = []
        for c in range(first_session_col, ws.max_column + 1):
            s_date = _parse_date(ws.cell(7, c).value)
            if not s_date:
                continue
            term_name = _clean_cell_text(ws.cell(6, c).value) or (settings.term_for_date(s_date) or "")
            day_name = _clean_cell_text(ws.cell(8, c).value) or s_date.strftime("%a")
            held_cell = ws.cell(9, c).value
            marks = {}
            for s_idx, r in enumerate(student_rows):
                mv = ws.cell(r, c).value
                if mv is None or mv == "":
                    continue
                try:
                    fv = float(mv)
                    marks[s_idx] = int(fv) if fv.is_integer() else fv
                except (TypeError, ValueError):
                    continue
            held = bool(held_cell == 1 or str(held_cell).strip() == "1" or marks)
            sessions.append(Session(date=s_date, day_name=day_name, term_name=term_name, held=held, marks=marks))

        sessions.sort(key=lambda s: s.date)
        sub = Subject(
            name=sub_name,
            section=section,
            year_level=year_level,
            meeting_days=meeting_days,
            created_on=created_on,
            students=students,
            sessions=sessions,
        )
        if sched_raw:
            sub.meeting_schedule = []
            for item in sched_raw.split(";"):
                item = item.strip()
                if not item:
                    continue
                parts = item.split(maxsplit=1)
                day = parts[0]
                times = parts[1].replace("-", "–").split("–") if len(parts) > 1 else []
                sub.meeting_schedule.append({
                    "day": day,
                    "start_time": times[0].strip() if len(times) > 0 else "",
                    "end_time": times[1].strip() if len(times) > 1 else "",
                })
        sub.ensure_seating()
        subjects.append(sub)

    return AttendanceProject(settings=settings, no_class_dates=no_class_dates, subjects=subjects)
