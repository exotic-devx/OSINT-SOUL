"""JSON, HTML, and PDF report exporters for OSINT SOUL."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Iterable

from .config import APP_NAME, APP_VERSION
from .models import ResultStatus, ScanRecord, SearchResult, utc_now_iso


def export_json(
    output_path: Path | str,
    scan: ScanRecord,
    results: Iterable[SearchResult],
) -> Path:
    """Export a scan and its results as structured UTF-8 JSON."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    result_list = [r.to_dict() for r in results]
    payload = {
        "application": APP_NAME,
        "version": APP_VERSION,
        "exported_at": utc_now_iso(),
        "scan": scan.to_dict(),
        "results": result_list,
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def export_html(
    output_path: Path | str,
    scan: ScanRecord,
    results: Iterable[SearchResult],
) -> Path:
    """Export a polished dark-themed standalone HTML intelligence report."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows_list = list(results)
    found_count = sum(1 for r in rows_list if r.status == ResultStatus.FOUND.value)
    info_count = sum(1 for r in rows_list if r.status == ResultStatus.INFO.value)
    err_count = sum(
        1 for r in rows_list if r.status in (ResultStatus.ERROR.value, ResultStatus.RATE_LIMITED.value)
    )

    def _badge_class(status: str) -> str:
        return {
            "found": "badge-found",
            "info": "badge-info",
            "rate_limited": "badge-warn",
            "error": "badge-err",
        }.get(status, "badge-muted")

    table_rows_html = []
    for r in rows_list:
        safe_url = html.escape(r.url, quote=True)
        url_cell = (
            f'<a href="{safe_url}" target="_blank" rel="noopener noreferrer">{safe_url}</a>'
            if r.url.startswith(("http://", "https://"))
            else "—"
        )
        table_rows_html.append(
            f"""
            <tr>
              <td>{html.escape(r.platform)}</td>
              <td><span class="badge {_badge_class(r.status)}">{html.escape(r.status.replace('_', ' ').upper())}</span></td>
              <td>{html.escape(r.source_tool)}</td>
              <td>{url_cell}</td>
              <td>{html.escape(r.details)}</td>
            </tr>
            """
        )

    rows_block = "\n".join(table_rows_html) or (
        '<tr><td colspan="5" class="empty">No results recorded for this scan.</td></tr>'
    )

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(APP_NAME)} Report — {html.escape(scan.normalized_query)}</title>
<style>
  :root {{
    color-scheme: dark;
    --bg: #070709;
    --panel: rgba(255,255,255,0.045);
    --border: rgba(255,255,255,0.12);
    --text: #f5f5f7;
    --muted: #a1a1aa;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 36px 24px;
    font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
    background: radial-gradient(circle at top left, rgba(255,255,255,0.06), transparent 40%), var(--bg);
    color: var(--text);
    line-height: 1.5;
  }}
  .container {{ max-width: 1120px; margin: 0 auto; }}
  .header {{
    padding: 24px 28px;
    border-radius: 16px;
    background: var(--panel);
    border: 1px solid var(--border);
    margin-bottom: 20px;
  }}
  .brand {{ font-size: 12px; letter-spacing: 0.22em; color: var(--muted); text-transform: uppercase; }}
  h1 {{ margin: 8px 0 6px; font-size: 26px; font-weight: 600; }}
  .meta {{ color: var(--muted); font-size: 13px; }}
  .stats {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
    gap: 12px;
    margin-bottom: 20px;
  }}
  .stat {{
    padding: 16px 18px;
    border-radius: 14px;
    background: var(--panel);
    border: 1px solid var(--border);
  }}
  .stat-val {{ font-size: 24px; font-weight: 600; }}
  .stat-lbl {{ font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.08em; }}
  .card {{
    border-radius: 16px;
    background: var(--panel);
    border: 1px solid var(--border);
    overflow: hidden;
  }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ padding: 12px 14px; text-align: left; border-bottom: 1px solid rgba(255,255,255,0.07); vertical-align: top; }}
  th {{ font-size: 11px; letter-spacing: 0.1em; text-transform: uppercase; color: var(--muted); background: rgba(255,255,255,0.03); }}
  tr:hover td {{ background: rgba(255,255,255,0.03); }}
  a {{ color: #e4e4e7; text-decoration: none; border-bottom: 1px solid rgba(255,255,255,0.25); word-break: break-all; }}
  a:hover {{ color: #ffffff; border-bottom-color: #ffffff; }}
  .badge {{ display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 600; letter-spacing: 0.04em; border: 1px solid var(--border); }}
  .badge-found {{ background: rgba(255,255,255,0.16); color: #ffffff; border-color: rgba(255,255,255,0.45); }}
  .badge-info {{ background: rgba(255,255,255,0.08); color: #d4d4d8; }}
  .badge-warn {{ background: rgba(250,204,21,0.12); color: #fde68a; border-color: rgba(250,204,21,0.35); }}
  .badge-err {{ background: rgba(248,113,113,0.12); color: #fecaca; border-color: rgba(248,113,113,0.35); }}
  .badge-muted {{ background: rgba(255,255,255,0.04); color: #a1a1aa; }}
  .empty {{ text-align: center; color: var(--muted); padding: 28px; }}
  .footer {{ margin-top: 20px; font-size: 12px; color: var(--muted); text-align: center; }}
</style>
</head>
<body>
  <div class="container">
    <div class="header">
      <div class="brand">{html.escape(APP_NAME)} v{html.escape(APP_VERSION)} • Intelligence Report</div>
      <h1>{html.escape(scan.normalized_query)}</h1>
      <div class="meta">
        Module: <strong>{html.escape(scan.module.upper())}</strong> &nbsp;|&nbsp;
        Type: <strong>{html.escape(scan.input_type.upper())}</strong> &nbsp;|&nbsp;
        Status: <strong>{html.escape(scan.status.upper())}</strong> &nbsp;|&nbsp;
        Duration: <strong>{scan.duration_seconds:.2f}s</strong> &nbsp;|&nbsp;
        Exported: <strong>{html.escape(utc_now_iso())}</strong>
      </div>
      {f'<div class="meta" style="margin-top:8px;">{html.escape(scan.summary)}</div>' if scan.summary else ''}
    </div>
    <div class="stats">
      <div class="stat"><div class="stat-val">{len(rows_list)}</div><div class="stat-lbl">Total Entries</div></div>
      <div class="stat"><div class="stat-val">{found_count}</div><div class="stat-lbl">Found Matches</div></div>
      <div class="stat"><div class="stat-val">{info_count}</div><div class="stat-lbl">Metadata Items</div></div>
      <div class="stat"><div class="stat-val">{err_count}</div><div class="stat-lbl">Limited / Errors</div></div>
    </div>
    <div class="card">
      <table>
        <thead>
          <tr><th>Platform / Field</th><th>Status</th><th>Source Tool</th><th>URL</th><th>Details</th></tr>
        </thead>
        <tbody>
          {rows_block}
        </tbody>
      </table>
    </div>
    <div class="footer">
      Generated locally by {html.escape(APP_NAME)}. Only publicly available sources and authorized searches are displayed.
    </div>
  </div>
</body>
</html>
"""
    path.write_text(doc, encoding="utf-8")
    return path


def export_pdf(
    output_path: Path | str,
    scan: ScanRecord,
    results: Iterable[SearchResult],
) -> Path:
    """Export a clean vector PDF report using ReportLab."""
    from reportlab.lib import colors  # type: ignore[import-untyped]
    from reportlab.lib.pagesizes import A4, landscape  # type: ignore[import-untyped]
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # type: ignore[import-untyped]
    from reportlab.lib.units import mm  # type: ignore[import-untyped]
    from reportlab.platypus import (  # type: ignore[import-untyped]
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows_list = list(results)

    doc = SimpleDocTemplate(
        str(path),
        pagesize=landscape(A4),
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"{APP_NAME} Report - {scan.normalized_query}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "SoulTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=18,
        textColor=colors.HexColor("#111114"),
        spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "SoulSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        textColor=colors.HexColor("#52525b"),
        spaceAfter=10,
    )
    cell_style = ParagraphStyle(
        "SoulCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#18181b"),
        wordWrap="CJK",
    )
    hdr_style = ParagraphStyle(
        "SoulHdr",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8,
        textColor=colors.white,
    )

    found_count = sum(1 for r in rows_list if r.status == ResultStatus.FOUND.value)
    elements = [
        Paragraph(f"{APP_NAME} v{APP_VERSION} — Intelligence Report", title_style),
        Paragraph(
            f"Target: <b>{html.escape(scan.normalized_query)}</b> &nbsp;|&nbsp; "
            f"Module: <b>{html.escape(scan.module.upper())}</b> &nbsp;|&nbsp; "
            f"Type: <b>{html.escape(scan.input_type.upper())}</b> &nbsp;|&nbsp; "
            f"Status: <b>{html.escape(scan.status.upper())}</b> &nbsp;|&nbsp; "
            f"Found: <b>{found_count}</b> / {len(rows_list)} &nbsp;|&nbsp; "
            f"Duration: <b>{scan.duration_seconds:.2f}s</b> &nbsp;|&nbsp; "
            f"Exported: {html.escape(utc_now_iso())}",
            sub_style,
        ),
    ]
    if scan.summary:
        elements.append(Paragraph(html.escape(scan.summary), sub_style))
    elements.append(Spacer(1, 6))

    data = [[
        Paragraph("Platform / Field", hdr_style),
        Paragraph("Status", hdr_style),
        Paragraph("Source", hdr_style),
        Paragraph("URL", hdr_style),
        Paragraph("Details", hdr_style),
    ]]
    if rows_list:
        for r in rows_list:
            data.append([
                Paragraph(html.escape(r.platform), cell_style),
                Paragraph(html.escape(r.status.replace("_", " ").upper()), cell_style),
                Paragraph(html.escape(r.source_tool), cell_style),
                Paragraph(html.escape(r.url or "—"), cell_style),
                Paragraph(html.escape(r.details or "—"), cell_style),
            ])
    else:
        data.append([
            Paragraph("No results recorded for this scan.", cell_style),
            "", "", "", "",
        ])

    col_widths = [46 * mm, 24 * mm, 32 * mm, 88 * mm, 78 * mm]
    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111114")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f4f5")]),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d4d4d8")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ])
    )
    elements.append(table)
    elements.append(Spacer(1, 10))
    elements.append(
        Paragraph(
            f"Generated locally by {APP_NAME}. Data originates solely from public sources and authorized searches.",
            sub_style,
        )
    )

    doc.build(elements)
    return path
