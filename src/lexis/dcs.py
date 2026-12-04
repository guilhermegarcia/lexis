"""ctypes bridge to macOS DictionaryServices.

Uses the private DCS* functions that Dictionary.app itself relies on, so we see
exactly the dictionaries the user has enabled, in their order. Nothing here
ships or caches dictionary content: every lookup reads the user's own
system-installed dictionaries at runtime.

Ownership rule (CoreFoundation "Create/Copy rule"): objects returned by a
function whose name contains Copy or Create must be released with CFRelease;
objects returned by Get functions are borrowed and must not be released.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import re
import sys
from dataclasses import dataclass

_DCS_PATH = (
    "/System/Library/Frameworks/CoreServices.framework/Frameworks/"
    "DictionaryServices.framework/DictionaryServices"
)
_UTF8 = 0x08000100  # kCFStringEncodingUTF8

# DCSRecordCopyData versions: 0-2 return XHTML, 3 returns plain text.
VERSION_XHTML = 0
VERSION_TEXT = 3

# DCSCopyRecordsForSearchString methods (3rd argument; the 4th is the maximum number
# of results, NULL for no limit). 2 matches parts of headwords; 3 behaves like exact.
SEARCH_EXACT = 0
SEARCH_PREFIX = 1


class DictionaryServicesUnavailable(RuntimeError):
    """Raised when not on macOS or the framework cannot be loaded."""


_V = ctypes.c_void_p


class _CFRange(ctypes.Structure):
    _fields_ = [("location", ctypes.c_long), ("length", ctypes.c_long)]


_cf = None
_ds = None


def _load() -> None:
    global _cf, _ds
    if _ds is not None:
        return
    if sys.platform != "darwin":
        raise DictionaryServicesUnavailable("Lexis needs macOS (it reads Dictionary.app's dictionaries).")
    try:
        cf = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
        ds = ctypes.CDLL(_DCS_PATH)
    except OSError as e:  # pragma: no cover - only on broken systems
        raise DictionaryServicesUnavailable(str(e)) from e

    sigs = {
        (cf, "CFStringCreateWithCString"): (_V, [_V, ctypes.c_char_p, ctypes.c_uint32]),
        (cf, "CFStringGetCString"): (ctypes.c_bool, [_V, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]),
        (cf, "CFStringGetLength"): (ctypes.c_long, [_V]),
        (cf, "CFStringGetMaximumSizeForEncoding"): (ctypes.c_long, [ctypes.c_long, ctypes.c_uint32]),
        (cf, "CFArrayGetCount"): (ctypes.c_long, [_V]),
        (cf, "CFArrayGetValueAtIndex"): (_V, [_V, ctypes.c_long]),
        (cf, "CFRetain"): (_V, [_V]),
        (cf, "CFRelease"): (None, [_V]),
        (ds, "DCSGetActiveDictionaries"): (_V, []),
        (ds, "DCSDictionaryGetName"): (_V, [_V]),
        (ds, "DCSDictionaryGetShortName"): (_V, [_V]),
        (ds, "DCSDictionaryGetIdentifier"): (_V, [_V]),
        (ds, "DCSCopyRecordsForSearchString"): (_V, [_V, _V, _V, _V]),
        (ds, "DCSRecordGetHeadword"): (_V, [_V]),
        (ds, "DCSRecordCopyData"): (_V, [_V, ctypes.c_long]),
        (ds, "DCSCopyTextDefinition"): (_V, [_V, _V, _CFRange]),
    }
    for (lib, name), (res, args) in sigs.items():
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = res, args
    _cf, _ds = cf, ds


def _cfstr(s: str) -> int:
    """New CFString (caller owns; release it)."""
    return _cf.CFStringCreateWithCString(None, s.encode("utf-8"), _UTF8)


def _pystr(ref: int | None) -> str | None:
    """Borrowed CFString -> Python str."""
    if not ref:
        return None
    size = _cf.CFStringGetMaximumSizeForEncoding(_cf.CFStringGetLength(ref), _UTF8) + 1
    buf = ctypes.create_string_buffer(size)
    if not _cf.CFStringGetCString(ref, buf, size, _UTF8):
        return None
    return buf.value.decode("utf-8")


def _take_str(ref: int | None) -> str | None:
    """Owned CFString -> Python str, releasing the CF object."""
    try:
        return _pystr(ref)
    finally:
        if ref:
            _cf.CFRelease(ref)


@dataclass(frozen=True)
class Record:
    headword: str
    xhtml: str
    text: str


# Dictionary identifiers are stable across macOS display languages (names are not).
_ENGLISH_IDS = {"NOAD", "ODE", "OAWT", "OTE"}
_LANG_WORDS = {"French": "fr", "Italian": "it", "Spanish": "es", "Portuguese": "pt",
               "German": "de", "Dutch": "nl", "Swedish": "sv", "Polish": "pl",
               "Russian": "ru"}


def languages_of(identifier: str) -> tuple[str, ...]:
    """Best guess at a dictionary's languages from its identifier ((), if unknown).

    com.apple.dictionary.fr.Multi → ("fr",); ….pt-en.oup → ("pt", "en");
    ….OxfordFrench → ("fr", "en"); ….NOAD → ("en",).
    """
    head = identifier.removeprefix("com.apple.dictionary.").split(".")[0]
    parts = head.split("-")
    if all(re.fullmatch(r"[a-z]{2}(_[A-Za-z]+)?", p) for p in parts):
        return tuple(p[:2] for p in parts)
    if head in _ENGLISH_IDS:
        return ("en",)
    for word, code in _LANG_WORDS.items():
        if word in head:
            return (code, "en")
    return ()


@dataclass(eq=False)
class Dictionary:
    """An enabled dictionary. Holds a retained DCSDictionaryRef."""

    ref: int
    identifier: str
    name: str
    short_name: str

    @property
    def languages(self) -> tuple[str, ...]:
        return languages_of(self.identifier)

    def lookup(self, word: str) -> list[Record]:
        recs = self._search(word, SEARCH_EXACT, None)
        if not recs:
            return []
        try:
            out = []
            for i in range(_cf.CFArrayGetCount(recs)):
                r = _cf.CFArrayGetValueAtIndex(recs, i)
                out.append(
                    Record(
                        headword=_pystr(_ds.DCSRecordGetHeadword(r)) or word,
                        xhtml=_take_str(_ds.DCSRecordCopyData(r, VERSION_XHTML)) or "",
                        text=_take_str(_ds.DCSRecordCopyData(r, VERSION_TEXT)) or "",
                    )
                )
            return out
        finally:
            _cf.CFRelease(recs)

    def completions(self, prefix: str, limit: int = 20) -> list[str]:
        """Headwords starting with `prefix`, in the dictionary's order (no entry data)."""
        recs = self._search(prefix, SEARCH_PREFIX, limit)
        if not recs:
            return []
        try:
            out = []
            for i in range(_cf.CFArrayGetCount(recs)):
                hw = _pystr(_ds.DCSRecordGetHeadword(_cf.CFArrayGetValueAtIndex(recs, i)))
                if hw and hw not in out:
                    out.append(hw)
            return out
        finally:
            _cf.CFRelease(recs)

    def _search(self, word: str, method: int, limit: int | None) -> int | None:
        """Owned CFArray of records (release it), or None."""
        word = word.strip()
        if not word:
            return None
        query = _cfstr(word)
        try:
            return _ds.DCSCopyRecordsForSearchString(self.ref, query, method, limit)
        finally:
            _cf.CFRelease(query)


def active_dictionaries() -> list[Dictionary]:
    """Dictionaries enabled in Dictionary.app → Settings, in the user's order."""
    _load()
    arr = _ds.DCSGetActiveDictionaries()  # Get rule: borrowed
    if not arr:
        return []
    out = []
    for i in range(_cf.CFArrayGetCount(arr)):
        d = _cf.CFRetain(_cf.CFArrayGetValueAtIndex(arr, i))
        name = _pystr(_ds.DCSDictionaryGetName(d)) or "?"
        out.append(
            Dictionary(
                ref=d,
                identifier=_pystr(_ds.DCSDictionaryGetIdentifier(d)) or name,
                name=name,
                short_name=_pystr(_ds.DCSDictionaryGetShortName(d)) or name,
            )
        )
    return out


def fallback_define(word: str) -> str | None:
    """Public, stable API: plain-text definition from the default dictionary."""
    _load()
    q = _cfstr(word)
    try:
        rng = _CFRange(0, _cf.CFStringGetLength(q))  # length in UTF-16 units
        return _take_str(_ds.DCSCopyTextDefinition(None, q, rng))
    finally:
        _cf.CFRelease(q)
