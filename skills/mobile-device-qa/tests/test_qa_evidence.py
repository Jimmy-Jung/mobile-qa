"""회귀 계획과 보고서 판정 계약. Author: JunyoungJung · 2026-12-16."""

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import qa_evidence as qa


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.assets = self.root / "assets"
        self.assets.mkdir()
        self.png = self.assets / "final shot.png"
        Image.new("RGB", (4, 5), "red").save(self.png)
        self.report = self.root / "report.md"
        self.report.write_text("| A |\n|---|\n| ![final][shot] |\n\n[shot]: assets/final%20shot.png\n")
        self.run = self.root / "run.json"
        self.item = {"path": "assets/final shot.png", "stage": "final", "build": "2",
                     "sha256": hashlib.sha256(self.png.read_bytes()).hexdigest()}
        self.target = {"platform": "iOS", "device": "tablet", "orientation": "portrait", "build": "2"}
        self.data = {"schema": 1, "project": "sample", "targets": {"A": self.target},
                     "cases": {"WF-01": {"A": {"status": "pass", "assets": [self.item]}}},
                     "gif_omission": "static review"}
        self.save()

    def save(self):
        self.run.write_text(json.dumps(self.data))

    def errors(self):
        self.save()
        return qa.audit(self.report, self.run)["errors"]

    def test_reference_image_in_table_and_no_false_build_claim(self):
        self.assertEqual(qa.audit(self.report)["builds"], "not_checked")
        self.assertEqual(qa.audit(self.report, self.run), {"errors": [], "images": 1, "builds": "matched"})

    def test_checks_links_but_does_not_follow_remote_links_or_code(self):
        with self.report.open("a") as stream:
            stream.write("\n`![x](absent.png)` [online](https://example.org)\n")
        self.assertFalse(self.errors())
        with self.report.open("a") as stream:
            stream.write("\n[missing](missing.json) ![remote](https://example.org/a.png)")
        self.assertEqual(len(self.errors()), 2)

    def test_broken_corrupt_symlink_and_encoded_escape(self):
        self.png.write_bytes(b"broken")
        self.assertTrue(self.errors())
        self.png.unlink()
        self.png.symlink_to(self.report)
        with self.assertRaises(ValueError):
            qa.local_file(self.root, "assets/final shot.png")
        self.report.write_text("![a](%2E%2E/file.png)")
        self.assertTrue(self.errors())

    def test_old_build_hash_and_missing_before(self):
        self.item["build"] = "1"
        self.assertIn("WF-01/A 빌드 불일치", self.errors())
        self.item["build"] = "2"
        self.target["before_build"] = "1"
        self.assertIn("WF-01/A 수정 전 근거 누락", self.errors())
        self.item["sha256"] = "a" * 64
        self.assertIn("WF-01/A 파일 해시 불일치", self.errors())

    def test_missing_gif_and_real_animation(self):
        del self.data["gif_omission"]
        self.assertTrue(self.errors())
        gif = self.assets / "motion.gif"
        one = Image.new("RGB", (4, 5), "blue")
        one.save(gif)
        with self.report.open("a") as stream:
            stream.write("\n![motion](assets/motion.gif)")
        self.assertTrue(qa.audit(self.report)["errors"])
        one.save(gif, save_all=True, append_images=[Image.new("RGB", (4, 5), "green")])
        self.data["cases"]["WF-01"]["A"]["assets"].append(
            dict(self.item, path="assets/motion.gif", sha256=hashlib.sha256(gif.read_bytes()).hexdigest()))
        self.assertFalse(self.errors())

    def test_renaming_a_screenshot_does_not_create_motion_evidence(self):
        gif = self.assets / "still.gif"
        gif.write_bytes(self.png.read_bytes())
        self.report.write_text("![still](assets/still.gif)")
        self.assertTrue(qa.audit(self.report)["errors"])

    def test_missing_target_cannot_pass_and_workflows_are_scoped(self):
        self.data["targets"]["B"] = dict(self.target, orientation="landscape")
        self.assertIn("WF-01/B 판정 누락", self.errors())
        table = qa.matrix(qa.load_run(self.run), True)
        self.assertIn("WF-01 | 통과 | 미검증", table)
        self.assertIn("WF-10 | 미검증 | 미검증", table)
        self.data["cases"]["WF-01"]["B"] = {"status": "blocked", "reason": "offline"}
        self.assertFalse(self.errors())
        self.data["cases"]["WF-01"]["B"] = self.data["cases"]["WF-01"]["A"]
        self.assertIn("WF-01/B 다른 대상 또는 단계의 첨부 혼입", self.errors())

    def test_search_requires_catalog_status_and_never_returns_notes(self):
        (self.root / "project-qa.md").write_text("verified 항목 없음\nprivate_value 실패")
        (self.root / "flows").mkdir()
        (self.root / "flows/index.md").write_text(
            "| ID | 상태·과거 범위 | 목적 |\n| --- | --- | --- |\n"
            "| `FLOW-1 r2` | verified | run |\n| FLOW-2 | draft | verified |\n| FLOW-3 | verified stale | old |")
        with patch.object(qa, "locate", return_value={"project_key": "sample", "store_dir": self.root}):
            plan = qa.plan(self.root, "", self.run, "3")
            self.assertEqual(len(plan["sources"]), 2)
            self.assertEqual(plan["sources"][1]["id"], "FLOW-1")
            self.assertEqual(plan["sources"][1]["revision"], "r2")
            self.assertNotIn("private_value", str(plan))
            self.assertTrue(plan["recheck"][0]["build_changed"])
            self.assertEqual(qa.plan(self.root, "", self.run, "2")["recheck"], [])
            self.data["cases"]["WF-01"]["A"]["status"] = "fail"
            self.save()
            self.assertEqual(qa.plan(self.root, "", self.run, "2")["recheck"][0]["previous"], "fail")
            self.data["project"] = "other"
            self.save()
            with self.assertRaises(ValueError):
                qa.plan(self.root, "", self.run)

    def test_duplicate_json_and_invalid_status_are_rejected(self):
        self.run.write_text('{"schema":1,"schema":1}')
        with self.assertRaises(ValueError):
            qa.load_run(self.run)
        self.data["cases"]["WF-01"]["A"]["status"] = "unknown"
        with self.assertRaises(ValueError):
            self.errors()
