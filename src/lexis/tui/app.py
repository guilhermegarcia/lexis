"""Textual TUI: search on top, dictionaries with hits on the left, entry on the right.

Navigation follows Conjugo (github.com/guilhermegarcia/conj): vim keys, h / l to
pick a pane, j / k to move in it, chords for gg and yy, Esc to leave the search box.
"""

from __future__ import annotations

import shutil
import subprocess
import time

from rich.text import Text
from textual import events, on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.command import CommandPalette
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.timer import Timer
from textual.widgets import Footer, Input, OptionList, Static
from textual.widgets.option_list import Option

from .. import AUTHOR, NAME, WEBSITE, __version__, dcs, link, search
from ..render import render_record
from .entry import EntryView
from .layout import latin

CHORD_TIMEOUT = 0.8  # seconds allowed between the two keys of gg / yy
DEBOUNCE = 0.2
THEME = "tokyo-night"  # Textual's built-in port of tokyonight (night variant)
# Actions allowed while the search box has focus (the rest are letters you type).
TYPING_ACTIONS = {"focus_search", "leave_search", "command_palette", "hard_quit"}

WELCOME = f"""\
[b $accent]{NAME}[/] [dim]{__version__}[/dim]
the dictionaries enabled in macOS Dictionary.app, in the terminal
[dim]by {AUTHOR} • [link="https://{WEBSITE}"]{WEBSITE}[/link][/dim]

Type a word or phrase. Only dictionaries with an entry are listed.
Choose dictionaries and their order in Dictionary.app → Settings,
or limit them for one session with [b]lexis -d[/b] NAME.

[b]Esc   [/b] leave the search box (to the dictionaries)
[b]/     [/b] back to the search box
[b]^h ^l [/b] dictionaries / entry (also h outside the entry)
[b]j  k  [/b] down / up (Ctrl-d / Ctrl-u: half page)
[b]gg  G [/b] top / bottom
[b]yy  Y [/b] in the list: copy this entry / every entry

In the entry, the cursor moves like vim's (no counts):
[b]h j k l  w b e ge  W B E  0 ^ _ $  f t F T ; ,  {{ }}[/b]
[b]v V o[/b] select;  [b]y[/b] + any motion yanks ([b]yiw yaw y$ yf, yy[/b])
[b]d     [/b] look up the word under the cursor (or the selection), same language
[b]^o    [/b] back to the entry before [b]d[/b]
[b]C     [/b] conjugate the verb under the cursor (needs Conjugo)
[b]H     [/b] hide the sidebar
[b]?     [/b] this page / back to the entry
[b]q     [/b] quit (Ctrl-q: without asking)
[b]Ctrl-p[/b] commands, including the theme picker

[dim]Entries come from your Mac's own dictionaries.
Built with Claude Code[/dim]
"""


class QuitScreen(ModalScreen[bool]):
    """Asked by q. y / Enter / q again quits; n / Esc stays."""

    BINDINGS = [
        Binding("y,enter,q", "answer(True)", "Quit"),
        Binding("n,escape", "answer(False)", "Stay"),
    ]

    def compose(self) -> ComposeResult:
        yield Static(f"Quit {NAME}?\n\n[b]y[/b] / [b]q[/b] / [b]Enter[/b] quit · [b]n[/b] / [b]Esc[/b] stay",
                     id="quit-dialog")

    def action_answer(self, quit_: bool) -> None:
        self.dismiss(quit_)


class LexisApp(App):
    TITLE = NAME
    CSS_PATH = "app.tcss"
    BINDINGS = [
        Binding("slash", "focus_search", "Search", key_display="/"),
        Binding("escape", "leave_search", "Leave search", show=False),
        # Footer order: search, panes, motion, then the rest. One footer entry per pair.
        Binding("ctrl+h,backspace", "pane('results')", "Panes", key_display="^h/^l"),
        Binding("ctrl+l", "pane('main')", "Entry", show=False),
        # Terminals send Ctrl-h as Backspace, hence both. h: the entry's cursor key when
        # it has focus; elsewhere it brings back the list. Only Ctrl-l enters the entry
        # (user's call, 2026-11-29): a stray l in the list shouldn't leave it.
        Binding("h,left", "pane('results')", "Dictionaries", show=False),
        Binding("j", "move(1)", "Move", key_display="j/k"),
        Binding("k", "move(-1)", "Up", show=False),
        Binding("y", "yank", "Copy", key_display="yy"),
        Binding("Y", "copy_all", "Copy all", show=False),
        Binding("C", "conjugate", "Conjugate", key_display="C"),
        Binding("H", "toggle_side", "Sidebar", show=False),  # on the help page; footer space is tight
        Binding("ctrl+d", "move(10)", "Half page down", show=False),
        Binding("ctrl+u", "move(-10)", "Half page up", show=False),
        Binding("g", "top", "Top", show=False),
        Binding("G", "bottom", "Bottom", show=False),
        Binding("ctrl+o", "back", "Back", show=False),  # undoes d, like vim's jump list
        Binding("question_mark", "home", "Help", key_display="?"),
        Binding("q", "ask_quit", "Quit"),
        # Separate action so ctrl+q passes check_action while the search box has focus.
        Binding("ctrl+q", "hard_quit", "Quit", show=False, priority=True),
    ]

    def __init__(self, dictionaries: list[dcs.Dictionary], query: str = "",
                 notice: str | None = None) -> None:
        super().__init__()
        self.initial = query
        self.notice = notice  # why there are no dictionaries (no Spanish one enabled...)
        self.dictionaries = dictionaries
        self.word = ""
        self.hits: list[tuple[dcs.Dictionary, list[dcs.Record]]] = []
        self.current: int | None = None
        self.matched = ""
        self._debounce: Timer | None = None
        self._chord: tuple[str, float] | None = None  # first key of gg / yy, and when
        self._theme_before: str | None = None  # set while the theme picker is open
        self._history: list[tuple] = []  # what d left, for Ctrl-o (see _snapshot)

    # ------------------------------------------------------------ layout
    def compose(self) -> ComposeResult:
        with Horizontal(id="top"):
            yield Static(NAME, id="brand")
            yield Input(placeholder="word or phrase…", id="search")
        with Horizontal(id="body"):
            with Vertical(id="side"):
                yield OptionList(id="results")
                yield Static(id="sidehelp")
            with VerticalScroll(id="main"):
                yield Static(WELCOME, id="welcome")
                yield Static(id="dict-title")
                yield EntryView(id="entry")
        # Compact, and Ctrl-p listed on the help page instead, so the keys fit 80 columns.
        yield Footer(compact=True, show_command_palette=False)

    def _set_window_title(self) -> None:
        """Name the terminal window after the app (OSC 2), not the shell command."""
        if self._driver is not None and not self.is_headless:
            self._driver.write(f"\x1b]2;{NAME}\x07")

    def on_mount(self) -> None:
        self.theme = THEME
        self._set_window_title()
        self._show_page(welcome=True)
        self._update_sidehelp()
        box = self.query_one("#search", Input)
        box.focus()
        if self.initial:
            box.value = self.initial
            self.lookup(self.initial, focus_list=True)

    # ------------------------------------------------------------ theme preview
    # Textual's picker applies a theme only on Enter. Preview the highlighted one
    # instead, and put the old theme back if the picker is closed with Esc.
    def search_themes(self) -> None:
        self._theme_before = self.theme
        super().search_themes()

    @on(CommandPalette.OptionHighlighted)
    def _preview_theme(self, event: CommandPalette.OptionHighlighted) -> None:
        if self._theme_before is None:
            return  # the ordinary command palette, not the theme picker
        hit = getattr(event.highlighted_event.option, "hit", None)
        name = getattr(hit, "text", None) or str(getattr(hit, "prompt", ""))
        if name in self.available_themes and name != self.theme:
            self.theme = name

    @on(CommandPalette.Closed)
    def _end_theme_preview(self, event: CommandPalette.Closed) -> None:
        if self._theme_before is None:
            return
        if not event.option_selected:
            self.theme = self._theme_before
        self._theme_before = None

    # ------------------------------------------------------------ pages
    def _show_page(self, welcome: bool) -> None:
        self.query_one("#welcome").display = welcome
        self.query_one("#dict-title").display = not welcome
        self.query_one("#entry").display = not welcome

    def _update_sidehelp(self) -> None:
        total = len(self.dictionaries)
        if not total:
            msg = "[dim]no dictionary in this language[/dim]" if self.notice else "[dim]no dictionaries[/dim]"
        elif not self.word:
            msg = f"[dim]{total} dictionaries enabled[/dim]"
        elif not self.hits:
            msg = "[dim]no match[/dim]"
        else:
            msg = f"[dim]{len(self.hits)} of {total} dictionaries[/dim]"
            found = self._found()
            if len(found) == 1:  # base verb of a pronominal, or one completed word
                msg += f" [dim]· {found[0]}[/dim]"
        self.query_one("#sidehelp", Static).update(msg)

    # ------------------------------------------------------------ search
    @on(Input.Changed, "#search")
    def _typed(self, event: Input.Changed) -> None:
        self._history.clear()  # a new search starts a new trail of d jumps
        if self._debounce:
            self._debounce.stop()
        self._debounce = self.set_timer(DEBOUNCE, lambda: self.lookup(event.value))

    @on(Input.Submitted, "#search")
    def _submitted(self, event: Input.Submitted) -> None:
        self._history.clear()
        if self._debounce:
            self._debounce.stop()
        self.lookup(event.value, focus_list=True)

    def on_key(self, event) -> None:
        if event.key == "down" and self.focused is self.query_one("#search") and self.hits:
            self._focus_list()
            event.stop()

    def _focus_list(self) -> None:
        """Focus the dictionary list (the entry if the sidebar is hidden or empty).

        Unlike conj, Enter and Esc land here rather than in the entry: people with
        several dictionaries switch between them more often than they scroll one.
        """
        results = self.query_one("#results", OptionList)
        if results.option_count and self.query_one("#side").display:
            results.focus()
        else:
            self._focus_entry()

    def _focus_entry(self) -> None:
        entry = self.query_one("#entry", EntryView)
        (entry if entry.display and entry.has_entry else self.query_one("#main")).focus()

    @work(exclusive=True, thread=True, group="lookup")
    def lookup(self, word: str, focus_list: bool = False) -> None:
        matched, hits = search.lookup(self.dictionaries, word)
        self.call_from_thread(self._show_hits, word.strip(), hits, focus_list, matched)

    def _show_hits(self, word: str, hits, focus_list: bool, matched: str = "") -> None:
        # Keep the same dictionary selected across lookups when it still has a hit.
        keep = self.hits[self.current][0] if self.current is not None and self.hits else None
        self.word, self.hits = word, hits
        self.matched = matched or word  # "lever" when "se lever" itself had no entry
        results = self.query_one("#results", OptionList)
        results.set_options(self._option(d, recs) for d, recs in hits)
        self._update_sidehelp()
        if not hits:
            self.current = None
            if word:
                self._show_page(welcome=False)
                self.query_one("#dict-title", Static).update("")
                message = self.notice or f"No entries for “{word}”."
                self.query_one("#entry", EntryView).set_message(Text(message, style="dim" if not self.notice else ""))
            else:
                self._show_page(welcome=True)
            return
        index = next((i for i, (d, _) in enumerate(hits) if d is keep), 0)
        results.highlighted = index
        self.show(index, force=True)
        if focus_list:
            self._focus_list()

    def _found(self) -> list[str]:
        """The headwords found instead of the query (completions differ per dictionary)."""
        if not self.matched or self.matched == self.word:
            return []
        return list(dict.fromkeys(recs[0].headword for _, recs in self.hits))

    def _option(self, d: dcs.Dictionary, recs: list[dcs.Record]) -> Option:
        text = Text(d.short_name)
        if len(recs) > 1:
            text.append(f"  {len(recs)}", style="dim")
        if len(self._found()) > 1:  # each dictionary completed the query its own way
            text.append(f"  {recs[0].headword}", style="dim")
        return Option(text)

    @on(OptionList.OptionHighlighted, "#results")
    def _highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if 0 <= event.option_index < len(self.hits):
            self.show(event.option_index)

    @on(OptionList.OptionSelected, "#results")
    def _selected(self, _: OptionList.OptionSelected) -> None:
        self.query_one("#main").focus()

    # ------------------------------------------------------------ entry
    def show(self, index: int, force: bool = False) -> None:
        if index == self.current and not force:
            return
        self.current = index
        d, recs = self.hits[index]
        self._show_page(welcome=False)
        self.query_one("#dict-title", Static).update(d.name)
        self.query_one("#entry", EntryView).set_entry(
            Text("\n\n").join(render_record(r.xhtml, r.text) for r in recs))
        self.query_one("#main", VerticalScroll).scroll_home(animate=False)

    # ------------------------------------------------------------ actions
    def action_hard_quit(self) -> None:
        self.exit()

    def action_ask_quit(self) -> None:
        self.push_screen(QuitScreen(), lambda quit_: self.exit() if quit_ else None)

    def action_focus_search(self) -> None:
        box = self.query_one("#search", Input)
        box.focus()
        box.select_all()  # typing replaces the previous query

    def action_leave_search(self) -> None:
        """Esc: give focus to the dictionary list, so the next key is a command (Esc q quits)."""
        if isinstance(self.focused, Input):
            self._focus_list()

    def action_home(self) -> None:
        """?: show the help page; press again to go back to the entry."""
        if self.query_one("#welcome").display and self.current is not None:
            self._show_page(welcome=False)
        else:
            self._show_page(welcome=True)
            self.query_one("#main", VerticalScroll).scroll_home(animate=False)

    # ------------------------------------------------------------ vim motions
    def _second_of(self, key: str) -> bool:
        """True when `key` completes a chord (gg, yy); otherwise remember it as the first key."""
        now = time.monotonic()
        if self._chord and self._chord[0] == key and now - self._chord[1] < CHORD_TIMEOUT:
            self._chord = None
            return True
        self._chord = (key, now)
        return False

    def _in_results(self) -> OptionList | None:
        results = self.query_one("#results", OptionList)
        return results if self.focused is results else None

    def action_move(self, delta: int) -> None:
        if results := self._in_results():
            step = results.action_cursor_down if delta > 0 else results.action_cursor_up
            for _ in range(abs(delta)):
                step()
            return
        main = self.query_one("#main", VerticalScroll)
        if abs(delta) == 1:
            main.scroll_relative(y=2 * delta, animate=False)
        else:
            main.scroll_relative(y=(main.size.height // 2) * (1 if delta > 0 else -1), animate=False)

    def action_top(self) -> None:
        if not self._second_of("g"):
            return
        if results := self._in_results():
            results.action_first()
        else:
            self.query_one("#main", VerticalScroll).scroll_home(animate=False)

    def action_bottom(self) -> None:
        if results := self._in_results():
            results.action_last()
        else:
            self.query_one("#main", VerticalScroll).scroll_end(animate=False)

    def action_pane(self, which: str) -> None:
        """Ctrl-h / Ctrl-l: focus the dictionary list or the entry; j / k then move in that pane."""
        if which == "main":
            self._focus_entry()
            return
        results = self.query_one("#results", OptionList)
        if not results.option_count:
            return
        self.query_one("#side").display = True  # h brings back a hidden sidebar
        results.focus()

    def action_toggle_side(self) -> None:
        side = self.query_one("#side")
        side.display = not side.display
        if not side.display:
            self._focus_entry()  # the entry's cursor, ready to move (user's call, 2026-12-03)

    # ------------------------------------------------------------ yank
    def action_yank(self) -> None:
        if self.current is None or not self._second_of("y"):
            return
        d, recs = self.hits[self.current]
        self._to_clipboard("\n\n".join(r.text for r in recs))
        self.notify(f"copied “{self.word}” · {d.short_name}", timeout=1.5)

    def action_copy_all(self) -> None:
        if not self.hits:
            return
        self._to_clipboard("\n\n".join(
            f"== {d.name}\n" + "\n\n".join(r.text for r in recs) for d, recs in self.hits))
        self.notify(f"copied “{self.word}” · {len(self.hits)} dictionaries", timeout=1.5)

    def yank_text(self, text: str) -> None:
        """Called by the entry's yank keys."""
        self._to_clipboard(text)
        shown = text if len(text) <= 40 else text[:39] + "…"
        self.notify(f"yanked “{shown}”", timeout=1.5)

    # ------------------------------------------------------------ d (define) and Ctrl-o
    def go_to_definition(self, word: str) -> None:
        """d in the entry: look `word` up in the dictionaries of the entry's language."""
        if self.current is None:
            return
        here = self.hits[self.current][0]
        self._define(word, search.same_language(self.dictionaries, here))

    @work(exclusive=True, thread=True, group="lookup")
    def _define(self, word: str, dictionaries: list[dcs.Dictionary]) -> None:
        matched, hits = search.lookup(dictionaries, word)
        self.call_from_thread(self._jump, word, matched, hits)

    def _jump(self, word: str, matched: str, hits) -> None:
        if not hits:
            self.notify(f"No entry for “{word}” in this language.", timeout=1.5)
            return
        self._history.append(self._snapshot())
        self._set_query(word)
        self._show_hits(word, hits, focus_list=False, matched=matched)

    def _snapshot(self) -> tuple:
        entry = self.query_one("#entry", EntryView)
        offset = entry.buffer.offset if entry.buffer else 0
        return (self.query_one("#search", Input).value, self.word, self.matched,
                self.hits, self.current, offset)

    def action_back(self) -> None:
        """Ctrl-o: back to the entry, dictionary list and cursor that d left."""
        if not self._history:
            return
        query, self.word, self.matched, self.hits, current, offset = self._history.pop()
        self._set_query(query)
        results = self.query_one("#results", OptionList)
        results.set_options(self._option(d, recs) for d, recs in self.hits)
        results.highlighted = current
        self._update_sidehelp()
        self.show(current, force=True)
        # After the refresh, so the restored entry is laid out before scrolling to the cursor.
        self.call_after_refresh(self.query_one("#entry", EntryView).move_cursor, offset)

    def _set_query(self, text: str) -> None:
        """Show `text` in the search box without searching every dictionary for it."""
        if self._debounce:
            self._debounce.stop()
        box = self.query_one("#search", Input)
        with box.prevent(Input.Changed):
            box.value = text

    # ------------------------------------------------------------ Conjugo link
    def action_conjugate(self) -> None:
        """C: open Conjugo on the word under the cursor (in the list: on the headword)."""
        if self.current is None:
            return
        d, recs = self.hits[self.current]
        entry = self.query_one("#entry", EntryView)
        word = entry.word_under_cursor() if self.focused is entry else recs[0].headword
        if word:
            self._find_verb(word, d.languages)

    @work(exclusive=True, thread=True, group="conj")
    def _find_verb(self, word: str, langs: tuple[str, ...]) -> None:
        found = link.verb(word, langs)
        self.call_from_thread(self._open_conj, word, found)

    def _open_conj(self, word: str, found: tuple[str, str] | None) -> None:
        if found is None:
            self.notify("Not a verb.", timeout=1.5)
            return
        lang, lemma = found
        if link.came_from(lang, lemma):
            self.exit()  # opened from conj on this verb: go back instead of nesting
            return
        with self.suspend():
            link.run_conj(lang, word, lemma)
        self._set_window_title()  # the other app renamed the window

    def _to_clipboard(self, text: str) -> None:
        if shutil.which("pbcopy"):
            subprocess.run(["pbcopy"], input=text.encode(), check=False)
        else:
            self.copy_to_clipboard(text)

    # ------------------------------------------------------------ keyboard layout
    async def on_event(self, event) -> None:
        """Cyrillic layout: a command key acts as the Latin key in its place (о = j).

        Text stays as typed: in the search box, and wherever a widget asks for the
        next character itself (raw_keys: Lexis's f/t). See layout.py.
        """
        if isinstance(event, events.Key):
            typing = isinstance(self.focused, Input) or getattr(self.focused, "raw_keys", False)
            event = latin(event, plain=not typing) or event  # Ctrl + ч is ctrl+h even when typing
        await super().on_event(event)

    def check_action(self, action: str, parameters: tuple) -> bool | None:
        if isinstance(self.screen, QuitScreen):
            return action == "hard_quit"  # only the dialog's own keys
        if action == "conjugate" and not link.conj_command():
            return False  # Conjugo isn't installed: no key, no footer entry
        # Letter bindings must not fire while typing in the search box. (Textual also
        # drops printable keys from the footer while an Input has focus.)
        if isinstance(self.focused, Input) and action not in TYPING_ACTIONS:
            return False
        return True
