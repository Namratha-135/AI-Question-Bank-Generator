import os
import json
from flask import Flask, render_template, request
from werkzeug.utils import secure_filename
from PyPDF2 import PdfReader
from dotenv import load_dotenv
from google import genai
from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from io import BytesIO
from flask import send_file
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet

load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

app = Flask(__name__)

latest_question_bank = None
latest_existing_questions = []

bloom_levels = [
    "Remember",
    "Understand",
    "Apply",
    "Analyze",
    "Evaluate",
    "Create"
]

@app.route("/")
def home():
    return render_template("index.html",bloom_labels=[],
        bloom_values=[]
    )



@app.route("/upload", methods=["POST"])
def upload():

    global latest_question_bank
    global latest_existing_questions

    if "file" not in request.files:
        return "No file selected"

    file = request.files["file"]

    if file.filename == "":
        return "Please select a PDF file"

    if not file.filename.lower().endswith(".pdf"):
        return "Only PDF files are allowed"

    filename = secure_filename(file.filename)

    try:
        # Get user preferences
        try:
            num_mcqs = int(request.form.get("num_mcqs", 5))
            num_descriptive = int(
                request.form.get("num_descriptive", 5)
            )
            total_marks = int(
                request.form.get("total_marks", 50)
            )

        except ValueError:
            return "Please enter valid whole numbers."

        # Validate user inputs
        if num_mcqs < 0 or num_descriptive < 0:
            return "Question counts cannot be negative."

        if num_mcqs + num_descriptive == 0:
            return "Please request at least one question."

        if total_marks < num_mcqs + num_descriptive:
            return "Total marks must be at least equal to the total number of questions."

        if num_descriptive == 0 and total_marks != num_mcqs:
            return "When there are no descriptive questions, total marks must equal the number of MCQs."

        # Extract text from PDF
        reader = PdfReader(file.stream)

        extracted_text = ""

        for page in reader.pages:
            page_text = page.extract_text()

            if page_text:
                extracted_text += page_text + "\n"

        if not extracted_text.strip():
            return "No selectable text found in this PDF."

        # Clean extracted text
        cleaned_text = clean_text(extracted_text)

        # Generate questions using Gemini
        question_bank = generate_question_bank(
            cleaned_text,
            num_mcqs,
            num_descriptive
        )

        # Check generated question count
        if (
            len(question_bank["mcqs"]) != num_mcqs
            or len(question_bank["descriptive"]) != num_descriptive
        ):
            return (
                "Gemini did not generate the requested number "
                "of questions. Please try again."
            )

        # Allocate marks
        question_bank = allocate_marks(
            question_bank,
            total_marks
        )

        # Generate summary
        summary = generate_summary(question_bank)

        # Store latest question bank
        latest_question_bank = question_bank

        # Extract existing questions from original PDF
        existing_questions = extract_existing_questions(
            extracted_text
        )

        latest_existing_questions = existing_questions

        # Initialize Bloom's level counts
        bloom_counts = {
            level: 0 for level in bloom_levels
        }

        # Count MCQ questions
        for mcq in question_bank["mcqs"]:
            level = mcq.get("bloom_level")

            if level in bloom_counts:
                bloom_counts[level] += 1

        # Count descriptive questions
        for item in question_bank["descriptive"]:
            level = item.get("bloom_level")

            if level in bloom_counts:
                bloom_counts[level] += 1

        # Display results
        return render_template(
            "index.html",
            filename=filename,
            mcqs=question_bank["mcqs"],
            descriptive=question_bank["descriptive"],
            existing_questions=existing_questions,
            bloom_labels=list(bloom_counts.keys()),
            bloom_values=list(bloom_counts.values()),
            summary=summary,
            num_mcqs=num_mcqs,
            num_descriptive=num_descriptive,
            total_marks=total_marks
        )

    except Exception as e:
        print("ERROR:", e)
        return f"Error occurred: {e}"

def clean_text(text):
    text = " ".join(text.split())
    return text

def extract_existing_questions(text):
    existing_questions = []
    sentences = text.split("\n")
    question_words = [
        "what", "why", "how",
        "when", "where", "who",
        "which", "explain", "describe", "define"
    ]
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        first_word = sentence.split()[0].lower()
        if sentence.endswith("?") or first_word in question_words:
            existing_questions.append(sentence)
    return existing_questions

def generate_question_bank(text, num_mcqs, num_descriptive):
    prompt = f"""
    You are an educational question paper generator.

    Read the following study material.

   Generate exactly:
1. {num_mcqs} multiple-choice questions.
2. {num_descriptive} descriptive questions.

    For each question, provide its Bloom's Taxonomy level.

    Use only these six levels:
    - Remember
    - Understand
    - Apply
    - Analyze
    - Evaluate
    - Create

    For each MCQ provide:
    - Question
    - Four options (A, B, C, D)
    - Correct answer
    - Bloom's level

    For each descriptive question provide:
    - Question
    - Bloom's level

    Return valid JSON in this format:

    {{
        "mcqs": [
            {{
                "question": "Question here",
                "options": {{
                    "A": "Option 1",
                    "B": "Option 2",
                    "C": "Option 3",
                    "D": "Option 4"
                }},
                "answer": "B",
                "bloom_level": "Remember"
            }}
        ],
        "descriptive": [
            {{
                "question": "Question here",
                "bloom_level": "Understand"
            }}
        ]
    }}

    Choose the Bloom's level based on the thinking skill
    required to answer the question, not just its wording.

    Use only information supported by the study material.

    Study material:
    {text}
    """

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config={
            "response_mime_type": "application/json"
        }
    )
    return json.loads(response.text)



def allocate_marks(question_bank, total_marks):

    mcqs = question_bank["mcqs"]
    descriptive = question_bank["descriptive"]

    # Every MCQ receives 1 mark
    for mcq in mcqs:
        mcq["marks"] = 1

    remaining_marks = total_marks - len(mcqs)

    if not descriptive:
        return question_bank

    # Give every descriptive question at least 1 mark
    remaining_marks -= len(descriptive)

    bloom_weights = {
        "Remember": 2,
        "Understand": 3,
        "Apply": 5,
        "Analyze": 6,
        "Evaluate": 8,
        "Create": 10
    }

    weights = [
        bloom_weights.get(item.get("bloom_level"), 2)
        for item in descriptive
    ]

    total_weight = sum(weights)

    # Distribute the remaining marks proportionally
    exact_shares = [
        (remaining_marks * weight) / total_weight
        for weight in weights
    ]

    extra_marks = [int(share) for share in exact_shares]

    # Distribute leftover marks using largest remainders
    leftover = remaining_marks - sum(extra_marks)

    remainders = [
        share - int(share) for share in exact_shares
    ]

    order = sorted(
        range(len(remainders)),
        key=lambda i: remainders[i],
        reverse=True
    )

    for i in order[:leftover]:
        extra_marks[i] += 1

    # Final descriptive marks
    for item, extra in zip(descriptive, extra_marks):
        item["marks"] = 1 + extra

    return question_bank

def generate_summary(question_bank):

    mcqs = question_bank["mcqs"]
    descriptive = question_bank["descriptive"]

    total_mcqs = len(mcqs)
    total_descriptive = len(descriptive)

    total_questions = total_mcqs + total_descriptive

    mcq_marks = sum(
        question.get("marks", 0) for question in mcqs
    )

    descriptive_marks = sum(
        question.get("marks", 0) for question in descriptive
    )

    total_marks = mcq_marks + descriptive_marks

    summary = {
        "total_questions": total_questions,
        "total_mcqs": total_mcqs,
        "total_descriptive": total_descriptive,
        "mcq_marks": mcq_marks,
        "descriptive_marks": descriptive_marks,
        "total_marks": total_marks
    }

    return summary




def create_word_file(question_bank):
    from docx import Document
    from docx.shared import Inches, Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.enum.section import WD_SECTION

    doc = Document()

    # Page margins
    section = doc.sections[0]
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.7)
    section.left_margin = Inches(0.65)
    section.right_margin = Inches(0.65)

    # Default font
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Arial"
    normal_style.font.size = Pt(10)
    normal_style.font.color.rgb = RGBColor(37, 38, 65)

    # Helper: cell background color
    def set_cell_shading(cell, fill):
        shading = OxmlElement("w:shd")
        shading.set(qn("w:fill"), fill)
        cell._tc.get_or_add_tcPr().append(shading)

    # Helper: cell margins
    def set_cell_margins(cell):
        tc = cell._tc
        tcPr = tc.get_or_add_tcPr()

        margins = OxmlElement("w:tcMar")

        for margin in ["top", "start", "bottom", "end"]:
            node = OxmlElement(f"w:{margin}")
            node.set(qn("w:w"), "120")
            node.set(qn("w:type"), "dxa")
            margins.append(node)

        tcPr.append(margins)

    # Title
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(5)

    run = title.add_run("AI GENERATED QUESTION PAPER")
    run.bold = True
    run.font.name = "Arial"
    run.font.size = Pt(21)
    run.font.color.rgb = RGBColor(55, 48, 163)

    # Subtitle
    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(20)

    run = subtitle.add_run(
        "Generated using Gemini AI and Bloom's Taxonomy"
    )
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(119, 119, 119)

    # Create table
    table = doc.add_table(rows=1, cols=3)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table.style = "Table Grid"

    table.columns[0].width = Inches(4.5)
    table.columns[1].width = Inches(1.7)
    table.columns[2].width = Inches(0.7)

    # Header
    headers = ["QUESTIONS", "BLOOM'S LEVEL", "MARKS"]

    for index, heading in enumerate(headers):
        cell = table.rows[0].cells[index]
        cell.text = heading
        cell.width = table.columns[index].width
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER

        set_cell_shading(cell, "4338CA")
        set_cell_margins(cell)

        for paragraph in cell.paragraphs:
            paragraph.paragraph_format.space_after = Pt(0)

            for run in paragraph.runs:
                run.bold = True
                run.font.size = Pt(10)
                run.font.color.rgb = RGBColor(255, 255, 255)

    # Repeat header on subsequent pages
    trPr = table.rows[0]._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    trPr.append(tbl_header)

    # Add question rows
    all_questions = []

    for mcq in question_bank["mcqs"]:
        question_text = str(mcq["question"])

        for key, value in mcq["options"].items():
            question_text += f"\n{key}. {value}"

        all_questions.append((
            question_text,
            mcq["bloom_level"],
            mcq["marks"]
        ))

    for item in question_bank["descriptive"]:
        all_questions.append((
            item["question"],
            item["bloom_level"],
            item["marks"]
        ))

    for index, (question, level, marks) in enumerate(
        all_questions, start=1
    ):
        cells = table.add_row().cells

        cells[0].width = Inches(4.5)
        cells[1].width = Inches(1.7)
        cells[2].width = Inches(0.7)

        for cell in cells:
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            set_cell_margins(cell)

        # Alternate row colors
        row_color = "FFFFFF" if index % 2 != 0 else "F5F5FF"

        for cell in cells:
            set_cell_shading(cell, row_color)

        # Question text
        paragraph = cells[0].paragraphs[0]
        paragraph.paragraph_format.space_after = Pt(2)
        paragraph.paragraph_format.line_spacing = 1.15

        question_run = paragraph.add_run(
            f"{index}. {question}"
        )
        question_run.font.size = Pt(10)
        question_run.font.color.rgb = RGBColor(37, 38, 65)

        # Bloom's level
        cells[1].text = str(level)

        for paragraph in cells[1].paragraphs:
            for run in paragraph.runs:
                run.font.size = Pt(10)
                run.font.color.rgb = RGBColor(81, 69, 205)

        # Marks
        cells[2].text = str(marks)

        for paragraph in cells[2].paragraphs:
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

            for run in paragraph.runs:
                run.bold = True
                run.font.size = Pt(10)
                run.font.color.rgb = RGBColor(55, 48, 163)

    # Footer
    footer = section.footer
    footer_paragraph = footer.paragraphs[0]
    footer_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

    footer_run = footer_paragraph.add_run(
        "AI Question Bank Generator  |  Page "
    )
    footer_run.font.size = Pt(8)
    footer_run.font.color.rgb = RGBColor(119, 119, 119)

    # Automatic page number
    page_field = OxmlElement("w:fldSimple")
    page_field.set(qn("w:instr"), "PAGE")
    footer_paragraph._p.append(page_field)

    # Save to memory
    from io import BytesIO

    file_stream = BytesIO()
    doc.save(file_stream)
    file_stream.seek(0)

    return file_stream



def create_pdf_file(question_bank):
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    )
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.units import mm
    from xml.sax.saxutils import escape
    from io import BytesIO

    file_stream = BytesIO()

    pdf = SimpleDocTemplate(
        file_stream,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=18 * mm,
        bottomMargin=20 * mm
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "CustomTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=21,
        leading=26,
        textColor=colors.HexColor("#3730A3"),
        alignment=TA_CENTER,
        spaceAfter=8
    )

    subtitle_style = ParagraphStyle(
        "Subtitle",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#777777"),
        alignment=TA_CENTER,
        spaceAfter=20
    )

    header_style = ParagraphStyle(
        "TableHeader",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        textColor=colors.white,
        leading=13
    )

    question_style = ParagraphStyle(
        "Question",
        parent=styles["Normal"],
        fontSize=10,
        leading=15,
        textColor=colors.HexColor("#252641")
    )

    level_style = ParagraphStyle(
        "Level",
        parent=styles["Normal"],
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#5145CD")
    )

    marks_style = ParagraphStyle(
        "Marks",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#3730A3")
    )

    content = []

    content.append(Paragraph(
        "AI GENERATED QUESTION PAPER",
        title_style
    ))

    content.append(Paragraph(
        "Generated using Gemini AI and Bloom's Taxonomy",
        subtitle_style
    ))

    content.append(Spacer(1, 8))

    table_data = [[
        Paragraph("QUESTIONS", header_style),
        Paragraph("BLOOM'S LEVEL", header_style),
        Paragraph("MARKS", header_style)
    ]]

    for index, mcq in enumerate(question_bank["mcqs"], start=1):

        question_text = (
            f"<b>{index}. {escape(str(mcq['question']))}</b>"
        )

        for key, value in mcq["options"].items():
            question_text += (
                f"<br/>{escape(str(key))}. "
                f"{escape(str(value))}"
            )

        table_data.append([
            Paragraph(question_text, question_style),
            Paragraph(
                escape(str(mcq["bloom_level"])),
                level_style
            ),
            Paragraph(str(mcq["marks"]), marks_style)
        ])

    descriptive_start = len(question_bank["mcqs"]) + 1

    for index, item in enumerate(
        question_bank["descriptive"],
        start=descriptive_start
    ):

        question_text = (
            f"<b>{index}. {escape(str(item['question']))}</b>"
        )

        table_data.append([
            Paragraph(question_text, question_style),
            Paragraph(
                escape(str(item["bloom_level"])),
                level_style
            ),
            Paragraph(str(item["marks"]), marks_style)
        ])

    table = Table(
        table_data,
        colWidths=[112 * mm, 43 * mm, 20 * mm],
        repeatRows=1,
        hAlign="CENTER"
    )

    table.setStyle(TableStyle([

        # Header
        ("BACKGROUND", (0, 0), (-1, 0),
         colors.HexColor("#4338CA")),

        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),

        # Table rows
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [
             colors.white,
             colors.HexColor("#F5F5FF")
         ]),

        # Borders
        ("GRID", (0, 0), (-1, -1),
         0.5, colors.HexColor("#DDDDF0")),

        ("LINEBELOW", (0, 0), (-1, 0),
         1.5, colors.HexColor("#6366F1")),

        # Spacing
        ("TOPPADDING", (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),

        # Alignment
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (2, 1), (2, -1), "CENTER"),

    ]))

    content.append(table)

    def add_page_number(canvas, doc):
        canvas.saveState()

        canvas.setStrokeColor(
            colors.HexColor("#E0E0EF")
        )
        canvas.line(
            15 * mm,
            14 * mm,
            195 * mm,
            14 * mm
        )

        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(
            colors.HexColor("#777777")
        )

        canvas.drawString(
            15 * mm,
            9 * mm,
            "AI Question Bank Generator"
        )

        canvas.drawRightString(
            195 * mm,
            9 * mm,
            f"Page {doc.page}"
        )

        canvas.restoreState()

    pdf.build(
        content,
        onFirstPage=add_page_number,
        onLaterPages=add_page_number
    )

    file_stream.seek(0)

    return file_stream

@app.route("/download/word")
def download_word():

    if latest_question_bank is None:
        return "Please upload a PDF first."

    file_stream = create_word_file(latest_question_bank)

    return send_file(
        file_stream,
        as_attachment=True,
        download_name="Question_Bank.docx",
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )


@app.route("/download/pdf")
def download_pdf():

    if latest_question_bank is None:
        return "Please upload a PDF first."

    file_stream = create_pdf_file(latest_question_bank)

    return send_file(
        file_stream,
        as_attachment=True,
        download_name="Question_Bank.pdf",
        mimetype="application/pdf"
    )


def create_existing_questions_word(questions):
    doc = Document()

    doc.add_heading("Existing Questions from PDF", 0)

    for question in questions:
        doc.add_paragraph(question, style="List Number")

    file_stream = BytesIO()
    doc.save(file_stream)
    file_stream.seek(0)

    return file_stream


def create_existing_questions_pdf(questions):
    file_stream = BytesIO()

    pdf = SimpleDocTemplate(file_stream)
    styles = getSampleStyleSheet()

    content = [
        Paragraph("Existing Questions from PDF", styles["Title"]),
        Spacer(1, 20)
    ]

    for index, question in enumerate(questions, start=1):
        content.append(
            Paragraph(f"{index}. {question}", styles["Normal"])
        )
        content.append(Spacer(1, 12))

    pdf.build(content)

    file_stream.seek(0)
    return file_stream


@app.route("/download/existing/word")
def download_existing_word():

    if not latest_existing_questions:
        return "No existing questions available."

    file_stream = create_existing_questions_word(
        latest_existing_questions
    )

    return send_file(
        file_stream,
        as_attachment=True,
        download_name="Existing_Questions.docx",
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )


@app.route("/download/existing/pdf")
def download_existing_pdf():

    if not latest_existing_questions:
        return "No existing questions available."

    file_stream = create_existing_questions_pdf(
        latest_existing_questions
    )

    return send_file(
        file_stream,
        as_attachment=True,
        download_name="Existing_Questions.pdf",
        mimetype="application/pdf"
    )

if __name__ == "__main__":
    app.run(debug=True)