import json
import tempfile
import unittest
from pathlib import Path

from cubicrouter.channels import CHANNELS
from cubicrouter.listing_router import build_packages


def make_fixture(root: Path):
    assets = root / "assets"
    (assets / "renders").mkdir(parents=True)
    payload = b"fake-glb-payload"
    glb = assets / "kit.glb"
    glb.write_bytes(payload)
    import hashlib

    manifest = {
        "name": "fixture-kit",
        "module_count": 3,
        "total_vertices": 120,
        "total_polygons": 90,
        "disclaimer": "視覺化／模擬用，非建築師簽證圖，不可施工。",
        "modules": [
            {"key": "wall", "category": "structure", "label": "實牆", "size_m": [1, 0.1, 2.7]}
        ],
        "files": [
            {
                "name": "kit.glb",
                "bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
        ],
        "views": ["renders/hero.png"],
    }
    (assets / "renders" / "hero.png").write_bytes(b"fake-png")
    mp = root / "manifest.json"
    mp.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return mp, assets, manifest


class ChannelTests(unittest.TestCase):
    def test_channels_cover_two_markets(self):
        self.assertEqual(CHANNELS["fab"].market, "game")
        self.assertEqual(CHANNELS["cgtrader"].market, "game")
        self.assertEqual(CHANNELS["cults3d"].market, "print")
        self.assertEqual(CHANNELS["thangs"].market, "print")
        self.assertEqual(CHANNELS["pixup"].market, "local")
        self.assertEqual(CHANNELS["gumroad"].market, "store")

    def test_no_channel_claims_automatic_upload(self):
        for key, ch in CHANNELS.items():
            self.assertFalse(ch.upload_api, key + " 不應宣稱有公開上傳 API")


class BuildPackagesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.mp, self.assets, self.manifest = make_fixture(self.root)
        self.out = self.root / "out"

    def test_builds_fab_and_cults3d_packages(self):
        index = build_packages(
            self.mp, self.assets, self.out, channels=["fab", "cults3d"]
        )
        keys = [p["channel"] for p in index["packages"]]
        self.assertEqual(keys, ["fab", "cults3d"])
        for key in keys:
            md = self.out / "packages" / key / "listing.md"
            self.assertTrue(md.is_file(), md)
            text = md.read_text(encoding="utf-8")
            self.assertIn("fixture-kit", text)
            self.assertIn("Modular Home Kit", text)
            self.assertIn("視覺化／模擬用，非建築師簽證圖，不可施工。", text)
            self.assertIn("個人使用", text)
            self.assertIn("商業列印轉售", text)
            self.assertIn("不可手動上架以外的自動上傳", text)

    def test_print_channel_flags_missing_stl(self):
        index = build_packages(self.mp, self.assets, self.out, channels=["cults3d"])
        pkg = index["packages"][0]
        self.assertEqual(pkg["status"], "needs_derivative")
        text = (self.out / "packages" / "cults3d" / "listing.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("needs_derivative", text)
        self.assertIn("STL", text)

    def test_game_channel_has_asset_and_price(self):
        index = build_packages(self.mp, self.assets, self.out, channels=["fab"])
        pkg = index["packages"][0]
        self.assertEqual(pkg["status"], "ready")
        self.assertEqual(pkg["assets"], ["kit.glb"])
        self.assertGreater(pkg["price_usd"], 0)
        listing = json.loads(
            (self.out / "packages" / "fab" / "listing.json").read_text(encoding="utf-8")
        )
        self.assertEqual(listing["channel"], "fab")
        self.assertEqual(listing["manifest"], "fixture-kit")

    def test_no_secret_like_strings_in_output(self):
        build_packages(
            self.mp,
            self.assets,
            self.out,
            channels=["fab", "cults3d", "pixup", "gumroad"],
        )
        for md in (self.out / "packages").glob("*/listing.md"):
            text = md.read_text(encoding="utf-8").lower()
            for needle in ("api_key", "apikey", "token=", "password", "secret="):
                self.assertNotIn(needle, text, md)

    def test_unknown_channel_is_rejected(self):
        with self.assertRaises(ValueError):
            build_packages(self.mp, self.assets, self.out, channels=["no-such"])


if __name__ == "__main__":
    unittest.main()
