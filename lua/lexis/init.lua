-- Lexis for Neovim: the macOS dictionary entries for the word under the cursor, in a float.
-- The entries come from `lexis --json`, already laid out with highlight groups
-- (render.render_lines), so this file only draws them. See doc/lexis.txt.
local M = {}

M.config = {
  cmd = { "lexis" }, -- command that runs Lexis
  border = "rounded",
  width = 84, -- the window's widest; long lines wrap
  max_width = 0.9, -- fraction of the editor
  max_height = 0.85,
}

local ns = vim.api.nvim_create_namespace("lexis")

local function set_highlights()
  local links = {
    LexisDict = "Statement",
    LexisInfo = "Special",
    LexisHw = "Title",
    LexisL = "Title",
    LexisInf = "Title",
    LexisPh = "Special",
    LexisPos = "Type",
    LexisPs = "Type",
    LexisSn = "Number",
    LexisEx = "@markup.italic",
    LexisWork = "@markup.italic",
    LexisGg = "Comment",
    LexisSy = "Comment",
    LexisLg = "Comment",
    LexisReg = "Comment",
    LexisLbl = "Comment",
    LexisGe = "Comment",
    LexisInd = "Comment",
    LexisAuthor = "Comment",
    LexisEtym = "Comment",
    LexisGlue = "Comment",
    LexisSyn = "String",
    LexisTr = "String",
    LexisTrans = "Function",
    LexisAnt = "WarningMsg",
    LexisLabelBlock = "Title",
  }
  for group, target in pairs(links) do
    vim.api.nvim_set_hl(0, group, { link = target, default = true })
  end
end

function M.setup(opts)
  M.config = vim.tbl_deep_extend("force", M.config, opts or {})
  set_highlights()
end

-- Spell checking in one language ('spell' on, a single 'spelllang' entry) restricts
-- the first search to it. A list like en,fr,it,pt says nothing.
local function guessed_lang()
  if not vim.wo.spell then
    return nil
  end
  local langs = {}
  for _, entry in ipairs(vim.opt_local.spelllang:get()) do
    local code = entry:sub(1, 2):lower()
    if code:match("^%a%a$") and not vim.tbl_contains(langs, code) then
      table.insert(langs, code)
    end
  end
  return #langs == 1 and langs[1] or nil
end

-- The word under the cursor, without French/Italian elision (l'eau) or hyphenated
-- clitics (levantou-se).
local function current_word()
  local word = vim.fn.expand("<cword>")
  word = vim.fn.substitute(word, [[\v^\a{1,3}['’]\ze\a]], "", "")
  word = vim.fn.substitute(word, [[\v\a\zs-.*$]], "", "")
  return word
end

local function run(word, args, on_done)
  local cmd = vim.deepcopy(M.config.cmd)
  table.insert(cmd, "--json")
  vim.list_extend(cmd, args)
  table.insert(cmd, word)
  local ok, err = pcall(vim.system, cmd, { text = true }, function(res)
    vim.schedule(function()
      if res.code ~= 0 then
        local msg = vim.trim(res.stderr or "")
        vim.notify("lexis failed: " .. (msg ~= "" and msg or ("exit " .. res.code)), vim.log.levels.ERROR)
        return
      end
      local decoded, data = pcall(vim.json.decode, res.stdout)
      if not decoded then
        vim.notify("lexis: unreadable output", vim.log.levels.ERROR)
        return
      end
      on_done(data)
    end)
  end)
  if not ok then
    vim.notify("lexis: cannot run " .. M.config.cmd[1] .. " (" .. tostring(err) .. ")", vim.log.levels.ERROR)
  end
end

-- Search with `args`; with `fallback`, an empty result is retried on every dictionary.
local function search(word, args, fallback, on_found, on_missing)
  run(word, args, function(data)
    if data.found then
      on_found(data)
    elseif fallback then
      run(word, {}, function(all)
        if all.found then
          on_found(all)
        else
          on_missing()
        end
      end)
    else
      on_missing()
    end
  end)
end

-- Lines, highlight spans {line, start, end, group} and, per entry, its first line.
-- Older Lexis versions have no `lines`: the plain text, one line per entry.
local function layout(data)
  local lines, spans, entries, headers = {}, {}, {}, {}
  local function add(text, group)
    table.insert(lines, text)
    if group and #text > 0 then
      table.insert(spans, { #lines - 1, 0, #text, group })
    end
  end

  local heads = {}
  for _, e in ipairs(data.entries) do
    if vim.fn.tolower(e.headword) ~= vim.fn.tolower(data.query) and not vim.tbl_contains(heads, e.headword) then
      table.insert(heads, e.headword)
    end
  end
  if #heads == #data.entries then -- no entry is the word itself: say what was found
    add(data.query .. " → " .. table.concat(heads, ", "), "LexisInfo")
  end

  local last
  for _, e in ipairs(data.entries) do
    if e.dictionary ~= last then
      if #lines > 0 then
        add("")
      end
      add("▎" .. e.dictionary, "LexisDict")
      table.insert(headers, #lines)
      last = e.dictionary
    else
      add("")
    end
    table.insert(entries, { first = #lines + 1, entry = e })
    for _, l in ipairs(e.lines or { { text = e.text, hl = {} } }) do
      table.insert(lines, l.text)
      for _, h in ipairs(l.hl) do
        table.insert(spans, { #lines - 1, h[1], h[2], h[3] })
      end
    end
  end
  return lines, spans, entries, headers
end

-- The entry the cursor is in (entries are in buffer order).
local function entry_at(entries, lnum)
  local found
  for _, item in ipairs(entries) do
    if item.first <= lnum then
      found = item.entry
    end
  end
  return found
end

-- Fill `buf` with `data`, size `win` to it (creating it if nil); returns win, entries, headers.
local function draw(buf, win, data)
  local cfg = M.config
  local lines, spans, entries, headers = layout(data)
  vim.bo[buf].modifiable = true
  vim.api.nvim_buf_set_lines(buf, 0, -1, false, lines)
  vim.api.nvim_buf_clear_namespace(buf, ns, 0, -1)
  for _, sp in ipairs(spans) do
    if sp[3] > sp[2] then
      pcall(vim.api.nvim_buf_set_extmark, buf, ns, sp[1], sp[2], { end_col = sp[3], hl_group = sp[4] })
    end
  end
  vim.bo[buf].modifiable = false

  local widest = 0
  for _, l in ipairs(lines) do
    widest = math.max(widest, vim.fn.strdisplaywidth(l))
  end
  local w = math.min(widest + 1, cfg.width, math.floor(vim.o.columns * cfg.max_width) - 2)
  local max_h = math.floor((vim.o.lines - vim.o.cmdheight) * cfg.max_height) - 2
  local opts = {
    relative = "editor",
    width = w,
    height = max_h,
    row = 0,
    col = math.floor((vim.o.columns - w) / 2),
    border = cfg.border,
    title = " " .. data.query .. " ",
    title_pos = "center",
  }
  if win then
    vim.api.nvim_win_set_config(win, opts)
  else
    opts.style = "minimal"
    win = vim.api.nvim_open_win(buf, true, opts)
    vim.wo[win].wrap = true
    vim.wo[win].linebreak = true
    vim.wo[win].breakindent = true
    vim.wo[win].breakindentopt = "shift:2"
    vim.wo[win].cursorline = false
  end
  -- Height after wrapping, then centre.
  local h = math.min(vim.api.nvim_win_text_height(win, {}).all, max_h)
  opts.height = h
  opts.row = math.floor((vim.o.lines - h) / 2) - 1
  vim.api.nvim_win_set_config(win, opts)
  vim.api.nvim_win_set_cursor(win, { entries[1] and entries[1].first or 1, 0 })
  vim.api.nvim_win_call(win, function()
    vim.fn.winrestview({ topline = 1 })
  end)
  return win, entries, headers
end

local function open(data)
  local buf = vim.api.nvim_create_buf(false, true)
  vim.bo[buf].bufhidden = "wipe"
  vim.bo[buf].filetype = "lexis"
  local win, entries, headers = draw(buf, nil, data)
  local history = {}
  local closing = false

  local function close()
    closing = true
    if vim.api.nvim_win_is_valid(win) then
      vim.api.nvim_win_close(win, true)
    end
  end
  local function show(new)
    data = new
    win, entries, headers = draw(buf, win, data)
  end
  -- Jump to the next/previous dictionary.
  local function jump(delta)
    return function()
      local lnum = vim.api.nvim_win_get_cursor(win)[1]
      local target
      if delta > 0 then
        for _, h in ipairs(headers) do
          if h > lnum then
            target = h
            break
          end
        end
        target = target or headers[1]
      else
        for i = #headers, 1, -1 do
          if headers[i] < lnum then
            target = headers[i]
            break
          end
        end
        target = target or headers[#headers]
      end
      if target then
        vim.api.nvim_win_set_cursor(win, { target, 0 })
        vim.cmd("normal! zt")
      end
    end
  end
  -- d: the word under the cursor, in the language of the entry it is in (a
  -- bilingual or unknown dictionary: that dictionary alone); Ctrl-o goes back.
  local function define()
    local word = current_word()
    if word == "" or not word:find("%a") then
      return
    end
    local e = entry_at(entries, vim.api.nvim_win_get_cursor(win)[1])
    local args = {}
    if e and e.languages and #e.languages == 1 then
      args = { "--lang", e.languages[1] }
    elseif e then
      args = { "--dict", e.id }
    end
    search(word, args, false, function(new)
      local cursor = vim.api.nvim_win_get_cursor(win)
      table.insert(history, { data = data, cursor = cursor })
      show(new)
    end, function()
      vim.notify("lexis: no entry for '" .. word .. "'", vim.log.levels.WARN)
    end)
  end
  local function back()
    local prev = table.remove(history)
    if prev then
      show(prev.data)
      pcall(vim.api.nvim_win_set_cursor, win, prev.cursor)
    end
  end
  -- C: conjugate the word under the cursor with the Conjugo plugin, if installed.
  local function conjugate()
    local has, conjugo = pcall(require, "conjugo")
    if not has then
      vim.notify("lexis: C needs the Conjugo plugin (github.com/guilhermegarcia/conj)", vim.log.levels.WARN)
      return
    end
    local word = current_word()
    local e = entry_at(entries, vim.api.nvim_win_get_cursor(win)[1])
    local lang = e and e.languages and #e.languages == 1 and e.languages[1] or nil
    close()
    conjugo.lookup({ word = word, lang = lang })
  end

  local map = function(key, fn, desc)
    vim.keymap.set("n", key, fn, { buffer = buf, nowait = true, desc = desc })
  end
  map("q", close, "Close Lexis")
  map("<Esc>", close, "Close Lexis")
  map("n", jump(1), "Next dictionary")
  map("p", jump(-1), "Previous dictionary")
  map("d", define, "Define the word under the cursor")
  map("<C-o>", back, "Back to the previous entry")
  map("C", conjugate, "Conjugate the word under the cursor (Conjugo)")
  vim.api.nvim_create_autocmd("WinLeave", {
    buffer = buf,
    callback = function()
      -- Notifications and the async lookup of `d` must not close it; leaving it does.
      vim.schedule(function()
        if not closing and vim.api.nvim_win_is_valid(win) and vim.api.nvim_get_current_win() ~= win then
          local cur = vim.api.nvim_win_get_config(vim.api.nvim_get_current_win())
          if cur.relative == "" then
            close()
          end
        end
      end)
    end,
  })
  return buf, win
end

--- Look up a word (default: the word under the cursor) and show its entries.
--- opts.lang (or b:lexis_lang): only dictionaries in that language. Otherwise the
--- spell-check language first, then every enabled dictionary if it has nothing.
--- opts.on_open(buf, win): called after the float opens (used by tests).
function M.lookup(opts)
  opts = opts or {}
  if vim.tbl_isempty(vim.api.nvim_get_hl(0, { name = "LexisDict" })) then
    set_highlights()
  end
  local word = opts.word or current_word()
  if word == "" or not word:find("%a") then
    vim.notify("lexis: no word under the cursor", vim.log.levels.WARN)
    return
  end
  local explicit = opts.lang or vim.b.lexis_lang
  local lang = explicit or guessed_lang()
  local args = lang and { "--lang", lang } or {}
  search(word, args, lang ~= nil and explicit == nil, function(data)
    local buf, win = open(data)
    if opts.on_open then
      opts.on_open(buf, win)
    end
  end, function()
    local where = explicit and (" (" .. explicit .. ")") or ""
    vim.notify("lexis: no entry for '" .. word .. "'" .. where, vim.log.levels.WARN)
  end)
end

return M
