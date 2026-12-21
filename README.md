# Lexis

[![tests](https://github.com/guilhermegarcia/lexis/actions/workflows/tests.yml/badge.svg)](https://github.com/guilhermegarcia/lexis/actions/workflows/tests.yml)
[![PyPI](https://img.shields.io/pypi/v/lexis-tui)](https://pypi.org/project/lexis-tui/)

The dictionaries you have enabled in macOS Dictionary.app, in the terminal.
Lexis reads them through macOS itself, shows every dictionary that has an
entry for a word, and runs from the `lexis` command.

By **Guilherme D. Garcia**. Built with [Claude Code](https://claude.com/claude-code)
(see [How it was made](#how-it-was-made)).

![Lexis: the dictionaries with an entry for "lexis" on the left, the entry on the right](https://raw.githubusercontent.com/guilhermegarcia/lexis/main/docs/screenshot.png)

*The screenshots use demo dictionaries written for this README; on your Mac,
Lexis shows your own (see [Dictionary content and copyright](#dictionary-content-and-copyright)).*

![Lexis's help page with the key list](https://raw.githubusercontent.com/guilhermegarcia/lexis/main/docs/help.png)

```
lexis                    # open the TUI
lexis serendipity        # open the TUI on a word
lexis -d french chat     # only dictionaries whose name contains "french"
lexis -L pt saudade      # only Portuguese dictionaries (guessed from their identifiers)
lexis -p ubiquitous      # print the entries to stdout (no TUI)
lexis -j ubiquitous      # JSON, for editor plugins and scripts
lexis -l                 # list the enabled dictionaries
```

## Features

- **Your dictionaries, your order:** Lexis shows the dictionaries enabled in
  Dictionary.app → Settings, in the order you set there. Monolingual,
  bilingual and thesaurus dictionaries all work, in any language macOS offers.
- **No content shipped:** the repository holds code only. Every entry is read
  at run time from the dictionaries already on your Mac, which come with macOS
  under their publishers' licenses.
- **Styled entries:** headwords, pronunciations, parts of speech, numbered
  senses, examples, labels, synonyms and translations each get their own style.
  The layout follows the dictionaries' own stylesheets.
- **Live search:** results update as you type. The sidebar lists only the
  dictionaries with an entry, and stays on the same dictionary as you search.
- **A cursor in the entry:** move through an entry with vim motions and yank
  a word, a line or a visual selection.
- **Look up as you read:** `d` on a word in an entry opens its own entry,
  in the same language (from a French dictionary, only French ones); `Ctrl-o`
  goes back.
- **Conjugation:** with [Conjugo](https://github.com/guilhermegarcia/conj)
  installed, `C` on a verb (*parlerions*, *went*) opens its conjugation in
  Conjugo; quitting Conjugo brings you back. Conjugo's `D` does the reverse.
- **Pronominal verbs:** *se lever*, *levantarse* or *andarsene* have no entry
  of their own in Apple's dictionaries, so Lexis looks up the base verb.
- **Partial words:** a query with no entry is completed, as in Dictionary.app:
  each dictionary shows its own first headword that starts with it (*invec* is
  *invected* in English, *invecchiare* in Italian). Up to two final characters
  are dropped if needed, which catches a typo at the end.
- **Scriptable:** `-p` prints plain text (also the default when the output is
  piped), `-j` prints JSON, and `-d` or `-L` restrict a lookup to some
  dictionaries or one language.

### Keys

Navigation follows [Conjugo](https://github.com/guilhermegarcia/conj), with one
difference: `Enter` and `Esc` land in the dictionary list rather than the entry,
because switching dictionaries is more common than scrolling a single entry.
The footer lists the main keys for the pane you are in.

| Key | Action |
|---|---|
| type, `↓`, `Enter` | search, then move to the dictionary list |
| `Esc` | leave the search box for the dictionary list (so `Esc` `q` quits) |
| `/` | back to the search box |
| `Ctrl-h` / `Ctrl-l` | focus the dictionary list / the entry |
| `j` / `k`, `Ctrl-d` / `Ctrl-u` | down / up in the focused pane |
| `gg` / `G` | first / last dictionary, or top / bottom of the entry |
| `H` | hide/show the dictionary sidebar (hiding it moves you to the entry) |
| `C` | conjugate the verb under the cursor, or the headword from the list (needs Conjugo) |
| `?` | home page with the key list; again to go back to the entry |
| `q` | quit (asks first: `y`/`q`/`Enter` quits, `n`/`Esc` stays); `Ctrl-q` quits at once |
| `Ctrl-p` | menu (`j`/`k`, `Enter`): theme (previewed as you move), sidebar, help, quit |

In the dictionary list, `yy` copies the entry on screen as plain text and `Y`
the entries from every dictionary. In the entry, the cursor works like vim's,
without counts (`3w` is just `w`).

| Key | Action |
|---|---|
| `h` `j` `k` `l`, arrows | move (`j`/`k` by screen line, like vim's `gj`/`gk`) |
| `w` `b` `e` `ge`, `W` `B` `E` `gE` | word and WORD motions |
| `0` `^` `_` `$` | start, first non-blank, end of the line (the whole line, however it wraps) |
| `f` `F` `t` `T` + character, `;` `,` | find a character on the line; repeat, reverse |
| `{` `}`, `gg` `G`, `Ctrl-d` `Ctrl-u` | previous/next entry, top/bottom, half page |
| `v` `V`, `o` | visual / visual line mode, jump to the other end; `Esc` leaves |
| `y` + any motion | yank (`yw`, `y$`, `y_`, `yf,`, `y}`…); in visual mode, the selection |
| `yiw` `yaw` `yiW` `yaW` | yank the word (`a`: with the spaces after it) |
| `yy` / `Y` | yank the line |
| `d` (or `gd`) | look up the word under the cursor (in visual mode, the selection) |
| `Ctrl-o` | back to the entry you were reading before `d` |

`d` stays in the entry's language: from a French dictionary it searches only
French dictionaries. From a bilingual one (French–English) it searches that
dictionary alone, which has both directions. Inflected forms work as in the
search box.

With a Cyrillic (or other non-Latin) keyboard layout active, the keys still
work: a letter counts as the Latin key in the same place. On macOS the mapping
comes from the layouts you have enabled, so it is right for Russian ЙЦУКЕН (`о`
is `j`), Russian – Phonetic (`й` is `j`), Ukrainian and the rest; elsewhere it
assumes ЙЦУКЕН. Text you type in the search box stays as typed. After `f`/`t`, the
character to find is taken as typed, so you can find a Cyrillic letter.
Every key has been checked on Russian – Phonetic and on Russian ЙЦУКЕН. On
ЙЦУКЕН, the keys for `^` and `$` type `,` and `%` instead, so they don't reach
the entry: use `_` for the first non-blank character and End for the end of
the line.

Many terminals send `Ctrl-h` as Backspace, so Backspace also moves to the
dictionary list (except in the search box, where it deletes).

## Install

You need macOS and [uv](https://docs.astral.sh/uv/). Then:

```sh
uv tool install lexis-tui
```

That puts `lexis` on your PATH. The package is `lexis-tui` (the name `lexis` is taken on
PyPI); the command is `lexis`. To update, run `uv tool upgrade lexis-tui`. The latest code
from GitHub: `uv tool install git+https://github.com/guilhermegarcia/lexis`.

To try it without installing: `uvx --from lexis-tui lexis`.

To change which dictionaries Lexis shows, or their order, open Dictionary.app →
Settings. Changes apply the next time you start `lexis`. To download more
dictionaries, tick them in the same list.

### JSON

`lexis -j WORD` prints one object:

```json
{"found": true, "query": "lexis",
 "entries": [{"dictionary": "<the dictionary's full name>", "short_name": "<its short name>",
              "id": "com.apple.dictionary.…", "languages": ["en"], "headword": "lexis",
              "text": "<the entry as plain text>", "html": "<the entry as XHTML>",
              "lines": [{"text": "<one line of the entry>", "hl": [[0, 5, "LexisHw"]]}]}]}
```

`entries` follows your dictionary order. `text` is Apple's plain-text version
of the entry, and `html` its XHTML. `languages` is Lexis's guess at the
dictionary's languages (empty if unknown). `lines` is the entry laid out as in
the terminal, each line with its highlight spans: UTF-8 byte columns and a
group named after the dictionary's class (`LexisHw` headword, `LexisPh`
pronunciation, `LexisSn` sense number, `LexisEx` example…). A word with no
entry gives `"found": false` and an empty list.

### Neovim

The repo is also a Neovim plugin (0.10 or later). `:Lexis` opens a floating
window with the entries for the word under the cursor, styled as in the TUI.
The plugin only draws the window: the entries come from `lexis --json`, so it
needs Lexis installed, with `lexis` on your PATH.

With lazy.nvim:

```lua
{
  "guilhermegarcia/lexis",
  cmd = "Lexis",
  keys = {
    { "\\Ldd", "<cmd>Lexis<cr>", desc = "define" },
    { "\\Ldf", "<cmd>Lexis fr<cr>", desc = "define (French)" },
  },
  opts = {},
}
```

`:Lexis {lang}` searches only that language's dictionaries. Plain `:Lexis`
searches the spell-check language first (when `'spell'` is on with a single
`'spelllang'`), then every enabled dictionary. In the window:

| Key | Action |
|---|---|
| `n` / `p` | next / previous dictionary |
| `d` | define the word under the cursor, in the same language; `Ctrl-o` goes back |
| `C` | conjugate the word under the cursor (needs [Conjugo](https://github.com/guilhermegarcia/conj)'s plugin) |
| `q` / `Esc` | close |

Everything else is an ordinary buffer: move and yank with the usual vim keys.
See `:help lexis` for the options and highlight groups.

## Using Lexis with Conjugo

[Conjugo](https://github.com/guilhermegarcia/conj) (`conj`) is a terminal verb
conjugator by the same author, with the same keys. Install both and they link
up; nothing needs configuring:

```sh
uv tool install lexis-tui      # Lexis is "lexis-tui" on PyPI; the command is lexis
uv tool install conjugo        # Conjugo is "conjugo" on PyPI; the command is conj
```

- In Lexis, `C` opens Conjugo on the verb under the cursor (or, from the
  dictionary list, on the headword). Inflected forms work: `C` on *parlerions*
  opens *parler*, with that form highlighted. If the word isn't a verb, Lexis
  says "Not a verb."
- In Conjugo, `D` opens Lexis on the current verb, limited to dictionaries in
  the verb's language. If none is enabled (no Spanish dictionary, say), Lexis
  says so and how to turn one on, rather than showing look-alikes from other
  languages.
- The second app runs in the same terminal while the first waits. Quitting it
  (`q`) brings you back to where you were.
- `C` and `D` on the verb you came from go back instead of opening another
  app, so `C D C D` switches between the dictionary and the conjugation.

Each key appears only when the other app is installed. Conjugo works on any
system; Lexis, and so `D`, needs macOS.

## Dictionary content and copyright

Lexis contains no dictionary content and never copies any. The dictionaries
it shows are the ones Apple installs with macOS and licenses to the Mac's
user; Lexis asks macOS for an entry when you look a word up, displays it, and
keeps nothing. It works like Dictionary.app or the system's Look Up panel,
only in a terminal.

- This repository holds code only. The tests use made-up entries, and the
  screenshots come from demo dictionaries written for them
  (`scripts/screenshots.py`).
- The dictionaries' text belongs to their publishers (Oxford University Press,
  Apple and others). Their names appear here only to refer to them.
- `yy`, `-p` and `-j` copy entries for your own use, as copying from
  Dictionary.app does. Sharing or republishing what you copy is subject to the
  dictionaries' own terms.
- Lexis is not affiliated with or endorsed by Apple or any dictionary publisher.

## Limitations

- Lexis uses DictionaryServices functions that Apple doesn't document (the ones
  Dictionary.app itself relies on). They have been stable for many macOS
  releases, but a future one could change them. When nothing matches, `-p`
  falls back on the public `DCSCopyTextDefinition`.
- Wikipedia isn't shown: it is an online source, not a local dictionary.
- The styling approximates Dictionary.app. A few labels lose a space, and
  bilingual dictionaries put sense numbers on their own line.

## Development

```sh
uv run pytest                        # tests (the DictionaryServices ones need macOS)
uv run lexis -p WORD                 # the quickest way to check output by eye
uv run python scripts/screenshots.py # the TUI on demo dictionaries, for docs/*.png
```

The code is organized as follows:

| Module | Role |
|---|---|
| `dcs.py` | `ctypes` bridge to DictionaryServices: enabled dictionaries, lookups |
| `render.py` | entry XHTML → styled terminal text |
| `search.py` | lookups across dictionaries, pronominal and completion fallbacks |
| `link.py` | the Conjugo link (`conj -j`, then `conj` in the same terminal) |
| `cli.py` | command line: TUI, `--plain`, `--json`, `--list`, `--dict`, `--lang` |
| `tui/` | Textual app; `buffer.py` is the entry cursor (pure, tested), `entry.py` its widget |

## How it was made

Lexis was built with [Claude Code](https://claude.com/claude-code),
Anthropic's coding agent. Guilherme D. Garcia designed the app and directed
the work: the idea of reading the dictionaries already on the Mac rather than
shipping any, the interface and its keys (taken from Conjugo), and the review
of the output. Claude Code found how Dictionary.app reads its dictionaries,
and wrote most of the code, the tests and the documentation. Commits made with
it carry a `Co-Authored-By: Claude` line.

## Credits

- Dictionary content: the publishers of the dictionaries that come with macOS
  (Oxford University Press, Apple and others), displayed from your own Mac;
  none of it is included here (see
  [Dictionary content and copyright](#dictionary-content-and-copyright)).
- Interface: [Textual](https://textual.textualize.io).

## License

The code is MIT (`LICENSE`), © 2026 Guilherme D. Garcia. Dictionary content
belongs to its publishers and is not part of this project.
