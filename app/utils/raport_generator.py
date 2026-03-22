import io
from datetime import datetime, timezone
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
from reportlab.lib.enums import TA_CENTER
from app.firestore.main import get_all_issues, get_all_pull_requests, get_all_push


def generate_raport():
    issues = get_all_issues()
    pull_requests = get_all_pull_requests()
    push = get_all_push()

    lines_issue = ["## Raport Issues\n"]
    lines_pull = ["## Raport Pull Requests\n"]
    lines_push = ["## Raport Push\n"]

    if not issues:
        print("[INFO] No issues in database.")
        lines_issue.append("None")
    if not pull_requests:
        print("[INFO] No pull requests in database.")
        lines_pull.append("None")
    if not push:
        print("[INFO] No pushes in database.")
        lines_push.append("None")

    for issue in issues:
        timings = issue.get('timings_ms') or {}
        timing_final = round(sum(v for k, v in timings.items() if k.endswith("_ms") and k != "total_ms"), 2)
        lines_issue.append(
            f"- Issue #{issue.get('issue_number')} | "
            f"{issue.get('owner')}/{issue.get('repo')} | "
            f"Status: {issue.get('status')} | "
            f"Error: {issue.get('error') or 'None'} | "
            f"Timestamp: {issue.get('timestamp') or 'None'} | "
            f"Timing Final: {timing_final} ms"
        )

    for pull in pull_requests:
        timings = pull.get('timings_ms') or {}
        timing_final = round(sum(v for k, v in timings.items() if k.endswith("_ms") and k != "total_ms"), 2)
        lines_pull.append(
            f"- PR #{pull.get('issue_number')} | "
            f"- PR id #{pull.get('pull_request_id')} | "
            f"{pull.get('owner')}/{pull.get('repo')} | "
            f"Status: {pull.get('status')} | "
            f"Error: {pull.get('error') or 'None'} | "
            f"Timestamp: {pull.get('timestamp') or 'None'} | "
            f"Timing Final: {timing_final} ms"
        )
    
    for pu in push:
        lines_push.append(
            f"{pu.get('owner')}/{pu.get('repo')} | "
            f"Status: {pu.get('status')} | "
            f"Changed files: {pu.get('changed_files_count')} | "
            f"Error: {pu.get('error') or 'None'} | "
            f"Timestamp: {pu.get('timestamp') or 'None'} | "
        )

    return "\n".join(lines_issue), "\n".join(lines_pull), "\n".join(lines_push)

def generate_raport_pdf(raport_issues: str, raport_pulls: str, raport_push: str) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20*mm,
        leftMargin=20*mm,
        topMargin=20*mm,
        bottomMargin=20*mm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("title", fontSize=18, fontName="Helvetica-Bold", alignment=TA_CENTER, spaceAfter=6)
    subtitle_style = ParagraphStyle("subtitle", fontSize=10, fontName="Helvetica", alignment=TA_CENTER, textColor=colors.grey, spaceAfter=14)
    section_style = ParagraphStyle("section", fontSize=13, fontName="Helvetica-Bold", spaceBefore=12, spaceAfter=6, textColor=colors.HexColor("#2c3e50"))
    item_style = ParagraphStyle("item", fontSize=9, fontName="Helvetica", spaceAfter=3, leftIndent=10)
    status_ok = ParagraphStyle("ok", fontSize=9, fontName="Helvetica", textColor=colors.HexColor("#27ae60"))
    status_err = ParagraphStyle("err", fontSize=9, fontName="Helvetica", textColor=colors.HexColor("#e74c3c"))

    story = []
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


    story.append(Paragraph("GitHub Bot — Raport Dzienny", title_style))
    story.append(Paragraph(now, subtitle_style))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#2c3e50")))
    story.append(Spacer(1, 10))

    def parse_and_render_section(section_title: str, raw: str):
        story.append(Paragraph(section_title, section_style))
        lines = [l for l in raw.split("\n") if l.startswith("- ")]
        if not lines:
            story.append(Paragraph("Brak danych.", item_style))
            return

        for line in lines:
            line = line.lstrip("- ")
            is_error = "Status: error" in line
            style = status_err if is_error else status_ok
            story.append(Paragraph(line, style))

        story.append(Spacer(1, 6))

    parse_and_render_section("Issues", raport_issues)
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.lightgrey))

    parse_and_render_section("Pull Requests", raport_pulls)
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.lightgrey))

    parse_and_render_section("Push", raport_push)

    doc.build(story)
    return buffer.getvalue()