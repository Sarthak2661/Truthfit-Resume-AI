"""Section names shared by privacy filtering, rewriting and export."""
HEADINGS = {
    "Professional Summary": ["summary", "professional summary", "profile", "objective"],
    "Technical Skills": ["technical skills", "skills", "technologies", "tools and technologies"],
    "Work Experience": ["experience", "work experience", "employment", "professional experience", "employment history"],
    "Relevant Projects": ["projects", "relevant projects", "personal projects", "academic projects"],
    "Education": ["education", "qualifications"],
    "Certifications": ["certifications", "certificates"],
    "Achievements": ["achievements", "awards"],
}
ALIASES = {alias: section for section, aliases in HEADINGS.items() for alias in aliases}
