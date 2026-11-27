"""Link to Conjugo (`conj`): conjugate a word from Lexis.

The two apps are separate `uv tool` installs, so they talk through their
commands, never imports. Lexis asks `conj -j` whether a word is a verb form
(~0.1 s), then runs `conj` in the same terminal while the TUI is suspended;
quitting conj comes back to Lexis.

Each app tells the other which verb it came from (CONJ_FROM_LEXIS /
LEXIS_FROM_CONJ = "lang:lemma"). Asking to go back to that same verb exits
instead of opening a third app on top: conj → D → Lexis → C returns to conj.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess

from . import dcs

CONJ_LANGS = ("fr", "it", "es", "pt", "en", "de", "ru")
FROM_CONJ = "LEXIS_FROM_CONJ"  # set by conj when it opens Lexis
TO_CONJ = "CONJ_FROM_LEXIS"    # set by Lexis when it opens conj


def conj_command() -> str | None:
    return shutil.which("conj")


def conj_args(langs: tuple[str, ...]) -> list[str]:
    """Language arguments for `conj -j`, from the dictionary the word was read in.

    A monolingual dictionary restricts the search to its language (French
    "chat" is not a verb, though English "chat" is). A bilingual one only puts
    its foreign language first, since the word may be in either.
    """
    known = [lang for lang in langs if lang in CONJ_LANGS]
    if len(langs) == 1 and known:
        return [known[0]]
    foreign = [lang for lang in known if lang != "en"]
    return ["--prefer", foreign[0]] if foreign else []


def verb(word: str, langs: tuple[str, ...] = ()) -> tuple[str, str] | None:
    """(lang, lemma) if conj knows `word` as a verb or verb form, else None."""
    exe = conj_command()
    if not exe or not word:
        return None
    if langs[:1] == ("de",) and word[:1].isupper():
        # German capitalizes nouns: "Haus" is not "haus!" (imperative of hausen).
        return None
    try:
        out = subprocess.run([exe, "-j", *conj_args(langs), word],
                             capture_output=True, text=True, timeout=10, check=False)
        data = json.loads(out.stdout or "{}")
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return None
    if not data.get("found"):
        return None
    return data["lang"], data["lemma"]


def came_from(lang: str, lemma: str) -> bool:
    """True when this Lexis was opened by conj on this very verb."""
    return os.environ.get(FROM_CONJ) == f"{lang}:{lemma}"


def run_conj(lang: str, word: str, lemma: str) -> None:
    """Run conj on `word` (the form, so conj highlights it). Blocks until conj quits."""
    exe = conj_command()
    if exe:
        subprocess.run([exe, lang, word], env={**os.environ, TO_CONJ: f"{lang}:{lemma}"}, check=False)
