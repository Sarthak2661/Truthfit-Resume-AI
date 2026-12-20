from io import BytesIO
import json

from docx import Document
from fastapi import HTTPException
from pypdf import PdfReader
import pytest

from apps.api.app.services import resume_builder as rb


def test_templates_and_reordering_roundtrip():
    text = "Education\nBSc Computing\nSkills\nPython, C++ and SQL\nProjects\n\u2022 Built [ETL] & tested 40% of rows."
    entry = {"text": text, "document": rb.structure(text)}
    for template in rb.TEMPLATES:
        for font in rb.FONTS:
            layout = rb.Layout(template=template, font=font)
            sections = rb.resume(entry, layout)
            for fmt in rb.TYPES:
                assert rb.render(sections, layout, fmt)
    layout = rb.Layout(order=[1, 0, 2])
    sections = rb.resume(entry, layout)
    assert sections[0]["title"] == "Skills"
    data = json.loads(rb.render(sections, layout, "json"))
    assert data["skills"][0]["keywords"] == ["Python, C++ and SQL"]
    assert data["projects"][0]["highlights"] == ["\u2022 Built [ETL] & tested 40% of rows."]
    assert entry["document"] == rb.structure(text)


def test_page_limit_and_readback(monkeypatch):
    text = "Projects\n" + "\n".join(f"Project {i} used SQL" for i in range(64))
    sections = rb.structure(text)["sections"]
    with pytest.raises(HTTPException, match="Needs 2 pages"):
        rb.render(sections, rb.Layout(), "pdf")
    layout = rb.Layout(pages=2)
    assert len(PdfReader(BytesIO(rb.render(sections, layout, "pdf"))).pages) == 2
    doc = Document(BytesIO(rb.render(sections, layout, "docx")))
    assert sum(bool(p.paragraph_format.page_break_before) for p in doc.paragraphs) == 1
    monkeypatch.setattr(rb, "formatted", lambda *args: (b"bad", "missing lines"))
    with pytest.raises(HTTPException, match="extraction"):
        rb.render(sections, layout, "pdf")


def test_heading_privacy_and_structured_export():
    from source.services.resume_heatmap import redact_personal_details

    for heading in ("Professional Summary", "Work Experience", "Relevant Projects", "Technical Skills"):
        assert redact_personal_details(heading+"\nBuilt tools.").startswith(heading)
    assert "Jane Smith" not in redact_personal_details("Jane Smith\nWork Experience")
    text = "[REDACTED NAME]\nWork Experience\nAnalyst | Example Ltd | 2020 - 2023\n- Built tools."
    entry = {"text": text, "document": rb.structure(text)}
    layout = rb.Layout(contact_space=True)
    sections = rb.resume(entry, layout)
    doc = Document(BytesIO(rb.render(sections, layout, "docx")))
    assert [p.text for p in doc.paragraphs[:3]] == ["", "", ""]
    assert "REDACTED" not in rb.render(sections, layout, "txt").decode()
    job = json.loads(rb.render(sections, layout, "json"))["work"][0]
    assert (job["name"], job["position"]) == ("Example Ltd", "Analyst")
    assert (job["startDate"], job["endDate"]) == ("2020", "2023")
    assert entry["document"] == rb.structure(text)
