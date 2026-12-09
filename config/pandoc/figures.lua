-- Number actual Pandoc figures and provide a navigable list, not orphan captions.
function Pandoc(doc)
  local entries = pandoc.List()
  local number = 0
  doc = doc:walk({Figure = function(fig)
    number = number + 1
    local caption = pandoc.utils.stringify(fig.caption.long)
    if caption == '' then caption = 'Imagen' end
    if fig.identifier == '' then fig.identifier = 'thesis-figure-' .. number end
    local prefix = pandoc.Str('Figura ' .. number .. '.')
    local first = fig.caption.long[1]
    if first and (first.t == 'Plain' or first.t == 'Para') then
      first.content:insert(1, pandoc.Space())
      first.content:insert(1, pandoc.Strong({prefix}))
    else
      fig.caption.long:insert(1, pandoc.Plain({pandoc.Strong({prefix})}))
    end
    entries:insert(pandoc.Plain({pandoc.Link('Figura ' .. number .. '. ' .. caption, '#' .. fig.identifier)}))
    -- Pandoc 3.1's DOCX writer does not export Figure identifiers as bookmarks.
    -- A surrounding Div does; move the identifier to that Div.
    local id = fig.identifier
    fig.identifier = ''
    return pandoc.Div({fig}, pandoc.Attr(id))
  end})
  if #entries == 0 then return doc end
  local blocks = pandoc.List()
  for _, block in ipairs(doc.blocks) do
    blocks:insert(block)
    if block.t == 'Div' and block.identifier == 'thesis-contents' then
      blocks:insert(pandoc.Div({pandoc.Para('Índice de figuras')}, pandoc.Attr('', {}, {['custom-style']='TOC Heading'})))
      for _, entry in ipairs(entries) do
        blocks:insert(pandoc.Div({pandoc.Para(entry.content)}, pandoc.Attr('', {}, {['custom-style']='Thesis Figure List'})))
      end
    end
  end
  doc.blocks = blocks
  return doc
end
