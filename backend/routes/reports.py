"""
Election Report Export API Routes (/api/reports/*).
"""

from flask import Blueprint, Response, g, jsonify, request

from middleware.auth import get_db, require_roles
from services.results_service import compute_election_tally
from services.supabase_client import SupabaseError
from utils.audit import record_audit_log
from utils.report_generator import generate_excel_report, generate_pdf_report
from utils.security import is_valid_uuid

reports_bp = Blueprint("reports", __name__, url_prefix="/api/reports")


@reports_bp.get("/election/<election_id>")
@require_roles("super_admin", "election_admin")
def export_election_report(election_id: str):
    if not is_valid_uuid(election_id):
        return jsonify({"error": "Validation Error", "message": "Invalid election ID."}), 400

    fmt = (request.args.get("format") or "pdf").lower().strip()
    if fmt not in ("pdf", "xlsx", "excel"):
        return jsonify({"error": "Validation Error", "message": "Format must be 'pdf' or 'xlsx'."}), 400

    db = get_db()
    try:
        election = db.select("elections", filters={"id": f"eq.{election_id}"}, single=True)
        if not election:
            return jsonify({"error": "Not Found", "message": "Election not found."}), 404

        tally = compute_election_tally(db, election)
        record_audit_log(
            db,
            action="REPORT_EXPORTED",
            actor_id=g.current_user["id"],
            actor_role=g.current_user["role"],
            resource_type="election",
            resource_id=election_id,
            details={"format": fmt},
        )

        if fmt == "pdf":
            pdf_bytes = generate_pdf_report(tally)
            return Response(
                pdf_bytes,
                mimetype="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="smartvote-report-{election_id[:8]}.pdf"'},
            )

        xlsx_bytes = generate_excel_report(tally)
        return Response(
            xlsx_bytes,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="smartvote-report-{election_id[:8]}.xlsx"'},
        )
    except SupabaseError as exc:
        return jsonify({"error": "Export Failed", "message": exc.message}), exc.status_code
