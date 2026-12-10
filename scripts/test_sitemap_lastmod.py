import tempfile
import unittest
from pathlib import Path

from agent_catalog import Document
from sitemap_lastmod import document_signature, update_records, write_dates


class SitemapLastmodTests(unittest.TestCase):
    def test_substantive_changes_only_affect_the_page_using_the_content(self):
        def signature(title='Квартира', copy='Проєкт квартири', asset='cover-a', script='initial'):
            html = f"""<html><head><title>{title}</title><script>{script}</script></head>
            <body><header><a href="/">PISKOR</a></header>
            <main><h1>{copy}</h1><img alt="Обкладинка" src="/assets/cover.webp"></main>
            </body></html>"""
            return document_signature(Document(html).root, 'https://piskor.com.ua/portfolio/', lambda _: asset)

        original = signature()
        self.assertEqual(signature(script='deferred'), original)
        self.assertEqual(signature(copy='Проєкт   квартири'), original)
        self.assertNotEqual(signature(title='Інтер’єр квартири'), original)
        self.assertNotEqual(signature(copy='Дизайн квартири'), original)
        self.assertNotEqual(signature(asset='cover-b'), original)

    def test_preserves_unchanged_dates_and_dates_a_reverted_page_again(self):
        en, uk = 'https://piskor.com.ua/en/', 'https://piskor.com.ua/'
        t1, t2, t3 = '2026-12-04T10:00:00Z', '2026-12-09T10:00:00Z', '2026-12-10T10:00:00Z'
        start = update_records({}, {uk: 'uk-a', en: 'en-a'}, t1, 'initial')
        changed = update_records(start, {uk: 'uk-a', en: 'en-b'}, t2, 'edit')
        reverted = update_records(changed, {uk: 'uk-a', en: 'en-a'}, t3, 'revert')
        self.assertEqual(changed[uk], start[uk])
        self.assertEqual(changed[en]['lastmod'], t2)
        self.assertEqual(reverted[en]['lastmod'], t3)
        self.assertEqual(reverted[en]['revision'], 'revert')

    def test_writes_lastmod_without_changing_media_or_language_alternates(self):
        url = 'https://piskor.com.ua/en/'
        stamp = '2026-12-09T10:00:00Z'
        source = f"""<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
            xmlns:image="http://www.google.com/schemas/sitemap-image/1.1"
            xmlns:video="http://www.google.com/schemas/sitemap-video/1.1"
            xmlns:xhtml="http://www.w3.org/1999/xhtml">
  <url>
    <loc>{url}</loc>
    <xhtml:link rel="alternate" hreflang="en" href="{url}" />
    <image:image><image:loc>{url}photo.webp?v=123</image:loc></image:image>
    <video:video><video:content_loc>{url}film.mp4</video:content_loc></video:video>
  </url>
</urlset>
"""
        expected = source.replace(f'<loc>{url}</loc>', f'<loc>{url}</loc>\n    <lastmod>{stamp}</lastmod>')
        with tempfile.TemporaryDirectory() as folder:
            sitemap = Path(folder) / 'sitemap.xml'
            sitemap.write_text(source)
            write_dates(sitemap, {url: stamp})
            self.assertEqual(sitemap.read_text(), expected)
            write_dates(sitemap, {url: stamp})
            self.assertEqual(sitemap.read_text(), expected)
            write_dates(sitemap, {})
            self.assertEqual(sitemap.read_text(), source)
