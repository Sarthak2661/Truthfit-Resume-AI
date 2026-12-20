"""Generate files in memory from an immutable approved application version."""
from difflib import unified_diff
from io import BytesIO
import json
from pathlib import Path
import re
from typing import Literal

from docx import Document
from docx.shared import Pt, RGBColor
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from pypdf import PdfReader
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import registerFont, stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab import __file__ as reportlab_file
from reportlab.pdfgen.canvas import Canvas

from source.services.resume_headings import ALIASES

W, H = A4
MARGIN = 42
FONTS = {"Arial": ("Helvetica", "Helvetica-Bold"),
         "Times New Roman": ("Times-Roman", "Times-Bold"),
         "Courier New": ("Courier", "Courier-Bold")}
# Embedded fonts supply a Unicode mapping for text extraction (including bullet points).
def register_faces():
    windows = Path("C:/Windows/Fonts")
    linux = Path("/usr/share/fonts/truetype")
    for family, files, alternative in (
        ("Arial", "arial", "LiberationSans"),
        ("Times New Roman", "times", "LiberationSerif"),
        ("Courier New", "cour", "LiberationMono"),
    ):
        for root, regular, bold in (
            (windows, files, files+"bd"),
            (linux/"liberation2", alternative+"-Regular", alternative+"-Bold"),
            (linux/"liberation", alternative+"-Regular", alternative+"-Bold"),
        ):
            if all((root/(file+".ttf")).is_file() for file in (regular, bold)):
                names = ("TF"+regular, "TF"+bold)
                for name, file in zip(names, (regular, bold)):
                    registerFont(TTFont(name, str(root/(file+".ttf"))))
                FONTS[family] = names
                break
    for face in ("Vera", "VeraBd"):
        registerFont(TTFont(face, str(Path(reportlab_file).parent/"fonts"/(face+".ttf"))))


register_faces()


def pdf_face(family, bold, text):
    face = FONTS[family][int(bold)]
    if not face.startswith("TF") and not text.isascii():
        return "VeraBd" if bold else "Vera"
    return face


TEMPLATES = {
    "Professional": ("203654", []),
    "Data engineer": ("075C60", ["Professional Summary", "Technical Skills", "Work Experience", "Relevant Projects"]),
    "Software developer": ("34469A", ["Technical Skills", "Relevant Projects", "Work Experience"]),
    "Data analyst": ("724285", ["Professional Summary", "Technical Skills", "Achievements", "Relevant Projects"]),
    "Fresher or graduate": ("225C88", ["Education", "Relevant Projects", "Technical Skills", "Certifications"]),
    "Experienced professional": ("603E31", ["Professional Summary", "Work Experience", "Achievements"]),
}
TYPES = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
         "txt": "text/plain", "md": "text/markdown", "json": "application/json"}


class Layout(BaseModel):
    model_config = ConfigDict(extra="forbid")
    template: Literal["Professional", "Data engineer", "Software developer", "Data analyst",
                      "Fresher or graduate", "Experienced professional"] = "Professional"
    font: Literal["Arial", "Times New Roman", "Courier New"] = "Arial"
    size: float = Field(default=10.5, ge=9, le=13, multiple_of=0.5)
    spacing: Literal["Compact", "Standard", "Relaxed"] = "Standard"
    pages: Literal[1, 2] = 1
    contact_space: bool = False
    order: list[int] = Field(default_factory=list, max_length=300)


def structure(text):
    sections = []
    for line in text.splitlines(keepends=True):
        title = line.strip().rstrip(":").casefold()
        if title in ALIASES or title == "additional contributions":
            sections.append(dict(id=len(sections), title=line.strip(), content=line))
        else:
            if not sections:
                sections.append(dict(id=0, title="", content=""))
            sections[-1]["content"] += line
    return {"sections": sections}


def resume(entry, layout):
    sections = (entry.get("document") or structure(entry["text"]))["sections"]
    if "".join(s["content"] for s in sections) != entry["text"]:
        raise HTTPException(409, "Version mismatch. Verify a new rewrite.")
    if layout.contact_space:
        # Strip only standalone privacy markers. The browser supplies contacts after download.
        sections = [{**s, "content": re.sub(r"(?m)^[ \t]*\[REDACTED [A-Z ]+\][ \t]*\r?\n?", "", s["content"])}
                    for s in sections]
    if layout.order:
        if sorted(layout.order) != list(range(len(sections))):
            raise HTTPException(422, "Every section must appear exactly once.")
        return [sections[i] for i in layout.order]
    priorities = TEMPLATES[layout.template][1]

    def priority(s):
        if not s["title"]:
            return -1
        name = ALIASES.get(s["title"].lower().rstrip(":"))
        return priorities.index(name) if name in priorities else len(priorities)

    return sorted(sections, key=priority)


def plain(sections):
    return "\n\n".join(s["content"].strip() for s in sections if s["content"].strip())


def layout_pages(sections, layout):
    """Shared A4 line breaks, leading and page breaks. Do not truncate."""
    pages = [[]]
    used = 60 if layout.contact_space else 0
    heading_size, gap = {
        "Professional": (3, 10), "Software developer": (1, 8), "Data engineer": (2, 8),
        "Data analyst": (3, 6), "Fresher or graduate": (4, 12), "Experienced professional": (2.5, 12)
    }[layout.template]
    step = {"Compact": 1.2, "Standard": 1.4, "Relaxed": 1.65}[layout.spacing]
    for section in sections:
        content = section["content"].splitlines()
        category = ALIASES.get(section["title"].lower().rstrip(":"))
        for index, raw in enumerate(content):
            if not raw.strip():
                continue
            heading = bool(section["title"]) and not index
            title = (not used and len(pages) == 1 and not section["title"] and len(raw) < 52
                     and not raw.startswith(("[", "-", "*")) and not raw.endswith("."))
            subhead = (category in {"Relevant Projects", "Work Experience"} and index > 0
                       and not raw.startswith((" ", "-", "*", "\u2022")) and index+1 < len(content)
                       and content[index+1].lstrip().startswith(("-", "*", "\u2022")))
            bold = heading or title or subhead
            size = layout.size + (7 if title else heading_size if heading else 0.5 if subhead else 0)
            font = pdf_face(layout.font, bold, raw)
            height = round(size * step, 1)
            line = ""
            lines = []
            for word in raw.split():
                candidate = (line + " " + word).strip()
                if stringWidth(candidate, font, size) > W - 2*MARGIN - 12:
                    if not line or stringWidth(word, font, size) > W - 2*MARGIN - 12:
                        raise HTTPException(422, "A long word or link cannot fit. Choose a smaller font.")
                    lines.append(line)
                    line = word
                else:
                    line = candidate
            lines.append(line)
            for i, line in enumerate(lines):
                before = (gap if heading else 5 if subhead else 0) if not i and used else 0
                reserve = layout.size * step if bold else 0
                if used + before + height + reserve > H - 2*MARGIN - 12:
                    pages.append([])
                    used = before = 0
                used += before + height
                pages[-1].append(dict(text=line, heading=heading, title=title, bold=bold, face=font,
                                      continued=bool(i), size=size, height=height,
                                      before=before, y=round(MARGIN + used - (height-size)*0.5, 2)))
    if len(pages) > layout.pages:
        raise HTTPException(422, f"Needs {len(pages)} pages. Reduce spacing or font size, or increase the page limit.")
    return pages


def formatted(sections, layout, fmt):
    pages = layout_pages(sections, layout)
    buf = BytesIO()
    accent = TEMPLATES[layout.template][0]
    if fmt == "pdf":
        pdf = Canvas(buf, pagesize=A4)
        pdf.setTitle("Resume")
        for page in pages:
            for row in page:
                if any(ord(c) < 32 for c in row["text"]):
                    raise HTTPException(422, "Unsupported control character.")
                pdf.setFont(row["face"], row["size"])
                pdf.setFillColor(HexColor("#"+(accent if row["heading"] else "182334")))
                pdf.drawString(MARGIN, H-row["y"], row["text"])
            pdf.showPage()
        pdf.save()
        extracted = "\n".join(p.extract_text() for p in PdfReader(BytesIO(buf.getvalue())).pages)
    else:
        doc = Document()
        sheet = doc.sections[0]
        if layout.contact_space:
            for height in (24, 15, 15):
                para = doc.add_paragraph()
                para.paragraph_format.line_spacing = Pt(height)
                para.paragraph_format.space_after = Pt(0)
                para.paragraph_format.space_before = Pt(0)
        sheet.page_width, sheet.page_height = Pt(W), Pt(H)
        sheet.left_margin = sheet.right_margin = sheet.top_margin = sheet.bottom_margin = Pt(MARGIN)
        for number, page in enumerate(pages):
            run = None
            for i, row in enumerate(page):
                if row["continued"] and run is not None:
                    run.add_break()
                    run.add_text(row["text"])
                    continue
                style = "Title" if row["title"] else "Heading 1" if row["heading"] else "Normal"
                p = doc.add_paragraph(style=style)
                pf = p.paragraph_format
                pf.page_break_before = bool(number and not i)
                pf.keep_with_next = pf.widow_control = False
                pf.space_before, pf.space_after = Pt(row["before"]), Pt(0)
                pf.line_spacing = Pt(row["height"])
                run = p.add_run(row["text"])
                font = run.font
                font.name, font.size, font.bold = layout.font, Pt(row["size"]), row["bold"]
                font.color.rgb = RGBColor.from_string(accent if row["heading"] else "182334")
        doc.save(buf)
        extracted = "\n".join(p.text for p in Document(BytesIO(buf.getvalue())).paragraphs)
    return buf.getvalue(), extracted


def records(lines, kind):
    """Map explicit labels and conventional delimited headings, retaining ambiguous lines."""
    items = []
    labels = {
        "work": {"employer": "name", "company": "name", "role": "position", "title": "position"},
        "projects": {"project": "name", "description": "description"},
        "education": {"institution": "institution", "university": "institution", "degree": "studyType", "major": "area"},
        "certificates": {"certificate": "name", "issuer": "issuer"},
    }[kind]
    for i, line in enumerate(lines):
        key, sep, value = line.partition(":")
        field = labels.get(key.lower().strip()) if sep and value.strip() else None
        parts = re.split(r"\s+\|\s+", line)
        bullet = line.startswith(("-", "*", "\u2022"))
        if field:
            if not items or field in items[-1]:
                items.append({})
            items[-1][field] = value.strip()
        elif not bullet and kind == "certificates":
            items.append(dict(zip(("name", "issuer"), parts)))
            if len(parts) > 2 and re.fullmatch(r"\d{4}(?:-\d{2}){0,2}", parts[2]):
                items[-1]["date"] = parts[2]
        elif not bullet and len(parts) >= 2 and kind in {"work", "education"}:
            fields = ("position", "name") if kind == "work" else ("studyType", "institution")
            record = dict(zip(fields, parts))
            if len(parts) > 2:
                dates = re.fullmatch(r"(\d{4}(?:-\d{2}){0,2})(?:\s+[-\u2013]\s+(\d{4}(?:-\d{2}){0,2}|present))?", parts[2], re.I)
                if dates:
                    record["startDate"] = dates[1]
                    if dates[2] and dates[2].lower() != "present":
                        record["endDate"] = dates[2]
            items.append(record)
        elif kind == "education" and not bullet and re.match(r"^(?:Bachelor|Master|Doctor|BSc|MSc|B\.?Tech|MBA|PhD)\b", line, re.I):
            items.append({"studyType": line})
        elif kind == "projects" and not bullet and i+1 < len(lines) and lines[i+1].startswith(("-", "*", "\u2022")):
            items.append({"name": line})
        else:
            if not items:
                items.append({})
            items[-1].setdefault("courses" if kind == "education" else "highlights", []).append(line)
    return items


def json_resume(sections):
    data = {"basics": {}, "meta": {"version": "1.0.0"}, "x-truthfit": {"sections": sections}}
    for s in sections:
        name = ALIASES.get(s["title"].lower().rstrip(":"))
        lines = [x.strip() for x in s["content"].splitlines()[int(bool(s["title"])):] if x.strip()]
        if not lines:
            continue
        if name == "Professional Summary" or not s["title"]:
            data["basics"]["summary"] = (data["basics"].get("summary", "") + "\n" + "\n".join(lines)).strip()
        elif name == "Technical Skills":
            data.setdefault("skills", []).append({"name": s["title"], "keywords": lines})
        elif name in {"Work Experience", "Relevant Projects"}:
            key = "work" if name == "Work Experience" else "projects"
            data.setdefault(key, []).extend(records(lines, key))
        elif name == "Education":
            data.setdefault("education", []).extend(records(lines, "education"))
        elif name == "Certifications":
            data.setdefault("certificates", []).extend(records(lines, "certificates"))
        elif name == "Achievements":
            data.setdefault("awards", []).extend({"summary": line} for line in lines)
        else:
            data.setdefault("projects", []).append({"highlights": lines})
    return data


def render(sections, layout, fmt):
    expected = plain(sections)
    if fmt in ("pdf", "docx"):
        data, extracted = formatted(sections, layout, fmt)
    elif fmt == "json":
        data = json.dumps(json_resume(sections), indent=2, ensure_ascii=False).encode()
        extracted = plain(json.loads(data)["x-truthfit"]["sections"])
    elif fmt == "md":
        # Escape user-controlled Markdown and HTML, including heading-like evidence.
        lines = []
        for s in sections:
            for i, line in enumerate(s["content"].strip().splitlines()):
                lines.append(("## " if not i and s["title"] else "") +
                             re.sub(r"([\\*_\x60#<>\[\]~!|+-])", r"\\\1", line.strip()))
            lines.append("")
        data = "  \n".join(lines).encode()
        extracted = re.sub(r"\\(.)", r"\1", re.sub(r"^## ", "", data.decode(), flags=re.M))
    else:
        data = expected.encode()
        extracted = data.decode()
    if not expected or extracted.split() != expected.split():
        raise HTTPException(422, "Text extraction did not match the approved content. Try another format.")
    return data


def preview(sections, layout, master):
    text = plain(sections)
    diff = list(unified_diff(master.splitlines(), text.splitlines(), "Master snapshot", "Approved", lineterm=""))
    result = dict(sections=[dict(id=s["id"], title=s["title"] or "Overview") for s in sections],
                  text=text, diff=diff, accent=TEMPLATES[layout.template][0])
    try:
        result["pages"] = layout_pages(sections, layout)
    except HTTPException as error:
        result["warning"] = error.detail
    return result
