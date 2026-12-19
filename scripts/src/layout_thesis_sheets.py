"""Lay out opt-in reading plates in the staged DOCX, preserving figure anchors."""
from copy import deepcopy
from pathlib import Path
import sys

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.oxml.ns import qn
from docx.shared import Cm


def layout(source: Path, destination: Path):
    doc = Document(str(source))
    # noinspection PyProtectedMember
    portrait = deepcopy(doc.sections[-1]._sectPr)
    wide = deepcopy(portrait)
    wide.orientation = WD_ORIENT.LANDSCAPE
    wide.page_width, wide.page_height = Cm(42), Cm(29.7)
    wide.left_margin = wide.right_margin = Cm(2.5)
    wide.top_margin = wide.bottom_margin = Cm(2)
    # Only the actual cover uses the special first-page header and footer.
    wide.titlePg_val = False
    active = False
    first_section = True
    plates = 0
    for paragraph in doc.paragraphs:
        # noinspection PyProtectedMember
        node = paragraph._p
        marker = node.style
        if marker in ('ThesisPlateBegin', 'ThesisPlateEnd'):
            if (marker == 'ThesisPlateBegin') == active:
                raise ValueError('Unbalanced thesis reading plate')
            props = deepcopy(wide if active else portrait)
            if not first_section:
                props.titlePg_val = False
            # Place the section end on the preceding paragraph when possible.
            # A dedicated boundary is necessary after a table.
            previous = node.getprevious()
            if previous is not None and previous.tag == qn('w:p'):
                previous.get_or_add_pPr().append(props)
                node.getparent().remove(node)
            else:
                node.get_or_add_pPr().append(props)
            active = not active
            first_section = False
            plates += int(active)
        elif active:
            for inline in node.xpath('.//wp:inline'):
                extent = inline.extent
                ratio = min(Cm(32) / extent.cx, Cm(17.8) / extent.cy)
                cx, cy = round(extent.cx * ratio), round(extent.cy * ratio)
                extent.cx, extent.cy = cx, cy
                for transform in inline.xpath('.//pic:spPr/a:xfrm/a:ext'):
                    transform.set('cx', str(cx))
                    transform.set('cy', str(cy))
    if active:
        raise ValueError('Unclosed thesis reading plate')
    if plates:
        doc.sections[-1].different_first_page_header_footer = False
    doc.save(str(destination))
    return plates


if __name__ == '__main__':
    print(f'Laid out {layout(Path(sys.argv[1]), Path(sys.argv[2]))} reading plates.')
