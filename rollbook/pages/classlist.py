"""Subjects, students, trash bin, forms, and auto-class selection."""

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


class ClasslistPageMixin:
    def _build_classlist_page(self, page):
        page.columnconfigure(0, weight=1, uniform="cl")
        page.columnconfigure(1, weight=1, uniform="cl")
        page.rowconfigure(0, weight=1)

        left = Card(page, padx=14, pady=14)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        subj_cols = ("Code", "Subject", "Year level", "Meets", "Time", "Students", "Added")
        subj_defaults = self._default_subject_columns()
        def _build_subj_actions(r):
            Btn(r, "+ New subject", self._add_subject, "primary", small=True).pack(side="right")
            self._pack_table_controls(r, lambda: self.subj_tree)
        self._section_head(
            left.body,
            "Subjects",
            "Pick one to manage its students",
            _build_subj_actions,
        )
        self.subj_tree = self._tree(
            left.body,
            subj_cols,
            (72, 134, 90, 68, 74, 64, 78),
            name_col=1,
            table_key="classlist_subjects",
            default_columns=subj_defaults,
        )
        self.subj_tree.column("Subject", anchor="w")
        self.subj_tree.bind("<<TreeviewSelect>>", self._on_subject_tree_select)
        self.subj_tree.bind("<Double-1>", lambda _e: self._edit_subject(), add="+")
        bar = tk.Frame(left.body, bg=C["surface"])
        bar.pack(fill="x", pady=(12, 0))
        Btn(bar, "Edit", self._edit_subject).pack(side="left")

        right = Card(page, padx=14, pady=14)
        right.grid(row=0, column=1, sticky="nsew")
        head_row = tk.Frame(right.body, bg=C["surface"])
        head_row.pack(fill="x", pady=(0, 12))
        title_box = tk.Frame(head_row, bg=C["surface"])
        title_box.pack(side="left", fill="x", expand=True)
        self.stud_sub = label(title_box, "Students", 12, True)
        self.stud_sub.pack(anchor="w")
        self.stud_meta = label(title_box, " ", 9, fg=C["muted"])
        self.stud_meta.pack(anchor="w")
        Btn(head_row, "+ Add student", self._add_student, "primary", small=True).pack(side="right")
        self._pack_table_controls(head_row, lambda: self.stud_tree)

        self.stud_tree = self._tree(
            right.body,
            ("#", "ID / Number", "Last name", "First name", "Added"),
            (36, 98, 116, 116, 80),
            name_col=(2, 3),
            table_key="classlist_students",
        )
        self._bind_student_table(self.stud_tree, "classlist")
        self.stud_tree.bind("<Double-1>", lambda _e: self._edit_student(), add="+")
        self.stud_tree.bind("<Button-3>", self._on_stud_tree_right_click, add="+")
        bar = tk.Frame(right.body, bg=C["surface"])
        bar.pack(fill="x", pady=(12, 0))
        Btn(bar, "Edit", self._edit_student).pack(side="left")
        Btn(bar, "Remove", self._remove_student, "danger").pack(side="left", padx=8)
        Btn(bar, "Paste names", self._paste_student_names, "secondary", small=True).pack(side="right", padx=(0, 6))
        Btn(bar, "Import names from .txt…", self._import_students, "ghost").pack(side="right")

    @staticmethod
    def _compact_subject_time(sub: Subject) -> str:
        if sub.meeting_schedule:
            starts = [m.get("start_time", "").strip() for m in sub.meeting_schedule if m.get("start_time")]
            if starts:
                if len(set(starts)) == 1:
                    return starts[0]
                return f"{sub.meeting_schedule[0].get('day', '')} {starts[0]}".strip()
        return (sub.start_time or sub.time_schedule or "—").strip()

    def _default_subject_columns(self) -> List[str]:
        cols = ["Subject", "Year level", "Time", "Students", "Added"]
        if any(s.course_code for s in self.project.subjects):
            cols.insert(0, "Code")
        return cols

    def _subject_summary(self, i: int, sub: Subject) -> tuple:
        added = sub.created_on.isoformat() if sub.created_on else "—"
        return (
            sub.course_code or "—",
            sub.name,
            sub.class_info or "—",
            "/".join(sub.meeting_days) or "—",
            self._compact_subject_time(sub),
            len(sub.students),
            added,
        )

    def _refresh_subject_tree(self):
        self.subj_tree._default_columns = self._default_subject_columns()
        self._apply_table_column_visibility(self.subj_tree)
        self.subj_tree.delete(*self.subj_tree.get_children())
        for i, sub in enumerate(self.project.subjects):
            self.subj_tree.insert("", tk.END, iid=str(i), values=self._subject_summary(i, sub))
        if self.project.subjects:
            idx = min(self.current_subject_idx, len(self.project.subjects) - 1)
            self.subj_tree.selection_set(str(idx))

    def _refresh_subject_combo(self):
        names = [s.name for s in self.project.subjects]
        self.subject_combo["values"] = names
        if names:
            self.current_subject_idx = min(self.current_subject_idx, len(names) - 1)
            self.subject_combo.current(self.current_subject_idx)
        else:
            self.subject_var.set("")
        if hasattr(self, "manage_class_var"):
            current = self._current_subject()
            self.manage_class_var.set(self._selected_class_label(current))

    @staticmethod
    def _selected_class_label(sub: Optional[Subject]) -> str:
        if not sub:
            return "No class selected"
        title = f"{sub.course_code} · {sub.name}" if sub.course_code else sub.name
        return title if len(title) <= 28 else title[:27].rstrip() + "…"

    def _on_subject_tree_select(self, _e=None):
        sel = self.subj_tree.selection()
        if sel and int(sel[0]) != self.current_subject_idx:
            self._set_subject(int(sel[0]))

    def _set_subject(self, idx: int):
        if idx < 0 or idx >= len(self.project.subjects):
            return
        self.current_subject_idx = idx
        self.subject_combo.current(idx)
        if hasattr(self, "manage_class_var"):
            self.manage_class_var.set(self._selected_class_label(self.project.subjects[idx]))
        if self.subj_tree.selection() != (str(idx),):
            self.subj_tree.selection_set(str(idx))
        self._prefer_open = True
        self._load_students_for_current()
        self._refresh_attendance()
        self._refresh_seating()
        self._refresh_groupings()
        self._refresh_overview()

    def _resolve_scheduled_subject(
        self, now: Optional[datetime] = None
    ) -> Tuple[Optional[int], bool, Optional[Tuple[str, str]]]:
        """Return (subject_idx, is_current, (day_str, start_str)) for the active or next upcoming class."""
        now = now or datetime.now()
        today_idx = now.weekday()
        day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        day = day_names[today_idx]
        minute_now = now.hour * 60 + now.minute
        match = None
        upcoming = None  # (day_offset, start_min, idx, day_str, start_str)
        for idx, sub in enumerate(self.project.subjects):
            meetings = sub.meeting_schedule or [
                {"day": d, "start_time": sub.start_time, "end_time": sub.end_time}
                for d in sub.meeting_days
            ]
            for meeting in meetings:
                mday = meeting.get("day", "")
                if mday not in day_names:
                    continue
                try:
                    start = datetime.strptime(meeting.get("start_time", ""), "%I:%M %p")
                    end = datetime.strptime(meeting.get("end_time", ""), "%I:%M %p")
                except ValueError:
                    continue
                start_min = start.hour * 60 + start.minute
                end_min = end.hour * 60 + end.minute
                if mday == day and start_min <= minute_now < end_min:
                    match = idx
                    break
                offset = (day_names.index(mday) - today_idx) % 7
                if offset == 0 and start_min <= minute_now:
                    offset = 7
                cand = (offset, start_min, idx, mday, meeting.get("start_time", ""))
                if upcoming is None or cand[:2] < upcoming[:2]:
                    upcoming = cand
            if match is not None:
                break

        if match is not None:
            return match, True, None
        if upcoming is not None:
            return upcoming[2], False, (upcoming[3], upcoming[4])
        return None, False, None

    def _apply_auto_class_selection(self, force: bool = False):
        if not self.winfo_exists() or not self.project.settings.auto_select_class_by_time:
            return
        target_idx, is_current, upcoming_info = self._resolve_scheduled_subject()
        if target_idx is not None and (force or target_idx != self._last_auto_class_idx):
            self._last_auto_class_idx = target_idx
            if target_idx != self.current_subject_idx:
                self._set_subject(target_idx)
                if is_current:
                    self.status.set(f"Switched to {self.project.subjects[target_idx].name} for its scheduled class time.")
                elif upcoming_info is not None:
                    self.status.set(
                        f"Selected upcoming class: {self.project.subjects[target_idx].name} ({upcoming_info[0]} {upcoming_info[1]})."
                    )
        elif target_idx is None:
            self._last_auto_class_idx = None

    def _auto_select_class_by_time(self):
        if not self.winfo_exists():
            return
        self._apply_auto_class_selection(force=False)
        self.after(30000, self._auto_select_class_by_time)

    def _load_students_for_current(self):
        self.stud_tree.delete(*self.stud_tree.get_children())
        self.stud_tree._row_tooltips = {}
        sub = self._current_subject()
        if self.stud_sub:
            self.stud_sub.configure(text=sub.name if sub else "Add a subject first")
        if hasattr(self, "stud_meta"):
            if sub:
                meets = "/".join(sub.meeting_days)
                time_txt = self._compact_subject_time(sub)
                n_stud = len(sub.students)
                parts = [p for p in (meets, time_txt, f"{n_stud} student{'s' if n_stud != 1 else ''}") if p and p != "—"]
                self.stud_meta.configure(text=" · ".join(parts))
            else:
                self.stud_meta.configure(text=" ")
        if not sub:
            return
        for display_i, i in enumerate(self._student_indices(sub)):
            st = sub.students[i]
            first, last = self._student_name_parts(st)
            added = st.added_on.isoformat() if st.added_on else "—"
            if st.highlight and st.note:
                self.stud_tree._row_tooltips[str(i)] = f"{st.highlight}: {st.note}"
            elif st.highlight or st.note:
                self.stud_tree._row_tooltips[str(i)] = st.highlight or st.note
            self.stud_tree.insert("", tk.END, iid=str(i), values=(display_i + 1, st.id or "", last, first, added))

    def _after_roster_change(self):
        self._refresh_subject_tree_counts()
        self._load_students_for_current()
        self._refresh_attendance()
        self._refresh_seating()
        self._refresh_groupings()
        self._refresh_overview()
        self._persist()

    def _refresh_subject_tree_counts(self):
        for i, sub in enumerate(self.project.subjects):
            if self.subj_tree.exists(str(i)):
                self.subj_tree.item(str(i), values=self._subject_summary(i, sub))

    # ---- subject dialogs
    def _subject_form(self, sub: Optional[Subject] = None):
        return ask_form(
            self,
            "Edit subject" if sub else "New subject",
            [
                dict(key="name", label="Subject name", required=True, value=sub.name if sub else "", width=44),
                dict(key="course_code", label="Course code", value=sub.course_code if sub else "", width=20, hint="Optional, e.g. IT 101"),
                dict(key="year_level", label="Year level", kind="choice", choices=YEAR_LEVEL_CHOICES,
                     value=sub.year_level if sub else ""),
                dict(key="section", label="Section", value=sub.section if sub else "",
                     hint="Optional, e.g. BSIT 2-A"),
                dict(key="meetings", label="Weekly meeting times", kind="meetings", required=True,
                     value=(sub.meeting_schedule or [
                         {"day": d, "start_time": sub.start_time, "end_time": sub.end_time}
                         for d in sub.meeting_days
                     ]) if sub else [{"day": "Mon"}, {"day": "Wed"}],
                     hint="Add one row per meeting. End time defaults to one hour after start and can be changed."),
            ],
            subtitle="Sessions are generated from the start date on the days you pick.",
            submit="Save changes" if sub else "Create subject",
        )

    def _add_subject(self):
        res = self._subject_form()
        if not res:
            return
        sub = Subject(
            name=res["name"],
            course_code=res["course_code"],
            section=res["section"],
            year_level=res["year_level"],
            meeting_days=list(dict.fromkeys(m["day"] for m in res["meetings"])),
            start_time=res["meetings"][0]["start_time"],
            end_time=res["meetings"][0]["end_time"],
            meeting_schedule=res["meetings"],
            created_on=datetime.now().date(),
        )
        self.project.generate_sessions_for(sub, force=True)
        today = datetime.now().date()
        for delta in range(1, 7):
            past_day = today - timedelta(days=delta)
            if past_day.strftime("%a") in sub.meeting_days and not self.project.is_no_class(past_day):
                self.project.ensure_session_for_date(sub, past_day)
                break
        self.project.subjects.append(sub)
        self.current_subject_idx = len(self.project.subjects) - 1
        self._prefer_open = True
        self._refresh_all()
        self.status.set(f"Added subject “{sub.name}”.")

    def _edit_subject(self):
        sub = self._current_subject()
        if not sub:
            return
        res = self._subject_form(sub)
        if not res:
            return
        sub.name, sub.course_code, sub.section, sub.year_level = res["name"], res["course_code"], res["section"], res["year_level"]
        sub.meeting_schedule = res["meetings"]
        sub.meeting_days = list(dict.fromkeys(m["day"] for m in res["meetings"]))
        sub.start_time = res["meetings"][0]["start_time"] if res["meetings"] else ""
        sub.end_time = res["meetings"][0]["end_time"] if res["meetings"] else ""
        self.project.generate_sessions_for(sub, force=True)
        self._prefer_open = True
        self._refresh_all()
        self.status.set(f"Updated “{sub.name}”.")

    def _remove_subject(self):
        sub = self._current_subject()
        if not sub:
            messagebox.showinfo("No class selected", "There is no class subject to delete.")
            return
        if messagebox.askyesno("Move class to trash", f"Move “{sub.name}” to the trash bin?\n\nYou can restore it for 30 days."):
            idx = min(self.current_subject_idx, len(self.project.subjects) - 1)
            self.project.deleted_subjects.append({"subject": sub.to_dict(), "deleted_on": datetime.now().date().isoformat()})
            del self.project.subjects[idx]
            self.current_subject_idx = max(0, idx - 1)
            self._prefer_open = True
            self._refresh_all()
            self.status.set(f"Moved “{sub.name}” to trash. Restore it from Tools → Trash bin within 30 days.")

    def _open_trash_bin(self):
        self.project.prune_expired_trash()
        dialog = tk.Toplevel(self)
        dialog.title("Class trash bin · 30 day recovery")
        dialog.configure(bg=C["surface"])
        dialog.transient(self)
        body = tk.Frame(dialog, bg=C["surface"])
        body.pack(fill="both", expand=True, padx=20, pady=18)
        label(body, "Deleted classes", 16, True).pack(anchor="w")
        label(body, "Classes stay here for 30 days, then are removed automatically.", 9, fg=C["muted"]).pack(anchor="w", pady=(3, 12))
        tree = self._tree(body, ("Class", "Deleted", "Expires", "Action"), (250, 110, 110, 150), height=8, table_key="trash")
        def refresh():
            tree.delete(*tree.get_children())
            for i, entry in enumerate(self.project.deleted_subjects):
                deleted = datetime.strptime(entry["deleted_on"], "%Y-%m-%d").date()
                name = entry["subject"].get("name", "Untitled class")
                tree.insert("", tk.END, iid=str(i), values=(name, deleted.isoformat(), (deleted + __import__('datetime').timedelta(days=30)).isoformat(), "Double-click to restore"))
        refresh()
        actions = tk.Frame(body, bg=C["surface"])
        actions.pack(fill="x", pady=(12, 0))
        def restore():
            sel = tree.selection()
            if not sel: return
            entry = self.project.deleted_subjects[int(sel[0])]
            class_name = entry["subject"].get("name", "this class")
            if not messagebox.askyesno(
                "Restore class", f"Restore “{class_name}” to your class list?\n\nIts students, schedule, attendance, and seating data will return.", parent=dialog
            ):
                return
            entry = self.project.deleted_subjects.pop(int(sel[0]))
            self.project.subjects.append(Subject.from_dict(entry["subject"]))
            self.current_subject_idx = len(self.project.subjects) - 1
            self._refresh_all(); self._persist(); refresh()
            self.status.set("Class restored from trash.")
        tree.bind("<Double-1>", lambda _event: restore())
        def purge():
            sel = tree.selection()
            if not sel: return
            if messagebox.askyesno("Delete permanently", "Permanently delete this class and all its data? This cannot be undone.", parent=dialog):
                del self.project.deleted_subjects[int(sel[0])]
                self._persist(); refresh()
        Btn(actions, "Restore class", restore, "primary").pack(side="left")
        Btn(actions, "Delete permanently", purge, "danger").pack(side="left", padx=8)
        Btn(actions, "Close", dialog.destroy, "ghost").pack(side="right")
        dialog.geometry("680x420")

    # ---- student dialogs
    def _student_form(self, st: Optional[Student] = None):
        first, last = self._student_name_parts(st) if st else ("", "")
        return ask_form(
            self,
            "Edit student" if st else "Add student",
            [
                dict(key="first", label="First name", required=True, value=first, group="a", width=22),
                dict(key="last", label="Last name", required=True, value=last, group="a", width=22),
                dict(key="id", label="ID / number", value=(st.id or "") if st else "", group="a", hint="Optional"),
                dict(key="highlight", label="Tag / highlight", kind="choice",
                     choices=["", "Late Enrollee", "Flagged", "Special Note"],
                     value=(st.highlight if st else ""), group="b", width=18,
                     hint="Optional badge (e.g. Late Enrollee)"),
                dict(key="note", label="Comment / note", value=(st.note if st else ""),
                     group="b", width=34, hint="Optional note shown on hover"),
            ],
            submit="Save changes" if st else "Add student",
        )

    def _selected_student_idx(self) -> Optional[int]:
        sel = self.stud_tree.selection()
        return int(sel[0]) if sel else None

    def _add_student(self):
        sub = self._current_subject()
        if not sub:
            messagebox.showinfo("No subject", "Add a subject first.")
            return
        res = self._student_form()
        if res:
            first = capitalize_name(res["first"])
            last = capitalize_name(res["last"])
            full_name = f"{first} {last}".strip()
            sub.students.append(
                Student(
                    name=full_name,
                    first_name=first,
                    last_name=last,
                    id=res["id"] or None,
                    added_on=datetime.now().date(),
                    highlight=res["highlight"],
                    note=res["note"],
                )
            )
            self._after_roster_change()
            self.status.set(f"Added {full_name}.")

    def _paste_student_names(self):
        sub = self._current_subject()
        if not sub:
            messagebox.showinfo("No subject", "Add a subject first.")
            return
        res = ask_form(
            self,
            "Paste student names",
            [dict(key="names", label="Names (one per line)", kind="multiline", required=True,
                  height=8, width=48,
                  hint="Paste a column of names from Excel (First Last or Last, First). Each nonblank line becomes an editable student." )],
            subtitle="One student will be created for each nonblank line.",
            submit="Add students",
        )
        if not res:
            return
        today = datetime.now().date()
        for raw_name in res["names"]:
            first, last = parse_student_name(raw_name)
            full_name = f"{first} {last}".strip()
            sub.students.append(Student(name=full_name, first_name=first, last_name=last, added_on=today))
        self._after_roster_change()
        self.status.set(f"Added {len(res['names'])} students to {sub.name}.")

    def _on_stud_tree_right_click(self, event):
        if self.stud_tree.identify_region(event.x, event.y) not in ("cell", "tree"):
            return
        iid = self.stud_tree.identify_row(event.y)
        if not iid:
            return
        self.stud_tree.selection_set(iid)
        self.stud_tree.focus(iid)
        self._open_student_context_menu(int(iid), event.x_root, event.y_root)

    def _open_student_context_menu(self, idx: int, x_root: int, y_root: int):
        sub = self._current_subject()
        if not sub or not (0 <= idx < len(sub.students)):
            return
        st = sub.students[idx]
        menu = tk.Menu(self, tearoff=0)
        has_note = bool(st.highlight or st.note)
        menu.add_command(
            label="Edit comment / tag…" if has_note else "Add comment / tag…",
            command=lambda i=idx: self._edit_student_comment(i),
        )
        menu.add_command(label="Edit student…", command=lambda i=idx: self._edit_student(i))
        if has_note:
            menu.add_separator()
            menu.add_command(label="Clear comment & tag", command=lambda i=idx: self._clear_student_comment(i))
        try:
            menu.tk_popup(x_root, y_root)
        finally:
            menu.grab_release()

    def _edit_student_comment(self, idx: int):
        sub = self._current_subject()
        if not sub or not (0 <= idx < len(sub.students)):
            return
        st = sub.students[idx]
        res = ask_form(
            self,
            f"Comment & tag · {st.name}",
            [
                dict(
                    key="highlight",
                    label="Tag / highlight",
                    kind="choice",
                    choices=["", "Late Enrollee", "Flagged", "Special Note"],
                    value=st.highlight,
                    width=22,
                    hint="Optional tag (e.g. Late Enrollee skips pre-enrollment absences)",
                ),
                dict(
                    key="note",
                    label="Comment / note",
                    value=st.note,
                    width=40,
                    hint="Optional note shown when hovering the comment button",
                ),
            ],
            submit="Save",
        )
        if res:
            st.highlight = res["highlight"]
            st.note = res["note"]
            self._after_roster_change()
            self.status.set(f"Updated note for {st.name}." if (st.highlight or st.note) else f"Cleared note for {st.name}.")

    def _clear_student_comment(self, idx: int):
        sub = self._current_subject()
        if not sub or not (0 <= idx < len(sub.students)):
            return
        st = sub.students[idx]
        st.highlight = ""
        st.note = ""
        self._after_roster_change()
        self.status.set(f"Cleared note for {st.name}.")

    def _edit_student(self, idx: Optional[int] = None):
        sub = self._current_subject()
        idx = self._selected_student_idx() if idx is None else idx
        if not sub or idx is None or not (0 <= idx < len(sub.students)):
            return
        st = sub.students[idx]
        res = self._student_form(st)
        if res:
            st.first_name = capitalize_name(res["first"])
            st.last_name = capitalize_name(res["last"])
            st.name = f"{st.first_name} {st.last_name}".strip()
            st.id = res["id"] or None
            st.highlight = res["highlight"]
            st.note = res["note"]
            self._after_roster_change()

    def _remove_student(self):
        sub, idx = self._current_subject(), self._selected_student_idx()
        if not sub or idx is None:
            return
        if not messagebox.askyesno("Remove student", f"Remove {sub.students[idx].name}?"):
            return
        for sess in sub.sessions:
            sess.marks = {(k - 1 if k > idx else k): v for k, v in sess.marks.items() if k != idx}
            sess.held = any(v is not None for v in sess.marks.values())
        sub.ensure_seating()
        for r in sub.seating:
            for c, v in enumerate(r):
                if v == idx:
                    r[c] = None
                elif v is not None and v > idx:
                    r[c] = v - 1
        del sub.students[idx]
        self._after_roster_change()

    def _import_students(self):
        sub = self._current_subject()
        if not sub:
            return
        path = filedialog.askopenfilename(title="Text file with one name per line",
                                          filetypes=[("Text", "*.txt"), ("All", "*.*")])
        if not path:
            return
        added = 0
        today = datetime.now().date()
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    first, last = parse_student_name(line.strip())
                    full_name = f"{first} {last}".strip()
                    sub.students.append(Student(name=full_name, first_name=first, last_name=last, added_on=today))
                    added += 1
        self._after_roster_change()
        self.status.set(f"Imported {added} students into {sub.name}.")

    # ================================================================ HOLIDAYS
