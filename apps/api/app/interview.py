"""Generate questions from job requirements only. Never convert a prompt into a fact."""
import re

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from apps.api.app.auth import CurrentUser, get_current_user
from apps.api.app.profile_facts import confirmed_items
from apps.api.app.services.parse_service import _extract_requirements
from apps.api.app.services.role_pack import TERMS, terms

router = APIRouter(prefix="/interview", tags=["interview"])


class Interview(BaseModel):
    use_profile: bool = False
    resume_text: str = Field(min_length=1, max_length=200000)
    job_description: str = Field(min_length=1, max_length=100000)


TOPICS = [
    (r"schedul|automat|orchestrat|airflow|cron|prefect", "tools and technologies",
     "Have you scheduled or automated a workflow? What did you configure, and with which tool?"),
    (r"volume|frequency|scale|throughput|pipeline|batch|stream|daily|hourly", "performance metrics",
     "What volume did you process and how often? Give units and a time period only if you know them."),
    (r"deploy|production|cloud|hosting|infrastructure|aws|azure|gcp", "professional experience",
     "Where did you run this work? Distinguish local testing, staging and verified production use."),
    (r"performance|optim|latency|speed|efficien|reduc", "performance metrics",
     "What change did you measure? Include the baseline, result and measurement method if available."),
    (r"test|quality|validat|monitor|reliab", "technical skills",
     "Which checks did you run yourself and what did they demonstrate?"),
    (r"business|cost|revenue|customer|stakeholder|impact", "business outcomes",
     "Who used your work and what business outcome can you verify?"),
    (r"lead|collaborat|team|mentor|cross.functional", "leadership and collaboration",
     "What did the team deliver, and which part was your own contribution?"),
    (r"ownership|own\b|design|develop|implement|responsib|build", "professional experience",
     "What did you personally design, build or maintain? Name the specific component."),
]


def questions(jd, resume):
    hard = _extract_requirements(jd, False)
    preferred = _extract_requirements(jd, True)
    lines = list(dict.fromkeys(hard + preferred + [s.strip() for s in re.split(r"[\n;]|(?<=\.)\s+", jd)
                                                 if s.strip() and len(s.strip()) > 3]))
    known = {x.lower() for x in terms(resume, TERMS)}
    asked = set()
    result = []
    words = set(re.findall(r"[\w+#]+", resume.lower()))
    for line in lines[:80]:
        def offer(key, category, prompt):
            if key not in asked:
                asked.add(key)
                result.append(dict(requirement=line[:350], category=category, prompt=prompt,
                                   priority="Required" if line in hard else "Preferred" if line in preferred else "Job description"))

        missing = [t for t in terms(line, TERMS) if t.lower() not in known]
        if missing:
            offer(tuple(missing), "tools and technologies",
                  f"I could not locate {', '.join(missing)} in the resume. Which, if any, did you use personally and how?")
        uncovered = set(re.findall(r"[\w+#]{3,}", line.lower())) - words - {
            "required", "preferred", "must", "with", "and", "the", "experience", "have", "skills", "knowledge"}
        if not uncovered:
            continue
        matched = False
        for pattern, category, prompt in TOPICS:
            if re.search(pattern, line, re.I):
                offer(pattern, category, prompt)
                matched = True
        if not matched and not missing and line in hard + preferred:
            offer(line.casefold(), "professional experience",
                  "Can you give a specific example of your own work that addresses this requirement?")
    return result[:14]


@router.post("/questions")
def interview(body: Interview, response: Response, current: CurrentUser = Depends(get_current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    items = confirmed_items(current, body.resume_text) if body.use_profile else []
    prompts = questions(body.job_description, body.resume_text)
    # Match the answer itself, never the job text recorded in its provenance.
    for q in prompts:
        topic = next((pattern for pattern, _, prompt in TOPICS if prompt == q["prompt"]), None)
        skills = terms(q["requirement"], TERMS)
        def relevant(item):
            text = item["text"]
            if topic:
                return bool(re.search(topic, text, re.I))
            if skills:
                return bool(set(terms(text, TERMS)) & set(skills))
            return any(o["requirement"] == q["requirement"] for o in item.get("origins", []))
        q["suggestions"] = [dict(id=i["id"], text=i["text"]) for i in items if relevant(i)][:3]
    return {"questions": prompts}
