# lexis: notes for Claude

**Lexis** (command `lexis`, package/repo `lexis`), by Guilherme D. Garcia: a terminal
front end (Textual TUI plus `-p` plain and `-j` JSON CLI) for the dictionaries enabled in
macOS Dictionary.app. The display name and author live in `lexis/__init__.py` (`NAME`,
`AUTHOR`); the README credits Claude Code. Sister project: Conjugo (`~/Repos/conj`),
whose keys, layout and repo style Lexis copies on purpose. When conj's TUI conventions
change, mirror them here.

`docs/screenshot.png` (demo entry "lexis") and `docs/help.png` (help page) are CleanShot
captures the user takes of `scripts/screenshots.py [lexis]`, which runs the TUI on demo
dictionaries (never real ones). Ask for new ones after visible UI changes. Not Textual's
SVG export: on GitHub it loses its web font and pane borders show as dashes.
The app names the terminal window itself (`_set_window_title`, OSC 2; again after `C`
returns from conj), so captures show "Lexis", not the command.

## Versions

- The one source is `version` in `pyproject.toml`; `__version__` reads it from the
  installed package (`importlib.metadata`). Bump with `uv version --bump minor` (new
  features) or `--bump patch` (fixes only) when pushing a batch of changes, commit,
  then tag `vX.Y.Z` and `git push --tags`. Same scheme in conj.

## Commands

- `uv run pytest -q`: tests. Rendering tests use hand-written XHTML; the
  DictionaryServices and JSON tests run on macOS only.
- `uv run lexis -p <word>`: the quickest way to check output by eye.
- `uv run python scripts/screenshots.py [lexis]`: the TUI on demo dictionaries, for `docs/*.png`.
- `uv tool install --reinstall .`: refresh the global `lexis` after changes.
- `lexis --json` (`cli.print_json`) is the contract for editor plugins: keys `found`,
  `query`, `entries[{dictionary, short_name, id, languages, headword, text, html, lines}]`.
  Keep them stable. `lines` (`render.render_lines`) is the entry laid out by the same
  renderer as the TUI, with `GROUPS` (class -> `Lexis<Class>` highlight group) in place
  of `STYLES`: `[{text, hl: [[byte_start, byte_end, group]]}]`. Byte columns, because
  Neovim extmarks take them. A span's group is its innermost non-glue group.

## Decisions (don't relitigate without reason)

- **No dictionary content in the repo, ever, including screenshots, README examples and
  notes.** The user explicitly wants no copyright issues. Entries are read at run time
  from the user's own system dictionaries. Test fixtures are hand-written fake entries
  ("blorp"). `scripts/screenshots.py` runs the real TUI on `DemoDictionary` objects with
  entries written in that script; never screenshot a real dictionary. Before publishing,
  grep the repo (and `git log -p`) for real entry text. Dictionary *names* and
  identifiers are fine (nominative use). The README's "Dictionary content and copyright"
  section states the position; keep it accurate.
- **Private API.** `dcs.py` dlopens
  `/System/Library/Frameworks/CoreServices.framework/Frameworks/DictionaryServices.framework/DictionaryServices`.
  Its symbols live in the dyld shared cache, so `nm` shows nothing, but ctypes finds them.
  Used: `DCSGetActiveDictionaries` (enabled dictionaries in the user's order; the
  network-backed Wikipedia is not in it), `DCSDictionaryGet{Name,ShortName,Identifier}`,
  `DCSCopyRecordsForSearchString(dict, CFString, NULL, NULL)`, `DCSRecordGetHeadword`,
  `DCSRecordCopyData(rec, version)` (0–2 XHTML, 3 plain text). The public
  `DCSCopyTextDefinition` is the `-p` fallback; its range argument is a `CFRange` struct
  passed by value (a ctypes Structure, not an array).
- **CF ownership:** `Copy*`/`Create*` results are released (`_take_str`, `CFRelease`);
  `Get*` results are borrowed. Dictionaries are `CFRetain`ed because they outlive the
  borrowed array. Getting this wrong leaks or double-frees.
- The dictionary bundles are MobileAssets under
  `/System/Library/AssetsV2/com_apple_MobileAsset_DictionaryServices_dictionary3macOS/`
  (`Body.data` is a compressed private format). Use the API, not the files.
- Active list prefs: `defaults read com.apple.DictionaryServices DCSActiveDictionaries`.

## Rendering (`render.py`)

- Layout comes from the bundles' `DefaultStyle.css` convention: classes matching
  `x_x[dho]<N>` (and `…sub`) are `display:block`. Each starts a new line, indented by the
  number of block ancestors. The first sub-sense after a sense number (`t_first` without
  `hasSn`) stays inline, as in Dictionary.app.
- Semantic classes map to styles in `STYLES` (`hw`, `ph`, `pos`, `sn`, `df`, `ex`, `syn`,
  `trans`…). `gp` spans are punctuation glue: dim unless another class matched.
- ElementTree puts the text after a child in `child.tail`, which belongs to the *parent*:
  it gets the parent's style.
- Adjacent spans often both carry a separating space; `_Builder.ends_space` collapses
  them. Don't call `Text.plain` per append: quadratic on long entries ("run" is ~100 KB).
- XHTML that won't parse falls back on the plain-text version.

## TUI (`tui/app.py`)

- Copied from conj's `tui/app.py`: same bindings, `check_action` guard (while the search
  Input has focus only `TYPING_ACTIONS` fire, so letters stay typeable), `gg`/`yy` chords
  by hand (`_second_of`, 0.8 s), `QuitScreen`, the Ctrl-p menu (`tui/menu.py`), `catppuccin-mocha`.
- **Ctrl-p is a plain menu (user's call, 2026-12-08):** no searchable command palette
  (`ENABLE_COMMAND_PALETTE = False`). `tui/menu.py` is copied as is from biblio and shared
  with conj and lexis (keep the three in step): `MenuScreen` (j/k, Enter, Esc; 64 columns,
  each item's key flush right) with Theme, Sidebar, Help, Quit; `ThemeScreen` previews the
  highlighted theme, Enter keeps it, Esc restores it. `check_action` lets nothing but
  `hard_quit` through while `QuitScreen` or one of `MENU_SCREENS` is up.
- **Deliberate difference from conj:** Enter / Esc / `lexis WORD` focus the dictionary list
  (`_focus_list`), not the entry: users switch dictionaries more than they scroll one entry
  (user's call, 2026-11-27). The footer shows `^h/^l` and `j/k` (one entry per pair via
  `key_display`). Textual hides printable bindings from the footer while the Input has focus.
- Footer: `Footer(compact=True, show_command_palette=False)`; `^p Menu` in the footer and
  first on the help page (highlighted); `q` and `H` only on the help page (as in conj). Same as conj, whose longer key list must fit 80 columns.
- The sidebar lists only dictionaries with hits; `_show_hits` keeps the same dictionary
  selected across lookups. Lookups run in a thread worker (`exclusive=True`), debounced.
- Test headlessly with `App.run_test()` + Pilot. Stub `app._to_clipboard` in tests, or
  `yy` overwrites the real clipboard.

## Entry cursor (`tui/buffer.py`, `tui/entry.py`)

- `Buffer` is pure (no Textual) and unit-tested: the entry `Text` is wrapped to the
  pane width; the cursor is an **offset into the unwrapped plain text**, so a re-wrap
  never moves it and yanks copy original text. `starts[row]` maps screen lines to offsets
  (found by searching the plain text, since wrapping drops spaces at breaks).
- Motions are targets: `Buffer.target(motion, count, char)`; moving goes there, and `y`
  yanks `span()` from the cursor to there with vim's INCLUSIVE / LINEWISE sets, so every
  motion composes with `y`. "Line" is the logical line (0 ^ _ $ f t yy), except j/k,
  which move by screen line (gj/gk). `w` with no next word goes to the end (vim; makes
  `yw` on the last word work). A failed f/t yanks nothing.
- `EntryView.on_key` runs before the widget's bindings: after f/F/t/T it consumes the next
  key as the character to find (so "fw" doesn't also fire w).
- No vim counts in the entry (user's call, 2026-12-03): keep the motions basic. Digits
  do nothing but `0` (line start). Jumping to sense numbers was tried and dropped:
  dictionaries number senses differently (1, A, A.1, a). `Buffer`'s `count` arguments
  remain but the entry passes 1.
- Token scans must start at a whitespace boundary (`_scan_from`): a regex started inside
  a word splits it ("blorp" from offset 1 is "lorp").
- `EntryView` keys are widget bindings (they beat the app's j/k/y/g/G while the entry has
  focus) dispatched to `action_key`, with a tiny operator state (`y`, `yi`, `g`). Its
  shown bindings (j/k Move, d Define, yy Yank) make the footer context-aware; with C it is
  66 of 80 columns, so check the width before adding one.
- Cursor/selection colors come from theme variables (`block-cursor-*`,
  `screen-selection-*`) blended onto the background (`_color`): rich's `reverse` is lost
  when Textual converts rich Text, and theme values may be `transparent` or have alpha.
- `has_focus` is not yet updated inside `on_focus`/`on_blur`: pass `focused=` to `_redraw`.
- Pane keys: `Ctrl-h`/`Ctrl-l` (user's choice, mirroring Neovim splits; conj has them too).
  Textual parses `\x08` (Ctrl-h) as `backspace`, so the binding is `ctrl+h,backspace`.
  Outside the entry, plain `h` still focuses the list, but plain `l` does nothing:
  only `Ctrl-l` enters the entry (user's call, 2026-11-29).

- `d` (free: the entry is read-only, no delete operator; `gd`, vim's "go to definition",
  is an alias; user's call, 2026-12-03) calls
  `app.go_to_definition`: `search.lookup` on `search.same_language` (monolingual: the
  monolingual dictionaries of that language; bilingual or unknown: that dictionary
  alone, which has both directions; user's call, 2026-12-03), in
  the "lookup" worker group. A hit pushes `_snapshot()` (query, hits, dictionary, cursor
  offset) on `_history`; `Ctrl-o` pops it. A new search clears the history. The search
  box is set under `box.prevent(Input.Changed)`, or the debounce would search every
  dictionary and undo the language restriction.

- **Footer:** `tui/footer.py` (`KeyFooter`, same file in all the sibling apps) replaces Textual's
  `Footer`, which keeps every key it ever showed: a leak at each `refresh_bindings` or focus change (tested). It also empties a Textual cache that keeps
  the drawn lines of the last 1024 widgets, gone or not (30 MB in conj).
- **Memory:** Apple's `DCSRecordCopyData` loses about 1.2 KB per call in some dictionaries (the Multidictionnaire),
  though we release what it returns, with or without an autorelease pool. Too little to matter for searches typed by
  hand. Measure with the physical footprint: RSS also counts the mapped dictionary files, and always climbs.
- **Memory mode:** `tui/lean.py` (same file in all the sibling apps; user, 2026-12-25): the TUI starts itself
  again, once, with `MallocSpaceEfficient=1`, which macOS's malloc reads only as a program starts. After some use
  it takes 55 MB, not 91, for about 25 ms at start. Hence no heavy import at the top of `cli.py`, and a lazy
  `__version__` (`__init__.py`); both tested. Apple's dictionary code leaves many gaps: it gains the most here.
- **Non-Latin keyboard layouts** (`tui/layout.py`, same file in both apps): `App.on_event`
  sees every key first; outside an Input it rewrites a non-Latin letter to the Latin key
  at the same position. Like vim's langmap. Layouts disagree (й is q on ЙЦУКЕН, j on
  the user's Russian – Phonetic), so on macOS `table()` asks Carbon (TIS enabled sources
  + UCKeyTranslate) what each US key produces on each enabled layout, keeping only
  non-Latin letters (accented Latin is never remapped); "." -> "/" only for a layout
  that puts "." on the "/" key (Russian – PC). Fallback: ЙЦУКЕН. Tests pin `table`. A focused widget with `raw_keys` True is left
  alone (Lexis's f/t waiting for its character). Pilot tests need a pause after a focus
  change, or the next key is still typed into the search box.

## Conjugo link (`link.py`)

- Separate `uv tool` envs, so no imports: `C` runs `conj -j [lang | --prefer lang] WORD`
  in a thread worker (~0.1 s), then `App.suspend()` + `conj LANG WORD` (the form, so conj
  highlights it). The test driver can't suspend: tests replace `app.suspend` with
  `contextlib.nullcontext` and stub `link.verb` / `link.run_conj`.
- Language hint from `dcs.languages_of(identifier)` (identifiers are stable; display
  names are localized): monolingual dictionaries restrict conj's search, bilingual ones
  only `--prefer` the foreign language. French *chat* in the Multidictionnaire is "Not a
  verb.", in the French–English dictionary it finds English *chat*.
- `CONJ_FROM_LEXIS` / `LEXIS_FROM_CONJ` = "lang:lemma": going back to the verb you came
  from exits instead of nesting a third app. conj's side is `conj/link.py` (key `D`,
  runs `lexis --lang LANG LEMMA`). `--lang` never falls back on other languages (comer
  would match the English noun in a German–English dictionary): with no dictionary in
  that language, `-p`/`-l` exit with `missing_language_message` and the TUI shows it as
  its `notice` (user's call, 2026-11-27).
- `C` is hidden (check_action False) when `conj` isn't on PATH.
- Pronominal fallback (`search.base_forms`): Apple's dictionaries resolve inflected
  forms (parlerions → parler) but not "se lever"/"levantarse"; those are retried as the
  base verb, only when the query itself finds nothing.
- Completion fallback (`search.completions`, after `base_forms`): Dictionary.app shows
  each dictionary's first headword starting with the query; exact lookup
  (`SEARCH_EXACT`) doesn't. On a miss, every dictionary's `completions` (method
  `SEARCH_PREFIX`, headwords only) gives its own headword ("invec": invected in
  English, invecchiare in Italian), each then looked up exactly in its own dictionary.
  Typos: up to `MAX_TRIM` final characters dropped, one level for all dictionaries at
  once, never below `MIN_PREFIX`. When headwords differ, the sidebar shows each one
  (`_found`) and `-p` lists them all.

## Known rough edges

- Some labels lose a space (a label span followed directly by text); bilingual sense
  numbers sit on their own line; wrapped lines lose their hanging indent.
- `base_forms` is naive ("universe" → "univer"); harmless because it only runs on misses.
- Ideas: headword suggestions while typing.

## Neovim plugin (`plugin/lexis.lua`, `lua/lexis/init.lua`, `doc/lexis.txt`)

- Copied in shape from conj's plugin (same config keys, float, `vim.system` on the
  JSON, `on_open` hook for tests). It draws `lines` only: no XHTML parsing in Lua.
- `:Lexis [lang]`: explicit lang (or `b:lexis_lang`) restricts with `--lang`; with
  none, the single spell-check language is tried first, then all dictionaries.
- Float keys: `n`/`p` dictionaries, `d` define (entry's single language -> `--lang`,
  else `--dict <id>`), `Ctrl-o` back (history stack in `open`), `C` closes and calls
  `require("conjugo").lookup` with the entry's language. Close on leaving the window,
  scheduled, so the async `d` lookup and notifications don't close it.
- Test headlessly: `nvim --headless --clean -l script.lua` with the repo on 'rtp' and
  `lookup({ lang = "pt", on_open = ... })`. Skip 'spell' with --clean (no pt spell file;
  it prompts to download).

## Environment

- Python only via uv (`uv run`, `uv add`), never pip.
- The user's shell prints a harmless `_uv_dropbox_guard: command not found`; filter it out.
- `ls`/`rm` are aliased in the user's zsh: use `command ls` / `command rm`.

## Releases (user's call, 2026-12-08)

- On PyPI as `lexis-tui` (the name `lexis` is taken); the module and command stay `lexis`, and
  `version("lexis-tui")` in `__init__.py` must match the distribution name.
- `.github/workflows/publish.yml` publishes through PyPI trusted publishing (no token;
  environment `pypi`), as in biblio and conj: `uv version --bump patch`, commit, push, then
  `git tag vX.Y.Z && git push origin vX.Y.Z`. Never tag without the user's go-ahead.
- CI (`tests.yml`) runs on macOS only (DictionaryServices); tests needing an enabled
  dictionary skip themselves on runners without one. README images use absolute
  raw.githubusercontent.com URLs so PyPI shows them.
