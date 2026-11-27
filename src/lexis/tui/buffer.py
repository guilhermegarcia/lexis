"""A read-only text buffer with a vim-style cursor, for the entry pane.

Pure logic, no Textual: the entry's styled text is wrapped to the pane width,
and the cursor is an offset into the unwrapped plain text. Keeping the offset
canonical means a resize (re-wrap) never loses the cursor, and yanks copy the
original text, spaces and line breaks included, not the wrapped lines.

Every motion is a *target*: `target(motion, count, char)` says where the cursor
would go without moving it. Moving goes there; the `y` operator yanks from the
cursor to there, with vim's inclusive / exclusive / linewise rules. So any
motion combines with `y` (y$, y_, yf,, y}, 3yw...) without special cases.

As in vim, "line" means the logical line, between line breaks, however it is
wrapped: 0 ^ _ $ f t and yy work on it. j / k are the exception: they move by
screen line (vim's gj / gk), which suits long wrapped definitions better.
Words follow vim: a run of word characters, or a run of other non-blanks;
WORDs (W B E) are runs of non-blanks. { and } jump between blank lines, which
in an entry pane separate the entries.
"""

from __future__ import annotations

import bisect
import re

from rich.console import Console
from rich.style import Style
from rich.text import Text

TOKEN = re.compile(r"\w+|[^\w\s]+")  # vim word
BIG = re.compile(r"\S+")             # vim WORD
WORD = re.compile(r"\w+")            # what C conjugates
_CONSOLE = Console(width=10_000, color_system=None, legacy_windows=False)

INCLUSIVE = {"e", "E", "ge", "gE", "$", "f", "t"}   # y + these includes the target character
LINEWISE = {"j", "k", "gg", "G", "_", "{", "}"}     # y + these yanks whole lines
CHAR_MOTIONS = {"f", "F", "t", "T"}                 # take a character argument


class Buffer:
    def __init__(self, text: Text, width: int) -> None:
        self.text = text
        self.plain = text.plain
        self.offset = 0
        self.goal = 0  # remembered column for j/k, like vim's curswant
        self.anchor: int | None = None  # visual-mode start; None outside visual mode
        self.linewise = False  # V rather than v
        self.last_find: tuple[str, str] | None = None  # (f/F/t/T, char), for ; and ,
        self.width = 0
        self.lines: list[Text] = []
        self.starts: list[int] = []
        self.rewrap(width)

    # ------------------------------------------------------------ layout
    def rewrap(self, width: int) -> None:
        self.width = max(1, width)
        self.lines = list(self.text.wrap(_CONSOLE, self.width, overflow="fold"))
        if not self.lines:
            self.lines = [Text()]
        self.starts = []
        pos = 0
        for line in self.lines:
            s = line.plain
            if s:
                found = self.plain.find(s, pos)
                start = found if found >= 0 else pos
            else:  # an empty line sits just after the next line break
                nl = self.plain.find("\n", pos)
                start = nl + 1 if nl >= 0 else pos
            self.starts.append(start)
            pos = start + len(s)
        self.offset = self._clamp(self.offset)

    @property
    def row(self) -> int:
        return self._row_of(self.offset)

    @property
    def col(self) -> int:
        return self.offset - self.starts[self.row]

    def _row_of(self, offset: int) -> int:
        return max(0, bisect.bisect_right(self.starts, offset) - 1)

    def _len(self, row: int) -> int:
        return len(self.lines[row].plain)

    def _at(self, row: int, col: int) -> int:
        return self.starts[row] + max(0, min(col, self._len(row) - 1))

    def _clamp(self, offset: int) -> int:
        """Nearest offset that is on a screen line (not in whitespace dropped by wrapping)."""
        offset = max(0, min(offset, max(len(self.plain) - 1, 0)))
        row = self._row_of(offset)
        return self._at(row, offset - self.starts[row])

    def line_bounds(self, offset: int | None = None) -> tuple[int, int]:
        """Start and end (exclusive, before the line break) of the logical line at `offset`."""
        offset = self.offset if offset is None else offset
        start = self.plain.rfind("\n", 0, offset) + 1
        end = self.plain.find("\n", offset)
        return start, end if end >= 0 else len(self.plain)

    def _scan_from(self, offset: int) -> int:
        """Where a token scan may start: after the last whitespace at or before `offset`.

        Starting a regex scan inside a word would split it ("blorp" read from its
        second letter is the token "lorp"), so scans begin at a whitespace boundary.
        """
        return max(self.plain.rfind(ws, 0, offset + 1) for ws in " \n\t") + 1

    # ------------------------------------------------------------ targets
    def target(self, motion: str, count: int = 1, char: str = "") -> int:
        """Where `motion` (repeated `count` times) would put the cursor."""
        if motion in ("j", "k"):
            row = self.row + (count if motion == "j" else -count)
            return self._at(max(0, min(row, len(self.lines) - 1)), self.goal)
        if motion in (";", ","):
            if not self.last_find:
                return self.offset
            kind, char = self.last_find
            if motion == ",":
                kind = {"f": "F", "F": "f", "t": "T", "T": "t"}[kind]
            motion = kind
        offset = self.offset
        for _ in range(max(1, count)):
            nxt = self._step(motion, offset, char)
            if nxt is None or nxt == offset:
                break
            offset = nxt
        return offset

    def _step(self, motion: str, o: int, char: str) -> int | None:
        p = self.plain
        start, end = self.line_bounds(o)
        if motion == "h":
            return o - 1 if o > start else o
        if motion == "l":
            return o + 1 if o + 1 < end else o
        if motion == "0":
            return start
        if motion in ("^", "_"):
            line = p[start:end]
            return start + (len(line) - len(line.lstrip()))
        if motion == "$":
            return max(start, end - 1)
        if motion == "gg":
            return 0
        if motion == "G":
            return self.starts[-1]
        if motion in ("w", "W", "e", "E"):
            pattern = TOKEN if motion in ("w", "e") else BIG
            for m in pattern.finditer(p, self._scan_from(o)):
                pos = m.start() if motion in ("w", "W") else m.end() - 1
                if pos > o:
                    return pos
            # No next word: w goes to the end, as in vim (so yw on the last word yanks it).
            return len(p) if motion in ("w", "W") and o < len(p) - 1 else None
        if motion in ("b", "B", "ge", "gE"):
            pattern = TOKEN if motion in ("b", "ge") else BIG
            ends = motion in ("ge", "gE")
            found = [m.end() - 1 if ends else m.start() for m in pattern.finditer(p, 0, o + ends)]
            found = [pos for pos in found if pos < o]
            return found[-1] if found else None
        if motion in CHAR_MOTIONS:
            if not char:
                return None
            if motion == "f":
                i = p.find(char, o + 1, end)
            elif motion == "t":
                i = p.find(char, o + 2, end)
                i = i - 1 if i >= 0 else -1
            elif motion == "F":
                i = p.rfind(char, start, o)
            else:  # T
                i = p.rfind(char, start, o - 1)
                i = i + 1 if i >= 0 else -1
            return i if i >= 0 else None
        if motion == "}":
            i = p.find("\n\n", o + 1)
            return i + 1 if i >= 0 else max(len(p) - 1, 0)
        if motion == "{":
            i = p.rfind("\n\n", 0, max(o - 1, 0))
            return i + 1 if i >= 0 else 0
        return None

    # ------------------------------------------------------------ moving
    def move_to(self, offset: int, keep_goal: bool = False) -> None:
        self.offset = self._clamp(offset)
        if not keep_goal:
            self.goal = self.col

    def move(self, motion: str, count: int = 1, char: str = "") -> None:
        if motion in CHAR_MOTIONS and char:
            self.last_find = (motion, char)
        self.move_to(self.target(motion, count, char), keep_goal=motion in ("j", "k"))

    # Named motions (used by tests and the half-page keys).
    def left(self) -> None: self.move("h")
    def right(self) -> None: self.move("l")
    def down(self, n: int = 1) -> None: self.move("j", n)
    def up(self, n: int = 1) -> None: self.move("k", n)
    def line_start(self) -> None: self.move("0")
    def first_nonblank(self) -> None: self.move("^")
    def line_end(self) -> None: self.move("$")
    def top(self) -> None: self.move("gg")
    def bottom(self) -> None: self.move("G")
    def word_forward(self) -> None: self.move("w")
    def word_end(self) -> None: self.move("e")
    def word_back(self) -> None: self.move("b")

    # ------------------------------------------------------------ the y operator
    def span(self, motion: str, count: int = 1, char: str = "") -> str:
        """The text `y{count}{motion}` yanks, by vim's rules for that motion."""
        if motion in CHAR_MOTIONS and char:
            self.last_find = (motion, char)
        if motion in (";", ",") and self.last_find:
            kind = self.last_find[0]
            if motion == ",":
                kind = {"f": "F", "F": "f", "t": "T", "T": "t"}[kind]
            dest = self.target(motion, count)
            motion = kind
        else:
            if motion in CHAR_MOTIONS and self._step(motion, self.offset, char) is None:
                return ""  # f/t found nothing: yank nothing, not the character under the cursor
            dest = self.target(motion, count, char)
        if motion in LINEWISE:
            if motion == "_":  # y_ / 3y_: this line and the next count-1
                dest = self._logical_lines_down(count - 1)
            lo = self.line_bounds(min(self.offset, dest))[0]
            hi = self.line_bounds(max(self.offset, dest))[1]
            return self.plain[lo:hi]
        if dest == self.offset and motion not in INCLUSIVE:
            return ""  # the motion couldn't move (no match, end of text)
        lo, hi = sorted((self.offset, dest))
        if motion in INCLUSIVE:
            hi += 1
        return self.plain[lo:hi]

    def _logical_lines_down(self, n: int) -> int:
        offset = self.offset
        for _ in range(n):
            nl = self.plain.find("\n", offset)
            if nl < 0:
                break
            offset = nl + 1
        return offset

    def lines_span(self, count: int = 1) -> str:
        """yy / Y / 3yy: this logical line and the next count-1."""
        return self.span("_", count).strip()

    def text_object(self, kind: str, obj: str) -> str:
        """iw aw iW aW: the word (and, for a, the spaces after it) under the cursor."""
        m = self._token_at(TOKEN if obj == "w" else BIG)
        if not m:
            return ""
        lo, hi = m.span()
        if kind == "a":
            trail = re.match(r"[ \t]*", self.plain[hi:]).end()
            hi += trail
        return self.plain[lo:hi]

    # Shorthands kept for C and the tests.
    def _token_at(self, pattern: re.Pattern = TOKEN) -> re.Match | None:
        for m in pattern.finditer(self.plain, self._scan_from(self.offset)):
            if m.start() <= self.offset < m.end():
                return m
            if m.start() > self.offset:
                break
        return None

    def word_under_cursor(self) -> str | None:
        """The run of word characters under the cursor (for C: conjugate it)."""
        m = self._token_at(WORD)
        return m.group() if m else None

    def inner_word(self) -> str:
        return self.text_object("i", "w")

    def to_word_end(self) -> str:
        return self.span("e")

    def logical_line(self) -> str:
        return self.lines_span(1)

    def to_line_end(self) -> str:
        return self.span("$").rstrip()

    # ------------------------------------------------------------ visual mode
    def toggle_visual(self, linewise: bool = False) -> None:
        """v / V: start a selection, switch between the two kinds, or leave it."""
        if self.anchor is not None and self.linewise == linewise:
            self.anchor = None
        else:
            if self.anchor is None:
                self.anchor = self.offset
            self.linewise = linewise

    def swap_ends(self) -> None:
        """o in visual mode: jump to the other end of the selection."""
        if self.anchor is not None:
            self.anchor, self.offset = self.offset, self.anchor
            self.goal = self.col

    def selection(self) -> tuple[int, int] | None:
        """(first, last) selected offsets, both inclusive."""
        if self.anchor is None:
            return None
        lo, hi = min(self.anchor, self.offset), max(self.anchor, self.offset)
        if self.linewise:
            lo, hi = self.line_bounds(lo)[0], max(self.line_bounds(hi)[1] - 1, lo)
        return lo, hi

    def selected_text(self) -> str:
        sel = self.selection()
        return self.plain[sel[0]:sel[1] + 1] if sel else ""

    # ------------------------------------------------------------ display
    def render(self, cursor: Style | None, selection: Style | None) -> Text:
        """The wrapped text, with the cursor and selection drawn in (cursor=None hides it)."""
        lines = list(self.lines)
        sel = self.selection()
        if sel and selection is not None:
            for row, line in enumerate(lines):
                start, end = self.starts[row], self.starts[row] + len(line.plain)
                lo, hi = max(sel[0], start), min(sel[1] + 1, end)
                if lo < hi:
                    line = lines[row] = line.copy()
                    line.stylize(selection, lo - start, hi - start)
        if cursor is not None:
            row, col = self.row, self.col
            line = lines[row].copy()
            if col >= len(line.plain):  # empty line: draw the cursor on a space
                line.append(" ")
            line.stylize(cursor, col, col + 1)
            lines[row] = line
        return Text("\n").join(lines)
