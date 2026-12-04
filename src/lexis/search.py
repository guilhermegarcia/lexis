"""Lookups across dictionaries, with fallbacks for pronominal verbs and partial words.

Apple's dictionaries resolve inflected forms themselves (parlerions → parler),
but not pronominal citation forms: "se lever", "levantarse" and "sich freuen" find nothing,
while "lever" and "levantar" do. When a query finds nothing, it is retried
without the pronoun.

If that finds nothing either, the query is completed as Dictionary.app does:
each dictionary shows its own first headword starting with it ("invec": invected
in English, invecchiare in Italian). A query with a typo at the end ("работаты")
is completed after dropping up to two final characters.
"""

from __future__ import annotations

import re

from . import dcs

_PRONOMINAL = [
    (re.compile(r"(?i)^sich\s+(.+)$"), r"\1"),                          # de: sich freuen
    (re.compile(r"(?i)^(?:se\s+|s['’]\s*)(?:en\s+)?(.+)$"), r"\1"),  # fr: se lever, s'en aller
    (re.compile(r"(?i)^(\w+)-se$"), r"\1"),                          # pt: levantar-se
    (re.compile(r"(?i)^(\w+)rsene$"), r"\1re"),                      # it: andarsene
    (re.compile(r"(?i)^(\w+)rsi$"), r"\1re"),                        # it: alzarsi
    (re.compile(r"(?i)^(\w+r)se$"), r"\1"),                          # es: levantarse
]


def base_forms(word: str) -> list[str]:
    """The query without a reflexive pronoun, if it has one ("se lever" → ["lever"])."""
    word = word.strip()
    out = []
    for pattern, repl in _PRONOMINAL:
        base = pattern.sub(repl, word)
        if base != word and base not in out:
            out.append(base)
    return out


MIN_PREFIX = 3  # shorter prefixes complete to arbitrary words
MAX_TRIM = 2


def completions(dictionaries: list[dcs.Dictionary], word: str) -> list[tuple[dcs.Dictionary, str]]:
    """(dictionary, its first headword starting with `word`), for each dictionary that
    has one, in the user's order.

    With no headword in any dictionary, `word` loses its last character (up to
    MAX_TRIM of them) and every dictionary is asked again: a typo is trimmed the
    same way everywhere, so one dictionary's shorter prefix can't outrank the
    others' longer one.
    """
    word = word.strip()
    for cut in range(MAX_TRIM + 1):
        prefix = word[: len(word) - cut]
        if len(prefix) < MIN_PREFIX:
            break
        found = [(d, hw) for d in dictionaries
                 if (hw := next((h for h in d.completions(prefix)
                                 if h.casefold() != word.casefold()), None))]
        if found:
            return found
    return []


def same_language(dictionaries: list[dcs.Dictionary], current: dcs.Dictionary) -> list[dcs.Dictionary]:
    """Where d (define) looks up a word read in `current`'s entry, `current` included.

    From a monolingual dictionary, every monolingual one in its language: from the
    French Multidictionnaire, only French ones, so "chat" isn't the English verb.
    A bilingual dictionary (or one whose language is unknown) searches only
    itself: it has both directions, so the word is found whichever language it is
    in (user's call, 2026-12-03).
    """
    if len(current.languages) != 1:
        return [current]
    return [d for d in dictionaries if d is current or d.languages == current.languages]


Hits = list[tuple[dcs.Dictionary, list[dcs.Record]]]


def lookup(dictionaries: list[dcs.Dictionary], word: str) -> tuple[str, Hits]:
    """(the word that matched, dictionaries with entries for it), in the user's order.

    After a completion each dictionary has its own headword; the word returned is
    the first dictionary's.
    """
    for candidate in [word.strip(), *base_forms(word)]:
        hits = [(d, recs) for d in dictionaries if (recs := d.lookup(candidate))]
        if hits:
            return candidate, hits
    hits, first = [], ""
    for d, hw in completions(dictionaries, word):
        if recs := d.lookup(hw):
            hits.append((d, recs))
            first = first or hw
    if hits:
        return first, hits
    return word.strip(), []
