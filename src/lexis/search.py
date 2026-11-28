"""Lookups across dictionaries, with fallbacks for pronominal verbs and partial words.

Apple's dictionaries resolve inflected forms themselves (parlerions → parler),
but not pronominal citation forms: "se lever", "levantarse" and "sich freuen" find nothing,
while "lever" and "levantar" do. When a query finds nothing, it is retried
without the pronoun.

If that finds nothing either, the query is completed as Dictionary.app does:
the first headword starting with it ("работат" → "работать"). A query with a typo
at the end ("работаты") is completed after dropping up to two final characters.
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


def completion(dictionaries: list[dcs.Dictionary], word: str) -> str | None:
    """The first headword starting with `word` (or with `word` minus up to MAX_TRIM
    final characters), in the user's dictionary order; None if there is none."""
    word = word.strip()
    for cut in range(MAX_TRIM + 1):
        prefix = word[: len(word) - cut]
        if len(prefix) < MIN_PREFIX:
            break
        for d in dictionaries:
            for hw in d.completions(prefix):
                if hw.casefold() != word.casefold():
                    return hw
    return None


Hits = list[tuple[dcs.Dictionary, list[dcs.Record]]]


def lookup(dictionaries: list[dcs.Dictionary], word: str) -> tuple[str, Hits]:
    """(the word that matched, dictionaries with entries for it), in the user's order."""
    for candidate in [word.strip(), *base_forms(word)]:
        hits = [(d, recs) for d in dictionaries if (recs := d.lookup(candidate))]
        if hits:
            return candidate, hits
    if (hw := completion(dictionaries, word)) is not None:
        hits = [(d, recs) for d in dictionaries if (recs := d.lookup(hw))]
        if hits:
            return hw, hits
    return word.strip(), []
