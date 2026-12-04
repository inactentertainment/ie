"""Build public downloads from the current teleplays and site documents.

Run with python editorial/lives-we-inherit/build.py before publishing.
Requires reportlab, lxml and Liberation Mono fonts.
"""

from pathlib import Path
import re
import textwrap
from html import escape
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from lxml import html
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

root = Path(__file__).parent
site = root.parents[1] / 'productions/screenplays/the-lives-we-inherit'
output = site / 'downloads'
output.mkdir(exist_ok=True)
brand = 'InAct Entertainment LLC'
prefix = 'the-lives-we-inherit-'
font_dir = Path('/usr/share/fonts/truetype/liberation')
pdfmetrics.registerFont(TTFont('Script', str(font_dir / 'LiberationMono-Regular.ttf')))
pdfmetrics.registerFont(TTFont('ScriptBold', str(font_dir / 'LiberationMono-Bold.ttf')))

leading = 12.4
top = 725
bottom = 57
body_size = 12
width, height = letter
script_start = 108
cue = re.compile(r"[A-Z][A-Z .()0-9'’-]+")
scene = re.compile(r"^(?:INT\.|EXT\.|INT/EXT\.|EXT/INT\.) ")
ending = re.compile(r"^END OF EPISODE")
scripts = []

def wrap(text, cols):
    return textwrap.wrap(text, cols, break_long_words=False, break_on_hyphens=False) or ['']

def classify(block):
    lines = block.splitlines()
    first = lines[0]
    if len(lines) > 1 and cue.fullmatch(first) and len(first) < 35 and not first.startswith(('SUPER:', 'BLACK', 'HOLD', 'FADE', 'DISSOLVE', 'CUT')) and not scene.match(first):
        return 'dialogue', [(266, first, False)] + [(181, line, False) for line in wrap(' '.join(lines[1:]), 37)]
    if scene.match(first):
        return 'scene', [(script_start, line, True) for line in wrap(' '.join(lines), 64)]
    if first.endswith(' TO:') or first in {'FADE IN:', 'FADE OUT.', 'FADE TO BLACK.'}:
        return 'transition', [(max(script_start, 549 - len(first) * 7.2), first, False)]
    if ending.match(first):
        return 'end', [(script_start, line, True) for line in wrap(' '.join(lines), 64)]
    return 'action', [(script_start, line, False) for line in wrap(' '.join(lines), 64)]

for number in range(1, 7):
    source = (root / f'{number:02d}.fountain').read_text()
    front, text = source.split('\n\n', 1)
    title = next(line.split(' — ', 1)[1] for line in front.splitlines() if line.startswith('Episode:'))
    assert text.startswith('FADE IN:') and len(re.findall(r'(?m)^END OF EPISODE ', text)) == 1
    blocks = [classify(block) for block in text.strip().split('\n\n') if block.strip()]
    assert sum(kind == 'scene' for kind, _ in blocks) >= 10
    assert sum(kind == 'dialogue' for kind, _ in blocks) >= 20
    scripts.append((number, title, source, blocks))

def paginate(blocks):
    pages = []
    line_list = []
    baseline = top - 52
    for i, (kind, lines) in enumerate(blocks):
        needed = len(lines)
        if kind == 'scene' and i + 1 < len(blocks):
            needed += 1 + min(2, len(blocks[i + 1][1]))
        if baseline - (needed - 1) * leading < bottom and line_list:
            pages.append(line_list)
            baseline = top
            line_list = []
        for x, line, bold in lines:
            assert baseline >= bottom, (kind, line)
            assert x + pdfmetrics.stringWidth(line, 'ScriptBold' if bold else 'Script', body_size) <= 577, line
            line_list.append((x, baseline, line, bold))
            baseline -= leading
        baseline -= leading
    if line_list:
        pages.append(line_list)
    return pages

sections = [(number, title, paginate(blocks)) for number, title, _, blocks in scripts]
pdf = output / 'the-lives-we-inherit-season-one-scripts.pdf'
c = canvas.Canvas(str(pdf), pagesize=letter, pageCompression=1, invariant=1)
c.setTitle('The Lives We Inherit | Season One Teleplays')
c.setAuthor(brand)
c.setSubject('Six-episode limited series, season reading draft')
c.bookmarkPage('contents')
c.addOutlineEntry('Season contents', 'contents', 0)
ink = colors.HexColor('#171717')
quiet = colors.HexColor('#515151')

def titleline(x, y, font, size, txt, color=ink):
    c.setFillColor(color)
    c.setFont(font, size)
    c.drawString(x, y, txt)

titleline(72, 694, 'Helvetica-Bold', 10, 'INACT ENTERTAINMENT LLC', quiet)
titleline(72, 637, 'Helvetica-Bold', 36, 'The Lives We Inherit')
titleline(72, 605, 'Helvetica', 17, 'Season One Teleplays')
titleline(72, 552, 'Helvetica', 11, 'Season reading draft   /   December 2026', quiet)
c.setStrokeColor(colors.HexColor('#CBCBCB'))
c.line(72, 524, 540, 524)
pageno = 2
for order, (number, title, pages) in enumerate(sections):
    y = 488 - order * 33
    titleline(72, y, 'Helvetica', 10, f'{number:02d}', quiet)
    titleline(107, y, 'Helvetica-Bold', 13, title)
    c.setFont('Helvetica', 11)
    c.setFillColor(quiet)
    c.drawRightString(540, y, str(pageno))
    c.linkRect('', f'episode-{number}', (72, y - 8, 540, y + 17), relative=0, thickness=0)
    pageno += len(pages)

cover_notes = [
    'This package includes the expanded pilot and development teleplays',
    'for Episodes 2 through 6.',
    '',
    'Family dialogue, composite characters, and disputed events are',
    'dramatized. Episode 6 marks its future as imagined. The 1824 story',
    'and the later household echo establish a thematic connection.',
    '',
    'The scripts run from opening through ending. The proposed',
    'six-hour season length is open for a timed read and expansion.'
]
for i, line in enumerate(cover_notes):
    titleline(72, 248 - 15 * i, 'Helvetica', 11, line, quiet)
c.showPage()

for number, title, pages in sections:
    for local, lines in enumerate(pages, 1):
        c.setFillColor(ink)
        if local == 1:
            c.bookmarkPage(f'episode-{number}')
            c.addOutlineEntry(f'Episode {number:02d} - {title}', f'episode-{number}', 0)
            titleline(script_start, 731, 'Helvetica-Bold', 16, title)
            titleline(script_start, 710, 'Helvetica', 10, f'EPISODE {number:02d}', quiet)
        else:
            titleline(script_start, 755, 'Helvetica', 9, f'THE LIVES WE INHERIT   /   EPISODE {number:02d}', quiet)
        c.setFont('Script', 10)
        c.setFillColor(quiet)
        c.drawRightString(551, 755, str(local))
        for x, y, line, bold in lines:
            titleline(x, y, 'ScriptBold' if bold else 'Script', body_size, line)
        c.showPage()
c.save()


def write_pilot():
    _, title, pages = sections[0]
    path = output / f'{prefix}expanded-pilot.pdf'
    pdf = canvas.Canvas(str(path), pagesize=letter, pageCompression=1, invariant=1)
    pdf.setAuthor(brand)
    pdf.setTitle(f'The Lives We Inherit | {title}')
    pdf.setFont('Helvetica-Bold', 12)
    pdf.drawCentredString(306, 517, 'THE LIVES WE INHERIT')
    pdf.setFont('Helvetica-Bold', 23)
    pdf.drawCentredString(306, 450, title)
    pdf.setFont('Helvetica', 12)
    pdf.drawCentredString(306, 415, 'Episode 01 · Expanded pilot draft')
    pdf.setFont('Helvetica', 10)
    pdf.drawCentredString(306, 355, brand)
    pdf.drawCentredString(306, 338, 'December 2026')
    pdf.showPage()
    for number, lines in enumerate(pages, 1):
        pdf.setFont('Script', 10)
        pdf.drawRightString(553, 754, f'{number}.')
        for x, y, line, bold in lines:
            pdf.setFont('ScriptBold' if bold else 'Script', body_size)
            pdf.drawString(x, y, line)
        pdf.showPage()
    pdf.save()


def write_story_map():
    raw = (root / 'season-plan.txt').read_text().strip().split('\n\n')
    assert len(raw)==6
    plan_path = output / 'the-lives-we-inherit-six-hour-story-map.pdf'
    c = canvas.Canvas(str(plan_path), pagesize=letter, pageCompression=1, invariant=1)
    c.setTitle('The Lives We Inherit | Six-Hour Story Map')
    c.setAuthor(brand)
    subtle = colors.HexColor('#4b4b4b')
    rule = colors.HexColor('#d1d1d1')
    for i, episode in enumerate(raw,1):
        heading, *sequences = episode.splitlines()
        assert len(sequences)==6
        number,title = heading.split(' | ')
        c.bookmarkPage(f'episode-{i}')
        c.addOutlineEntry(title, f'episode-{i}',0)
        c.setFillColor(subtle)
        c.setFont('Helvetica-Bold',10)
        c.drawString(65,733,'THE LIVES WE INHERIT')
        c.setFont('Helvetica',10)
        c.drawRightString(547,733,'SIX-HOUR STORY MAP')
        c.setFillColor(colors.black)
        c.setFont('Helvetica-Bold',23)
        c.drawString(65,687,title)
        c.setFont('Helvetica',11)
        c.setFillColor(subtle)
        c.drawString(66,664,f'Episode {number}   /   60-minute story target')
        c.drawString(66,646,'Time bands are writing targets. Screen time requires a timed read.')
        y=617
        for seq in sequences:
            times, caption = seq.split(' | ',1)
            c.setStrokeColor(rule)
            c.line(65,y,547,y)
            c.setFont('Helvetica-Bold',10)
            c.setFillColor(colors.black)
            c.drawString(65,y-18,times)
            c.setFont('Helvetica',11)
            lines=['']
            for word in caption.split():
                trial=f'{lines[-1]} {word}'.strip()
                if pdfmetrics.stringWidth(trial,'Helvetica',11)<=413:
                    lines[-1]=trial
                else:
                    lines.append(word)
            for j,line in enumerate(lines):
                c.drawString(133,y-18-14*j,line)
            y-=max(65,14*len(lines)+24)
        assert y>60
        c.setFont('Helvetica',9)
        c.setFillColor(subtle)
        c.drawString(65,46,'InAct Entertainment LLC')
        c.drawRightString(547,46,str(i))
        c.showPage()
    c.save()


def update_script_page(page_name, number):
    page = site / page_name
    markup = page.read_text()
    start = '<!-- Script from Fountain -->'
    end = '<!-- End script from Fountain -->'
    if start not in markup:
        raise ValueError(f'Missing generated script markers in {page.name}')
    _, _, source, _ = scripts[number - 1]
    body = source.split('\n\n', 1)[1].strip()
    chunks = re.split(r'(?m)(?=^(?:INT\.|EXT\.|INT/EXT\.|EXT/INT\.) )', body)
    html = ''.join(
        f'<pre id="scene-{index}">{escape(chunk.strip())}</pre>\n'
        for index, chunk in enumerate(chunks, 1) if chunk.strip()
    )
    before, rest = markup.split(start, 1)
    _, after = rest.split(end, 1)
    page.write_text(f'{before}{start}\n{html}{end}{after}')


def print_site_pages():
    names = ('producer-pitch-deck', 'series-bible', 'story-brief', 'continuity-ledger')
    styles = getSampleStyleSheet()
    ink = colors.HexColor('#191f28')
    quiet = colors.HexColor('#444e60')
    styles['Normal'].fontSize = 10.5
    styles['Normal'].leading = 14
    styles['Normal'].spaceAfter = 8
    styles['Normal'].textColor = ink
    styles['Heading1'].fontSize = 26
    styles['Heading1'].leading = 31
    styles['Heading1'].textColor = ink
    styles['Heading2'].textColor = ink
    styles['Heading3'].textColor = quiet
    styles.add(ParagraphStyle('Small', parent=styles['Normal'], fontSize=8.5, leading=11))
    tags = {'h1': 'Heading1', 'h2': 'Heading2', 'h3': 'Heading3',
            'p': 'Normal', 'li': 'Normal', 'dt': 'Heading3', 'dd': 'Normal',
            'div': 'Small', 'footer': 'Small'}

    def blocks(element):
        for child in element:
            tag = child.tag
            if tag in ('nav', 'script', 'style') or 'toolbar' in child.get('class', '').split() or not isinstance(tag, str):
                continue
            if tag == 'table':
                rows = []
                for row in child.xpath('.//tr'):
                    cells = [Paragraph(escape(cell.text_content().strip()), styles['Small'])
                             for cell in row.xpath('./th|./td')]
                    if cells:
                        rows.append(cells)
                width = 484 / len(rows[0])
                table = Table(rows, colWidths=[width] * len(rows[0]), repeatRows=1)
                table.setStyle(TableStyle([
                    ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#dce2ec')),
                    ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f3f5f8')]),
                    ('TOPPADDING', (0, 0), (-1, -1), 7),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
                ]))
                yield table
                yield Spacer(1, 12)
            elif tag in tags and not child.xpath('.//h1|.//h2|.//h3|.//p|.//section|.//div|.//table|.//ul|.//ol|.//dl'):
                text = child.text_content().strip()
                if text and tag != 'footer':
                    prefix_text = '• ' if tag == 'li' else ''
                    yield Paragraph(escape(prefix_text + text), styles[tags[tag]])
            else:
                yield from blocks(child)

    for name in names:
        page = html.parse(str(site / f'{name}.html'))
        title = page.xpath('string(//title)')
        main = page.xpath('//main|//article[@class="sheet"]')[0]
        flow = []
        slides = main.xpath('./section[@class="slide"]')
        if slides:
            for index, slide in enumerate(slides):
                if index:
                    flow.append(PageBreak())
                flow.extend(blocks(slide))
        else:
            if not main.xpath('.//h1'):
                flow.append(Paragraph(escape(title.split('|')[0].strip()), styles['Heading1']))
            flow.extend(blocks(main))
        doc = SimpleDocTemplate(str(output / f'{prefix}{name}.pdf'), pagesize=letter,
                                topMargin=55, bottomMargin=52, leftMargin=58,
                                rightMargin=58, title=title, author=brand, invariant=1)

        def footer(pdf, presentation):
            pdf.setFillColor(quiet)
            pdf.setFont('Helvetica', 8.5)
            pdf.drawString(58, 35, f'{brand}  |  The Lives We Inherit')
            pdf.drawRightString(554, 35, str(presentation.page))

        doc.build(flow, onFirstPage=footer, onLaterPages=footer)
    return names


def write_archive(paths):
    with ZipFile(output / f'{prefix}development-package.zip', 'w') as archive:
        for path in paths:
            archive.writestr(ZipInfo(path.name), path.read_bytes(), compress_type=ZIP_DEFLATED)


write_pilot()
write_story_map()
update_script_page('pilot-script.html', 1)
update_script_page('episode-02-script.html', 2)
documents = print_site_pages()
write_archive([output / f'{prefix}{name}.pdf' for name in (
    'expanded-pilot', 'six-hour-story-map', 'season-one-scripts', *documents,
)])
print('Script pages by episode:', [(number, len(pages)) for number, _, pages in sections])
