"""Guard the approved bilingual case scope and the actual CSS cover bounds."""
from pathlib import Path
import unittest

from case_cover_first_paint import EXACT_COVERS, VISIBLE_FRAMES
from case_minification import CASES_2025_EN, CASES_2025_UK, CASE_EXECUTOR_TOOL_PAGES, MINIFIED_CASES
from first_paint import PAGE_STYLE_SCOPES


class CaseFrameTests(unittest.TestCase):
    def test_both_languages_share_only_the_reviewed_photos(self):
        pages = {Path(name) for name in CASES_2025_UK | CASES_2025_EN}
        self.assertEqual(len(pages), 14)
        self.assertEqual({key for key in VISIBLE_FRAMES if '2025' in key.parts}, pages)
        self.assertTrue(pages.isdisjoint(EXACT_COVERS))
        for path in pages:
            with self.subTest(page=path):
                self.assertIn(path.as_posix(), MINIFIED_CASES & CASE_EXECUTOR_TOOL_PAGES & PAGE_STYLE_SCOPES)
                frame = VISIBLE_FRAMES[path]
                self.assertEqual(path.parent.name, Path(frame.master).parent.name)
                self.assertEqual(frame, VISIBLE_FRAMES[Path('en', 'portfolio', '2025', path.parent.name, 'index.html')])

    def test_mobile_frame_covers_css_box_without_vertical_crop_or_upscaling(self):
        for page in CASES_2025_UK:
            with self.subTest(page=page):
                frame = VISIBLE_FRAMES[Path(page)]
                self.assertEqual((frame.min_width, frame.max_width), (320, 420))
                width, height = frame.crop_size
                # Width/height of the CSS box increases monotonically with viewport width.
                visible_width = frame.max_width - 48
                visible_height = frame.max_width * 0.72
                self.assertGreaterEqual(height, visible_height * 1.75)
                self.assertGreaterEqual(width / height, visible_width / visible_height)
                self.assertLessEqual(width / height, frame.master_size[0] / frame.master_size[1])
                media, preload = frame.media
                self.assertIn('resolution <= 1.75dppx', media)
                self.assertIn('resolution > 1.75dppx', preload)
