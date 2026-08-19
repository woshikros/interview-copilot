from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import core


def read_text(path: str) -> str:
    return sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")


def read_json(path: str) -> dict:
    value = json.loads(read_text(path))
    if not isinstance(value, dict):
        raise ValueError("JSON根节点必须是对象")
    return value


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description="Interview Copilot local helper")
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    commands.add_parser("init")
    commands.add_parser("snapshot")
    commands.add_parser("purge")

    item = commands.add_parser("create-position")
    item.add_argument("--title", required=True)
    item.add_argument("--jd-file", required=True)
    commands.add_parser("list-positions")
    item = commands.add_parser("get-position")
    item.add_argument("--id", required=True)
    item = commands.add_parser("save-rubric")
    item.add_argument("--position-id", required=True)
    item.add_argument("--json-file", required=True)
    item = commands.add_parser("close-position")
    item.add_argument("--id", required=True)
    item = commands.add_parser("extend-retention")
    item.add_argument("--id", required=True)

    item = commands.add_parser("add-candidate")
    item.add_argument("--position-id", required=True)
    item.add_argument("--name", required=True)
    item.add_argument("--resume-file", required=True)
    item = commands.add_parser("set-resume-text")
    item.add_argument("--candidate-id", required=True)
    item.add_argument("--text-file", required=True)
    item = commands.add_parser("list-candidates")
    item.add_argument("--position-id")
    item = commands.add_parser("get-candidate")
    item.add_argument("--id", required=True)
    item = commands.add_parser("save-resume-analysis")
    item.add_argument("--candidate-id", required=True)
    item.add_argument("--json-file", required=True)

    item = commands.add_parser("create-meeting")
    item.add_argument("--candidate-id", required=True)
    item.add_argument("--subject", required=True)
    item.add_argument("--start", required=True)
    item.add_argument("--end", required=True)
    item.add_argument("--consent-confirmed", action="store_true")
    item = commands.add_parser("sync-meeting")
    item.add_argument("--interview-id", required=True)
    item = commands.add_parser("get-interview")
    item.add_argument("--id", required=True)
    item = commands.add_parser("save-interview-analysis")
    item.add_argument("--interview-id", required=True)
    item.add_argument("--json-file", required=True)
    item = commands.add_parser("update-question")
    item.add_argument("--id", required=True)
    item.add_argument("--status", required=True, choices=["pending", "asked", "skipped"])
    item.add_argument("--note", default="")
    item = commands.add_parser("save-decision")
    item.add_argument("--interview-id", required=True)
    item.add_argument("--decision", required=True)
    item.add_argument("--note", default="")

    item = commands.add_parser("serve")
    item.add_argument("--host", default="127.0.0.1")
    item.add_argument("--port", type=int, default=8765)
    return root


def execute(args: argparse.Namespace):
    command = args.command
    if command == "doctor": return core.doctor()
    if command == "init":
        with core.connect(): pass
        return {"ok": True, "data_home": str(core.APP_HOME)}
    if command == "snapshot": return core.snapshot()
    if command == "purge": return {"deleted": core.purge_expired()}
    if command == "create-position": return core.create_position(args.title, read_text(args.jd_file))
    if command == "list-positions": return core.list_positions()
    if command == "get-position": return core.get_position(args.id)
    if command == "save-rubric": return core.save_rubric(args.position_id, read_json(args.json_file))
    if command == "close-position": return core.close_position(args.id)
    if command == "extend-retention": return core.extend_retention(args.id)
    if command == "add-candidate": return core.add_candidate(args.position_id, args.name, Path(args.resume_file))
    if command == "set-resume-text": return core.set_resume_text(args.candidate_id, read_text(args.text_file))
    if command == "list-candidates": return core.list_candidates(args.position_id)
    if command == "get-candidate": return core.get_candidate(args.id)
    if command == "save-resume-analysis": return core.save_resume_analysis(args.candidate_id, read_json(args.json_file))
    if command == "create-meeting":
        return core.create_meeting(args.candidate_id, args.subject, args.start, args.end, args.consent_confirmed)
    if command == "sync-meeting": return core.sync_meeting(args.interview_id)
    if command == "get-interview": return core.get_interview(args.id)
    if command == "save-interview-analysis": return core.save_interview_analysis(args.interview_id, read_json(args.json_file))
    if command == "update-question": return core.update_question(args.id, args.status, args.note)
    if command == "save-decision": return core.save_decision(args.interview_id, args.decision, args.note)
    if command == "serve":
        from dashboard import serve
        serve(args.host, args.port)
        return None
    raise ValueError(f"unknown command: {command}")


def main() -> int:
    try:
        result = execute(parser().parse_args())
        if result is not None:
            print(json.dumps({"ok": True, "result": result}, ensure_ascii=False, indent=2))
        return 0
    except Exception as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
