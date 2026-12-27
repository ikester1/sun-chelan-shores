"""One universal 4 x 2.5 inch commissioning sticker; no site or device variants."""

import argparse
from pathlib import Path
import sys
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.pdfgen import canvas

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core.local_access import WIFI_SSID, MONITOR_URL

WIFI_PAYLOAD = "WIFI:T:nopass;S:" + WIFI_SSID + ";;"


# Preserve a quiet zone and identical encoded values at every installation.
def qr(pdf, value, x, y):
    code = QrCodeWidget(value)
    x0, y0, x1, y1 = code.getBounds()
    scale = 92 / (x1 - x0)
    drawing = Drawing(92, 92, transform=[scale, 0, 0, scale, -x0 * scale, -y0 * scale])
    drawing.add(code)
    renderPDF.draw(drawing, pdf, x, y)


# This printable proof is not commissioning evidence or authority to change connection identity.
def build(output):
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(output), pagesize=(288, 180), invariant=1)
    pdf.setTitle("Universal Septic Monitor Label - Commissioning Proof")
    pdf.setFillColorRGB(0.06, 0.24, 0.20)
    pdf.setFont("Helvetica-Bold", 15)
    pdf.drawCentredString(144, 160, "SEPTIC MONITOR")
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawCentredString(70, 137, "1  Join Wi-Fi")
    pdf.drawCentredString(216, 137, "2  Open Monitor")
    qr(pdf, WIFI_PAYLOAD, 24, 40)
    qr(pdf, MONITOR_URL, 170, 40)
    pdf.setFont("Helvetica", 9)
    pdf.drawCentredString(70, 28, WIFI_SSID)
    pdf.drawCentredString(216, 28, "If page doesn't open")
    pdf.setFont("Helvetica", 8)
    pdf.drawCentredString(70, 17, "No Wi-Fi password needed")
    pdf.drawCentredString(216, 17, "automatically")
    pdf.setFont("Helvetica", 5.5)
    pdf.drawCentredString(
        144, 5, "COMMISSIONING PROOF - verify offline connection on hardware before final printing"
    )
    pdf.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.output)
