from __future__ import annotations

import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import core  # noqa: E402
import dashboard  # noqa: E402


class CoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        home = Path(self.temp.name)
        core.APP_HOME = home
        core.DB_PATH = home / "interviews.db"
        core.FILES_DIR = home / "files"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_position_candidate_and_scoring_flow(self) -> None:
        position = core.create_position("解决方案顾问", "负责客户需求拆解、AI方案设计、项目交付和业务价值验证。要求具备沟通能力和真实案例。")
        rubric = core.save_rubric(
            position["id"],
            {
                "role_summary": "客户侧AI落地",
                "criteria": [
                    {"id": "delivery", "title": "项目交付", "kind": "required", "weight": 1, "jd_evidence": "项目交付"},
                    {"id": "ai", "title": "AI方案", "kind": "preferred", "weight": 1, "jd_evidence": "AI方案设计"},
                ],
            },
        )
        self.assertEqual(sum(item["weight"] for item in rubric["rubric"]["criteria"]), 100)
        resume = Path(self.temp.name) / "resume.txt"
        resume.write_text("张三，负责多个政企客户的需求拆解、AI Agent方案设计与项目交付，形成验收报告并推动上线。" * 3, encoding="utf-8")
        candidate = core.add_candidate(position["id"], "张三", resume)
        saved = core.save_resume_analysis(
            candidate["id"],
            {
                "candidate_name": "张三",
                "summary": "有交付证据",
                "assessments": [
                    {"criterion_id": "delivery", "rating": 4, "evidence": ["推动上线"], "gap": "", "confidence": "high", "verified": True},
                    {"criterion_id": "ai", "rating": 3, "evidence": ["AI Agent方案"], "gap": "效果待核验", "confidence": "medium", "verified": True},
                ],
                "strengths": ["交付"], "risks": [],
                "questions": [{"criterion_id": "delivery", "question": "举例说明", "follow_up": "结果是什么"}],
            },
        )
        self.assertEqual(saved["resume_score"], 74.0)
        self.assertEqual(len(core.snapshot()["questions"]), 1)

    def test_docx_extraction_uses_standard_library(self) -> None:
        import zipfile
        path = Path(self.temp.name) / "resume.docx"
        xml = '<?xml version="1.0"?><w:document xmlns:w="x"><w:body><w:p><w:r><w:t>候选人项目经历和技能证据</w:t></w:r></w:p></w:body></w:document>'
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", xml)
        text, warning = core.extract_resume(path)
        self.assertIn("候选人项目经历", text)
        self.assertIsNone(warning)

    def test_retention_deletes_closed_position_after_deadline(self) -> None:
        position = core.create_position("测试岗位", "这是用于测试数据保留期限的岗位说明，包含足够多的字符以通过基础校验。")
        core.close_position(position["id"])
        deleted = core.purge_expired(datetime.now(timezone.utc) + timedelta(days=31))
        self.assertEqual(deleted, [position["id"]])
        self.assertEqual(core.list_positions(), [])

    def test_parse_tmeet_json_and_find_nested_value(self) -> None:
        parsed = core.parse_json_output('Hint\n{"data":{"meeting_info":{"meeting_id":"m1"}}}')
        self.assertEqual(core.find_value(parsed, {"meeting_id"}), "m1")

    def test_meeting_creation_requires_consent_and_calls_existing_tmeet(self) -> None:
        position = core.create_position("测试岗位", "负责客户需求分析、项目交付和复盘，要求具备沟通能力并提供真实案例作为验证依据。")
        resume = Path(self.temp.name) / "resume.txt"
        resume.write_text("候选人拥有客户沟通、需求分析和交付复盘经验。" * 6, encoding="utf-8")
        candidate = core.add_candidate(position["id"], "候选人", resume)
        with self.assertRaises(ValueError):
            core.create_meeting(candidate["id"], "面试", "2026-08-20T09:00:00+08:00", "2026-08-20T10:00:00+08:00", False)
        fake = {"data": {"meeting_id": "meeting-1", "meeting_code": "123456", "join_url": "https://example.test/join"}}
        with patch.object(core, "run_tmeet", return_value=fake) as call:
            meeting = core.create_meeting(candidate["id"], "面试", "2026-08-20T09:00:00+08:00", "2026-08-20T10:00:00+08:00", True)
        self.assertEqual(meeting["meeting_id"], "meeting-1")
        self.assertIn("--auto-record-type", call.call_args.args[0])
        self.assertIn("--auto-asr=true", call.call_args.args[0])

    def test_dashboard_only_syncs_due_meetings(self) -> None:
        future = {"status": "scheduled", "end_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}
        past = {"status": "scheduled", "end_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()}
        self.assertFalse(dashboard.due_for_sync(future))
        self.assertTrue(dashboard.due_for_sync(past))


if __name__ == "__main__":
    unittest.main()
