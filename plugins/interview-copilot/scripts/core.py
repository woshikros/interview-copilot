from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable
from xml.etree import ElementTree


APP_HOME = Path(os.environ.get("INTERVIEW_COPILOT_HOME", Path.home() / ".interview-copilot"))
DB_PATH = APP_HOME / "interviews.db"
FILES_DIR = APP_HOME / "files"


class ClosingConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        try:
            return bool(super().__exit__(exc_type, exc_value, traceback))
        finally:
            self.close()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def connect() -> sqlite3.Connection:
    APP_HOME.mkdir(parents=True, exist_ok=True)
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, factory=ClosingConnection)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    migrate(connection)
    return connection


def migrate(db: sqlite3.Connection) -> None:
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS positions (
          id TEXT PRIMARY KEY,
          title TEXT NOT NULL,
          jd_text TEXT NOT NULL,
          rubric_json TEXT,
          status TEXT NOT NULL DEFAULT 'draft',
          created_at TEXT NOT NULL,
          closed_at TEXT,
          delete_after TEXT
        );
        CREATE TABLE IF NOT EXISTS candidates (
          id TEXT PRIMARY KEY,
          position_id TEXT NOT NULL REFERENCES positions(id) ON DELETE CASCADE,
          name TEXT NOT NULL,
          resume_filename TEXT NOT NULL,
          resume_path TEXT,
          resume_text TEXT NOT NULL DEFAULT '',
          resume_score REAL,
          analysis_json TEXT,
          status TEXT NOT NULL DEFAULT 'pending_analysis',
          error_message TEXT,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS questions (
          id TEXT PRIMARY KEY,
          candidate_id TEXT NOT NULL REFERENCES candidates(id) ON DELETE CASCADE,
          criterion_id TEXT NOT NULL,
          question TEXT NOT NULL,
          follow_up TEXT NOT NULL DEFAULT '',
          status TEXT NOT NULL DEFAULT 'pending',
          note TEXT NOT NULL DEFAULT '',
          sort_order INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS interviews (
          id TEXT PRIMARY KEY,
          candidate_id TEXT NOT NULL UNIQUE REFERENCES candidates(id) ON DELETE CASCADE,
          subject TEXT NOT NULL,
          start_at TEXT NOT NULL,
          end_at TEXT NOT NULL,
          meeting_id TEXT,
          meeting_code TEXT,
          join_link TEXT,
          status TEXT NOT NULL DEFAULT 'scheduled',
          record_file_id TEXT,
          smart_minutes TEXT,
          transcript TEXT,
          analysis_json TEXT,
          interview_score REAL,
          composite_score REAL,
          recommendation TEXT,
          consent_confirmed INTEGER NOT NULL DEFAULT 0,
          manual_decision TEXT,
          manual_note TEXT NOT NULL DEFAULT '',
          last_sync_at TEXT,
          error_message TEXT,
          created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_candidates_position ON candidates(position_id);
        CREATE INDEX IF NOT EXISTS idx_questions_candidate ON questions(candidate_id, sort_order);
        CREATE INDEX IF NOT EXISTS idx_interviews_status ON interviews(status, end_at);
        """
    )
    db.commit()


def row_dict(row: sqlite3.Row | None, json_fields: Iterable[str] = ()) -> dict[str, Any] | None:
    if row is None:
        return None
    result = dict(row)
    for field in json_fields:
        raw = result.get(field)
        result[field.removesuffix("_json")] = json.loads(raw) if raw else None
        result.pop(field, None)
    if "consent_confirmed" in result:
        result["consent_confirmed"] = bool(result["consent_confirmed"])
    return result


def require_row(db: sqlite3.Connection, table: str, item_id: str, json_fields: Iterable[str] = ()) -> dict[str, Any]:
    if table not in {"positions", "candidates", "interviews", "questions"}:
        raise ValueError("invalid table")
    result = row_dict(db.execute(f"SELECT * FROM {table} WHERE id = ?", (item_id,)).fetchone(), json_fields)
    if result is None:
        raise ValueError(f"{table} item not found: {item_id}")
    return result


def create_position(title: str, jd_text: str) -> dict[str, Any]:
    title, jd_text = title.strip(), jd_text.strip()
    if not title or len(jd_text) < 30:
        raise ValueError("岗位名称不能为空，JD至少需要30个字符")
    item_id = new_id("pos")
    with connect() as db:
        db.execute(
            "INSERT INTO positions(id,title,jd_text,status,created_at) VALUES(?,?,?,'draft',?)",
            (item_id, title, jd_text, utc_now()),
        )
        return require_row(db, "positions", item_id, ("rubric_json",))


def list_positions() -> list[dict[str, Any]]:
    with connect() as db:
        return [row_dict(row, ("rubric_json",)) for row in db.execute("SELECT * FROM positions ORDER BY created_at DESC")]


def get_position(position_id: str) -> dict[str, Any]:
    with connect() as db:
        return require_row(db, "positions", position_id, ("rubric_json",))


def normalize_rubric(payload: dict[str, Any]) -> dict[str, Any]:
    criteria = payload.get("criteria")
    if not isinstance(criteria, list) or not criteria:
        raise ValueError("评分标准必须包含criteria数组")
    cleaned: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(criteria):
        if not isinstance(item, dict):
            continue
        criterion_id = str(item.get("id") or f"criterion_{index + 1}").strip()
        if criterion_id in seen:
            raise ValueError(f"重复的criterion id: {criterion_id}")
        seen.add(criterion_id)
        kind = "preferred" if item.get("kind") == "preferred" else "required"
        cleaned.append(
            {
                "id": criterion_id,
                "title": str(item.get("title") or criterion_id).strip(),
                "description": str(item.get("description") or "").strip(),
                "kind": kind,
                "weight": float(item.get("weight") or 0),
                "jd_evidence": str(item.get("jd_evidence") or item.get("jdEvidence") or "").strip(),
            }
        )
    required = [item for item in cleaned if item["kind"] == "required"]
    preferred = [item for item in cleaned if item["kind"] == "preferred"]

    def assign(items: list[dict[str, Any]], total: float) -> None:
        if not items:
            return
        supplied = sum(max(0.0, float(item["weight"])) for item in items)
        for item in items:
            item["weight"] = round(
                total * max(0.0, float(item["weight"])) / supplied if supplied else total / len(items), 2
            )
        items[-1]["weight"] = round(total - sum(item["weight"] for item in items[:-1]), 2)

    if required and preferred:
        assign(required, 70.0)
        assign(preferred, 30.0)
    else:
        assign(required or preferred, 100.0)
    return {
        "role_summary": str(payload.get("role_summary") or payload.get("roleSummary") or "").strip(),
        "criteria": cleaned,
        "confirmed": True,
        "prompt_version": str(payload.get("prompt_version") or "2026-08-v1"),
    }


def save_rubric(position_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    rubric = normalize_rubric(payload)
    with connect() as db:
        require_row(db, "positions", position_id)
        db.execute(
            "UPDATE positions SET rubric_json = ?, status = 'active' WHERE id = ?",
            (json.dumps(rubric, ensure_ascii=False), position_id),
        )
        return require_row(db, "positions", position_id, ("rubric_json",))


def extract_resume(path: Path) -> tuple[str, str | None]:
    extension = path.suffix.lower()
    if extension in {".txt", ".md", ".json"}:
        for encoding in ("utf-8-sig", "utf-8", "gb18030"):
            try:
                return path.read_text(encoding=encoding).strip(), None
            except UnicodeDecodeError:
                continue
    if extension == ".docx":
        with zipfile.ZipFile(path) as archive:
            root = ElementTree.fromstring(archive.read("word/document.xml"))
        text = "\n".join(node.text or "" for node in root.iter() if node.tag.endswith("}t"))
        return text.strip(), None
    if extension == ".pdf":
        try:
            from pypdf import PdfReader  # type: ignore

            text = "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
            return text.strip(), None
        except ImportError:
            executable = shutil.which("pdftotext")
            if executable:
                completed = subprocess.run(
                    [executable, "-layout", str(path), "-"], capture_output=True, text=True,
                    encoding="utf-8", errors="replace", timeout=60, check=False,
                )
                if completed.returncode == 0:
                    return completed.stdout.strip(), None
            return "", "本机没有PDF文字提取器；请让Codex读取该PDF后使用set-resume-text写回"
    return "", "不支持该文件格式；请上传PDF、DOCX、TXT或Markdown"


def add_candidate(position_id: str, name: str, source_path: Path) -> dict[str, Any]:
    if not source_path.is_file():
        raise ValueError(f"简历文件不存在: {source_path}")
    item_id = new_id("cand")
    target_dir = FILES_DIR / position_id
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / f"{item_id}{source_path.suffix.lower()}"
    shutil.copy2(source_path, target_path)
    text, warning = extract_resume(target_path)
    status = "pending_analysis" if len(text) >= 80 else "needs_text"
    with connect() as db:
        require_row(db, "positions", position_id)
        db.execute(
            """INSERT INTO candidates
               (id,position_id,name,resume_filename,resume_path,resume_text,status,error_message,created_at)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (item_id, position_id, name.strip() or source_path.stem, source_path.name, str(target_path), text, status, warning, utc_now()),
        )
        return require_row(db, "candidates", item_id, ("analysis_json",))


def set_resume_text(candidate_id: str, text: str) -> dict[str, Any]:
    if len(text.strip()) < 80:
        raise ValueError("提取后的简历文字过短")
    with connect() as db:
        require_row(db, "candidates", candidate_id)
        db.execute(
            "UPDATE candidates SET resume_text=?, status='pending_analysis', error_message=NULL WHERE id=?",
            (text.strip(), candidate_id),
        )
        return require_row(db, "candidates", candidate_id, ("analysis_json",))


def list_candidates(position_id: str | None = None) -> list[dict[str, Any]]:
    with connect() as db:
        if position_id:
            rows = db.execute("SELECT * FROM candidates WHERE position_id=? ORDER BY created_at", (position_id,))
        else:
            rows = db.execute("SELECT * FROM candidates ORDER BY created_at")
        return [row_dict(row, ("analysis_json",)) for row in rows]


def get_candidate(candidate_id: str) -> dict[str, Any]:
    with connect() as db:
        return require_row(db, "candidates", candidate_id, ("analysis_json",))


def weighted_score(criteria: list[dict[str, Any]], assessments: list[dict[str, Any]]) -> float:
    ratings = {str(item.get("criterion_id") or item.get("criterionId")): float(item.get("rating") or 0) for item in assessments}
    score = sum(float(item.get("weight") or 0) * min(5.0, max(0.0, ratings.get(str(item["id"]), 0.0))) / 5.0 for item in criteria)
    return round(score, 1)


def save_resume_analysis(candidate_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    with connect() as db:
        candidate = require_row(db, "candidates", candidate_id, ("analysis_json",))
        position = require_row(db, "positions", candidate["position_id"], ("rubric_json",))
        rubric = position.get("rubric")
        if not rubric:
            raise ValueError("岗位尚未保存评分标准")
        assessments = payload.get("assessments") or []
        score = weighted_score(rubric["criteria"], assessments)
        analysis = {
            "summary": str(payload.get("summary") or ""),
            "assessments": assessments,
            "strengths": list(payload.get("strengths") or []),
            "risks": list(payload.get("risks") or []),
            "questions": list(payload.get("questions") or []),
            "prompt_version": str(payload.get("prompt_version") or "2026-08-v1"),
        }
        db.execute("DELETE FROM questions WHERE candidate_id=?", (candidate_id,))
        for index, question in enumerate(analysis["questions"]):
            db.execute(
                """INSERT INTO questions(id,candidate_id,criterion_id,question,follow_up,status,note,sort_order)
                   VALUES(?,?,?,?,?,'pending','',?)""",
                (
                    new_id("q"), candidate_id,
                    str(question.get("criterion_id") or question.get("criterionId") or "general"),
                    str(question.get("question") or ""), str(question.get("follow_up") or question.get("followUp") or ""), index,
                ),
            )
        inferred_name = str(payload.get("candidate_name") or payload.get("candidateName") or candidate["name"]).strip()
        db.execute(
            "UPDATE candidates SET name=?,resume_score=?,analysis_json=?,status='ready',error_message=NULL WHERE id=?",
            (inferred_name, score, json.dumps(analysis, ensure_ascii=False), candidate_id),
        )
        return require_row(db, "candidates", candidate_id, ("analysis_json",))


def tmeet_executable() -> str | None:
    configured = os.environ.get("INTERVIEW_COPILOT_TMEET", "").strip()
    if configured and Path(configured).expanduser().is_file():
        return str(Path(configured).expanduser().resolve())
    return shutil.which("tmeet")


def run_tmeet(args: list[str], timeout: int = 120) -> dict[str, Any]:
    executable = tmeet_executable()
    if not executable:
        raise RuntimeError("未找到本机tmeet，请先安装并登录腾讯会议官方CLI")
    command = [executable, *args]
    if os.name == "nt" and Path(executable).suffix.lower() in {".cmd", ".bat"}:
        command = [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/s", "/c", executable, *args]
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    completed = subprocess.run(
        command, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, check=False, creationflags=creationflags,
        env={**os.environ, "TMEET_AGENT": "Interview Copilot", "TMEET_MODEL": "Codex"},
    )
    if completed.returncode != 0:
        message = (completed.stderr or completed.stdout or "tmeet执行失败").strip()
        raise RuntimeError(re.sub(r"[A-Za-z0-9_-]{32,}", "[hidden]", message)[:1000])
    return parse_json_output(completed.stdout)


def parse_json_output(output: str) -> dict[str, Any]:
    start, end = output.find("{"), output.rfind("}")
    if start < 0 or end < start:
        raise RuntimeError("tmeet没有返回可识别的JSON")
    parsed = json.loads(output[start : end + 1])
    return parsed if isinstance(parsed, dict) else {"data": parsed}


def find_value(value: Any, keys: set[str]) -> str | None:
    if isinstance(value, dict):
        for key in keys:
            if key in value and isinstance(value[key], (str, int, float)):
                return str(value[key])
        for child in value.values():
            found = find_value(child, keys)
            if found:
                return found
    if isinstance(value, list):
        for child in value:
            found = find_value(child, keys)
            if found:
                return found
    return None


def create_meeting(candidate_id: str, subject: str, start_at: str, end_at: str, consent_confirmed: bool) -> dict[str, Any]:
    if not consent_confirmed:
        raise ValueError("创建会议前必须确认已告知候选人录制和AI辅助评估用途")
    with connect() as db:
        require_row(db, "candidates", candidate_id)
        if db.execute("SELECT 1 FROM interviews WHERE candidate_id=?", (candidate_id,)).fetchone():
            raise ValueError("第一版每位候选人只支持一场面试")
    result = run_tmeet(
        ["meeting", "create", "--subject", subject, "--start", start_at, "--end", end_at,
         "--auto-record-type", "cloud", "--auto-asr=true", "--format", "json"],
        timeout=180,
    )
    meeting_id = find_value(result, {"meeting_id", "meetingId"})
    if not meeting_id:
        raise RuntimeError("腾讯会议没有返回meeting_id")
    item_id = new_id("int")
    with connect() as db:
        db.execute(
            """INSERT INTO interviews
               (id,candidate_id,subject,start_at,end_at,meeting_id,meeting_code,join_link,status,consent_confirmed,created_at)
               VALUES(?,?,?,?,?,?,?,?, 'scheduled',1,?)""",
            (
                item_id, candidate_id, subject, start_at, end_at, meeting_id,
                find_value(result, {"meeting_code", "meetingCode"}),
                find_value(result, {"join_url", "join_link", "joinUrl", "joinLink"}), utc_now(),
            ),
        )
        return require_row(db, "interviews", item_id, ("analysis_json",))


def readable_text(value: Any) -> str:
    parts: list[str] = []

    def walk(item: Any) -> None:
        if isinstance(item, dict):
            text = next((str(item[key]) for key in ("text", "content", "transcript_text") if item.get(key)), "")
            if text:
                speaker = next((str(item[key]) for key in ("speaker_name", "user_name", "speaker") if item.get(key)), "")
                timestamp = next((str(item[key]) for key in ("start_time", "startTime", "begin_time") if item.get(key)), "")
                parts.append(" ".join(part for part in (f"[{timestamp}]" if timestamp else "", f"{speaker}:" if speaker else "", text) if part))
            for child in item.values():
                walk(child)
        elif isinstance(item, list):
            for child in item:
                walk(child)

    walk(value)
    return "\n".join(dict.fromkeys(parts))


def sync_meeting(interview_id: str) -> dict[str, Any]:
    with connect() as db:
        interview = require_row(db, "interviews", interview_id, ("analysis_json",))
    meeting_id = interview.get("meeting_id")
    records = run_tmeet(["record", "list", "--meeting-id", meeting_id, "--format", "json"])
    record_file_id = find_value(records, {"record_file_id", "recordFileId"})
    if not record_file_id:
        return update_sync(interview_id, "waiting_recording", error_message=None)
    minutes_text = None
    try:
        minutes = run_tmeet(["record", "smart-minutes", "--record-file-id", record_file_id, "--lang", "zh", "--format", "json"])
        minutes_text = readable_text(minutes) or json.dumps(minutes, ensure_ascii=False)
    except RuntimeError:
        pass
    try:
        transcript_payload = run_tmeet(
            ["record", "transcript-get", "--record-file-id", record_file_id, "--meeting-id", meeting_id, "--format", "json"]
        )
        transcript = readable_text(transcript_payload)
    except RuntimeError:
        transcript = ""
    status = "pending_evaluation" if transcript else "processing"
    return update_sync(interview_id, status, record_file_id, minutes_text, transcript or None, None)


def get_interview(interview_id: str) -> dict[str, Any]:
    with connect() as db:
        return require_row(db, "interviews", interview_id, ("analysis_json",))


def update_sync(interview_id: str, status: str, record_file_id: str | None = None, smart_minutes: str | None = None,
                transcript: str | None = None, error_message: str | None = None) -> dict[str, Any]:
    with connect() as db:
        db.execute(
            """UPDATE interviews SET status=?,record_file_id=COALESCE(?,record_file_id),
               smart_minutes=COALESCE(?,smart_minutes),transcript=COALESCE(?,transcript),
               error_message=?,last_sync_at=? WHERE id=?""",
            (status, record_file_id, smart_minutes, transcript, error_message, utc_now(), interview_id),
        )
        return require_row(db, "interviews", interview_id, ("analysis_json",))


def save_interview_analysis(interview_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    with connect() as db:
        interview = require_row(db, "interviews", interview_id, ("analysis_json",))
        candidate = require_row(db, "candidates", interview["candidate_id"], ("analysis_json",))
        position = require_row(db, "positions", candidate["position_id"], ("rubric_json",))
        rubric = position.get("rubric")
        if not rubric:
            raise ValueError("岗位评分标准不存在")
        assessments = list(payload.get("assessments") or [])
        interview_score = weighted_score(rubric["criteria"], assessments)
        resume_score = float(candidate.get("resume_score") or 0)
        composite = round(resume_score * 0.4 + interview_score * 0.6, 1)
        required_gap = any(
            item["kind"] == "required" and next(
                (float(a.get("rating") or 0) for a in assessments if str(a.get("criterion_id") or a.get("criterionId")) == item["id"]), 0
            ) < 3
            for item in rubric["criteria"]
        )
        recommendation = "建议推进" if composite >= 80 and not required_gap else "补充核验" if composite >= 65 or not required_gap else "谨慎推进"
        analysis = {
            "summary": str(payload.get("summary") or ""),
            "assessments": assessments,
            "contradictions": list(payload.get("contradictions") or []),
            "unverified": list(payload.get("unverified") or []),
            "prompt_version": str(payload.get("prompt_version") or "2026-08-v1"),
        }
        db.execute(
            """UPDATE interviews SET analysis_json=?,interview_score=?,composite_score=?,recommendation=?,
               status='ready',error_message=NULL WHERE id=?""",
            (json.dumps(analysis, ensure_ascii=False), interview_score, composite, recommendation, interview_id),
        )
        return require_row(db, "interviews", interview_id, ("analysis_json",))


def snapshot() -> dict[str, Any]:
    purge_expired()
    with connect() as db:
        positions = [row_dict(row, ("rubric_json",)) for row in db.execute("SELECT * FROM positions ORDER BY created_at DESC")]
        candidates = [row_dict(row, ("analysis_json",)) for row in db.execute("SELECT * FROM candidates ORDER BY created_at")]
        questions = [row_dict(row) for row in db.execute("SELECT * FROM questions ORDER BY sort_order")]
        interviews = [row_dict(row, ("analysis_json",)) for row in db.execute("SELECT * FROM interviews ORDER BY created_at DESC")]
    return {
        "positions": positions,
        "candidates": candidates,
        "questions": questions,
        "interviews": interviews,
        "system": {
            "tmeet_available": bool(tmeet_executable()),
            "data_home": str(APP_HOME),
            "local_only": True,
        },
    }


def update_question(question_id: str, status: str, note: str = "") -> dict[str, Any]:
    if status not in {"pending", "asked", "skipped"}:
        raise ValueError("问题状态必须是pending、asked或skipped")
    with connect() as db:
        db.execute("UPDATE questions SET status=?,note=? WHERE id=?", (status, note, question_id))
        return require_row(db, "questions", question_id)


def save_decision(interview_id: str, decision: str, note: str = "") -> dict[str, Any]:
    with connect() as db:
        db.execute("UPDATE interviews SET manual_decision=?,manual_note=? WHERE id=?", (decision, note, interview_id))
        return require_row(db, "interviews", interview_id, ("analysis_json",))


def close_position(position_id: str) -> dict[str, Any]:
    closed = datetime.now(timezone.utc)
    delete_after = closed + timedelta(days=30)
    with connect() as db:
        db.execute(
            "UPDATE positions SET status='closed',closed_at=?,delete_after=? WHERE id=?",
            (closed.isoformat(), delete_after.isoformat(), position_id),
        )
        return require_row(db, "positions", position_id, ("rubric_json",))


def extend_retention(position_id: str) -> dict[str, Any]:
    with connect() as db:
        position = require_row(db, "positions", position_id, ("rubric_json",))
        base = datetime.fromisoformat(position["delete_after"]) if position.get("delete_after") else datetime.now(timezone.utc)
        extended = max(base, datetime.now(timezone.utc)) + timedelta(days=30)
        db.execute("UPDATE positions SET delete_after=? WHERE id=?", (extended.isoformat(), position_id))
        return require_row(db, "positions", position_id, ("rubric_json",))


def purge_expired(now: datetime | None = None) -> list[str]:
    current = (now or datetime.now(timezone.utc)).isoformat()
    with connect() as db:
        expired = [row["id"] for row in db.execute(
            "SELECT id FROM positions WHERE status='closed' AND delete_after IS NOT NULL AND delete_after<=?", (current,)
        )]
        for position_id in expired:
            db.execute("DELETE FROM positions WHERE id=?", (position_id,))
            folder = (FILES_DIR / position_id).resolve()
            if FILES_DIR.resolve() in folder.parents:
                shutil.rmtree(folder, ignore_errors=True)
    return expired


def doctor() -> dict[str, Any]:
    executable = tmeet_executable()
    version = None
    authenticated = False
    message = "未找到tmeet"
    if executable:
        try:
            version_payload = run_tmeet(["-V"], timeout=20)
            version = json.dumps(version_payload, ensure_ascii=False)
        except Exception:
            # Version output is plain text in some CLI versions.
            version = "installed"
        try:
            run_tmeet(["auth", "status", "--format", "json"], timeout=30)
            authenticated = True
            message = "已登录"
        except Exception as error:
            message = str(error)
    return {
        "data_home": str(APP_HOME),
        "database": str(DB_PATH),
        "tmeet_path": executable,
        "tmeet_version": version,
        "tmeet_authenticated": authenticated,
        "message": message,
    }
