#!/usr/bin/env python3
"""Build and validate an offline, semantic HTML reading edition.

The text needs only the Python standard library. With --plates the edition also
carries the plates, drawn from the component PDFs that scripts/build.py makes, and
Book III's own reader. External links are preserved but never fetched; local links,
fragments, and image alternative text are checked offline.
"""
import argparse
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
import re
import shutil
from urllib.parse import unquote, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[1]
MANUSCRIPTS = [
    'books/07_septimus/manuscript/clavis.md',
    'books/00_accusator/manuscript/de-officio-accusatoris.md',
    'books/01_matricis_intervallorum/manuscript/reading-edition.md',
    'books/04_graduum/manuscript/reading-edition.md',
    'books/05_notoria/manuscript/reading-edition.md',
    'books/00_matres/manuscript/de-matribus-noctis.md',
    'books/06_disputationes/manuscript/de-potestate-et-accusatione.md',
    'books/07_septimus/manuscript/de-vinculis.md',
    'books/07_septimus/manuscript/quaestio.md',
]
BOOK_III = ('Pseudomonarchia Escalationum', 'books/03_escalationum/output/Pseudomonarchia_Escalationum.html',
            'books/03_escalationum/reader.html')
FONTS = ['IMFeENrm28P.ttf', 'static/EBGaramond-Regular400.ttf', 'static/EBGaramond-Italic400.ttf']
PLATE_WIDTH = 1400  # pixels; about 200 dpi on the 7 in leaf, so the small lettering survives zooming
CSS = '''
@font-face { font-family: "Codex Title"; src: url("fonts/IMFeENrm28P.ttf"); font-display: swap; }
@font-face { font-family: "Codex Text"; src: url("fonts/EBGaramond-Regular400.ttf"); font-display: swap; }
@font-face { font-family: "Codex Text"; src: url("fonts/EBGaramond-Italic400.ttf"); font-style: italic; font-display: swap; }
:root { color-scheme: light dark; --bg: #ede6d4; --fg: #161918; --muted: #5a4331; --accent: #8c211b; --line: #b9a98f; }
@media (prefers-color-scheme: dark) { :root { --bg: #161918; --fg: #ede6d4; --muted: #c9b99f; --accent: #eb9a8c; --line: #5f564a; } }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg); font: 1.3rem/1.55 "Codex Text", Georgia, serif; overflow-wrap: anywhere; }
a { color: var(--accent); text-decoration-thickness: 1px; text-underline-offset: .15em; }
a:focus-visible, summary:focus-visible { outline: .2em solid var(--accent); outline-offset: .15em; }
.skip-link { position: absolute; left: 1rem; top: -5rem; padding: .6rem 1rem; background: var(--bg); z-index: 1; }
.skip-link:focus { top: 1rem; }
header, main, footer { max-width: 42rem; margin: auto; padding: 1rem 1.25rem; }
header { font-size: 1.05rem; }
main { padding-bottom: 3rem; }
h1, h2, h3, h4, h5, h6 { line-height: 1.2; font-family: "Codex Title", "Codex Text", Georgia, serif; font-weight: 400; scroll-margin-top: 1rem; text-wrap: balance; }
h1 { font-size: clamp(2.2rem, 8vw, 3.2rem); margin: 1rem 0; } h2 { font-size: 1.9rem; margin: 2.6em 0 .7em; } h3 { font-size: 1.45rem; margin: 2em 0 .6em; } h4, h5, h6 { font-size: 1.25rem; }
blockquote { margin: 1.5em 0; padding-left: 1.25rem; border-left: 2px solid var(--accent); font-style: italic; }
img { display: block; max-width: 100%; height: auto; }
.plate { margin: 1.5rem 0; } .plate img { width: 100%; border: 1px solid var(--line); }
table { width: 100%; border-collapse: collapse; margin: 1.5rem 0; font-size: 1.1rem; line-height: 1.4; }
th, td { border-block: 1px solid var(--line); padding: .55rem .6rem; text-align: left; vertical-align: top; }
th { font-weight: 400; color: var(--muted); }
code, pre { font-family: ui-monospace, monospace; font-size: .85em; } pre { overflow-x: auto; padding: 1rem; border: 1px solid var(--line); }
.toc { margin: 1.5rem 0; padding: .7rem 0; border-block: 1px solid var(--line); font-size: 1.15rem; }
summary { cursor: pointer; color: var(--accent); } .toc ul { list-style: none; padding: 0; }
.toc li { margin: .35rem 0; } .toc .sub { padding-left: 1.4rem; }
.books { padding-left: 0; list-style: none; } .books li { margin: .9rem 0; font-size: 1.4rem; }
.turn { display: flex; flex-wrap: wrap; justify-content: space-between; gap: .75rem 2rem; padding-top: 1rem; border-top: 1px solid var(--line); }
.turn a { flex: 1 1 14rem; } .turn a[rel=next] { text-align: right; } .turn span { display: block; }
.muted { color: var(--muted); }
@media (max-width: 40rem) {
  body { font-size: 1.2rem; }
  table, tbody, tr, td { display: block; } thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  tr { padding: 1rem 0; border-top: 1px solid var(--line); } td { padding: .3rem 0; border: 0; }
  td[data-label]:not(:first-child)::before { content: attr(data-label) ": "; color: var(--muted); font-style: italic; }
}
@media print {
  :root { --bg: #fff; --fg: #000; --muted: #333; --accent: #000; --line: #999; }
  .skip-link, header, footer, .toc { display: none; } body { font-size: 11.5pt; } main { max-width: none; padding: 0; } a { text-decoration: none; }
  h2, h3 { break-after: avoid; } .plate { break-inside: avoid; } .plate img { width: auto; max-height: 8.5in; margin: auto; }
}
'''.strip()


def _comment_free(text):
    return re.sub(r'<!--.*?-->', '', text, flags=re.S)


def _heading_map(text):
    """Make the first title the only h1 and remove source-level jumps."""
    levels = [len(m.group(1)) for line in _comment_free(text).splitlines()
              if (m := re.match(r'^(#{1,6})\s+', line))]
    if not levels:
        return {}
    later = levels[1:]
    base = min(later) if later else 2
    mapping = {}
    for level in set(later):
        mapping[level] = min(6, 2 + level - base)
    return mapping


def _slug(text, used):
    value = re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-') or 'section'
    candidate = value
    number = 2
    while candidate in used:
        candidate = f'{value}-{number}'
        number += 1
    used.add(candidate)
    return candidate


def _split_target(target):
    parts = target.strip().split(None, 1)
    return parts[0], parts[1] if len(parts) > 1 else ''


def _inline(text):
    tokens = []

    def token(value):
        tokens.append(value)
        return f'\x00{len(tokens) - 1}\x00'

    def code(match):
        return token('<code>' + escape(match.group(1)) + '</code>')

    text = re.sub(r'`([^`]+)`', code, text)

    def image(match):
        alt, target = match.group(1), match.group(2)
        url, title = _split_target(target)
        title_attr = f' title="{escape(title.strip(chr(34) + chr(39)), quote=True)}"' if title else ''
        return token(f'<img src="{escape(url, quote=True)}" alt="{escape(alt, quote=True)}" loading="lazy" decoding="async"{title_attr}>')

    text = re.sub(r'!\[([^\]]*)\]\(([^)]+)\)', image, text)

    def link(match):
        label, target = match.group(1), match.group(2)
        url, title = _split_target(target)
        parsed = urlsplit(url)
        if parsed.path.endswith('.md'):
            url = urlunsplit(parsed._replace(path=parsed.path[:-3] + '.html'))
        title_attr = f' title="{escape(title.strip(chr(34) + chr(39)), quote=True)}"' if title else ''
        return token(f'<a href="{escape(url, quote=True)}"{title_attr}>{escape(label)}</a>')

    text = re.sub(r'(?<!!)\[([^\]]+)\]\(([^)]+)\)', link, text)
    rendered = escape(text)
    rendered = re.sub(r'\*\*([^*]+)\*\*|__([^_]+)__', lambda m: '<strong>' + (m.group(1) or m.group(2)) + '</strong>', rendered)
    rendered = re.sub(r'(?<!\w)\*([^*]+)\*(?!\w)|(?<!\w)_([^_]+)_(?!\w)', lambda m: '<em>' + (m.group(1) or m.group(2)) + '</em>', rendered)
    return re.sub(r'\x00(\d+)\x00', lambda m: tokens[int(m.group(1))], rendered)


def _is_table_separator(line):
    cells = line.strip().strip('|').split('|')
    return bool(cells) and all(re.fullmatch(r'\s*:?-{3,}:?\s*', cell) for cell in cells)


def render_markdown(text, plates=None):
    """Render the manuscript Markdown subset to semantic HTML fragments.

    plates maps a heading to the (path, alternative text, width, height) of the plate that opens its section. Where the text
    has a "Reading the plate" paragraph, that paragraph becomes the image's description.
    """
    plates = plates or {}
    plate = None
    text = _comment_free(text)
    lines = text.splitlines()
    heading_map = _heading_map(text)
    used_ids = set()
    headings = []
    out = []
    i = 0
    heading_count = 0
    previous_level = 1
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        heading = re.match(r'^(#{1,6})\s+(.+?)\s*#*$', line)
        if heading:
            source_level = len(heading.group(1))
            level = 1 if heading_count == 0 else heading_map.get(source_level, source_level)
            level = min(level, previous_level + 1)
            heading_count += 1
            previous_level = level
            label = heading.group(2)
            anchor = _slug(re.sub(r'[*_`]', '', label), used_ids)
            out.append(f'<h{level} id="{anchor}">{_inline(label)}</h{level}>')
            headings.append((level, anchor, re.sub(r'[*_`]', '', label)))
            if label in plates:
                url, alt = (escape(value, quote=True) for value in plates[label][:2])
                width, height = plates[label][2:]
                plate = (len(out), anchor)
                out.append(f'<figure class="plate"><a href="{url}" title="Open the plate at full size">'
                           f'<img src="{url}" alt="{alt}" width="{width}" height="{height}" loading="lazy" decoding="async"></a></figure>')
            i += 1
            continue
        if line.startswith('```'):
            language = line[3:].strip()
            i += 1
            code = []
            while i < len(lines) and not lines[i].startswith('```'):
                code.append(lines[i])
                i += 1
            i += i < len(lines)
            class_attr = f' class="language-{escape(language, quote=True)}"' if language else ''
            out.append(f'<pre><code{class_attr}>{escape(chr(10).join(code))}</code></pre>')
            continue
        if line.startswith('|') and i + 1 < len(lines) and _is_table_separator(lines[i + 1]):
            headers = [cell.strip() for cell in line.strip().strip('|').split('|')]
            i += 2
            rows = []
            while i < len(lines) and lines[i].startswith('|'):
                rows.append([cell.strip() for cell in lines[i].strip().strip('|').split('|')])
                i += 1
            table = ['<table><thead><tr>']
            labels = [escape(re.sub(r'[*_`]', '', cell), quote=True) for cell in headers]
            table.extend(f'<th scope="col">{_inline(cell)}</th>' for cell in headers)
            table.append('</tr></thead><tbody>')
            for row in rows:
                table.append('<tr>' + ''.join(
                    f'<td data-label="{label}">{_inline(cell)}</td>' for label, cell in zip(labels, row)) + '</tr>')
            table.append('</tbody></table>')
            out.append(''.join(table))
            continue
        if re.match(r'^\s*[-*+]\s+', line):
            items = []
            while i < len(lines) and re.match(r'^\s*[-*+]\s+', lines[i]):
                items.append(re.sub(r'^\s*[-*+]\s+', '', lines[i]))
                i += 1
            out.append('<ul>' + ''.join(f'<li>{_inline(item)}</li>' for item in items) + '</ul>')
            continue
        if re.match(r'^\s*\d+[.)]\s+', line):
            items = []
            while i < len(lines) and re.match(r'^\s*\d+[.)]\s+', lines[i]):
                items.append(re.sub(r'^\s*\d+[.)]\s+', '', lines[i]))
                i += 1
            out.append('<ol>' + ''.join(f'<li>{_inline(item)}</li>' for item in items) + '</ol>')
            continue
        if line.lstrip().startswith('>'):
            quote = []
            while i < len(lines) and lines[i].lstrip().startswith('>'):
                quote.append(lines[i].lstrip()[1:].lstrip())
                i += 1
            out.append('<blockquote><p>' + _inline(' '.join(quote)) + '</p></blockquote>')
            continue
        paragraph = [line.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r'^(#{1,6})\s+|^\s*[-*+]\s+|^\s*\d+[.)]\s+|^\s*>|^```|^\|', lines[i]):
            paragraph.append(lines[i].strip())
            i += 1
        ident = ''
        if plate and paragraph[0].startswith('**Reading the plate.**'):
            index, anchor = plate
            ident = f' id="{anchor}-plate"'
            out[index] = out[index].replace('<img ', f'<img aria-describedby="{anchor}-plate" ')
            plate = None
        out.append(f'<p{ident}>' + _inline(' '.join(paragraph)) + '</p>')
    return '\n'.join(out), headings


def _local_path(source, target, root):
    parsed = urlsplit(target)
    if parsed.scheme or parsed.netloc or not parsed.path:
        return None
    path = (source.parent / unquote(parsed.path)).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        raise ValueError(f'{source}: local target escapes repository: {target}')
    return path, parsed.fragment


def validate_sources(root, manuscripts=None):
    root = Path(root)
    manuscripts = MANUSCRIPTS if manuscripts is None else manuscripts
    problems = []
    for relative in manuscripts:
        source = root / relative
        if not source.is_file():
            problems.append(f'Missing manuscript: {relative}')
            continue
        text = _comment_free(source.read_text(encoding='utf-8'))
        for match in re.finditer(r'(!?)\[([^\]]*)\]\(([^)]+)\)', text):
            image, label, target = match.groups()
            url = _split_target(target)[0]
            if image and not label.strip():
                problems.append(f'{relative}: image has empty alternative text: {target}')
            if image and urlsplit(url).scheme:
                problems.append(f'{relative}: external image is not offline: {url}')
            try:
                local = _local_path(source, url, root)
            except ValueError as error:
                problems.append(str(error))
                continue
            if local and not local[0].exists():
                problems.append(f'{relative}: missing local target: {target}')
    return problems


class _DocumentCheck(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.headings = []
        self.references = []
        self.images = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.ids.add(attrs['id'])
        if re.fullmatch(r'h[1-6]', tag):
            self.headings.append(int(tag[1]))
        if tag == 'img':
            self.images.append(attrs.get('alt'))
        for name in ('href', 'src'):
            if name in attrs:
                self.references.append(attrs[name])


def validate_html(root, output):
    root, output = Path(root).resolve(), Path(output).resolve()
    problems = []
    pages = sorted(page for page in output.rglob('*.html') if page != output / BOOK_III[2])
    if not pages:
        return ['No HTML pages found.']
    parsed_pages = {}
    for page in pages:
        parser = _DocumentCheck()
        parser.feed(page.read_text(encoding='utf-8'))
        parsed_pages[page.resolve()] = parser
        relative = page.relative_to(output)
        if parser.headings.count(1) != 1:
            problems.append(f'{relative}: expected exactly one h1')
        if any(b > a + 1 for a, b in zip(parser.headings, parser.headings[1:])):
            problems.append(f'{relative}: heading levels skip a rank')
        for alt in parser.images:
            if alt is None or not alt.strip():
                problems.append(f'{relative}: image missing alternative text')
        for reference in parser.references:
            parsed = urlsplit(reference)
            if parsed.scheme or parsed.netloc or not parsed.path:
                if parsed.fragment and not reference.startswith('#'):
                    continue
                target = page
                fragment = parsed.fragment
            else:
                target = (page.parent / unquote(parsed.path)).resolve()
                fragment = parsed.fragment
            try:
                target.relative_to(output)
            except ValueError:
                problems.append(f'{relative}: output reference escapes edition: {reference}')
                continue
            if parsed.path and not target.exists():
                problems.append(f'{relative}: missing output target: {reference}')
            elif fragment and target.suffix == '.html':
                target_parser = parsed_pages.get(target)
                if target_parser is None:
                    target_parser = _DocumentCheck()
                    target_parser.feed(target.read_text(encoding='utf-8'))
                    parsed_pages[target] = target_parser
                if fragment not in target_parser.ids:
                    problems.append(f'{relative}: missing fragment target: {reference}')
    return problems


def plate_pages(root):
    """Where each plate stands in the built component PDFs: manuscript -> [(heading, file, page)].

    A fourth value names the picture where it is not simply the plate of its section.
    """
    import pymupdf
    books = root / 'books'

    def manifest(folder):
        return json.loads((books / folder / 'build-manifest.json').read_text(encoding='utf-8'))

    found = {}
    folder = '01_matricis_intervallorum/out'
    data, pdf = manifest(folder), books / folder / 'Clavicula_Matricis_et_Intervallorum.pdf'
    roman = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII', 'XIII', 'XIV', 'XV', 'XVI', 'XVII']
    front = next(page for page in data['pages'] if page['key'] == 'frontispiece')
    found[MANUSCRIPTS[2]] = (
        [('Clavicula Matricis et Intervallorum', pdf, front['page'], front['title'])]
        + [(f"{roman[c['number'] - 1]}. {c['title']}", pdf, c['plate_page']) for c in data['chapters']]
        + [(f"Unnumbered plate. {leaf['title']}", pdf, leaf['plate_page']) for leaf in data['interleaves']])

    # Book IV keeps no manifest. Its outline marks the text leaf that follows each plate.
    pdf = books / '04_graduum/output/Clavicula_Graduum.pdf'
    with pymupdf.open(pdf) as document:
        found[MANUSCRIPTS[3]] = [(title, pdf, page - 1) for _, title, page in document.get_toc()
                                 if re.match(r'[IVX]+\. ', title)]

    folder = '05_notoria/manuscript/out'
    data, pdf = manifest(folder), books / folder / 'Ars_Notoria_Stigmatum_reading.pdf'
    opening = next(page['title'] for page in data['layout'] if page['kind'] == 'plate')
    found[MANUSCRIPTS[4]] = [(opening, books / folder / (data['figures']['found']['stem'] + '.svg'), 1)] + [
        (page['title'], pdf, page['page']) for page in data['layout'] if page['kind'] in ('computed-plate', 'exact-plate')]

    data = manifest('06_disputationes/out')
    sections = re.findall(r'^#+ (.+)\n\s*<!-- plate: \w+ -->', (root / MANUSCRIPTS[6]).read_text(encoding='utf-8'), re.M)
    found[MANUSCRIPTS[6]] = [(heading, books / '06_disputationes/out' / data['pdf'], plate['page'])
                             for heading, plate in zip(sections, data['plates'], strict=True)]

    data = manifest('00_accusator/out')
    found[MANUSCRIPTS[1]] = [(plate['faces_section'], books / '00_accusator/out' / data['pdf'], plate['page'])
                             for plate in data['plates']]

    data = manifest('07_septimus/out')['books']
    for manuscript, name, headings in [(MANUSCRIPTS[0], 'clavis', ['Clavis']),
                                       (MANUSCRIPTS[7], 'vinculis', ['De Vinculis', 'Tabula VI'])]:
        art = [page for page in data[name]['page_map'] if page.get('kind') == 'illumination']
        found[manuscript] = [(heading, books / '07_septimus/out' / data[name]['pdf'], page['page'], page['title'])
                             for heading, page in zip(headings, art, strict=True)]
    return found


def write_plates(root, output):
    """Draw every plate into the edition: manuscript -> {heading: (path, alternative text, width, height)}."""
    import io
    import pymupdf
    from PIL import Image
    written = {}
    for manuscript, plates in plate_pages(root).items():
        written[manuscript] = {}
        folder = PurePosixPath('plates') / PurePosixPath(manuscript).parts[1] / PurePosixPath(manuscript).stem
        (output / folder).mkdir(parents=True, exist_ok=True)
        for number, (heading, source, page, *name) in enumerate(plates, 1):
            if source.suffix == '.svg':
                import cairosvg
                data = cairosvg.svg2png(url=str(source), output_width=PLATE_WIDTH, background_color='#ede6d4')
            else:
                with pymupdf.open(source) as document:
                    leaf = document[page - 1]
                    area = leaf.rect
                    if manuscript == MANUSCRIPTS[3]:
                        area.y1 -= 45  # Book IV's plates overlap their folio line; leave the cut line out
                    zoom = PLATE_WIDTH / area.width
                    data = leaf.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=area).tobytes('png')
            target = folder / f'{number:02}.webp'
            image = Image.open(io.BytesIO(data)).convert('RGB')
            image.save(output / target, quality=82, method=6)
            written[manuscript][heading] = (target.as_posix(), name[0] if name else f'Plate: {heading}', *image.size)
    return written


def build(root=ROOT, output=None, plates=False):
    root = Path(root).resolve()
    output = Path(output).resolve() if output else root / 'build' / 'html'
    problems = validate_sources(root)
    if problems:
        raise ValueError('\n'.join(problems))
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    (output / 'style.css').write_text(CSS + '\n', encoding='utf-8')
    (output / 'fonts').mkdir()
    for font in FONTS:
        shutil.copyfile(ROOT / 'common/fonts' / font, output / 'fonts' / Path(font).name)
    drawn = write_plates(root, output) if plates else {}
    entries = []
    pages = []
    for relative in MANUSCRIPTS:
        source = root / relative
        text = source.read_text(encoding='utf-8')
        depth = len(PurePosixPath(relative).parts) - 1
        prefix = '../' * depth
        placed = {heading: (prefix + path, *rest) for heading, (path, *rest) in drawn.get(relative, {}).items()}
        body, headings = render_markdown(text, placed)
        if body.count('<figure class="plate">') != len(placed):
            raise ValueError(f'{relative}: a plate has no section of its name')
        title = next((label for level, _, label in headings if level == 1), source.stem)
        page = output / PurePosixPath(relative).with_suffix('.html')
        page.parent.mkdir(parents=True, exist_ok=True)
        toc = ''.join(f'<li class="{"sub" if level > 2 else "part"}"><a href="#{anchor}">{escape(label)}</a></li>'
                      for level, anchor, label in headings if level > 1)
        toc_html = f'<nav class="toc" aria-label="Contents"><details><summary>Contents</summary><ul>{toc}</ul></details></nav>' if toc else ''
        if toc_html:
            body = body.replace('</h1>', '</h1>' + toc_html, 1)
        pages.append((page, prefix, title, body))
        entries.append((relative, page.relative_to(output).as_posix(), title))
        for match in re.finditer(r'!\[[^\]]*\]\(([^)]+)\)', _comment_free(text)):
            target = match.group(1).split()[0]
            local = _local_path(source, target, root)
            if local:
                asset_output = output / local[0].relative_to(root)
                asset_output.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(local[0], asset_output)
    order = [(path, title) for _, path, title in entries]
    if plates:
        title, source, target = BOOK_III
        (output / target).parent.mkdir(parents=True, exist_ok=True)
        order.insert(3, (target, title))
        # Its own toolbar gains the way back into the edition.
        reader = (root / source).read_text(encoding='utf-8')
        links = ''.join(f'<a href="../../{path}">{label}</a>' for label, path in
                        [('Codex Intervallorum', 'index.html'), ('Previous book', order[2][0]), ('Next book', order[4][0])])
        if '</nav>' not in reader:
            raise ValueError(f'{source}: the reader has no toolbar')
        (output / target).write_text(reader.replace('</nav>', links + '</nav>', 1), encoding='utf-8')
    for page, prefix, title, body in pages:
        place = [path for path, _ in order].index(page.relative_to(output).as_posix())
        turn = ''
        if place:
            path, name = order[place - 1]
            turn += f'<a rel="prev" href="{prefix}{path}"><span class="muted">Previous</span>{escape(name)}</a>'
        if place + 1 < len(order):
            path, name = order[place + 1]
            turn += f'<a rel="next" href="{prefix}{path}"><span class="muted">Next</span>{escape(name)}</a>'
        html = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} | Codex Intervallorum</title><link rel="stylesheet" href="{prefix}style.css"></head>
<body><a class="skip-link" href="#main">Skip to content</a>
<header><a href="{prefix}index.html">Codex Intervallorum</a></header>
<main id="main"><article>{body}</article></main>
<footer><nav class="turn" aria-label="Reading order">{turn}</nav></footer></body></html>'''
        page.write_text(html + '\n', encoding='utf-8')
    items = ''.join(f'<li><a href="{escape(path, quote=True)}">{escape(title)}</a></li>' for path, title in order)
    index = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Codex Intervallorum | Reading edition</title><link rel="stylesheet" href="style.css"></head>
<body><a class="skip-link" href="#main">Skip to content</a><header><h1>Codex Intervallorum</h1><p class="muted">Offline reading edition</p></header>
<main id="main"><ol class="books">{items}</ol></main></body></html>'''
    (output / 'index.html').write_text(index + '\n', encoding='utf-8')
    problems = validate_html(root, output)
    if problems:
        raise ValueError('\n'.join(problems))
    return entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='validate the existing output without rebuilding')
    parser.add_argument('--plates', action='store_true',
                        help='add the plates and Book III; the component books must be built first (scripts/build.py)')
    parser.add_argument('--output', type=Path, default=ROOT / 'build' / 'html')
    args = parser.parse_args()
    if args.check:
        problems = validate_html(ROOT, args.output)
        if problems:
            raise SystemExit('\n'.join(problems))
        print(f'HTML check passed: {args.output}')
    else:
        entries = build(ROOT, args.output, plates=args.plates)
        print(f'Built and validated {len(entries)} manuscripts in {args.output}')


if __name__ == '__main__':
    main()
