"""
QR Code generator for non-revealing voter participation receipts.
"""

import base64
import io
import json
import qrcode


def generate_receipt_qr_data_url(receipt_code: str, election_id: str, voted_at: str) -> str:
    """
    Generate a base64 PNG data URL for a participation verification QR code.
    NEVER encodes candidate_id or voter choice.
    """
    payload = json.dumps(
        {
            "issuer": "SmartVote",
            "type": "participation_receipt",
            "receipt_code": receipt_code,
            "election_id": election_id,
            "voted_at": voted_at,
        },
        separators=(",", ":"),
    )

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#14213D", back_color="#FFFFFF")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"
