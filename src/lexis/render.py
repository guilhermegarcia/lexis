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


# Editor plugins get Neovim highlight groups instead of terminal styles: one
# group per semantic class (LexisHw, LexisPh, ...), LexisGlue for ``gp`` spans.
GROUPS: dict[str, str] = {c: "Lexis" + c[0].upper() + c[1:] for c in STYLES if c != "x_xoLblBlk"}
GROUPS["x_xoLblBlk"] = "LexisLabelBlock"


def _style(classes: list[str], styles: dict[str, str], glue: str) -> str | None:
    found = [styles[c] for c in classes if c in styles]
    if found:
        return " ".join(found)
    if "gp" in classes:
        return glue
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


def _walk(el: ET.Element, b: _Builder, styles: list[str], depth: int,
          table: dict[str, str], glue: str) -> None:
    classes = _classes(el)
    if _is_block(classes):
        b.newline(depth)
        depth += 1
    own = _style(classes, table, glue)
    if own:
        styles = styles + [own]
    current = " ".join(styles) or None
    b.add(el.text, current)
    for child in el:
        _walk(child, b, styles, depth, table, glue)
        # A child's tail belongs to this element; after a block child it
        # starts a fresh line at this element's depth.
        if _is_block(_classes(child)) and child.tail and child.tail.strip():
            b.newline(max(depth - 1, 0))
        b.add(child.tail, current)


def render_xhtml(xhtml: str, styles: dict[str, str] = STYLES, glue: str = "dim") -> Text:
    """Raise ValueError if the markup cannot be parsed.

    `styles` maps classes to span styles and `glue` styles ``gp`` spans; pass
    `GROUPS` and "LexisGlue" for editor highlight groups (see `render_lines`).
    """
    try:
        root = ET.fromstring(xhtml.encode("utf-8"))
    except ET.ParseError as e:
        raise ValueError(str(e)) from e
    entries = [el for el in root.iter() if el.tag.endswith("}entry") or "entry" in _classes(el)]
    b = _Builder()
    for i, entry in enumerate(entries or [root]):
        if i:
            b.newline(0, blank=True)
        _walk(entry, b, [], 0, styles, glue)
    b.text.rstrip()
    return b.text


def render_record(xhtml: str, plain: str, styles: dict[str, str] = STYLES,
                  glue: str = "dim") -> Text:
    """Styled entry, or the plain-text version if the XHTML will not parse."""
    if xhtml:
        try:
            return render_xhtml(xhtml, styles, glue)
        except ValueError:
            pass
    return Text(plain)


def render_lines(xhtml: str, plain: str) -> list[dict]:
    """The entry laid out as for the terminal, for editor plugins.

    One ``{"text": str, "hl": [[start, end, group], ...]}`` per line. Columns
    are UTF-8 byte offsets (what Neovim's extmarks take); `group` is the
    innermost element's group (``LexisSn``, ``LexisPh``...); ``LexisGlue``
    only for punctuation outside any styled span.
    """
    text = render_record(xhtml, plain, GROUPS, "LexisGlue")
    plain_text = text.plain
    lines: list[dict] = []
    start = 0
    for line in plain_text.split("\n"):
        end = start + len(line)
        hl = []
        for span in text.spans:
            a, z = max(span.start, start), min(span.end, end)
            if a < z and isinstance(span.style, str) and span.style:
                # Innermost group, but glue inside a styled span keeps that style
                # (a part of speech wrapped in gp stays LexisPos).
                tokens = span.style.split()
                group = next((t for t in reversed(tokens) if t != "LexisGlue"), tokens[-1])
                hl.append([len(line[:a - start].encode()), len(line[:z - start].encode()), group])
        lines.append({"text": line, "hl": hl})
        start = end + 1
    return lines
