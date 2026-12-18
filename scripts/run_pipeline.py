"""一条命令跑完整流水线：解析 → 规划 → 建稿 → 导出 → 核对 → result.json → 契约守卫。

用法：
    python scripts/run_pipeline.py --case case.json --work work
返回：
    stdout 逐阶段 JSON 以及最终汇总 {status, pages, coverage, pdf, guard}
退出码：
    0 result.json 合法；2 解析致命失败或契约不通过
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common
from common import write_json

HERE = Path(__file__).resolve().parent


def call(script, args):
    cmd = [sys.executable, str(HERE / script)] + args
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    out = (proc.stdout or "").strip().splitlines()
    payload = out[-1] if out else "{}"
    try:
        parsed = json.loads(payload)
    except json.JSONDecodeError:
        parsed = {"raw": payload}
    sys.stderr.write("[%s] rc=%d %s\n" % (script, proc.returncode, payload[:300]))
    if proc.returncode not in (0, 1, 3):
        sys.stderr.write((proc.stderr or "")[-2000:] + "\n")
    return proc.returncode, parsed


def existing_artifacts(work):
    """只返回真实存在的中间产物；失败出口不得留下悬空引用。"""
    artifacts = {}
    for key, name in (
        ("paper_index", "paper_index.json"),
        ("page_plan", "page_plan.json"),
        ("evidence_map", "evidence_map.json"),
        ("notes", "notes.md"),
        ("deck_snapshot", "deck_snapshot.json"),
        ("fit_report", "fit_report.json"),
        ("deviations", "deviations.json"),
        ("table_check", "table_check.json"),
        ("build_report", "build_report.json"),
        ("pdf_report", "pdf_report.json"),
    ):
        path = work / name
        if path.exists() and path.stat().st_size > 0:
            artifacts[key] = str(path)
    preview = work / "preview.png"
    if preview.exists() and preview.stat().st_size > 0:
        artifacts["preview"] = str(preview)
    return artifacts


def abort_result(case, work, index, reason):
    """解析期终止的失败出口。

    契约 required_fields 里 pptx_path / pdf_path / pdf_page_count 必须非 null：
    用 not_generated 哨兵与 0 表示“未生成”，同时保证 artifacts 只引用真实文件。
    """
    artifacts = existing_artifacts(work)
    limits = ["PIPELINE_ABORTED", "no_deck_generated:%s" % reason]
    if not artifacts:
        limits.append("NO_ARTIFACTS_GENERATED")
    else:
        limits.append("ARTIFACTS_PARTIAL:%s" % ",".join(sorted(artifacts)))
    result = {
        "case_id": case["case_id"],
        "task": case.get("task", "paper_to_ppt"),
        "status": "failed",
        "pptx_path": common.NOT_GENERATED,
        "pdf_path": common.NOT_GENERATED,
        "page_count": 0,
        "planned_page_count": 0,
        "pdf_page_count": 0,
        "page_count_source": "none",
        "pages": [],
        "artifacts": artifacts,
        "failures": [{"code": reason, "detail": "解析阶段终止，未生成演示稿"}],
        "uncertainties": ["未能进入建稿阶段，页面级信息不可用"],
        "limits": limits,
        "versions": [],
    }
    write_json(work / "result.json", result)
    return result


def run_import(case, case_path, work, args):
    """导入已有 deck：只改版式与页序，内容签名必须 8/8 不变。"""
    case_args = ["--case", str(case_path), "--work", str(work)]
    rc, build = call("starting_deck.py", case_args + ["--out", str(work / "deck.pptx")])
    if rc != 0:
        result = abort_result(case, work, build, "STARTING_DECK_FAILED")
        call("contract_guard.py", ["--case", str(case_path), "--result", str(work / "result.json")])
        print(json.dumps({"status": "failed", "pages": 0, "reason": "STARTING_DECK_FAILED"}, ensure_ascii=False))
        return 2

    pdf_ok = False
    if not args.skip_pdf:
        rc, pdf = call(
            "pdf_export.py",
            ["--pptx", str(work / "deck.pptx"), "--pdf", str(work / "deck.pdf"), "--report", str(work / "pdf_report.json")],
        )
        pdf_ok = rc == 0 and bool(pdf.get("ok"))
    else:
        write_json(work / "pdf_report.json", {"ok": False, "reason": "SKIPPED", "pdf": None, "method": "skipped"})

    call("fit_check.py", ["--work", str(work), "--pdf", str(work / "pdf_report.json")])
    call("table_check.py", ["--work", str(work), "--pptx", str(work / "deck.pptx")])
    if pdf_ok:
        call("pdf_overflow.py", ["--work", str(work), "--pdf", str(work / "deck.pdf")])
    else:
        write_json(work / "pdf_overflow.json", {"ok": False, "reason": "PDF_SKIPPED", "real_overflow_pages": []})
    call("starting_deck.py", case_args + ["--finalize"])
    rc, guard = call("contract_guard.py", ["--case", str(case_path), "--result", str(work / "result.json"), "--index", str(work / "paper_index.json")])
    result = common.read_json(work / "result.json")
    summary = {
        "status": result["status"],
        "pages": result["page_count"],
        "layout_changes": result.get("import", {}).get("layout_changes"),
        "content_pass": result.get("import", {}).get("content_signature_pass"),
        "pdf": common.is_generated(result.get("pdf_path")),
        "guard": bool(guard.get("ok")),
        "errors": guard.get("errors", []),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if (guard.get("ok") and result["status"] in ("ok", "partial")) else 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--work", default="work")
    ap.add_argument("--skip-pdf", action="store_true")
    args = ap.parse_args()

    case_path = Path(args.case).resolve()
    case = common.load_case(case_path)
    work = Path(args.work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    case_args = ["--case", str(case_path), "--work", str(work)]

    if case.get("starting_deck"):
        return run_import(case, case_path, work, args)

    rc, idx = call("paper_index.py", case_args)
    if rc != 0 or not idx.get("ok", False):
        reason = idx.get("reason") or "INDEX_FAILED"
        result = abort_result(case, work, idx, reason)
        rc2, guard = call("contract_guard.py", ["--case", str(case_path), "--result", str(work / "result.json")])
        print(json.dumps({"status": result["status"], "pages": 0, "reason": reason, "guard": guard.get("ok", False)}, ensure_ascii=False))
        return 0 if guard.get("ok") else 2

    call("conflict_check.py", ["--work", str(work)])
    rc, plan = call("page_plan.py", case_args + ["--index", str(work / "paper_index.json")])
    if rc != 0:
        result = abort_result(case, work, idx, "PLAN_FAILED")
        rc2, guard = call("contract_guard.py", ["--case", str(case_path), "--result", str(work / "result.json")])
        print(json.dumps({"status": "failed", "pages": 0, "reason": "PLAN_FAILED", "guard": guard.get("ok", False)}, ensure_ascii=False))
        return 0 if guard.get("ok") else 2

    call("deck_build.py", case_args + ["--out", str(work / "deck.pptx")])

    pdf_ok = False
    if not args.skip_pdf:
        rc, pdf = call(
            "pdf_export.py",
            ["--pptx", str(work / "deck.pptx"), "--pdf", str(work / "deck.pdf"), "--report", str(work / "pdf_report.json")],
        )
        pdf_ok = rc == 0 and bool(pdf.get("ok"))
    else:
        write_json(work / "pdf_report.json", {"ok": False, "reason": "SKIPPED", "pdf": None, "method": "skipped"})

    call("fit_check.py", ["--work", str(work), "--pdf", str(work / "pdf_report.json")])
    call("table_check.py", ["--work", str(work), "--pptx", str(work / "deck.pptx")])
    if pdf_ok:
        call("pdf_overflow.py", ["--work", str(work), "--pdf", str(work / "deck.pdf")])
    else:
        write_json(work / "pdf_overflow.json", {"ok": False, "reason": "PDF_SKIPPED", "real_overflow_pages": []})
    call("make_result.py", case_args + ["--out", str(work / "result.json")])
    rc, guard = call("contract_guard.py", ["--case", str(case_path), "--result", str(work / "result.json"), "--index", str(work / "paper_index.json")])

    result = common.read_json(work / "result.json")
    summary = {
        "status": result["status"],
        "pages": result["page_count"],
        "planned_pages": result.get("planned_page_count"),
        "pdf_pages": result.get("pdf_page_count"),
        "page_count_source": result.get("page_count_source"),
        "slot_fill_rate": result.get("evidence", {}).get("slot_fill_rate"),
        "coverage_status": result.get("coverage_status"),
        "pdf": common.is_generated(result.get("pdf_path")),
        "guard": bool(guard.get("ok")),
        "errors": guard.get("errors", []),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if (guard.get("ok") and result["status"] in ("ok", "partial")) else 2


if __name__ == "__main__":
    sys.exit(main())