import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts import build_html


class HeadingTests(unittest.TestCase):
    def test_repeated_source_titles_become_sections(self):
        body, headings = build_html.render_markdown('# Title\n\n# Part\n\n## Chapter\n\n### Detail\n')
        self.assertEqual([1, 2, 3, 4], [level for level, _, _ in headings])
        self.assertEqual(1, body.count('<h1'))

    def test_source_heading_jump_is_normalized(self):
        _, headings = build_html.render_markdown('# Title\n\n### Article\n')
        self.assertEqual([1, 2], [level for level, _, _ in headings])

    def test_duplicate_headings_have_unique_fragments(self):
        body, _ = build_html.render_markdown('# Title\n\n## Same\n\n## Same\n')
        self.assertIn('id="same"', body)
        self.assertIn('id="same-2"', body)


class InlineTests(unittest.TestCase):
    def test_raw_html_is_escaped(self):
        body, _ = build_html.render_markdown('# Title\n\n<script>alert(1)</script>\n')
        self.assertNotIn('<script>', body)
        self.assertIn('&lt;script&gt;', body)

    def test_image_has_alt_and_lazy_loading(self):
        body, _ = build_html.render_markdown('# Title\n\n![A sealed door](door.jpg)\n')
        self.assertIn('alt="A sealed door"', body)
        self.assertIn('loading="lazy"', body)

    def test_markdown_link_becomes_html_link(self):
        body, _ = build_html.render_markdown('# Title\n\n[Next](next.md)\n')
        self.assertIn('<a href="next.html">Next</a>', body)

    def test_table_has_column_headers(self):
        body, _ = build_html.render_markdown('# Title\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n')
        self.assertIn('<th scope="col">A</th>', body)
        self.assertIn('<td data-label="A">1</td>', body)


class ValidationTests(unittest.TestCase):
    def test_source_check_rejects_empty_alt_and_missing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            manuscript = root / 'book.md'
            manuscript.write_text('# Title\n\n![](missing.jpg)\n\n[Missing](none.md)\n')
            with patch.object(build_html, 'MANUSCRIPTS', ['book.md']):
                problems = build_html.validate_sources(root)
            self.assertTrue(any('empty alternative text' in problem for problem in problems))
            self.assertTrue(any('missing local target' in problem for problem in problems))

    def test_html_check_rejects_missing_fragment(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            (output / 'index.html').write_text('<html lang="en"><h1>Title</h1><a href="#absent">Bad</a></html>')
            problems = build_html.validate_html(output, output)
            self.assertTrue(any('missing fragment target' in problem for problem in problems))

    def test_html_check_rejects_heading_skip(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            (output / 'index.html').write_text('<h1>Title</h1><h3>Skipped</h3>')
            problems = build_html.validate_html(output, output)
            self.assertTrue(any('heading levels skip' in problem for problem in problems))


class BuildTests(unittest.TestCase):
    def test_offline_build_copies_assets_and_rewrites_links(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'one.md').write_text('# One\n\n![Door](door.jpg)\n\n[Two](two.md#part)\n')
            (root / 'two.md').write_text('# Two\n\n## Part\n\nText.\n')
            (root / 'door.jpg').write_bytes(b'image')
            output = root / 'out'
            with patch.object(build_html, 'MANUSCRIPTS', ['one.md', 'two.md']):
                entries = build_html.build(root, output)
                self.assertEqual([], build_html.validate_html(root, output))
            self.assertEqual(2, len(entries))
            self.assertEqual(b'image', (output / 'door.jpg').read_bytes())
            one = (output / 'one.html').read_text()
            self.assertIn('href="two.html#part"', one)
            self.assertIn('src="door.jpg"', one)
            self.assertIn('lang="en"', one)
            self.assertIn('Skip to content', one)


class RepositoryTests(unittest.TestCase):
    def test_checked_in_manuscripts_pass_source_validation(self):
        self.assertEqual([], build_html.validate_sources(build_html.ROOT))

    def test_all_checked_in_manuscripts_render_without_heading_skips(self):
        for relative in build_html.MANUSCRIPTS:
            with self.subTest(manuscript=relative):
                _, headings = build_html.render_markdown((build_html.ROOT / relative).read_text())
                levels = [level for level, _, _ in headings]
                self.assertEqual(1, levels.count(1))
                self.assertFalse(any(b > a + 1 for a, b in zip(levels, levels[1:])))


if __name__ == '__main__':
    unittest.main()
