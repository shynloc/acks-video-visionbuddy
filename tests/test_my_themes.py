import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import my_themes as themes


class LocalThemesTest(unittest.TestCase):
    def test_duplicate_save_offline_frames_and_reference_recovery(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {"VISIONBUDDY_THEME_DIR": tmp}):
            movie = Path(tmp) / "motion.mp4"
            movie.write_bytes(b"movie")
            art = Path(tmp) / "pose.png"
            art.write_bytes(b"art")
            data = {"project": "原项目", "name": "定格", "movie": str(movie), "style": "微缩场景",
                    "motion": "接触后抬起", "references":[{"role":"首帧", "path":str(art)}]}
            frames = (movie, 0, 5, [.4, 2, 4], [b"still1", b"still2", b"still3"])
            with patch.object(themes, "frames", return_value=frames):
                first = themes.save(data)
                self.assertEqual(first, themes.save(data))
            self.assertEqual(len(themes.listing()), 1)
            moved = art.with_name("新位置.png")
            art.rename(moved)
            key = first["id"]
            packet = themes.handoff(key, "慢慢提起滤芯。")
            self.assertFalse(packet["references"][-1]["available"])
            self.assertTrue(all(ref["available"] for ref in packet["references"][:3]))
            self.assertEqual(packet["quote"], "慢慢提起滤芯。")
            themes.relink({"id":key, "index":0, "path":str(moved)})
            self.assertTrue(moved.samefile(themes.handoff(key,"新的原句")["references"][-1]["path"]))
            with patch.object(themes, "frames", return_value=frames):
                snapshot = themes.save({**data, "keepImages":True,
                                        "references":[{"role":"原图", "path":str(moved)}]})
            moved.unlink()
            ref = themes.handoff(snapshot["id"], "收住。")["references"][-1]
            self.assertTrue(ref["available"])
            self.assertEqual(Path(ref["path"]).read_bytes(), b"art")
            with self.assertRaises(ValueError):
                themes.handoff(key, "")
            with self.assertRaises(ValueError):
                themes.read("../")
