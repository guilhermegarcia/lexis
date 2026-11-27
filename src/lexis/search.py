"""Lookups across dictionaries, with a fallback for pronominal verbs.

Apple's dictionaries resolve inflected forms themselves (parlerions → parler),
but not pronominal citation forms: "se lever", "levantarse" and "sich freuen" find nothing,
while "lever" and "levantar" do. When a query finds nothing, it is retried
without the pronoun.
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


Hits = list[tuple[dcs.Dictionary, list[dcs.Record]]]


def lookup(dictionaries: list[dcs.Dictionary], word: str) -> tuple[str, Hits]:
    """(the word that matched, dictionaries with entries for it), in the user's order."""
    for candidate in [word.strip(), *base_forms(word)]:
        hits = [(d, recs) for d in dictionaries if (recs := d.lookup(candidate))]
        if hits:
            return candidate, hits
    return word.strip(), []
