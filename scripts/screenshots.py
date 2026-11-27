"""Regenerate docs/screenshot.svg and docs/help.svg from the real TUI.

    uv run python scripts/screenshots.py

The screenshots must never show real dictionary text: Apple's dictionaries are
licensed to each Mac's user, not to this repository. So the app runs on three
demo dictionaries whose entries are written here, in the same XHTML structure
Apple uses (so the rendering is the real one). Only the interface is real.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from lexis.dcs import Record, languages_of
from lexis.tui.app import LexisApp

DOCS = Path(__file__).resolve().parent.parent / "docs"
WORD = "lexis"
NS = 'xmlns:d="http://www.apple.com/DTDs/DictionaryService-1.0.rng"'


def entry(body: str) -> str:
    return f'<?xml version="1.0" encoding="UTF-8"?><html {NS}><body><d:entry class="entry">{body}</d:entry></body></html>'


# Written for this screenshot; not taken from any dictionary.
ENGLISH = entry(
    '<span class="hg x_xh0"><span class="hw">lexis </span>'
    '<span class="prx"> | <span class="ph">ˈlɛk.sɪs</span> | </span></span>'
    '<span class="sg"><span class="se1 x_xd0"><span class="posg x_xdh"><span class="pos">noun </span></span>'
    '<span class="se2 x_xd1 hasSn"><span class="gp sn x_xdh">1 </span><span class="msDict x_xd1sub t_first">'
    '<span class="df">all the words of a language, considered as a whole</span><span class="gp">: </span>'
    '<span class="eg"><span class="ex">a study of how the lexis of English changed after 1066.</span></span></span></span>'
    '<span class="se2 x_xd1 hasSn"><span class="gp sn x_xdh">2 </span><span class="msDict x_xd1sub t_first">'
    '<span class="lg">linguistics </span><span class="df">vocabulary, as distinct from grammar</span><span class="gp">: </span>'
    '<span class="eg"><span class="ex">the course covers both grammar and lexis.</span></span></span></span>'
    '</span></span>'
    '<span class="subEntryBlock x_xo0"><span class="gp x_xoLblBlk">ORIGIN </span>'
    '<span class="etym x_xo1">from Greek <span class="trans">lexis</span> ‘speech, word’.</span></span>'
)
THESAURUS = entry(
    '<span class="hg x_xh0"><span class="hw">lexis </span></span>'
    '<span class="sg"><span class="se1 x_xd0"><span class="posg x_xdh"><span class="pos">noun </span></span>'
    '<span class="se2 x_xd1"><span class="eg"><span class="ex">the lexis of a language. </span></span>'
    '<span class="syn">vocabulary</span>, <span class="syn">lexicon</span>, <span class="syn">word stock</span>, '
    '<span class="syn">wordhoard</span>, <span class="syn">terminology</span>.</span></span></span>'
)
FRENCH = entry(
    '<span class="hg x_xh0"><span class="hw">lexis </span></span>'
    '<span class="sg"><span class="se1 x_xd0"><span class="posg x_xdh"><span class="pos">nom féminin </span></span>'
    '<span class="se2 x_xd1"><span class="lg">linguistique </span>'
    '<span class="df">L’ensemble des mots d’une langue, vu indépendamment de leur emploi dans le discours.</span>'
    '</span></span></span>'
)


class DemoDictionary:
    """Stands in for dcs.Dictionary: same attributes, made-up content."""

    def __init__(self, short_name: str, name: str, identifier: str, xhtml: str) -> None:
        self.short_name, self.name, self.identifier = short_name, name, identifier
        self.xhtml = xhtml

    @property
    def languages(self) -> tuple[str, ...]:
        return languages_of(self.identifier)

    def lookup(self, word: str) -> list[Record]:
        if word.strip().lower() != WORD:
            return []
        return [Record(WORD, self.xhtml, "")]


DEMO = [
    DemoDictionary("English", "Demo English Dictionary", "demo.en.dictionary", ENGLISH),
    DemoDictionary("English Thesaurus", "Demo English Thesaurus", "demo.en.thesaurus", THESAURUS),
    DemoDictionary("French", "Demo French Dictionary", "demo.fr.dictionary", FRENCH),
]


async def settle(app, pilot) -> None:
    await pilot.pause(0.4)
    await app.workers.wait_for_complete()
    await pilot.pause()


async def shoot() -> None:
    app = LexisApp(DEMO, query=WORD)
    async with app.run_test(size=(140, 40)) as pilot:
        await settle(app, pilot)
        # Show the entry cursor on a word, as you'd have it before pressing C or yiw.
        await pilot.press("ctrl+l", "j", "j", "w", "w")
        await pilot.pause()
        app.save_screenshot("screenshot.svg", path=str(DOCS))

    app = LexisApp(DEMO)
    async with app.run_test(size=(110, 32)) as pilot:
        await settle(app, pilot)
        app.save_screenshot("help.svg", path=str(DOCS))


if __name__ == "__main__":
    asyncio.run(shoot())
    print(f"wrote {DOCS / 'screenshot.svg'} and {DOCS / 'help.svg'}")
