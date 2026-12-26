"""Command-line entry point."""

from __future__ import annotations

import argparse
import json
import sys

from . import AUTHOR, NAME, dcs, search
from .tui import lean


def pick(dictionaries: list[dcs.Dictionary], wanted: list[str] | None) -> list[dcs.Dictionary]:
    """Keep the dictionaries whose short name, name or identifier contains one of `wanted`."""
    if not wanted:
        return dictionaries
    keys = [w.casefold() for w in wanted]
    return [d for d in dictionaries
            if any(k in f"{d.short_name}\n{d.name}\n{d.identifier}".casefold() for k in keys)]


LANGUAGE_NAMES = {
    "en": "English", "fr": "French", "it": "Italian", "es": "Spanish", "pt": "Portuguese",
    "de": "German", "ru": "Russian", "nl": "Dutch", "sv": "Swedish", "pl": "Polish",
}


def in_language(dictionaries: list[dcs.Dictionary], lang: str) -> list[dcs.Dictionary]:
    """The dictionaries whose guessed languages include `lang` (empty if none do).

    Used by Conjugo's D key. No fallback on other dictionaries: with no Spanish
    dictionary enabled, a Spanish verb would only find look-alikes in other
    languages (comer: the English noun "comer"). The caller says what's missing.
    """
    lang = lang.lower()
    return [d for d in dictionaries if lang in d.languages]


def missing_language_message(lang: str) -> str:
    name = LANGUAGE_NAMES.get(lang.lower(), lang)
    return (f"No {name} dictionary is enabled. Turn one on in Dictionary.app → Settings "
            "(Lexis shows the dictionaries enabled there).")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        prog="lexis",
        description=f"{NAME}: the dictionaries enabled in macOS Dictionary.app, in the terminal. "
                    "Without --plain, opens the interactive TUI.",
        epilog="Examples: lexis · lexis serendipity · lexis -d french chat · lexis -p lexis",
    )
    ap.add_argument("words", nargs="*", metavar="WORD", help="word or phrase to look up")
    ap.add_argument("-V", "--version", action="store_true", help="show the version and exit")
    ap.add_argument("-p", "--plain", action="store_true",
                    help="print the entries instead of opening the TUI (the default when piped)")
    ap.add_argument("-j", "--json", action="store_true",
                    help="print the entries as JSON (for editor plugins and scripts)")
    ap.add_argument("-d", "--dict", action="append", metavar="NAME",
                    help="only dictionaries whose name or identifier contains NAME (repeatable)")
    ap.add_argument("-L", "--lang", metavar="CODE",
                    help="only dictionaries in this language (fr, en, pt…), guessed from their "
                         "identifiers; says so if none is enabled")
    ap.add_argument("-l", "--list", action="store_true", help="list the enabled dictionaries")
    args = ap.parse_args(argv)
    if args.version:
        from . import __version__  # not at the top: see __init__.py

        print(f"{NAME} {__version__} (lexis) by {AUTHOR}")
        return
    query = " ".join(args.words).strip()
    tui = not (args.plain or args.json or args.list) and sys.stdout.isatty()
    if argv is None and tui:
        lean.relaunch()

    try:
        enabled = dcs.active_dictionaries()
    except dcs.DictionaryServicesUnavailable as e:
        sys.exit(f"lexis: {e}")
    dictionaries = pick(enabled, args.dict)
    if args.dict and not dictionaries:
        sys.exit(f"no enabled dictionary matches {', '.join(map(repr, args.dict))} (see lexis --list)")
    notice = None
    if args.lang:
        dictionaries = in_language(dictionaries, args.lang)
        if not dictionaries:
            notice = missing_language_message(args.lang)

    if args.list:
        if notice:
            sys.exit(notice)
        for d in dictionaries:
            print(f"{d.short_name}\t{d.name}\t{d.identifier}")
        return

    if args.json:
        print_json(dictionaries, query)
        return

    if tui:
        from .tui.app import LexisApp
        LexisApp(dictionaries, query=query, notice=notice).run()
        return

    if notice and not args.json:
        sys.exit(notice)
    if not query:
        ap.error("--plain needs a word")
    from rich.console import Console

    from .render import render_record

    # Colors and wrapping on a terminal; plain, unwrapped lines when piped.
    console = Console(highlight=False, soft_wrap=not sys.stdout.isatty())
    matched, hits = search.lookup(dictionaries, query)
    if matched != query:  # completed per dictionary: each may have its own headword
        found = ", ".join(dict.fromkeys(recs[0].headword for _, recs in hits)) or matched
        console.print(f"({query} → {found})", style="dim", markup=False)
    for i, (d, recs) in enumerate(hits):
        if i:
            console.print()
        console.print(f"== {d.name}", style="bold", markup=False)
        for r in recs:
            console.print(render_record(r.xhtml, r.text))
    if not hits:
        text = None if args.dict or args.lang else dcs.fallback_define(query)
        if not text:
            sys.exit(f"no entry found for {query!r}")
        print(text)


def print_json(dictionaries: list[dcs.Dictionary], query: str) -> None:
    """One object per matching entry, dictionaries in the user's order.

    {"found": bool, "query": str, "entries": [{"dictionary", "short_name", "id",
    "languages", "headword", "text", "html", "lines"}]}. Keep these keys stable:
    plugins depend on them. `lines` is the entry laid out with highlight groups
    (`render.render_lines`), so a plugin can draw it without parsing XHTML.
    """
    from .render import render_lines

    entries = [
        {"dictionary": d.name, "short_name": d.short_name, "id": d.identifier,
         "languages": list(d.languages), "headword": r.headword, "text": r.text.strip(),
         "html": r.xhtml, "lines": render_lines(r.xhtml, r.text.strip())}
        for d, recs in (search.lookup(dictionaries, query)[1] if query else []) for r in recs
    ]
    json.dump({"found": bool(entries), "query": query, "entries": entries}, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
