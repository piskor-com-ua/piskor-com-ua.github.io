"""Guard the approved bilingual case scope and the actual CSS cover bounds."""
from dataclasses import replace
from pathlib import Path
import unittest

from case_cover_first_paint import CASES, VISIBLE_FRAMES
from case_minification import REVIEWED_CASES, CASE_EXECUTOR_TOOL_PAGES, MINIFIED_CASES
from first_paint import PAGE_STYLE_SCOPES


SHINGLE = {Path(prefix, 'portfolio/2022/shingle-house-pidriasne/index.html') for prefix in ('', 'en')}
ZABAVA_UK = Path('portfolio/2022/zabava-restaurant-sambir/index.html')


class CaseFrameTests(unittest.TestCase):
    def test_both_languages_share_only_the_reviewed_photos(self):
        pages = {Path(name) for name in REVIEWED_CASES}
        self.assertEqual(len(pages), 86)
        self.assertEqual({key for key in VISIBLE_FRAMES if key.parts[-3] in ('2020', '2021', '2022', '2023', '2024', '2025')},
                         pages - SHINGLE)
        self.assertEqual(pages.intersection(CASES), SHINGLE)
        self.assertEqual(len({CASES[key].marker for key in SHINGLE}), 2)
        self.assertEqual(len({CASES[key].native_source for key in SHINGLE}), 1)
        for path in pages:
            with self.subTest(page=path):
                self.assertIn(path.as_posix(), MINIFIED_CASES & CASE_EXECUTOR_TOOL_PAGES & PAGE_STYLE_SCOPES)
                if path in SHINGLE:
                    self.assertEqual(CASES[path].size, (640, 320))
                    continue
                frame = VISIBLE_FRAMES[path]
                slug = path.parent.name
                directory = {'private-house-briukhovychi': 'nevelychuka',
                             'two-level-loft-lviv': 'bedroom-lighting-automation'}.get(slug, slug)
                self.assertEqual(directory, Path(frame.master).parent.name)
                if path == ZABAVA_UK:
                    self.assertNotIn(Path('en', path), VISIBLE_FRAMES)
                    continue
                english = VISIBLE_FRAMES[Path('en', 'portfolio', path.parts[-3], slug, 'index.html')]
                if path.parts[:2] == ('portfolio', '2020') and slug in {
                    'bortnianskoho-apartment', 'dolce-flower-lviv',
                    'green-accent-loft-apartment', 'sholts-restaurant-drohobych',
                }:
                    self.assertLess(frame.quality, english.quality)
                    self.assertNotEqual(frame.crop_sha, english.crop_sha)
                    self.assertEqual(frame.marker, f'data-{slug}-uk-inline-cover')
                    self.assertEqual(frame, replace(english, marker=frame.marker, quality=frame.quality,
                                                    crop_sha=frame.crop_sha))
                else:
                    self.assertEqual(frame, english)

    def test_mobile_frame_covers_css_box_without_vertical_crop_or_upscaling(self):
        for page in REVIEWED_CASES - {str(path) for path in SHINGLE}:
            with self.subTest(page=page):
                frame = VISIBLE_FRAMES[Path(page)]
                self.assertEqual((frame.min_width, frame.max_width), (320, 420))
                width, height = frame.crop_size
                # Width/height of the CSS box increases monotonically with viewport width.
                visible_width = frame.max_width - 48
                visible_height = frame.max_width * 0.72
                if Path(page).parts[-3] == '2020':
                    if Path(page).parent.name == 'bartativ-house-reconstruction':
                        self.assertIn('aspect-ratio:16/9', frame.frame_css)
                        self.assertEqual(width * 9, height * 16)
                        self.assertGreaterEqual(width, visible_width * 1.75)
                        continue
                    if Path(page).parent.name in ('urban-loft-odesa', 'zhyvyi-khlib-bakery-lviv', 'shenc-park-yavoriv'):
                        # Preserve the full portrait, including its vertical focal point at every width.
                        self.assertAlmostEqual(height, width * frame.master_size[1] / frame.master_size[0], delta=0.5)
                        self.assertGreaterEqual(width, visible_width * 1.75)
                        self.assertGreaterEqual(height, visible_height * 1.75)
                        continue
                if Path(page).parts[-3] == '2021':
                    slug = Path(page).parent.name
                    self.assertEqual(frame.timer, slug in ('berloha-lounge-bar-lviv', 'two-level-loft-lviv'))
                    if slug in ('aurum-blue-apartment-lviv', 'two-level-loft-lviv', 'berloha-lounge-bar-lviv'):
                        aspect = '1400/796' if slug == 'berloha-lounge-bar-lviv' else '3/2'
                        self.assertIn('aspect-ratio:' + aspect, frame.frame_css)
                        self.assertIn('object-position:center}', frame.frame_css)
                        w, h = map(int, aspect.split('/'))
                        self.assertGreaterEqual(width, visible_width * 1.75)
                        self.assertGreaterEqual(height, visible_width * h / w * 1.75)
                        self.assertAlmostEqual(width * h / w, height, delta=0.5)
                        continue
                self.assertGreaterEqual(height, visible_height * 1.75)
                self.assertGreaterEqual(width / height, visible_width / visible_height)
                self.assertLessEqual(width / height, frame.master_size[0] / frame.master_size[1])
                media, preload = frame.media
                self.assertIn('resolution <= 1.75dppx', media)
                self.assertIn('resolution > 1.75dppx', preload)
