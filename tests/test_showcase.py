import json
import tempfile
import unittest
from pathlib import Path

from cubicrouter.showcase import build_showcase


def make_fixture(root: Path):
    assets = root / "assets"
    (assets / "renders").mkdir(parents=True)
    (assets / "renders" / "sample-iso.png").write_bytes(b"fake-png")
    (assets / "kit.glb").write_bytes(b"fake-glb")
    manifest = {
        "name": "fixture-kit",
        "module_count": 3,
        "total_vertices": 120,
        "total_polygons": 90,
        "disclaimer": "視覺化／模擬用，非建築師簽證圖，不可施工。",
        "modules": [
            {"key": "wall", "category": "structure", "label": "實牆", "size_m": [1, 0.1, 2.7]}
        ],
        "files": [{"name": "kit.glb", "bytes": 8, "sha256": "x"}],
        "views": ["renders/sample-iso.png"],
    }
    mp = root / "manifest.json"
    mp.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return mp, assets


class ShowcaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.mp, self.assets = make_fixture(self.root)
        self.out = self.root / "showcase-out"

    def test_showcase_has_render_disclaimer_and_creator(self):
        result = build_showcase(
            self.mp,
            self.assets,
            self.out,
            creator="台灣創客工作室",
            title="三件共創樣品",
        )
        html_path = Path(result["html"])
        self.assertTrue(html_path.is_file())
        html = html_path.read_text(encoding="utf-8")
        self.assertIn("視覺化／模擬用，非建築師簽證圖，不可施工。", html)
        self.assertIn("台灣創客工作室", html)
        self.assertIn("三件共創樣品", html)
        self.assertIn("sample-iso.png", html)
        self.assertIn("實牆", html)
        self.assertNotIn("https://", html)

    def test_model_card_is_generated(self):
        result = build_showcase(self.mp, self.assets, self.out)
        card = Path(result["card"])
        self.assertTrue(card.is_file())
        text = card.read_text(encoding="utf-8")
        self.assertIn("fixture-kit", text)
        self.assertIn("## 模組", text)
        self.assertIn("## 授權", text)


if __name__ == "__main__":
    unittest.main()
