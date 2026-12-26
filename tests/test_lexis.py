"""Tests: XHTML rendering on hand-written markup (no real dictionary content), the CLI, and a smoke test of DictionaryServices."""

import json
import sys

import pytest

from lexis.render import render_record, render_xhtml

NS = 'xmlns:d="http://www.apple.com/DTDs/DictionaryService-1.0.rng"'

ENTRY = f"""<?xml version="1.0" encoding="UTF-8"?>
<html {NS}><body><d:entry class="entry">
<span class="hg x_xh0"><span class="hw">blorp </span><span class="prx"> | <span class="ph">blɔrp</span> | </span></span>
<span class="sg"><span class="se1 x_xd0"><span class="posg x_xdh"><span class="pos"><span class="gp tg_pos">noun </span></span></span>
<span class="se2 x_xd1 hasSn"><span class="gp x_xdh sn ty_label tg_se2"> 1 </span><span class="msDict x_xd1sub t_first"><span class="df">a made-up word</span><span class="gp tg_df">: </span><span class="eg"><span class="ex"> say blorp</span></span></span></span>
<span class="se2 x_xd1 hasSn"><span class="gp x_xdh sn ty_label tg_se2"> 2 </span><span class="msDict x_xd1sub t_first"><span class="df">a second sense</span></span></span>
</span></span></d:entry></body></html>"""


def spans_for(text, needle):
    start = text.plain.index(needle)
    return {str(s.style) for s in text.spans if s.start <= start < s.end}


def test_layout_lines_and_indent():
    lines = render_xhtml(ENTRY).plain.splitlines()
    assert lines[0].startswith("blorp")
    assert lines[1] == "noun"
    # Sense number and its first sub-sense share a line, indented one level.
    assert lines[2].startswith("  1 a made-up word: say blorp")
    assert lines[3].startswith("  2 a second sense")


def test_semantic_styles():
    t = render_xhtml(ENTRY)
    assert "bold" in spans_for(t, "blorp")
    assert "cyan" in spans_for(t, "blɔrp")
    assert any("magenta" in s for s in spans_for(t, "noun"))
    assert any("yellow" in s for s in spans_for(t, "1 a"))
    assert "italic" in spans_for(t, "say blorp")


def test_tail_keeps_parent_style():
    t = render_xhtml(f'<html {NS}><body><d:entry class="entry"><span class="hw">word</span> plain</d:entry></body></html>')
    assert t.plain == "word plain"
    assert not spans_for(t, "plain")


def test_render_lines_for_editors():
    from lexis.render import render_lines

    lines = render_lines(ENTRY, "")
    assert [l["text"] for l in lines] == render_xhtml(ENTRY).plain.splitlines()

    def groups(i, needle):
        b = lines[i]["text"].encode()
        start = b.index(needle.encode())
        return {g for a, z, g in lines[i]["hl"] if a <= start < z}

    assert "LexisHw" in groups(0, "blorp")
    assert "LexisPh" in groups(0, "blɔrp")  # byte columns: ɔ is two bytes
    assert "LexisPos" in groups(1, "noun")
    assert "LexisSn" in groups(2, "1")
    b = lines[0]["text"].encode()
    for a, z, _ in lines[0]["hl"]:
        b[a:z].decode()  # every span falls on character boundaries


def test_render_lines_plain_fallback():
    from lexis.render import render_lines

    assert render_lines("<not xml", "one\ntwo") == [{"text": "one", "hl": []}, {"text": "two", "hl": []}]


def test_bad_markup_falls_back_to_plain_text():
    assert render_record("<html><unclosed>", "fallback text").plain == "fallback text"


# ------------------------------------------------------------ CLI

def fake(short, name, ident):
    from lexis.dcs import Dictionary
    return Dictionary(ref=0, identifier=ident, name=name, short_name=short)


def test_pick_matches_any_name_case_insensitively():
    from lexis.cli import pick

    ds = [fake("French", "Multidictionnaire", "com.apple.dictionary.fr.Multi"),
          fake("British English", "Oxford Dictionary of English", "com.apple.dictionary.ODE")]
    assert pick(ds, None) == ds
    assert pick(ds, ["FRENCH"]) == ds[:1]
    assert pick(ds, ["ode"]) == ds[1:]
    assert pick(ds, ["multi", "oxford"]) == ds
    assert pick(ds, ["german"]) == []


# ------------------------------------------------------------ DictionaryServices (macOS only)

needs_mac = pytest.mark.skipif(sys.platform != "darwin", reason="needs macOS")


@needs_mac
def test_active_dictionaries_and_lookup():
    from lexis import dcs

    dicts = dcs.active_dictionaries()
    if not dicts:
        pytest.skip("no dictionaries enabled in Dictionary.app")
    hits = [r for d in dicts for r in d.lookup("test")]
    assert hits, "expected at least one entry for 'test'"
    assert hits[0].xhtml.lstrip().startswith("<")
    assert hits[0].text
    assert all(d.lookup("   ") == [] for d in dicts)


@needs_mac
def test_json_contract(capsys):
    from lexis.cli import main

    main(["-j", "test"])
    out = json.loads(capsys.readouterr().out)
    assert set(out) == {"found", "query", "entries"}
    if out["found"]:
        entry = out["entries"][0]
        assert set(entry) == {"dictionary", "short_name", "id", "languages", "headword",
                              "text", "html", "lines"}
        assert all(set(line) == {"text", "hl"} for line in entry["lines"])
    main(["-j", "qwxzzv"])
    assert json.loads(capsys.readouterr().out) == {"found": False, "query": "qwxzzv", "entries": []}


# ------------------------------------------------------------ entry cursor (pure buffer)

from rich.text import Text  # noqa: E402

from lexis.tui.buffer import Buffer  # noqa: E402

SAMPLE = Text("blorp, the word's end\n  1 a made-up word: say blorp loudly to everyone\n\nnext entry")


def test_word_motions_follow_vim():
    b = Buffer(SAMPLE, 80)
    seen = []
    for _ in range(5):
        b.word_forward()
        seen.append(b.inner_word())
    assert seen == [",", "the", "word", "'", "s"]
    b.top()
    b.word_end()
    assert b.offset == 4  # end of "blorp", not a jump from inside the word
    b.word_back()
    assert b.offset == 0


def test_wrapping_keeps_offsets_and_cursor():
    b = Buffer(SAMPLE, 20)
    for start, line in zip(b.starts, b.lines):
        assert SAMPLE.plain[start:start + len(line.plain)] == line.plain
    b.down(2)
    offset = b.offset
    b.rewrap(60)
    assert b.offset == offset  # a resize never moves the cursor in the text


def test_yanks():
    b = Buffer(SAMPLE, 20)
    b.move_to(SAMPLE.plain.index("loudly"))  # on a later screen line of a wrapped line
    assert b.logical_line() == "1 a made-up word: say blorp loudly to everyone"  # yy: whole line
    b.move_to(SAMPLE.plain.index("made"))
    assert b.inner_word() == "made" and b.to_word_end() == "made"
    assert b.to_line_end() == "made-up word: say blorp loudly to everyone"
    b.toggle_visual()
    b.word_forward()
    b.word_forward()
    assert b.selected_text() == "made-u"
    assert b.word_under_cursor() == "up"


def test_cursor_drawn_on_empty_lines():
    from rich.style import Style

    b = Buffer(SAMPLE, 80)
    b.down(2)
    assert b.lines[b.row].plain == ""
    assert b.render(Style(bold=True), None).plain.split("\n")[b.row] == " "


# ------------------------------------------------------------ languages, fallback, conj link

def test_languages_from_identifiers():
    from lexis.dcs import languages_of

    assert languages_of("com.apple.dictionary.fr.Multi") == ("fr",)
    assert languages_of("com.apple.dictionary.pt-en.oup") == ("pt", "en")
    assert languages_of("com.apple.dictionary.OxfordFrench") == ("fr", "en")
    assert languages_of("com.apple.dictionary.OxfordRussian") == ("ru", "en")
    assert languages_of("com.apple.dictionary.NOAD") == ("en",)
    assert languages_of("com.apple.dictionary.AppleDictionary") == ()


def test_in_language_never_falls_back_on_other_languages():
    from lexis.cli import in_language, missing_language_message

    ds = [fake("French", "Multi", "com.apple.dictionary.fr.Multi"),
          fake("American English", "NOAD", "com.apple.dictionary.NOAD")]
    assert in_language(ds, "FR") == ds[:1]
    assert in_language(ds, "es") == []  # no look-alikes from other languages (comer)
    assert missing_language_message("es").startswith("No Spanish dictionary is enabled.")


@needs_mac
def test_missing_language_is_reported(capsys):
    from lexis.cli import main

    with pytest.raises(SystemExit) as stop:
        main(["-p", "--lang", "xx", "hablar"])
    assert "No xx dictionary is enabled" in str(stop.value)


def test_tui_says_which_language_is_missing(monkeypatch):
    import asyncio

    from lexis.tui.app import LexisApp

    async def run():
        app = LexisApp([], query="hablar", notice="No Spanish dictionary is enabled. Turn one on.")
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause(0.4)
            await app.workers.wait_for_complete()
            await pilot.pause()
            return str(app.query_one("#entry").render()), str(app.query_one("#sidehelp").render())
    entry, side = asyncio.run(run())
    assert "No Spanish dictionary is enabled" in entry
    assert "no dictionary in this language" in side


@pytest.mark.parametrize("word,base", [
    ("se lever", ["lever"]), ("s'en aller", ["aller"]), ("levantarse", ["levantar"]),
    ("levantar-se", ["levantar"]), ("alzarsi", ["alzare"]), ("andarsene", ["andare"]),
    ("sich freuen", ["freuen"]), ("sich anziehen", ["anziehen"]),
    ("parler", []),
])
def test_pronominals_fall_back_on_the_base_verb(word, base):
    from lexis.search import base_forms

    assert base_forms(word) == base


class _Completing:
    def __init__(self, headwords):
        self.headwords = headwords

    def completions(self, prefix):
        return [h for h in self.headwords if h.startswith(prefix)]

    def lookup(self, word):
        return [word] if word in self.headwords else []


@pytest.mark.parametrize("word,hw", [
    ("blor", "blorp"), ("blorpi", "blorping"), ("blorpqx", "blorp"),  # typo: trimmed
    ("blorpqxz", None),  # more than MAX_TRIM characters off
    ("bl", None),        # shorter than MIN_PREFIX
])
def test_completion(word, hw):
    from lexis.search import completions

    dicts = [_Completing([]), _Completing(["blorp", "blorping"])]
    assert [h for _, h in completions(dicts, word)] == ([hw] if hw else [])


def test_each_dictionary_completes_to_its_own_headword():
    from lexis.search import lookup

    en, it, none = _Completing(["blorped"]), _Completing(["blorpicchiare"]), _Completing(["flarn"])
    matched, hits = lookup([en, none, it], "blorp")
    assert matched == "blorped"
    assert [(d, recs) for d, recs in hits] == [(en, ["blorped"]), (it, ["blorpicchiare"])]
    # A typo is trimmed for every dictionary at once: the one completing the longer
    # prefix wins over one that would need it shorter.
    assert lookup([_Completing(["blorz"]), _Completing(["blorpx"])], "blorpq")[1][0][1] == ["blorpx"]


@pytest.mark.skipif(sys.platform != "darwin", reason="DictionaryServices is macOS-only")
def test_completions_from_a_real_dictionary():
    from lexis import dcs

    dicts = dcs.active_dictionaries()
    assert all(isinstance(h, str) for d in dicts for h in d.completions("tes"))


@pytest.mark.parametrize("langs,args", [
    (("fr",), ["fr"]), (("fr", "en"), ["--prefer", "fr"]), (("en",), ["en"]),
    (("de", "en"), ["--prefer", "de"]), (("nl", "en"), []), ((), []),
])
def test_conj_language_arguments(langs, args):
    from lexis.link import conj_args

    assert conj_args(langs) == args


# ------------------------------------------------------------ TUI: cursor keys and C

def _app_with(monkeypatch, verb_result, conj_installed=True):
    from lexis import link
    from lexis.tui.app import LexisApp

    d = fake("French", "Multi", "com.apple.dictionary.fr.Multi")
    entry = '<html {NS}><body><d:entry class="entry"><span class="hw">parler</span> verbe intransitif</d:entry></body></html>'
    rec = __import__("lexis.dcs", fromlist=["Record"]).Record("parler", entry.replace("{NS}", NS), "parler verbe")
    d.lookup = lambda word: [rec] if word.strip() else []
    asked, opened = [], []
    monkeypatch.setattr(link, "conj_command", lambda: "/bin/conj" if conj_installed else None)
    monkeypatch.setattr(link, "verb", lambda word, langs=(): asked.append((word, langs)) or verb_result)
    monkeypatch.setattr(link, "run_conj", lambda *a: opened.append(a))
    monkeypatch.delenv(link.FROM_CONJ, raising=False)
    app = LexisApp([d], query="parlons")
    app.suspend = __import__("contextlib").nullcontext  # the test driver can't suspend
    app._to_clipboard = lambda text: asked.append(("clipboard", text))
    return app, asked, opened


def _run(app, *keys):
    import asyncio

    async def run():
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause(0.4)
            await app.workers.wait_for_complete()
            await pilot.pause()
            await pilot.press(*keys)
            await pilot.pause(0.3)
            await app.workers.wait_for_complete()
            await pilot.pause()
            return [n.message for n in app._notifications], [k.description for k in app.query("FooterKey")]
    return asyncio.run(run())


def test_c_conjugates_the_word_under_the_cursor(monkeypatch):
    app, asked, opened = _run_args = _app_with(monkeypatch, ("fr", "parler"))
    _, footer = _run(app, "ctrl+l", "w", "C")
    assert asked[0] == ("verbe", ("fr",))  # the word under the cursor, in the entry's language
    assert opened == [("fr", "verbe", "parler")]
    assert "Conjugate" in footer and "Define" in footer


def test_c_says_not_a_verb(monkeypatch):
    app, _, opened = _app_with(monkeypatch, None)
    notes, _ = _run(app, "ctrl+l", "C")
    assert "Not a verb." in notes and opened == []


def test_c_hidden_without_conj(monkeypatch):
    app, asked, _ = _app_with(monkeypatch, ("fr", "parler"), conj_installed=False)
    _, footer = _run(app, "ctrl+l", "C")
    assert "Conjugate" not in footer and asked == []


def test_c_returns_to_conj_when_opened_from_it(monkeypatch):
    from lexis import link

    app, _, opened = _app_with(monkeypatch, ("fr", "parler"))
    monkeypatch.setenv(link.FROM_CONJ, "fr:parler")
    _run(app, "ctrl+l", "C")
    assert opened == [] and not app.is_running


def test_entry_yank_keys(monkeypatch):
    app, asked, _ = _app_with(monkeypatch, None)
    _run(app, "ctrl+l", "y", "i", "w", "w", "y", "e", "y", "y")
    assert [t for k, t in asked if k == "clipboard"] == ["parler", "verbe", "parler verbe intransitif"]


# ------------------------------------------------------------ more vim motions

LONG = Text("  first line, with a comma; and more words here\nsecond line\n\nnext entry (n.)")


def at(b, motion, count=1, char=""):
    b.move(motion, count, char)
    return LONG.plain[b.offset]


def test_line_motions_use_the_whole_line_even_when_wrapped():
    b = Buffer(LONG, 12)  # the first line wraps over several screen lines
    b.move_to(LONG.plain.index("words"))
    assert at(b, "0") == " " and b.offset == 0
    assert at(b, "_") == "f" and at(b, "^") == "f"
    assert at(b, "$") == "e" and b.offset == LONG.plain.index("\n") - 1


def test_big_words_and_ge():
    b = Buffer(LONG, 80)
    b.move_to(LONG.plain.index("first"))
    assert at(b, "W") == "l"            # "line," is one WORD
    assert at(b, "E") == ","            # its end
    assert at(b, "w") == "w"            # "with"
    assert at(b, "ge") == ","           # back to the end of the previous word
    assert at(b, "B") == "l"


def test_find_char_and_repeat():
    b = Buffer(LONG, 80)
    b.move_to(0)
    assert at(b, "f", char="o") == "o" and b.offset == LONG.plain.index("comma") + 1
    assert at(b, ";") == "o" and b.offset == LONG.plain.index("more") + 1
    assert at(b, ",") == "o" and b.offset == LONG.plain.index("comma") + 1
    assert at(b, "t", char=";") == "a"  # just before the ;
    assert at(b, "F", char="w") == "w"
    assert at(b, "f", char="Z") == "w"  # no match: stays


def test_counts_and_paragraphs():
    b = Buffer(LONG, 80)
    b.move_to(LONG.plain.index("first"))
    assert at(b, "w", 3) == "w"          # first, line, "," -> with
    assert at(b, "}") == "\n"            # the blank line between entries
    assert at(b, "}") == ")"             # no more blank lines: the end
    assert at(b, "{") == "\n"


def test_y_with_any_motion():
    b = Buffer(LONG, 80)
    b.move_to(LONG.plain.index("first"))
    assert b.span("e") == "first"
    assert b.span("w", 2) == "first line"
    assert b.span("t", 1, ";") == "first line, with a comma"
    assert b.span("f", 1, ";") == "first line, with a comma;"
    assert b.span("$") == "first line, with a comma; and more words here"
    assert b.span("_", 2) == "  first line, with a comma; and more words here\nsecond line"
    assert b.text_object("a", "w") == "first "
    assert b.span("f", 1, "Z") == ""     # no match: nothing yanked


def test_visual_line_and_swap():
    b = Buffer(LONG, 12)
    b.move_to(LONG.plain.index("comma"))
    b.toggle_visual(linewise=True)
    assert b.selected_text() == LONG.plain.split("\n")[0]
    b.toggle_visual()  # v from V: same selection, characterwise
    b.move("e")
    assert b.selected_text() == "comma"
    b.swap_ends()
    assert b.offset == LONG.plain.index("comma")  # o: back to where the selection began


def test_entry_keys_and_find(monkeypatch):
    app, asked, _ = _app_with(monkeypatch, None)
    _run(app, "ctrl+l", "f", "b", "y", "e", "y", "w", "y", "dollar_sign", "underscore", "y", "f", "e")
    # entry text: "parler verbe intransitif"; fb lands on the b of "verbe"
    assert [t for k, t in asked if k == "clipboard"] == ["be", "be", "be intransitif", "parle"]


def test_german_capitalized_words_are_not_verbs(monkeypatch):
    from lexis import link

    monkeypatch.setattr(link, "conj_command", lambda: "/bin/conj")
    monkeypatch.setattr(link.subprocess, "run", lambda *a, **k: pytest.fail("conj should not be asked"))
    assert link.verb("Haus", ("de", "en")) is None


def test_cyrillic_layout_keys_act_as_latin(monkeypatch):
    """Russian layout: о is j, а is f; but the character after f stays as typed."""
    from lexis.tui import layout

    monkeypatch.setattr(layout, "table", lambda: dict(layout.FALLBACK))  # ЙЦУКЕН, not this Mac's
    app, asked, _ = _app_with(monkeypatch, None)
    _run(app, "ctrl+l", "у", "н", "н")  # у = e (to the end of "parler"), н н = yy
    assert [t for k, t in asked if k == "clipboard"] == ["parler verbe intransitif"]
    from lexis.tui.buffer import Buffer

    finds = []
    original = Buffer.move
    monkeypatch.setattr(Buffer, "move", lambda self, m, n=1, c="": finds.append((m, c)) or original(self, m, n, c))
    app, _, _ = _app_with(monkeypatch, None)
    _run(app, "ctrl+l", "а", "о")  # а = f; then о is the character to find, not j
    assert ("f", "о") in finds


def test_ctrl_with_cyrillic_layout_is_translated_even_while_typing(monkeypatch):
    """Ghostty (kitty protocol) sends Ctrl + ч as "ctrl+ч" with no character."""
    from textual import events

    from lexis.tui import layout

    monkeypatch.setattr(layout, "table", lambda: {"ч": "h", "л": "l", "я": "q", "й": "j"})
    assert layout.latin(events.Key("ctrl+ч", None), plain=False).key == "ctrl+h"
    assert layout.latin(events.Key("ctrl+л", None)).key == "ctrl+l"
    assert layout.latin(events.Key("й", "й"), plain=False) is None  # typing: text stays
    assert layout.latin(events.Key("ctrl+x", None)) is None


def test_plain_l_stays_in_the_dictionary_list(monkeypatch):
    app, *_ = _app_with(monkeypatch, ("fr", "parler"))
    _, footer = _run(app, "l")
    assert "Define" not in footer  # still in the list: the entry's keys aren't shown
    app, *_ = _app_with(monkeypatch, ("fr", "parler"))
    _, footer = _run(app, "ctrl+l")
    assert "Define" in footer


# ------------------------------------------------------------ d / gd: look up a word in the entry

def test_same_language():
    from lexis.search import same_language

    fr = fake("French", "Multi", "com.apple.dictionary.fr.Multi")
    en = fake("English", "ODE", "com.apple.dictionary.ODE")
    fr_en = fake("Fr–En", "Oxford French", "com.apple.dictionary.fr-en.oup")
    de_en = fake("De–En", "Oxford German", "com.apple.dictionary.de-en.oup")
    odd = fake("Odd", "Odd", "com.example.Odd")
    ds = [fr, en, fr_en, de_en, odd]
    assert same_language(ds, fr) == [fr]
    assert same_language(ds, en) == [en]
    assert same_language(ds, fr_en) == [fr_en]
    assert same_language(ds, odd) == [odd]


def _gd_app(monkeypatch):
    from lexis.dcs import Record
    from lexis.tui.app import LexisApp

    def record(hw, body):
        x = f'<html {NS}><body><d:entry class="entry"><span class="hw">{hw}</span> {body}</d:entry></body></html>'
        return Record(hw, x, f"{hw} {body}")

    fr = fake("French", "Multi", "com.apple.dictionary.fr.Multi")
    en = fake("English", "ODE", "com.apple.dictionary.ODE")
    asked = []
    fr_entries = {"blorp": record("blorp", "petit flarn vert"), "flarn": record("flarn", "animal")}
    fr.lookup = lambda w: asked.append(("fr", w)) or ([fr_entries[w]] if w in fr_entries else [])
    en.lookup = lambda w: asked.append(("en", w)) or ([record(w, "English")] if w in ("blorp", "vert") else [])
    fr.completions = en.completions = lambda prefix, limit=20: []
    app = LexisApp([fr, en], query="blorp")
    app._to_clipboard = lambda text: None
    return app, asked


def test_d_looks_up_the_word_in_the_same_language_and_ctrl_o_goes_back(monkeypatch):
    import asyncio

    from lexis.tui.entry import EntryView

    app, asked = _gd_app(monkeypatch)

    async def run():
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause(0.4)
            await app.workers.wait_for_complete()
            await pilot.press("ctrl+l")
            await pilot.pause()
            entry = app.query_one("#entry", EntryView)
            await pilot.press("w", "w", "d")  # on "flarn"
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert ("en", "flarn") not in asked  # only French dictionaries
            assert app.word == "flarn" and len(app.hits) == 1
            assert entry.buffer.text.plain.startswith("flarn animal")
            assert app.query_one("#search").value == "flarn"
            assert app.focused is entry
            await pilot.press("ctrl+o")
            await pilot.pause()
            assert app.word == "blorp" and len(app.hits) == 2
            assert entry.buffer.word_under_cursor() == "flarn"  # cursor where d left it
            await pilot.press("w", "g", "d")  # gd, the alias; "vert": an English word, not a French one
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert app.word == "blorp"
            return [n.message for n in app._notifications]

    notes = asyncio.run(run())
    assert "No entry for “vert” in this language." in notes


def test_hiding_the_sidebar_focuses_the_entry(monkeypatch):
    import asyncio

    from lexis.tui.entry import EntryView

    app, _, _ = _app_with(monkeypatch, None)

    async def run():
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause(0.4)
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert app.focused is app.query_one("#results")
            await pilot.press("H")
            await pilot.pause()
            return app.focused is app.query_one("#entry", EntryView)

    assert asyncio.run(run())



def test_ctrl_p_menu(monkeypatch):
    import asyncio
    from lexis.tui.app import LexisApp
    from lexis.tui.menu import MenuScreen, ThemeScreen

    async def run():
        app = LexisApp([], query="")
        async with app.run_test() as pilot:
            await pilot.press("ctrl+p")
            await pilot.pause()
            assert isinstance(app.screen, MenuScreen)
            assert [i.label for i in app.screen.items] == ["Theme", "Sidebar", "Help", "Quit"]
            before = app.theme
            await pilot.press("enter", "down")  # Theme, then preview the next one
            await pilot.pause(0.3)
            assert isinstance(app.screen, ThemeScreen) and app.theme != before
            await pilot.press("escape")
            await pilot.pause()
            assert app.theme == before

    asyncio.run(run())


def test_footer_lets_go_of_its_old_keys():
    """Textual's own Footer keeps every key it ever showed (tui/footer.py)."""
    import asyncio
    import gc

    from lexis.tui.app import LexisApp

    def alive():
        gc.collect()
        return sum(type(o).__name__ == "FooterKey" for o in gc.get_objects())

    async def run():
        app = LexisApp([], query="")
        async with app.run_test() as pilot:
            await pilot.pause(0.3)
            await pilot.press("escape")
            await pilot.pause()
            before = alive()
            for _ in range(20):
                app.refresh_bindings()
                await pilot.pause(0.05)
            assert 0 < alive() <= before + len(app.query("FooterKey"))

    asyncio.run(run())
