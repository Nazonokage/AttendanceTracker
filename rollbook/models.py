"""
Data models for the flexible Attendance & Performance Tracker.
Core focus: term-based attendance percentages, status bands, and flexible scheduling.
"""

from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import date, datetime, timedelta
from typing import List, Dict, Optional, Any
import json
from copy import deepcopy


def _parse_date(value) -> Optional[date]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y"):
            try:
                return datetime.strptime(value.strip(), fmt).date()
            except ValueError:
                continue
    return None


def _date_str(d: Optional[date]) -> str:
    return d.isoformat() if d else ""


def capitalize_name(text: str) -> str:
    """Normalize whitespace and capitalize each word in a name."""
    words = (text or "").strip().split()
    out = []
    for w in words:
        if "-" in w:
            out.append("-".join(p[0].upper() + p[1:].lower() if p else "" for p in w.split("-")))
        else:
            out.append(w[0].upper() + w[1:].lower())
    return " ".join(out)


def parse_student_name(raw: str) -> tuple[str, str]:
    """Parse 'Last, First' or 'First Last' into auto-capitalized (first_name, last_name)."""
    text = (raw or "").strip()
    if not text:
        return "", ""
    if "," in text:
        last_part, first_part = text.split(",", 1)
        return capitalize_name(first_part), capitalize_name(last_part)
    words = text.split()
    if len(words) == 1:
        return capitalize_name(words[0]), ""
    return capitalize_name(" ".join(words[:-1])), capitalize_name(words[-1])


@dataclass
class Term:
    name: str
    ends_on: Optional[date] = None  # optional inclusive end date

    def to_dict(self) -> dict:
        return {"name": self.name, "ends_on": _date_str(self.ends_on)}

    @classmethod
    def from_dict(cls, data: dict) -> "Term":
        return cls(name=data["name"], ends_on=_parse_date(data.get("ends_on")))


@dataclass
class NoClassRange:
    from_date: Optional[date]
    to_date: Optional[date] = None  # None = single day
    reason: str = ""

    def contains(self, d: date) -> bool:
        if not self.from_date:
            return False
        end = self.to_date or self.from_date
        return self.from_date <= d <= end

    def to_dict(self) -> dict:
        return {
            "from_date": _date_str(self.from_date),
            "to_date": _date_str(self.to_date),
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "NoClassRange":
        return cls(
            from_date=_parse_date(data.get("from_date")),
            to_date=_parse_date(data.get("to_date")),
            reason=data.get("reason", ""),
        )


@dataclass
class Student:
    name: str
    id: Optional[str] = None  # optional student number
    added_on: Optional[date] = None
    first_name: str = ""
    last_name: str = ""
    note: str = ""
    highlight: str = ""

    def __post_init__(self):
        first = capitalize_name(self.first_name)
        last = capitalize_name(self.last_name)
        if not first and not last and self.name:
            first, last = parse_student_name(self.name)
        elif not first and self.name:
            parsed_first, parsed_last = parse_student_name(self.name)
            first = parsed_first or capitalize_name(self.name)
            last = last or parsed_last
        elif not last and self.name:
            parsed_first, parsed_last = parse_student_name(self.name)
            if parsed_last and capitalize_name(self.name) != first:
                last = parsed_last
        self.first_name = first
        self.last_name = last
        full = " ".join(p for p in (first, last) if p).strip()
        self.name = full or capitalize_name(self.name)
        self.note = (self.note or "").strip()
        self.highlight = (self.highlight or "").strip()

    @property
    def last_first_name(self) -> str:
        if self.last_name and self.first_name:
            return f"{self.last_name}, {self.first_name}"
        return self.last_name or self.first_name or self.name

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "id": self.id,
            "added_on": _date_str(self.added_on),
            "note": self.note,
            "highlight": self.highlight,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Student":
        name = data.get("name", "")
        first, last = data.get("first_name", ""), data.get("last_name", "")
        return cls(
            name=name,
            id=data.get("id"),
            added_on=_parse_date(data.get("added_on")),
            first_name=first,
            last_name=last,
            note=data.get("note") or data.get("comment") or "",
            highlight=data.get("highlight") or data.get("tag") or "",
        )


@dataclass
class Session:
    """One class meeting column."""
    date: date
    day_name: str = ""  # e.g. Tue
    term_name: str = ""
    held: bool = False  # True once any mark is recorded
    # marks: student_index -> 1 (present), 0.5 (late), 0 (absent), None (blank)
    marks: Dict[int, Optional[float]] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "date": _date_str(self.date),
            "day_name": self.day_name,
            "term_name": self.term_name,
            "held": self.held,
            "marks": {str(k): v for k, v in self.marks.items()},
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Session":
        marks: Dict[int, Optional[float]] = {}
        for k, v in data.get("marks", {}).items():
            if v is None:
                marks[int(k)] = None
            else:
                fv = float(v)
                marks[int(k)] = int(fv) if fv.is_integer() else fv
        return cls(
            date=_parse_date(data["date"]),
            day_name=data.get("day_name", ""),
            term_name=data.get("term_name", ""),
            held=data.get("held", False),
            marks=marks,
        )


@dataclass
class Subject:
    name: str
    course_code: str = ""
    short_name: str = ""
    section: str = ""
    year_level: str = ""
    meeting_days: List[str] = field(default_factory=lambda: ["Mon", "Wed"])  # up to 3
    start_time: str = ""
    end_time: str = ""
    # One entry per weekly meeting: {day, start_time, end_time}.
    # Legacy subjects are upgraded from meeting_days/start_time/end_time on load.
    meeting_schedule: List[Dict[str, str]] = field(default_factory=list)
    created_on: Optional[date] = None
    students: List[Student] = field(default_factory=list)
    sessions: List[Session] = field(default_factory=list)
    # seating: list of rows, each row is list of student indices or None
    # seating_config: {rows, sections, pattern, overrides}
    seating_rows: int = 5
    seating_cols: int = 6
    seating_layout: List[List[int]] = field(default_factory=list)
    seating_config: Dict[str, Any] = field(default_factory=dict)
    seating: List[List[Optional[int]]] = field(default_factory=list)
    seating_pinned: List[List[bool]] = field(default_factory=list)
    seating_history: List[Dict[str, str]] = field(default_factory=list)

    @property
    def time_schedule(self) -> str:
        if self.meeting_schedule:
            return "; ".join(
                f"{m.get('day', '')} {m.get('start_time', '')}".strip()
                + (f"–{m['end_time']}" if m.get("end_time") else "")
                for m in self.meeting_schedule
            )
        s, e = self.start_time.strip(), self.end_time.strip()
        if s and e:
            return f"{s} – {e}"
        return s or e

    @property
    def class_info(self) -> str:
        return " · ".join(part for part in (self.year_level.strip(), self.section.strip()) if part)

    @staticmethod
    def default_seating_config(rows: int = 5, cols: int = 6) -> Dict[str, Any]:
        total_c = max(2, min(12, int(cols or 6)))
        left = total_c // 2
        right = total_c - left
        total_r = max(1, min(12, int(rows or 5)))
        return {
            "rows": total_r,
            "row_sections": [{"type": "seats", "rows": total_r}],
            "sections": [
                {"type": "seats", "cols": left},
                {"type": "aisle", "width": 1},
                {"type": "seats", "cols": right},
            ],
            "pattern": "grid",
            "overrides": {},
            "teacher_desk": True,
        }

    @classmethod
    def normalize_seating_config(cls, config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        if not isinstance(config, dict):
            return cls.default_seating_config()

        def _norm_axis(raw_list, count_key: str, max_total: int, fallback: int) -> List[Dict[str, Any]]:
            out: List[Dict[str, Any]] = []
            total = 0
            for sec in (raw_list or []):
                if not isinstance(sec, dict):
                    continue
                stype = sec.get("type")
                if stype == "aisle":
                    if out and out[-1]["type"] != "aisle":
                        out.append({"type": "aisle", "width": 1})
                elif stype == "seats":
                    try:
                        cnt = max(1, min(12, int(sec.get(count_key, 1) or 1)))
                    except (TypeError, ValueError):
                        cnt = 1
                    if total + cnt > max_total:
                        cnt = max(0, max_total - total)
                    if cnt >= 1:
                        # Automatically merge adjacent seat blocks when no aisle separates them.
                        if out and out[-1]["type"] == "seats":
                            merged = min(12, out[-1][count_key] + cnt)
                            total += merged - out[-1][count_key]
                            out[-1][count_key] = merged
                        else:
                            out.append({"type": "seats", count_key: cnt})
                            total += cnt
            while out and out[-1]["type"] == "aisle":
                out.pop()
            if not any(s["type"] == "seats" for s in out):
                out = [{"type": "seats", count_key: fallback}]
            return out

        sections = _norm_axis(config.get("sections"), "cols", 14, 6)
        raw_row_secs = config.get("row_sections")
        if not raw_row_secs:
            try:
                r_fallback = max(1, min(12, int(config.get("rows", 5) or 5)))
            except (TypeError, ValueError):
                r_fallback = 5
            raw_row_secs = [{"type": "seats", "rows": r_fallback}]
        row_sections = _norm_axis(raw_row_secs, "rows", 12, 5)
        rows = sum(s["rows"] for s in row_sections if s["type"] == "seats")

        pattern = config.get("pattern", "grid")
        if pattern not in ("grid", "checkerboard", "staggered"):
            pattern = "grid"
        raw_ov = config.get("overrides") or {}
        overrides: Dict[str, str] = {}
        if isinstance(raw_ov, dict):
            for k, v in raw_ov.items():
                if v in ("seat", "aisle", "blocked", "teacher_desk") and isinstance(k, str) and "-" in k:
                    overrides[k] = v
        return {
            "rows": rows,
            "row_sections": row_sections,
            "sections": sections,
            "pattern": pattern,
            "overrides": overrides,
            "teacher_desk": bool(config.get("teacher_desk", True)),
        }

    @classmethod
    def compile_seating_axes(
        cls, config: Dict[str, Any]
    ) -> Tuple[List[List[str]], List[Optional[int]], List[Optional[int]]]:
        """Compile seating_config into (grid[r][c], seat_row_nums[r], seat_col_nums[c])."""
        cfg = cls.normalize_seating_config(config)

        row_types: List[str] = []
        seat_row_nums: List[Optional[int]] = []
        r_counter = 0
        for sec in cfg["row_sections"]:
            if sec["type"] == "aisle":
                row_types.append("aisle")
                seat_row_nums.append(None)
            else:
                for _ in range(sec["rows"]):
                    r_counter += 1
                    row_types.append("seat")
                    seat_row_nums.append(r_counter)

        col_types: List[str] = []
        seat_col_nums: List[Optional[int]] = []
        c_counter = 0
        for sec in cfg["sections"]:
            if sec["type"] == "aisle":
                col_types.append("aisle")
                seat_col_nums.append(None)
            else:
                for _ in range(sec["cols"]):
                    c_counter += 1
                    col_types.append("seat")
                    seat_col_nums.append(c_counter)

        total_seat_cols = c_counter
        pattern = cfg["pattern"]
        overrides = cfg["overrides"]
        grid: List[List[str]] = []
        for r, rtype in enumerate(row_types):
            row_cells: List[str] = []
            for c, ctype in enumerate(col_types):
                if rtype == "aisle" or ctype == "aisle":
                    cell = "aisle"
                else:
                    sr_idx = (seat_row_nums[r] or 1) - 1
                    sc_idx = (seat_col_nums[c] or 1) - 1
                    if pattern == "checkerboard":
                        cell = "seat" if (sr_idx + sc_idx) % 2 == 0 else "blocked"
                    elif pattern == "staggered":
                        if total_seat_cols >= 3 and (
                            (sr_idx % 2 == 1 and sc_idx == 0)
                            or (sr_idx % 2 == 0 and sc_idx == total_seat_cols - 1)
                        ):
                            cell = "blocked"
                        elif total_seat_cols == 2 and (sr_idx + sc_idx) % 2 == 1:
                            cell = "blocked"
                        else:
                            cell = "seat"
                    else:
                        cell = "seat"
                ov = overrides.get(f"{r}-{c}")
                if ov in ("seat", "aisle", "blocked", "teacher_desk"):
                    cell = ov
                row_cells.append(cell)
            grid.append(row_cells)
        return grid, seat_row_nums, seat_col_nums

    @classmethod
    def compile_seating_config(cls, config: Dict[str, Any]) -> Tuple[List[List[str]], List[Optional[int]]]:
        grid, _row_nums, col_nums = cls.compile_seating_axes(config)
        return grid, col_nums

    def compiled_seating_grid(self) -> List[List[str]]:
        self.ensure_seating()
        grid, _ = self.compile_seating_config(self.seating_config)
        return grid

    def seating_capacity(self) -> int:
        grid = self.compiled_seating_grid()
        return sum(1 for row in grid for cell in row if cell == "seat")

    def seating_blocked_count(self) -> int:
        grid = self.compiled_seating_grid()
        return sum(1 for row in grid for cell in row if cell == "blocked")

    def is_active_seat(self, r: int, c: int) -> bool:
        grid = self.compiled_seating_grid()
        return 0 <= r < len(grid) and 0 <= c < len(grid[r]) and grid[r][c] == "seat"

    def seat_label(self, r: int, c: int) -> str:
        _, row_nums, col_nums = self.compile_seating_axes(self.seating_config)
        row_num = row_nums[r] if 0 <= r < len(row_nums) and row_nums[r] is not None else (r + 1)
        col_num = col_nums[c] if 0 <= c < len(col_nums) and col_nums[c] is not None else (c + 1)
        return f"R{row_num}·C{col_num}"

    def ensure_seating(self):
        migrated_from_legacy = False
        if not self.seating_config:
            migrated_from_legacy = True
            if self.seating_layout:
                first_row = [
                    int(n) for n in self.seating_layout[0]
                    if str(n).isdigit() and 1 <= int(n) <= 12
                ]
                sections: List[Dict[str, Any]] = []
                for idx, cnt in enumerate(first_row or [int(self.seating_cols or 6)]):
                    if idx:
                        sections.append({"type": "aisle", "width": 1})
                    sections.append({"type": "seats", "cols": cnt})
                self.seating_config = self.normalize_seating_config({
                    "rows": len(self.seating_layout),
                    "sections": sections,
                    "pattern": "grid",
                    "overrides": {},
                })
            else:
                self.seating_config = self.default_seating_config(
                    self.seating_rows or 5, self.seating_cols or 6
                )
        else:
            self.seating_config = self.normalize_seating_config(self.seating_config)

        grid, seat_nums = self.compile_seating_config(self.seating_config)
        rows = len(grid)
        grid_cols = len(grid[0]) if grid else 0
        seat_cols_only = sum(1 for n in seat_nums if n is not None)

        self.seating_rows = rows
        self.seating_cols = seat_cols_only
        self.seating_layout = [
            [s["cols"] for s in self.seating_config["sections"] if s["type"] == "seats"]
            for _ in range(rows)
        ]

        old_seating = self.seating
        old_pinned = self.seating_pinned
        normalized: List[List[Optional[int]]] = [[None] * grid_cols for _ in range(rows)]
        pinned_norm: List[List[bool]] = [[False] * grid_cols for _ in range(rows)]
        seen: set[int] = set()

        for r in range(rows):
            source = old_seating[r] if r < len(old_seating) else []
            source_p = old_pinned[r] if r < len(old_pinned) else []
            legacy_row = (
                migrated_from_legacy
                and len(source) == seat_cols_only
                and seat_cols_only < grid_cols
            )
            seat_idx_cursor = 0
            for c in range(grid_cols):
                if legacy_row:
                    if seat_nums[c] is None:
                        continue
                    src_c = seat_idx_cursor
                    seat_idx_cursor += 1
                else:
                    src_c = c
                if grid[r][c] != "seat":
                    continue
                val = source[src_c] if src_c < len(source) else None
                if isinstance(val, int) and 0 <= val < len(self.students) and val not in seen:
                    normalized[r][c] = val
                    pinned_norm[r][c] = bool(source_p[src_c]) if src_c < len(source_p) else False
                    seen.add(val)

        self.seating, self.seating_pinned = normalized, pinned_norm

    def seat_for_student(self, student_idx: int) -> Optional[tuple[int, int]]:
        """Return (row, col) for a seated student, or None if unassigned."""
        self.ensure_seating()
        for r, row in enumerate(self.seating):
            for c, val in enumerate(row):
                if val == student_idx:
                    return (r, c)
        return None

    def unassigned_students(self) -> List[int]:
        """Return indices of students who do not currently have a seat."""
        self.ensure_seating()
        seated = {v for row in self.seating for v in row if v is not None}
        return [i for i in range(len(self.students)) if i not in seated]

    def record_seating_event(self, event: str, limit: int = 120) -> None:
        """Append a timestamped seating activity entry, keeping the latest `limit` items."""
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.seating_history.insert(0, {"ts": stamp, "event": event})
        if len(self.seating_history) > limit:
            del self.seating_history[limit:]

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "course_code": self.course_code,
            "short_name": self.short_name,
            "section": self.section,
            "year_level": self.year_level,
            "meeting_days": self.meeting_days,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "meeting_schedule": self.meeting_schedule,
            "created_on": _date_str(self.created_on),
            "students": [s.to_dict() for s in self.students],
            "sessions": [s.to_dict() for s in self.sessions],
            "seating_rows": self.seating_rows,
            "seating_cols": self.seating_cols,
            "seating_layout": self.seating_layout,
            "seating_config": self.seating_config,
            "seating": self.seating,
            "seating_pinned": self.seating_pinned,
            "seating_history": self.seating_history,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Subject":
        schedule = data.get("meeting_schedule") or [
            {"day": day, "start_time": data.get("start_time", ""),
             "end_time": data.get("end_time", "")}
            for day in data.get("meeting_days", ["Mon", "Wed"])
        ]
        sub = cls(
            name=data["name"],
            course_code=data.get("course_code", ""),
            short_name=data.get("short_name", ""),
            section=data.get("section", ""),
            year_level=data.get("year_level", ""),
            meeting_days=data.get("meeting_days", ["Mon", "Wed"]),
            start_time=data.get("start_time", ""),
            end_time=data.get("end_time", ""),
            meeting_schedule=schedule,
            created_on=_parse_date(data.get("created_on")),
            students=[Student.from_dict(s) for s in data.get("students", [])],
            sessions=[sess for sess in (Session.from_dict(s) for s in data.get("sessions", [])) if sess.date is not None],
            seating_rows=data.get("seating_rows", 5),
            seating_cols=data.get("seating_cols", 6),
            seating_layout=data.get("seating_layout", []),
            seating_config=data.get("seating_config", {}),
            seating=data.get("seating", []),
            seating_pinned=data.get("seating_pinned", []),
            seating_history=list(data.get("seating_history", [])),
        )
        sub.ensure_seating()
        return sub


def _default_semester_label(ref: Optional[date] = None) -> str:
    d = ref or datetime.now().date()
    if d.month >= 6:
        return f"1st Semester, A.Y. {d.year}-{d.year + 1}"
    return f"2nd Semester, A.Y. {d.year - 1}-{d.year}"


@dataclass
class Settings:
    program: str = "BSIT"
    instructor: str = "Instructor Name"
    semester: str = field(default_factory=_default_semester_label)
    classes_start: date = field(default_factory=lambda: datetime.now().date())
    terms: List[Term] = field(default_factory=list)
    excellent_threshold: float = 0.90
    satisfactory_threshold: float = 0.60
    excellent_label: str = "Excellent"
    satisfactory_label: str = "Satisfactory"
    atrisk_label: str = "At Risk"
    attendance_weight: float = 0.10  # out of 1.0 (10%)
    max_sessions: int = 60
    max_students: int = 50
    dark_mode: bool = False
    auto_select_class_by_time: bool = True
    active_term: str = ""
    table_columns: Dict[str, List[str]] = field(default_factory=dict)

    def __post_init__(self):
        if not self.terms:
            self.terms = [
                Term("PRELIM"),
                Term("MIDTERM"),
                Term("PREFINAL"),
                Term("FINAL"),
            ]
        if not self.active_term and self.terms:
            self.active_term = self.terms[0].name

    def term_for_date(self, d: date) -> Optional[str]:
        """Assign session to the first dated term ending on/after d, else active_term."""
        dated = sorted((t for t in self.terms if t.ends_on is not None), key=lambda x: x.ends_on)
        for t in dated:
            if d <= t.ends_on:
                return t.name
        if self.active_term and any(t.name == self.active_term for t in self.terms):
            return self.active_term
        return self.terms[0].name if self.terms else None

    def status_for(self, pct: Optional[float]) -> str:
        if pct is None:
            return ""
        if pct >= self.excellent_threshold:
            return self.excellent_label
        if pct >= self.satisfactory_threshold:
            return self.satisfactory_label
        return self.atrisk_label

    def clamp_pct(self, pct: Optional[float]) -> Optional[float]:
        """Clamp a percentage between satisfactory_threshold (floor) and excellent_threshold (ceiling)."""
        if pct is None:
            return None
        low = min(self.satisfactory_threshold, self.excellent_threshold)
        high = max(self.satisfactory_threshold, self.excellent_threshold)
        return max(low, min(pct, high))

    def to_dict(self) -> dict:
        return {
            "program": self.program,
            "instructor": self.instructor,
            "semester": self.semester,
            "classes_start": _date_str(self.classes_start),
            "terms": [t.to_dict() for t in self.terms],
            "excellent_threshold": self.excellent_threshold,
            "satisfactory_threshold": self.satisfactory_threshold,
            "excellent_label": self.excellent_label,
            "satisfactory_label": self.satisfactory_label,
            "atrisk_label": self.atrisk_label,
            "attendance_weight": self.attendance_weight,
            "max_sessions": self.max_sessions,
            "max_students": self.max_students,
            "dark_mode": self.dark_mode,
            "auto_select_class_by_time": self.auto_select_class_by_time,
            "active_term": self.active_term,
            "table_columns": {k: list(v) for k, v in self.table_columns.items()},
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Settings":
        today = datetime.now().date()
        s = cls(
            program=data.get("program", "BSIT"),
            instructor=data.get("instructor", "Instructor Name"),
            semester=data.get("semester") or _default_semester_label(today),
            classes_start=_parse_date(data.get("classes_start")) or today,
            excellent_threshold=float(data.get("excellent_threshold", 0.90)),
            satisfactory_threshold=float(data.get("satisfactory_threshold", 0.60)),
            excellent_label=data.get("excellent_label", "Excellent"),
            satisfactory_label=data.get("satisfactory_label", "Satisfactory"),
            atrisk_label=data.get("atrisk_label", "At Risk"),
            attendance_weight=float(data.get("attendance_weight", 0.10)),
            max_sessions=int(data.get("max_sessions", 60)),
            max_students=int(data.get("max_students", 50)),
            dark_mode=bool(data.get("dark_mode", False)),
            auto_select_class_by_time=bool(data.get("auto_select_class_by_time", True)),
            active_term=data.get("active_term", ""),
            table_columns={
                str(k): [str(c) for c in v]
                for k, v in (data.get("table_columns") or {}).items()
                if isinstance(v, list)
            },
        )
        if data.get("terms"):
            s.terms = [Term.from_dict(t) for t in data["terms"]]
        return s


@dataclass
class AttendanceProject:
    settings: Settings = field(default_factory=Settings)
    no_class_dates: List[NoClassRange] = field(default_factory=list)
    subjects: List[Subject] = field(default_factory=list)
    deleted_subjects: List[Dict[str, Any]] = field(default_factory=list)

    # ---------- schedule generation ----------
    def is_no_class(self, d: date) -> bool:
        return any(r.contains(d) for r in self.no_class_dates)

    def generate_sessions_for(self, subject: Subject, force: bool = False) -> None:
        """
        Keep past/current scheduled sessions up to today (so missed days can still be marked)
        plus any held/marked sessions, without pre-generating future dates.
        """
        if subject.sessions and not force:
            return

        today = datetime.now().date()
        old_marks: Dict[date, Dict[int, Optional[float]]] = {}
        for sess in subject.sessions:
            if sess.held or any(v is not None for v in sess.marks.values()):
                old_marks[sess.date] = dict(sess.marks)

        day_map = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}
        wanted = {day_map[d] for d in subject.meeting_days if d in day_map}

        sessions: List[Session] = []
        seen_dates = set()
        current = self.settings.classes_start
        while current <= today and len(sessions) < self.settings.max_sessions:
            if current.weekday() in wanted and not self.is_no_class(current):
                marks = old_marks.get(current, {})
                held = any(v is not None for v in marks.values())
                sessions.append(
                    Session(
                        date=current,
                        day_name=current.strftime("%a"),
                        term_name=self.settings.term_for_date(current) or "",
                        held=held,
                        marks=marks,
                    )
                )
                seen_dates.add(current)
            current += timedelta(days=1)

        for d, marks in old_marks.items():
            if d not in seen_dates:
                sessions.append(
                    Session(
                        date=d,
                        day_name=d.strftime("%a"),
                        term_name=self.settings.term_for_date(d) or "",
                        held=True,
                        marks=marks,
                    )
                )
        sessions.sort(key=lambda s: s.date)
        subject.sessions = sessions

    def ensure_session_for_date(self, subject: Subject, target_date: date) -> tuple[int, Session]:
        """Return (index, Session) for target_date, inserting a session chronologically if missing."""
        for idx, sess in enumerate(subject.sessions):
            if sess.date == target_date:
                return idx, sess
        new_sess = Session(
            date=target_date,
            day_name=target_date.strftime("%a"),
            term_name=self.settings.term_for_date(target_date) or "",
            held=False,
            marks={},
        )
        subject.sessions.append(new_sess)
        subject.sessions.sort(key=lambda s: s.date)
        return subject.sessions.index(new_sess), new_sess

    def regenerate_all_schedules(self, force: bool = True) -> None:
        for sub in self.subjects:
            self.generate_sessions_for(sub, force=force)

    # ---------- performance calculations (the primary feature) ----------
    def student_term_stats(self, subject: Subject, student_idx: int) -> Dict[str, Any]:
        """
        Returns:
          {
            "terms": {term_name: {"present": n, "held": n, "pct": float|None}},
            "total_present": int,
            "total_held": int,
            "semester_pct": float|None,
            "attendance_grade": float|None,  # out of weight (e.g. 0.1)
            "status": str
          }
        """
        term_stats: Dict[str, Dict[str, Any]] = {
            t.name: {"present": 0.0, "held": 0, "pct": None} for t in self.settings.terms
        }
        total_present = 0.0
        total_held = 0

        student = subject.students[student_idx] if 0 <= student_idx < len(subject.students) else None
        is_late_enrollee = bool(
            student
            and student.highlight.strip().lower() == "late enrollee"
            and student.added_on is not None
        )

        for sess in subject.sessions:
            mark = sess.marks.get(student_idx)
            # Skip pre-enrollment unmarked sessions for Late Enrollee students.
            if is_late_enrollee and mark is None and sess.date < student.added_on:
                continue
            # a session is "held" if the class marked it held OR this student has a mark
            is_held = sess.held or mark is not None
            if not is_held:
                continue
            total_held += 1
            present = float(mark) if mark is not None else 0.0
            total_present += present

            tname = sess.term_name or self.settings.term_for_date(sess.date)
            if tname and tname in term_stats:
                term_stats[tname]["held"] += 1
                term_stats[tname]["present"] += present

        for tname, st in term_stats.items():
            st["present"] = int(st["present"]) if float(st["present"]).is_integer() else round(st["present"], 2)
            if st["held"] > 0:
                st["pct"] = st["present"] / st["held"]
            else:
                st["pct"] = None

        clean_total = int(total_present) if float(total_present).is_integer() else round(total_present, 2)
        semester_pct = (total_present / total_held) if total_held > 0 else None
        grade = (
            semester_pct * self.settings.attendance_weight
            if semester_pct is not None
            else None
        )
        status = self.settings.status_for(semester_pct)

        return {
            "terms": term_stats,
            "total_present": clean_total,
            "total_held": total_held,
            "semester_pct": semester_pct,
            "attendance_grade": grade,
            "status": status,
        }

    def class_term_averages(self, subject: Subject) -> Dict[str, Optional[float]]:
        """Average of student term % for each term (only students with data)."""
        if not subject.students:
            return {t.name: None for t in self.settings.terms}

        sums: Dict[str, float] = {t.name: 0.0 for t in self.settings.terms}
        counts: Dict[str, int] = {t.name: 0 for t in self.settings.terms}
        sem_sum = 0.0
        sem_count = 0

        for i in range(len(subject.students)):
            stats = self.student_term_stats(subject, i)
            for tname, st in stats["terms"].items():
                if st["pct"] is not None:
                    sums[tname] += st["pct"]
                    counts[tname] += 1
            if stats["semester_pct"] is not None:
                sem_sum += stats["semester_pct"]
                sem_count += 1

        result = {
            t: (sums[t] / counts[t] if counts[t] else None) for t in sums
        }
        result["SEMESTER"] = (sem_sum / sem_count) if sem_count else None
        return result

    def status_counts(self, subject: Subject) -> Dict[str, int]:
        counts = {
            self.settings.excellent_label: 0,
            self.settings.satisfactory_label: 0,
            self.settings.atrisk_label: 0,
        }
        for i in range(len(subject.students)):
            st = self.student_term_stats(subject, i)
            if st["status"] in counts:
                counts[st["status"]] += 1
        return counts

    def sessions_held_count(self, subject: Subject) -> int:
        return sum(1 for s in subject.sessions if s.held or any(v is not None for v in s.marks.values()))

    # ---------- persistence ----------
    def to_dict(self) -> dict:
        self.prune_expired_trash()
        return {
            "settings": self.settings.to_dict(),
            "no_class_dates": [r.to_dict() for r in self.no_class_dates],
            "subjects": [s.to_dict() for s in self.subjects],
            "deleted_subjects": self.deleted_subjects,
        }

    def prune_expired_trash(self, today: Optional[date] = None) -> None:
        today = today or datetime.now().date()
        cutoff = today - timedelta(days=30)
        self.deleted_subjects = [entry for entry in self.deleted_subjects
                                 if _parse_date(entry.get("deleted_on")) and _parse_date(entry["deleted_on"]) >= cutoff]

    @classmethod
    def from_dict(cls, data: dict) -> "AttendanceProject":
        return cls(
            settings=Settings.from_dict(data.get("settings", {})),
            no_class_dates=[NoClassRange.from_dict(r) for r in data.get("no_class_dates", [])],
            subjects=[Subject.from_dict(s) for s in data.get("subjects", [])],
            deleted_subjects=list(data.get("deleted_subjects", [])),
        )

    def save_json(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2)

    @classmethod
    def load_json(cls, path: str) -> "AttendanceProject":
        with open(path, "r", encoding="utf-8") as f:
            return cls.from_dict(json.load(f))


    def to_json_str(self) -> str:
        return json.dumps(self.to_dict())

    @classmethod
    def from_json_str(cls, payload: str) -> "AttendanceProject":
        return cls.from_dict(json.loads(payload))


def default_project() -> AttendanceProject:
    """Clean fresh project with today's date defaults and no sample data."""
    return AttendanceProject()


def sample_project() -> AttendanceProject:
    """Optional demo project with one sample class and roster."""
    today = datetime.now().date()
    proj = AttendanceProject()
    proj.no_class_dates = [
        NoClassRange(today + timedelta(days=21), today + timedelta(days=23), "Sample school break – edit or remove")
    ]
    subject = Subject(
        name="Data Communication and Networking 1",
        section="BSIT",
        meeting_days=["Tue", "Thu", today.strftime("%a")],
        start_time="09:00 AM",
        end_time="10:30 AM",
        created_on=today,
    )
    subject.meeting_days = list(dict.fromkeys(subject.meeting_days))
    subject.students = [
        Student("Jane Doe", added_on=today, first_name="Jane", last_name="Doe", id="2026001"),
        Student("Darren Watkins", added_on=today, first_name="Darren", last_name="Watkins", id="2026002"),
        Student("Maria Santos", added_on=today, first_name="Maria", last_name="Santos", id="2026003"),
        Student("Juan dela Cruz", added_on=today, first_name="Juan", last_name="dela Cruz", id="2026004"),
        Student("Aisha Reyes", added_on=today, first_name="Aisha", last_name="Reyes", id="2026005"),
        Student("Pedro Mendoza", added_on=today, first_name="Pedro", last_name="Mendoza", id="2026006"),
    ]
    proj.subjects = [subject]
    proj.generate_sessions_for(subject, force=True)
    if subject.sessions:
        session = subject.sessions[0]
        for index in range(len(subject.students)):
            session.marks[index] = 0 if index == 2 else 1
        session.held = True
    return proj
