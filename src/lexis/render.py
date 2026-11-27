"""Render Apple dictionary XHTML into styled rich Text.

Apple's entries are nested <span>s whose layout comes from the bundle's CSS.
Two conventions carry almost all of it:

* Classes matching ``x_x[dho]<N>`` (plus a ``sub`` suffix, e.g. ``x_xd1sub``)
  are ``display: block`` (header, definition and outdented sub-entry lines).
  We start a new line for them, indented by how many block ancestors they have.
  Exception: the first sub-sense right after a sense number (``t_first``
  without ``hasSn``) stays inline, as in Dictionary.app.
* Semantic classes (``hw`` headword, ``ph`` IPA, ``pos``, ``sn`` sense
  number, ``df`` definition, ``ex`` example, ``syn`` synonym, ``trans``
  translation, ...) get a terminal style. ``gp`` spans are punctuation glue.

Anything unexpected falls through as plain text, so new dictionaries degrade
gracefully instead of breaking.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from rich.text import Text

_BLOCK = re.compile(r"^x_x[a-z]+\d+(sub)?$", re.IGNORECASE)
_WS = re.compile(r"\s+")
_MAX_INDENT = 4

STYLES: dict[str, str] = {
    "hw": "bold",
    "l": "bold",
    "ph": "cyan",
    "pos": "italic magenta",
    "ps": "italic magenta",
    "sn": "bold yellow",
    "ex": "italic",
    "inf": "bold",
    "gg": "dim",
    "sy": "dim",
    "lg": "dim italic",
    "reg": "dim italic",
    "lbl": "dim italic",
    "ge": "dim italic",
    "ind": "dim italic",
    "author": "dim",
    "work": "dim italic",
    "etym": "dim",
    "syn": "green",
    "tr": "green",
    "trans": "bold green",
    "ant": "red",
    "x_xoLblBlk": "bold underline",
}


def _classes(el: ET.Element) -> list[str]:
    return el.get("class", "").split()


def _is_block(classes: list[str]) -> bool:
    if not any(_BLOCK.match(c) for c in classes):
        return False
    return not ("t_first" in classes and "hasSn" not in classes)


def _style(classes: list[str]) -> str | None:
    found = [STYLES[c] for c in classes if c in STYLES]
    if found:
        return " ".join(found)
    if "gp" in classes:
        return "dim"
    return None


class _Builder:
    def __init__(self) -> None:
        self.text = Text()
        self.line_empty = True
        self.indent = 0
        self.ends_space = False

    def newline(self, indent: int, blank: bool = False) -> None:
        if not self.line_empty:
            self.text.rstrip()
            self.text.append("\n\n" if blank else "\n")
            self.line_empty = True
            self.ends_space = False
        self.indent = min(indent, _MAX_INDENT)

    def add(self, s: str | None, style: str | None) -> None:
        if not s:
            return
        s = _WS.sub(" ", s)
        if s.startswith(" ") and self.ends_space:
            s = s[1:]  # adjacent spans both carry the separating space
            if not s:
                return
        if self.line_empty:
            s = s.lstrip()
            if not s:
                return
            self.text.append("  " * self.indent)
            self.line_empty = False
        self.text.append(s, style or None)
        self.ends_space = s.endswith(" ")


def _walk(el: ET.Element, b: _Builder, styles: list[str], depth: int) -> None:
    classes = _classes(el)
    if _is_block(classes):
        b.newline(depth)
        depth += 1
    own = _style(classes)
    if own:
        styles = styles + [own]
    current = " ".join(styles) or None
    b.add(el.text, current)
    for child in el:
        _walk(child, b, styles, depth)
        # A child's tail belongs to this element; after a block child it
        # starts a fresh line at this element's depth.
        if _is_block(_classes(child)) and child.tail and child.tail.strip():
            b.newline(max(depth - 1, 0))
        b.add(child.tail, current)


def render_xhtml(xhtml: str) -> Text:
    """Raise ValueError if the markup cannot be parsed."""
    try:
        root = ET.fromstring(xhtml.encode("utf-8"))
    except ET.ParseError as e:
        raise ValueError(str(e)) from e
    entries = [el for el in root.iter() if el.tag.endswith("}entry") or "entry" in _classes(el)]
    b = _Builder()
    for i, entry in enumerate(entries or [root]):
        if i:
            b.newline(0, blank=True)
        _walk(entry, b, [], 0)
    b.text.rstrip()
    return b.text


def render_record(xhtml: str, plain: str) -> Text:
    """Styled entry, or the plain-text version if the XHTML will not parse."""
    if xhtml:
        try:
            return render_xhtml(xhtml)
        except ValueError:
            pass
    return Text(plain)
