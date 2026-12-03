import unittest

import cue_library
import desk_plan
import skill_catalog


class CueLibraryTest(unittest.TestCase):
    def test_index_and_sources(self):
        entries = cue_library.lookup()["entries"]
        self.assertEqual(len({r["id"] for r in entries}), len(entries))
        self.assertEqual(len({c["id"] for _, c in cue_library.library()}), 20)
        for recipe, case in cue_library.library():
            with self.subTest(recipe=recipe["id"]):
                self.assertEqual(cue_library.search(recipe["id"])[0]["case"], case)
                self.assertEqual(cue_library.search(recipe["example"], spoken_only=True)[0]["id"], recipe["id"])
                self.assertTrue(all(recipe[key] for key in ("visual", "motion", "prompt", "style")))
                for code in recipe.get("assetRefs", {}):
                    skill_catalog.lookup(code)

    def test_new_sentences(self):
        for sentence, expected in (
            ("请把这盒筹码逐枚送到杯底。", "CUE-001"),
            ("顺着门板的外边往下看，就能认出这道边。", "CUE-012"),
            ("光线一变，皮革上的纹路更清楚了。", "CUE-013"),
            ("把这几枚徽章分成三类来讲。", "CUE-007"),
            ("I huffed and the paper castle shook.", "CUE-015"),
            ("另开一个窗口，把之前的问题重新问一次。", "CUE-019"),
        ):
            with self.subTest(sentence=sentence):
                hit = cue_library.lookup(sentence)["matches"][0]
                self.assertEqual(hit["id"], expected)
                self.assertTrue(hit["matchedWords"])
        self.assertFalse(cue_library.search("今天聊聊我这周的心情。"))
        self.assertTrue(cue_library.search("纸雕"))
        self.assertFalse(cue_library.search("纸雕", spoken_only=True))
        with self.assertRaises(ValueError):
            cue_library.lookup("")

    def test_directions_are_optional_and_never_override_annotations(self):
        source = {"kind": "srt", "text": "1\n00:00:01,200 --> 00:00:03,800\n看清表面的木纹。\n",
                  "composition": "mixed"}
        row = desk_plan.build(source, public_only=True)["rows"][0]
        self.assertEqual(row["quote"], "看清表面的木纹。")
        self.assertEqual(row["time"], {"start": 1.2, "end": 3.8})
        self.assertEqual(row["cueRecipe"]["id"], "CUE-013")
        self.assertFalse(row["candidates"])
        rows = desk_plan.build({"kind": "script", "text":
            "看清表面的木纹。（画面：无）打开麦克风看清纹路。（画面：OBJ-017）",
            "composition": "mixed"}, public_only=True)["rows"]
        self.assertEqual([r["mode"] for r in rows], ["none", "fixed"])
        self.assertTrue(all("cueRecipe" not in r for r in rows))
