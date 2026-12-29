import json
import os
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from grabber.screenshot import (
    compress_event_pictures,
    drop_unreferenced_pictures,
    keep_log_picture,
    pictures_for_event,
)
from grabber.share import write_confirmed_share
from grabber.store import connect, insert_event


def _noisy_png(path: Path) -> None:
    Image.frombytes("RGB", (1280, 720), os.urandom(1280 * 720 * 3)).save(path, "PNG")


class LogPictureTests(unittest.TestCase):
    def test_smaller_png_is_kept_as_webp(self):
        with TemporaryDirectory() as folder:
            png = Path(folder) / "shot.png"
            _noisy_png(png)
            png_size = png.stat().st_size
            kept = keep_log_picture(png)
            self.assertEqual(kept.suffix, ".webp")
            self.assertTrue(kept.is_file())
            self.assertFalse(png.exists())
            self.assertLess(kept.stat().st_size, png_size)

    def test_missing_png_uses_the_saved_webp(self):
        with TemporaryDirectory() as folder:
            webp = Path(folder) / "shot.webp"
            Image.new("RGB", (8, 8), "red").save(webp, "WEBP")
            kept = keep_log_picture(Path(folder) / "shot.png")
            self.assertEqual(kept, webp)

    def test_compress_rewrites_only_the_saved_row(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            shots = root / "screenshots"
            shots.mkdir()
            png = shots / "loot.png"
            _noisy_png(png)
            other = shots / "archive.png"
            _noisy_png(other)
            conn = connect(root / "grabber.sqlite")
            try:
                event_id = insert_event(
                    conn,
                    patch="test",
                    session_file=None,
                    kind="xp",
                    subject="Mining",
                    summary="Mined",
                    fields={"screenshot": str(png), "loot_screenshot": str(png)},
                    evidence=str(png),
                    fingerprint="log-picture",
                )
                conn.commit()
                changed = compress_event_pictures(conn, [event_id])
                self.assertEqual(changed, 1)
                row = conn.execute(
                    "SELECT evidence, fields_json FROM events WHERE id = ?",
                    (event_id,),
                ).fetchone()
                fields = json.loads(row["fields_json"])
                self.assertTrue(str(row["evidence"]).endswith(".webp"))
                self.assertTrue(str(fields["screenshot"]).endswith(".webp"))
                self.assertTrue(Path(row["evidence"]).is_file())
                self.assertTrue(other.is_file())
                pictures = pictures_for_event(row["evidence"], row["fields_json"])
                self.assertTrue(any(path.suffix == ".webp" and path.is_file() for _label, path in pictures))
            finally:
                conn.close()

    def test_cleanup_removes_unused_webp(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            shots = root / "screenshots"
            shots.mkdir()
            kept = shots / "kept.webp"
            unused = shots / "unused.webp"
            Image.new("RGB", (8, 8), "blue").save(kept, "WEBP")
            Image.new("RGB", (8, 8), "green").save(unused, "WEBP")
            conn = connect(root / "grabber.sqlite")
            try:
                insert_event(
                    conn,
                    patch="test",
                    session_file=None,
                    kind="note",
                    subject="Note",
                    summary="Kept",
                    fields={"screenshot": str(kept)},
                    evidence=str(kept),
                    fingerprint="kept-webp",
                )
                conn.commit()
                removed = drop_unreferenced_pictures(conn, shots)
                self.assertEqual(removed, 1)
                self.assertTrue(kept.is_file())
                self.assertFalse(unused.exists())
            finally:
                conn.close()

    def test_confirmed_share_leaves_webp_evidence_out(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            shot = root / "battle.webp"
            Image.new("RGB", (8, 8), "black").save(shot, "WEBP")
            conn = connect(root / "grabber.sqlite")
            try:
                insert_event(
                    conn,
                    patch="test",
                    session_file=None,
                    kind="battle",
                    subject="Pikachu",
                    summary="Defeated",
                    fields={"screenshot": str(shot)},
                    evidence=str(shot),
                    status="confirmed",
                    fingerprint="share-webp",
                )
                conn.commit()
                zip_path, count = write_confirmed_share(conn, root / "out")
                self.assertEqual(count, 1)
                with zipfile.ZipFile(zip_path) as packed:
                    payload = json.loads(packed.read("confirmed-events.json"))
                self.assertIsNone(payload[0]["evidence"])
                self.assertNotIn("screenshot", payload[0]["fields"])
            finally:
                conn.close()
