-- thesis.lua — pandoc filter for .docx output
--
-- 1) IMAGES: no image may exceed the text width or the maximum height set
--    below (so it fits on the page together with its caption). Small images
--    are not enlarged. If you write {width=60%} in the Markdown it is
--    respected, but the image is still shrunk if it would be too tall. If you
--    set height=... the filter leaves that image alone (full manual control).
-- 2) FRONT MATTER: replace the explicit contents marker with a Word TOC field.

-- ===== CONFIG (must match the margins in reference.docx) =====
local TEXT_W_CM = 15.0   -- A4 21 cm - 3.5 cm left - 2.5 cm right
local MAX_H_CM  = 19.0   -- maximum image height (leaves room for the caption)
local DEFAULT_DPI = 96   -- pandoc assumes 96 if the image declares no resolution
-- ===========================================================================

local TEXT_W = TEXT_W_CM / 2.54 * 72   -- in points
local MAX_H  = MAX_H_CM  / 2.54 * 72

-- ---------- reading image dimensions (PNG, JPEG, GIF) ----------
local function png_info(d)
  if #d < 24 then return nil end
  local w, h = string.unpack(">I4I4", d, 17)
  local dpi
  local p = d:find("pHYs", 1, true)
  if p and #d >= p + 12 then
    local ppu, _, unit = string.unpack(">I4I4B", d, p + 4)
    if unit == 1 and ppu > 0 then dpi = ppu * 0.0254 end
  end
  return w, h, dpi
end

local function jpeg_info(d)
  local pos, dpi = 3, nil
  while pos < #d do
    if d:byte(pos) ~= 0xFF then pos = pos + 1
    else
      local m = d:byte(pos + 1)
      if m == nil then return nil end
      if m == 0xFF then
        pos = pos + 1
      elseif m == 0xD8 or m == 0x01 or (m >= 0xD0 and m <= 0xD7) then
        pos = pos + 2
      else
        local len = string.unpack(">I2", d, pos + 2)
        if m == 0xE0 and d:sub(pos + 4, pos + 8) == "JFIF\0" then
          local units, xd = string.unpack(">BI2", d, pos + 11)
          if xd > 0 then
            if units == 1 then dpi = xd elseif units == 2 then dpi = xd * 2.54 end
          end
        end
        if m >= 0xC0 and m <= 0xCF and m ~= 0xC4 and m ~= 0xC8 and m ~= 0xCC then
          local h, w = string.unpack(">I2I2", d, pos + 5)
          return w, h, dpi
        end
        pos = pos + 2 + len
      end
    end
  end
  return nil
end

local function gif_info(d)
  if #d < 10 then return nil end
  local w, h = string.unpack("<I2I2", d, 7)
  return w, h, nil
end

local function image_info(d)
  if d:sub(1, 8) == "\137PNG\r\n\26\n" then return png_info(d) end
  if d:sub(1, 2) == "\255\216" then return jpeg_info(d) end
  if d:sub(1, 3) == "GIF" then return gif_info(d) end
  return nil
end

-- ---------- converting pandoc units to points ----------
local function to_pt(s, dpi)
  local num, unit = s:match("^([%d%.]+)%s*(%%?%a*)$")
  num = tonumber(num)
  if not num then return nil end
  if unit == "%" then return num / 100 * TEXT_W
  elseif unit == "cm" then return num / 2.54 * 72
  elseif unit == "mm" then return num / 25.4 * 72
  elseif unit == "in" then return num * 72
  elseif unit == "pt" then return num
  elseif unit == "px" or unit == "" then return num * 72 / dpi
  end
  return nil
end

-- Wide pipe-table source lines can give one column only a few millimetres.
-- Reserve half of the available width for an equal minimum share, retaining
-- the relative preferences of the original columns in the other half.
function Table(tbl)
  local n = #tbl.colspecs
  for _, spec in ipairs(tbl.colspecs) do
    if type(spec[2]) ~= 'number' then return nil end
  end
  local narrow = false
  for _, spec in ipairs(tbl.colspecs) do
    if spec[2] < 0.5 / n then narrow = true end
  end
  if not narrow then return nil end
  local specs = tbl.colspecs
  for i, spec in ipairs(specs) do
    specs[i] = {spec[1], 0.5 / n + 0.5 * spec[2]}
  end
  tbl.colspecs = specs
  return tbl
end

function Image(img)
  local is_diagram = img.src:match("^rendered_diagrams/") ~= nil
  if img.attributes.height and not is_diagram then return nil end
  if is_diagram then img.attributes.height = nil end
  local ok, _, data = pcall(pandoc.mediabag.fetch, img.src)
  if not ok or not data then return nil end
  local pw, ph, dpi = image_info(data)
  if not pw or pw == 0 then return nil end            -- SVG or another format: leave untouched
  dpi = dpi or DEFAULT_DPI

  local w
  if img.attributes.width then w = to_pt(img.attributes.width, dpi)
  elseif is_diagram then w = TEXT_W
  else w = pw * 72 / dpi end
  if not w then return nil end

  local h = w * ph / pw
  local scale = 1
  if w > TEXT_W then scale = TEXT_W / w end
  if h * scale > MAX_H then scale = MAX_H / h end
  if is_diagram and pw / ph > 2.7 then
    io.stderr:write("WARNING: wide Mermaid figure; inspect printed label size: " .. img.src .. "\n")
  end
  if scale < 1 or is_diagram then
    img.attributes.width = string.format("%.1fpt", w * scale)
    return img
  end
  return nil
end

-- Keep headings at document level for the contents field. Invisible markers
-- delimit only the plates selected by the author in the Markdown source.
function Div(div)
  if FORMAT ~= 'docx' or not div.classes:includes('figure-sheet') then return nil end
  local function marker(name)
    return pandoc.RawBlock('openxml', '<w:p><w:pPr><w:pStyle w:val="ThesisPlate' .. name .. '"/></w:pPr></w:p>')
  end
  div.content:insert(1, marker('Begin'))
  div.content:insert(marker('End'))
  return div.content
end

-- Explicit front matter in 00-portada.md, with a populated initial TOC.
-- Word can replace the cached entries with page-numbered entries on update.
local TOC_BEGIN = [[<w:r><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r><w:r><w:instrText xml:space="preserve"> TOC \o "1-3" \h \z \u </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r>]]
local TOC_END = [[<w:r><w:fldChar w:fldCharType="end"/></w:r>]]

local function styled(inlines, style)
  return pandoc.Div({pandoc.Para(inlines)}, pandoc.Attr('', {}, {['custom-style']=style}))
end

function Pandoc(doc)
  local entries = {}
  local counters = {0, 0, 0}
  for _, block in ipairs(doc.blocks) do
    if block.t == 'Header' and block.level <= 3 then
      local level = block.level
      local numbered = not block.classes:includes('unnumbered')
      if numbered then
        counters[level] = counters[level] + 1
        for i = level+1,3 do counters[i] = 0 end
      end
      if not block.classes:includes('unlisted') then
        local caption = pandoc.utils.stringify(block.content)
        if numbered then
          local nums = {}
          for i = 1,level do nums[i] = tostring(counters[i]) end
          caption = table.concat(nums, '.') .. '  ' .. caption
        end
        entries[#entries+1] = {level=level, inlines=pandoc.Inlines({pandoc.Link(caption, '#' .. block.identifier)})}
      end
    end
  end
  if #entries == 0 then
    entries[1] = {level=1, inlines=pandoc.Inlines({pandoc.Str('Actualizar el índice en el editor.')})}
  end
  entries[1].inlines:insert(1, pandoc.RawInline('openxml', TOC_BEGIN))
  entries[#entries].inlines:insert(pandoc.RawInline('openxml', TOC_END))
  local blocks = pandoc.List()
  for _, block in ipairs(doc.blocks) do
    if block.t == 'Div' and block.identifier == 'thesis-contents' then
      blocks:insert(styled('Índice general', 'TOC Heading'))
      for _, entry in ipairs(entries) do
        blocks:insert(styled(entry.inlines, 'toc ' .. entry.level))
      end
    else
      if block.t == 'Header' and block.level > 1 and block.classes:includes('page-start') then
        blocks:insert(pandoc.RawBlock('openxml', '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'))
      end
      blocks:insert(block)
    end
  end
  doc.blocks = blocks
  return doc
end
