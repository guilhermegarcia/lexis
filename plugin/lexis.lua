-- Lexis: :Lexis [lang] shows the dictionary entries for the word under the cursor.
if vim.g.loaded_lexis then
  return
end
vim.g.loaded_lexis = true

vim.api.nvim_create_user_command("Lexis", function(args)
  require("lexis").lookup({ lang = args.fargs[1] })
end, {
  nargs = "?",
  complete = function()
    return { "en", "fr", "it", "es", "pt", "de", "ru" }
  end,
  desc = "Lexis: look up the word under the cursor in the macOS dictionaries",
})
