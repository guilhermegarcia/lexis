"""The entry pane: styled entry text with a free vim cursor (see buffer.py).

Keys, while the entry has focus (no vim counts: user's call, 2026-12-03):
  h j k l, arrows            move (j/k by screen line, like vim's gj/gk)
  w b e ge, W B E gE         word and WORD motions
  0 ^ _ $                    line start, first non-blank, end (the whole line)
  f F t T + char, ; ,        find a character on the line, repeat, reverse
  { }  gg G  Ctrl-d Ctrl-u   previous/next entry, top/bottom, half page
  v V o                      visual / visual line mode, swap ends; Esc leaves
  y + any motion             yank (yw y$ y_ yf, y}...), yy/Y the line
  yiw yaw yiW yaW            yank a word (a: with the spaces after it)
  y in visual mode           yank the selection
  d (or gd)                  look up the word under the cursor (the selection in
                             visual mode) in dictionaries of the same language
Yanks go to the clipboard through the app, and d asks the app to look the word
up (`go_to_definition`). The app's own C key reads `word_under_cursor()`.
"""

from __future__ import annotations

from rich.style import Style
from rich.text import Text
from textual.binding import Binding
from textual.color import Color, ColorParseError
from textual.events import Key, Resize
from textual.geometry import Region
from textual.widgets import Static

from .buffer import CHAR_MOTIONS, Buffer

# key name -> token handled by action_key. Footer entries: j/k, d, yy (C is the app's); v made room for d within 80 columns.
_KEYS = {
    "h": "h", "left": "h", "l": "l", "right": "l",
    "j": "j", "down": "j", "k": "k", "up": "k",
    "w": "w", "b": "b", "e": "e", "W": "W", "B": "B", "E": "E",
    "0": "0", "circumflex_accent": "^", "underscore": "_", "dollar_sign": "$",
    "home": "0", "end": "$",
    "f": "f", "F": "F", "t": "t", "T": "T", "semicolon": ";", "comma": ",",
    "left_curly_bracket": "{", "right_curly_bracket": "}",
    "g": "g", "d": "d", "G": "G", "ctrl+d": "ctrl+d", "ctrl+u": "ctrl+u",
    "y": "y", "Y": "Y", "i": "i", "a": "a", "v": "v", "V": "V", "o": "o",
    "escape": "escape",
}
_SHOWN = {"j": ("j/k", "Move"), "d": ("d", "Define"), "y": ("yy", "Yank")}
MOTIONS = {"h", "l", "j", "k", "w", "b", "e", "W", "B", "E", "0", "^", "_", "$",
           "G", "{", "}", ";", ","}


class EntryView(Static, can_focus=True):
    BINDINGS = [
        Binding(key, f"key('{tok}')", _SHOWN[key][1] if key in _SHOWN else tok,
                key_display=_SHOWN[key][0] if key in _SHOWN else None, show=key in _SHOWN)
        for key, tok in _KEYS.items()
    ]

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.buffer: Buffer | None = None
        self._reset()

    def _reset(self) -> None:
        """Forget a half-typed command (operator, prefix)."""
        self.op = ""        # "y" while an operator waits for its motion
        self.prefix = ""    # "g", "i"/"a" (text object), or f/F/t/T waiting for a char

    # ------------------------------------------------------------ content
    def set_entry(self, text: Text) -> None:
        """Show an entry, cursor at the top."""
        self.buffer = Buffer(text, self.size.width or 80)
        self._reset()
        self._redraw()

    def move_cursor(self, offset: int) -> None:
        """Put the cursor at `offset` and scroll to it (Ctrl-o after gd)."""
        if self.buffer:
            self.buffer.move_to(offset)
            self._redraw(follow=True)

    def set_message(self, text: Text) -> None:
        """Show a message with no cursor (no entry, no match)."""
        self.buffer = None
        self._reset()
        self.update(text)

    @property
    def raw_keys(self) -> bool:
        """True while f/F/t/T waits for its character: keep it as typed (Cyrillic too)."""
        return self.prefix in CHAR_MOTIONS

    @property
    def has_entry(self) -> bool:
        return self.buffer is not None

    def word_under_cursor(self) -> str | None:
        return self.buffer.word_under_cursor() if self.buffer else None

    def on_resize(self, event: Resize) -> None:
        if self.buffer and event.size.width and event.size.width != self.buffer.width:
            self.buffer.rewrap(event.size.width)
            self._redraw()

    # has_focus isn't updated yet while Focus / Blur are handled: pass the state.
    def on_focus(self) -> None:
        self._redraw(focused=True)

    def on_blur(self) -> None:
        self._redraw(focused=False)

    def _redraw(self, follow: bool = False, focused: bool | None = None) -> None:
        if not self.buffer:
            return
        # Theme colors, not Style(reverse=True): reverse is lost when Textual converts
        # rich Text. The cursor is drawn only while the entry has focus.
        focused = self.has_focus if focused is None else focused
        cursor = Style(color=self._color("block-cursor-foreground"),
                       bgcolor=self._color("block-cursor-background")) if focused else None
        selection = Style(color=self._color("screen-selection-foreground"),
                          bgcolor=self._color("screen-selection-background"))
        self.update(self.buffer.render(cursor, selection))
        if follow:
            region = Region(0, self.virtual_region.y + self.buffer.row, 1, 1)
            self.parent.scroll_to_region(region, animate=False, immediate=True)

    def _color(self, name: str) -> str | None:
        """A theme variable as an opaque hex color for rich (None if transparent).

        Theme colors may be "transparent" or carry alpha, which rich can't parse:
        blend them onto the theme background.
        """
        var = self.app.theme_variables
        try:
            color = Color.parse(var[name])
            background = Color.parse(var.get("background", "#000000"))
        except (KeyError, ColorParseError):
            return None
        if color.a == 0:
            return None
        return (background + color).hex6

    # ------------------------------------------------------------ keys
    def on_key(self, event: Key) -> None:
        """After f/F/t/T the next key is a character to find, whatever it is.

        on_key runs before the bindings, so stopping the event here keeps, say,
        the "w" in "fw" from also moving a word.
        """
        if self.prefix in CHAR_MOTIONS and event.character and event.character.isprintable():
            event.stop()
            event.prevent_default()
            motion, self.prefix = self.prefix, ""
            self._motion(motion, event.character)

    def action_key(self, tok: str) -> None:
        b = self.buffer
        if b is None:
            return
        if tok == "escape":
            self._reset()
            b.anchor = None
            self._redraw()
            return
        prefix, self.prefix = self.prefix, ""
        if prefix == "g":
            if tok in ("g", "e", "E"):
                self._motion({"g": "gg", "e": "ge", "E": "gE"}[tok])
            elif tok == "d" and not self.op:
                self._define()
            else:
                self._reset()
            return
        if prefix in ("i", "a"):
            if self.op and tok in ("w", "W"):
                self._finish(b.text_object(prefix, tok))
            else:
                self._reset()
            return
        if tok == "g" or tok in CHAR_MOTIONS:
            self.prefix = tok  # wait for the second key / the character
            return
        if self.op:  # y is waiting for its motion
            if tok == "y":
                self._finish(b.lines_span())
            elif tok in ("i", "a"):
                self.prefix = tok
            elif tok in MOTIONS:
                self._motion(tok)
            else:
                self._reset()  # any other key cancels the operator, as in vim
            return
        if tok == "y":
            if b.anchor is not None:
                self._yank(b.selected_text())
                b.anchor = None
                self._redraw()
            else:
                self.op = "y"
            return
        if tok == "d":  # free: the entry is read-only, so there's no delete operator
            self._define()
            return
        if tok == "Y":
            self._yank(b.lines_span())
        elif tok in ("v", "V"):
            b.toggle_visual(linewise=tok == "V")
        elif tok == "o":
            b.swap_ends()
        elif tok in ("ctrl+d", "ctrl+u"):
            half = max(1, self.parent.size.height // 2)
            b.move("j" if tok == "ctrl+d" else "k", half)
        elif tok in MOTIONS:
            self._motion(tok)
            return
        self._redraw(follow=True)

    def _motion(self, motion: str, char: str = "") -> None:
        """Move, or, if y is waiting, yank from the cursor to where the motion goes."""
        b = self.buffer
        if self.op:
            self._finish(b.span(motion, 1, char))
            return
        b.move(motion, 1, char)
        self._redraw(follow=True)

    def _define(self) -> None:
        """d / gd: look up the word under the cursor (in visual mode, the selection)."""
        b = self.buffer
        self._reset()
        word = b.selected_text() if b.anchor is not None else b.word_under_cursor()
        b.anchor = None
        self._redraw()
        if word and word.strip():
            self.app.go_to_definition(" ".join(word.split()))

    def _finish(self, text: str) -> None:
        self._reset()
        self._yank(text)

    def _yank(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        self.app.yank_text(text)
        self._redraw()
