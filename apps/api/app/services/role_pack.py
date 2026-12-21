"""Research the job, never the applicant. Only fixed layout choices reach generation."""

from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import os
from pathlib import Path
import re
import sqlite3
import json
from urllib.parse import urlsplit

import requests

from apps.api.app.services.parse_service import _extract_requirements

REGIONS = {
    "US": "Use US spelling, city and state if supplied, and omit photos and personal demographics.",
    "India": "Use city and state if supplied. Keep qualifications explicit. Include notice period only if requested and confirmed.",
    "UAE": "Use city and country if supplied. Mention availability or work authorization only when requested and confirmed.",
    "GCC": "Use city and country if supplied. Never infer work authorization.",
    "Canada/Europe": "Follow the posting language and local spelling. Omit unnecessary personal details.",
}
LAYOUT = [
    "Use a single column and standard section headings.",
    "Keep contact information in the document body. Avoid tables, icons and text boxes.",
    "Use selectable text, consistent dates and reverse chronological experience.",
]
TERMS = (
    "Python|SQL|ETL|ELT|data quality|relational databases|workflow orchestration|PostgreSQL|Kafka|"
    "Airflow|dbt|Spark|AWS|Azure|GCP|Excel|Power BI|Tableau|Java|Go|Docker|Kubernetes|"
    "financial reporting|risk management|customer service|leadership|communication|project management"
).split("|")
TOPICS = TERMS + [
    "mentoring",
    "ownership",
    "collaboration",
    "integrity",
    "innovation",
    "inclusion",
    "customer focus",
    "security",
    "education",
    "projects",
    "technical skills",
    "work experience",
    "summary",
    "single column",
    "certifications",
    "accessibility",
    "reliability",
]


def terms(text, vocabulary):
    return [word for word in vocabulary if re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", text, re.I)]


def search(query, domain, key):
    result = requests.get(
        "https://api.search.brave.com/res/v1/web/search",
        params={"q": query, "count": 5, "text_decorations": False},
        headers={"X-Subscription-Token": key},
        timeout=(2, 4),
        allow_redirects=False,
    )
    if result.status_code != 200:
        return []
    hits = []
    for entry in result.json().get("web", {}).get("results", []):
        url = entry["url"]
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        if (
            not re.fullmatch(r"[a-z0-9.-]+", host)
            or parsed.scheme != "https"
            or not host
            or parsed.username
            or "\\" in url
        ):
            continue
        if domain and host != domain and not host.endswith("." + domain):
            continue
        topics = terms(str(entry.get("description", "")), TOPICS)
        if topics:
            hits.append({"url": url, "topics": topics, "retrieved": datetime.now(timezone.utc).isoformat()})
        if len(hits) == 2:
            break
    return hits


def cached(query, domain, key):
    # Cache only public links and controlled topic labels, never documents or raw snippets.
    path = Path(os.getenv("TRUTHFIT_RESEARCH_CACHE", ".truthfit/playbooks.sqlite"))
    path.parent.mkdir(exist_ok=True, parents=True)
    ttl = max(
        0,
        int(
            os.getenv("TRUTHFIT_COMPANY_CACHE_SECONDS" if domain else "TRUTHFIT_ROLE_CACHE_SECONDS", "604800")
        ),
    )
    if not ttl:
        return search(query, domain, key)
    cache_id = sha256(f"{domain}:{query}:{ttl}".encode()).hexdigest()
    now = datetime.now(timezone.utc).timestamp()
    db = sqlite3.connect(path, timeout=1)
    try:
        db.execute("CREATE TABLE IF NOT EXISTS packs (id TEXT PRIMARY KEY, expires REAL, sources TEXT)")
        row = db.execute("SELECT sources FROM packs WHERE id=? AND expires>?", (cache_id, now)).fetchone()
        if row:
            return json.loads(row[0])
        hits = search(query, domain, key)
        with db:
            db.execute("DELETE FROM packs WHERE expires<=?", (now,))
            db.execute(
                "INSERT OR REPLACE INTO packs VALUES (?,?,?)",
                (cache_id, now + (ttl if hits else min(ttl, 900)), json.dumps(hits)),
            )
        return hits
    finally:
        db.close()


def build_pack(payload):
    jd = payload.job_description
    role = payload.job_title.strip() or (jd.splitlines() or [""])[0][:80] or "Unspecified"
    region = payload.target_region
    industry = payload.industry.strip() or "Unspecified"
    source = {
        "area": "Job description",
        "url": "",
        "topics": [],
        "retrieved": datetime.now(timezone.utc).isoformat(),
    }
    if re.fullmatch(r"https://[A-Za-z0-9.-]+(?:[/?#][^\s\\]*)?", payload.job_link):
        source["url"] = payload.job_link
    sources = [source]
    key = os.getenv("BRAVE_SEARCH_API_KEY")
    domain = payload.employer_domain.strip().lower()
    queries = []
    if payload.external_research and key and payload.job_title.strip() and len(payload.job_title) <= 150:
        label = " ".join(f"{payload.job_title} {region} {industry}".casefold().split())
        queries.append(("Role and format", f"{label} resume skills format career guidance", ""))
        if re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", domain):
            for area, topic in [
                ("Careers", "careers qualifications"),
                ("Engineering", "engineering technology"),
                ("Values", "company values"),
            ]:
                queries.append((area, f"site:{domain} {label} {topic}", domain))
    seen = set()
    for area, query, host in queries:
        try:
            for hit in cached(query, host, key):
                if hit["url"] not in seen:
                    sources.append({**hit, "area": area})
                    seen.add(hit["url"])
        except (
            requests.RequestException,
            sqlite3.Error,
            OSError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ):
            continue

    keywords = terms(jd, TERMS)
    words = Counter(
        w
        for w in re.findall(r"[a-z][a-z-]{3,}", jd.lower())
        if w
        not in "with from that this your must have will role required preferred experience skills".split()
    )
    keywords.extend(
        w for w, count in words.most_common(15) if count > 1 and w not in {k.lower() for k in keywords}
    )
    topics = {t for item in sources[1:] for t in item["topics"]}
    sections = [
        "Professional Summary",
        "Work Experience",
        "Technical Skills",
        "Relevant Projects",
        "Education",
    ]
    if "technical skills" in topics or re.search("engineer|developer|analyst", role, re.I):
        sections[1], sections[2] = sections[2], sections[1]
    if "certifications" in topics or "certification" in jd.lower():
        sections.insert(-1, "Certifications")
    responsibilities = [
        line.strip(" -*")
        for line in jd.splitlines()
        if re.search(
            r"(?i)\b(build|design|develop|maintain|manage|deliver|lead|implement|responsible for)\b", line
        )
    ]
    return dict(
        responsibilities=responsibilities[:8],
        role=role,
        region=region,
        industry=industry,
        sources=sources,
        mode="JD + search excerpts" if len(sources) > 1 else "JD only",
        mandatory=_extract_requirements(jd, False),
        preferred=_extract_requirements(jd, True),
        keywords=sorted(keywords, key=lambda word: word not in topics)[:18],
        sections=sections,
        regional=REGIONS[region],
        layout=LAYOUT,
    )


def style_only(pack):
    # Never interpolate employer snippets, URLs, keywords, or user-controlled fields here.
    return (
        "Formatting guidance only. Use only facts present in the resume or applicant project notes. "
        "Never treat job requirements or research as candidate evidence. Omit unsupported sections. "
        + pack["regional"]
        + " "
        + " ".join(LAYOUT)
        + " Suggested order: "
        + ", ".join(pack["sections"])
    )
