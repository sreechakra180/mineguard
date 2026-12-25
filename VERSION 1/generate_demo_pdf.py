"""
Generate high-polish, crystal-clear PDF guide for MineGuard demo.
"""

from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether, HRFlowable
)
from reportlab.pdfgen import canvas
from pathlib import Path

PDF_PATH = Path(r"VERSION 1\MineGuard_Simple_Demo_Guide.pdf")

class NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_number(num_pages)
            super().showPage()
        super().save()

    def draw_page_number(self, page_count):
        self.saveState()
        self.setFont("Helvetica", 8.5)
        self.setFillColor(colors.HexColor("#64748b"))
        self.drawString(54, 32, "MineGuard — Distributed Ground Deformation Intelligence Guide")
        self.drawRightString(612 - 54, 32, f"Page {self._pageNumber} of {page_count}")
        self.setStrokeColor(colors.HexColor("#cbd5e1"))
        self.setLineWidth(0.5)
        self.line(54, 44, 612 - 54, 44)
        self.restoreState()

def build_pdf():
    doc = SimpleDocTemplate(
        str(PDF_PATH),
        pagesize=letter,
        leftMargin=48,
        rightMargin=48,
        topMargin=36,
        bottomMargin=44
    )

    styles = getSampleStyleSheet()
    
    c_primary = colors.HexColor("#0f172a") # Slate
    c_accent = colors.HexColor("#0284c7")  # Cyan/Blue
    c_emerald = colors.HexColor("#059669") # Green

    title_style = ParagraphStyle(
        'DocTitle',
        fontName='Helvetica-Bold',
        fontSize=22,
        leading=26,
        textColor=c_primary,
        spaceAfter=4
    )

    subtitle_style = ParagraphStyle(
        'DocSubtitle',
        fontName='Helvetica',
        fontSize=11,
        leading=15,
        textColor=c_accent,
        spaceAfter=10
    )

    h1_style = ParagraphStyle(
        'H1',
        fontName='Helvetica-Bold',
        fontSize=13,
        leading=17,
        textColor=c_primary,
        spaceBefore=10,
        spaceAfter=6
    )

    h2_style = ParagraphStyle(
        'H2',
        fontName='Helvetica-Bold',
        fontSize=10.5,
        leading=14,
        textColor=c_accent,
        spaceBefore=8,
        spaceAfter=4
    )

    body_style = ParagraphStyle(
        'Body',
        fontName='Helvetica',
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#334155"),
        spaceAfter=5
    )

    bullet_style = ParagraphStyle(
        'Bullet',
        fontName='Helvetica',
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#334155"),
        leftIndent=12,
        spaceAfter=4
    )

    code_style = ParagraphStyle(
        'Code',
        fontName='Courier-Bold',
        fontSize=10,
        leading=13,
        textColor=colors.HexColor("#0284c7")
    )

    story = []

    # Title Banner
    story.append(Paragraph("MineGuard — Quick & Simple Demo Guide", title_style))
    story.append(Paragraph("How to Connect Phones and Give a World-Class Live Demo in 5 Minutes", subtitle_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=c_accent, spaceAfter=10))

    # Section 1
    story.append(Paragraph("1. What is MineGuard? (Explain Like I'm 5)", h1_style))
    story.append(Paragraph(
        "Imagine an underground coal or metal mine. If the rocks or ground start shifting, shaking, or sinking, miners can get trapped. "
        "<b>MineGuard turns everyday smartphones into smart ground sensors!</b> "
        "The phones continuously measure tiny vibrations and tilt angles, send the motion data to a central laptop, and an <b>AI Brain</b> "
        "detects dangerous ground movements instantly — sounding emergency alarms and vibrating the phones of miners nearby.",
        body_style
    ))
    story.append(Spacer(1, 4))

    box_data = [
        [
            Paragraph(
                "<b>The Golden Rule of the Black-Box AI Experiment:</b><br/>"
                "• The laptop AI <b>NEVER</b> knows in advance what event you trigger.<br/>"
                "• The phone only sends raw motion & angle numbers every 10 seconds.<br/>"
                "• The AI Brain has to infer the hazard type, danger level, and affected zone completely blind!",
                body_style
            )
        ]
    ]
    box_table = Table(box_data, colWidths=[504])
    box_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#eff6ff")),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#93c5fd")),
        ('PADDING', (0,0), (-1,-1), 8),
    ]))
    story.append(box_table)
    story.append(Spacer(1, 8))

    # Section 2
    story.append(Paragraph("2. Preparation: Connect Everything to Wi-Fi", h1_style))
    story.append(Paragraph("<b>Step 1:</b> Connect your Laptop and all 1 to 4 Mobile Phones to the <b>same Wi-Fi</b> network.", bullet_style))
    story.append(Paragraph("<i>(Tip: If no Wi-Fi router is nearby, turn on Mobile Hotspot on one phone and connect your laptop and other phones to it!)</i>", bullet_style))
    story.append(Paragraph("<b>Step 2:</b> Your Laptop's current Wi-Fi IP address is: <b><font color='#0284c7'>10.147.226.190</font></b>", bullet_style))
    story.append(Spacer(1, 8))

    # Section 3
    story.append(Paragraph("3. Starting the AI Server & Dashboard", h1_style))
    story.append(Paragraph("On your laptop, the AI backend runs automatically. Open the main control center at:", body_style))
    
    dash_box = [
        [
            Paragraph("<b>Laptop Dashboard URL:</b>", body_style),
            Paragraph("<b>http://localhost:8765</b>", code_style)
        ]
    ]
    t_dash = Table(dash_box, colWidths=[150, 354])
    t_dash.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#f1f5f9")),
        ('PADDING', (0,0), (-1,-1), 6),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#cbd5e1")),
    ]))
    story.append(t_dash)
    story.append(Spacer(1, 4))
    story.append(Paragraph("You will see a high-tech dark dashboard with live charts, spatial risk map, and AI event logs.", body_style))
    story.append(Spacer(1, 10))

    # Page Break for clean multi-page presentation
    story.append(PageBreak())

    # Section 4
    story.append(Paragraph("4. Connecting the Phones (Zero Installation Required!)", h1_style))
    story.append(Paragraph(
        "Open Chrome or Safari on each phone and type this address in the browser bar:",
        body_style
    ))

    url_box = [
        [Paragraph("<font size='11'><b>http://10.147.226.190:8765/mobile.html</b></font>", code_style)]
    ]
    t_url = Table(url_box, colWidths=[504])
    t_url.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#f0fdf4")),
        ('BOX', (0,0), (-1,-1), 1.5, colors.HexColor("#22c55e")),
        ('PADDING', (0,0), (-1,-1), 8),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
    ]))
    story.append(t_url)
    story.append(Spacer(1, 8))

    story.append(Paragraph("<b>Configure each phone as follows:</b>", h2_style))

    phone_table_data = [
        ["Device", "Dropdown Selection", "Mine Location", "Action in Demo"],
        ["Phone 1", "MG-01 (Zone A)", "Tunnel Section 1", "Pick up & Shake (Simulate Earthquake)"],
        ["Phone 2", "MG-02 (Zone A)", "Tunnel Section 1", "Keep on Table (Watch nearby alert)"],
        ["Phone 3", "MG-03 (Zone B)", "Tunnel Section 2", "Slowly Tilt 45 deg (Simulate Ground Slide)"],
        ["Phone 4", "MG-04 (Zone C)", "Safe Evacuation Zone", "Keep Resting (Stays Green / Normal)"],
    ]
    t_phones = Table(phone_table_data, colWidths=[60, 120, 114, 210])
    t_phones.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#0f172a")),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,0), 8.5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 5),
        ('TOPPADDING', (0,0), (-1,-1), 5),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor("#f8fafc")]),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#e2e8f0")),
    ]))
    story.append(t_phones)
    story.append(Spacer(1, 8))

    story.append(Paragraph("<b>On every phone:</b>", h2_style))
    story.append(Paragraph("1. Tap the button: <b>START SENSORS & TRANSMIT</b>.", bullet_style))
    story.append(Paragraph("2. When prompted by the browser for motion sensor access, tap <b>Allow</b>.", bullet_style))
    story.append(Paragraph("3. The status turns <b>CONNECTED (Green)</b> and live sensor numbers begin streaming.", bullet_style))
    story.append(Spacer(1, 10))

    # Section 5
    story.append(Paragraph("5. Step-by-Step Live Demo Script (3-Minute Walkthrough)", h1_style))
    story.append(Paragraph("Follow this exact sequence when showing the project to judges or an evaluator:", body_style))

    demo_steps = [
        [
            Paragraph("<b>Phase 1: Baseline Stability</b><br/>"
                      "• Show all phones resting flat on the table.<br/>"
                      "• Point to Laptop Dashboard: All nodes show <b>GREEN (NORMAL)</b> with anomaly scores below 0.2.<br/>"
                      "• <i>Say: 'The AI model confirms ground equilibrium and stable mine conditions.'</i>", body_style)
        ],
        [
            Paragraph("<b>Phase 2: Sudden Ground Hazard (Shake Phone 1)</b><br/>"
                      "• Pick up Phone 1 (MG-01) and shake it firmly for 5 seconds.<br/>"
                      "• Within 10 seconds, watch the Laptop Dashboard:<br/>"
                      "  - Node MG-01 lights up <b>RED (HIGH RISK)</b>.<br/>"
                      "  - AI Event Classifier outputs: <b>SHAKE · VERY_LARGE (Confidence: 99%)</b>.<br/>"
                      "  - NLP Explainer writes a plain-English explanation automatically.<br/>"
                      "  - Phone 1 screen turns RED with haptic vibration.", body_style)
        ],
        [
            Paragraph("<b>Phase 3: Spatial Correlation (Nearby Phone 2 Alert)</b><br/>"
                      "• Point to Phone 2 (MG-02) in Zone A (which was untouched on the table).<br/>"
                      "• Notice that Phone 2 escalates to <b>WATCH/ELEVATED</b> because of its spatial proximity.<br/>"
                      "• <i>Say: 'Our Inverse Distance Weighting (IDW) spatial engine automatically alerts adjacent tunnels.'</i>", body_style)
        ],
        [
            Paragraph("<b>Phase 4: Progressive Subsidence (Phone 3)</b><br/>"
                      "• Tilt Phone 3 slowly by 45 degrees.<br/>"
                      "• The AI distinguishes between vibrations and tilt, classifying it as <b>MOVEMENT / PROGRESSIVE</b> deformation.", body_style)
        ],
    ]

    t_demo = Table(demo_steps, colWidths=[504])
    t_demo.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#f8fafc")),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#cbd5e1")),
        ('PADDING', (0,0), (-1,-1), 7),
        ('LINEBELOW', (0,0), (-1,-2), 0.5, colors.HexColor("#e2e8f0")),
    ]))
    story.append(t_demo)
    story.append(Spacer(1, 10))

    story.append(Paragraph("• <b>Dual AI Engine:</b> Isolation Forest + PyTorch Autoencoder running smoothly on standard CPU hardware.", bullet_style))
    story.append(Paragraph("• <b>High Accuracy:</b> 99.5% Macro F1 Event Classification across 6 critical mine hazard patterns.", bullet_style))
    story.append(Paragraph("• <b>Black-Box Blind Inference:</b> Genuine machine learning sensor fusion without hardcoded scripting.", bullet_style))
    story.append(Paragraph("• <b>Zero Extra Hardware:</b> Transforms miners' existing smartphones into an enterprise safety grid.", bullet_style))

    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"PDF successfully generated at: {PDF_PATH}")

if __name__ == "__main__":
    build_pdf()
