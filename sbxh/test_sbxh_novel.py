import unittest

from bs4 import BeautifulSoup

from capture_item_sbxh_novel import capture, parse_episodes
from extract_sbxh_novel import render_document


def episode(number, href=None, title='제목 &amp; 내용'):
    return (f'<a class="novel-ep-link" href="{href or f"/novel/1/{number}"}">'
            f'<span class="ne-num">{number}화</span><span class="ne-title">{title}</span></a>')


class TestNovelCapture(unittest.TestCase):
    def test_uses_source_host_and_explicit_numbers(self):
        content = '<link rel="canonical" href="https://dead.example/novel/1">'
        content += episode(1) + episode(2)
        self.assertEqual(parse_episodes(content, 'https://sbxh9.com/novel/1'), [
            (2, 'https://sbxh9.com/novel/1/2', '제목 & 내용'),
            (1, 'https://sbxh9.com/novel/1/1', '제목 & 내용')])

    def test_rejects_duplicate_numbers(self):
        with self.assertRaisesRegex(ValueError, 'duplicate episode numbers'):
            capture(episode(1) + episode(1), 'https://sbxh9.com/novel/1', 1)

    def test_rejects_duplicate_urls(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate episode URLs'):
            capture(episode(1) + episode(2, '/novel/1/1'), 'https://sbxh9.com/novel/1', 1)

    def test_rejects_empty_catalog(self):
        with self.assertRaisesRegex(ValueError, 'No novel episodes'):
            capture('<html>점검 중</html>', 'https://sbxh9.com/novel/1', 1)


class TestNovelDocument(unittest.TestCase):
    def test_preserves_paragraphs_and_escapes_markup(self):
        text = '<script>alert(1)</script> & 본문\n\n' + '한국어 문단 ' * 100
        soup = BeautifulSoup(render_document('제목 & 검증', text, 'https://sbxh9.com/novel/1/2'), 'html.parser')
        self.assertFalse(soup.select('script, iframe, img'))
        self.assertEqual([p.text for p in soup.select('main p')], text.split('\n\n'))
        self.assertEqual(soup.title.text, '제목 & 검증')

    def test_rejects_loading_placeholder(self):
        with self.assertRaisesRegex(ValueError, 'empty or incomplete'):
            render_document('제목', '불러오는 중...', 'https://sbxh9.com/novel/1/2')


if __name__ == '__main__':
    unittest.main()
