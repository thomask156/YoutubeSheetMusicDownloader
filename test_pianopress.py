"""Offline smoke tests using a synthetic two-staff video."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2 as cv
import imageio_ffmpeg
import numpy as np
import pypdfium2 as pdf

class PianoPressTest(unittest.TestCase):
    def test_score(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            with patch.dict(os.environ, PIANOPRESS_HOME=scratch):
                import score, library, duplicates, playlists, sharpen, recognize
            with patch.multiple(library, SHELF=root/'Scores', CACHE=root/'Previews'):
                self.assertEqual(library.listing(), [])
                frame = np.full((540, 960, 3), 255, np.uint8)
                for top in (150, 300):
                    for i in range(5):
                        y = top + 12*i
                        cv.line(frame, (55, y), (900, y), (0, 0, 0), 1)
                    for x in range(170, 840, 90):
                        cv.ellipse(frame, (x, top+18), (8, 6), -25, 0, 360, (0,0,0), -1)
                        cv.line(frame, (x+7, top+18), (x+7, top-20), (0,0,0), 2)
                cv.line(frame, (55,150), (55,348), (0,0,0), 2)
                path = root/'sample.mp4'
                writer = imageio_ffmpeg.write_frames(str(path), (960,540), fps=3, macro_block_size=1)
                next(writer)
                for _ in range(9):
                    writer.send(frame.tobytes())
                writer.close()
                items = score.scan(path, root, lambda _: None, rate=1)
                self.assertEqual(len(items), 1)
                self.assertTrue(items[0]['keep'])
                data = score.pdf(root, [0], 'Piano study')
                stored = library.save(data, 'Piano study', 'abcdefghijk')
                with pdf.PdfDocument(stored) as doc:
                    self.assertEqual(len(doc), 1)
                    self.assertEqual(doc.get_metadata_value('Title'), 'Piano study')
                self.assertEqual(duplicates.check(root, items, '12345678901'), stored.stem)
                self.assertEqual(len(library.listing()), 1)
                self.assertEqual(playlists.playlist_id('https://youtube.com/playlist?list=PL123'), 'PL123')
                with self.assertRaises(ValueError):
                    score.video_id('https://example.org/watch?v=abcdefghijk')

if __name__ == '__main__':
    unittest.main()
