# TruthFit Resume AI

[![Tests](https://github.com/Sarthak2661/Truthfit-Resume-AI/actions/workflows/tests.yml/badge.svg)](https://github.com/Sarthak2661/Truthfit-Resume-AI/actions/workflows/tests.yml)
[![Open Legacy Streamlit Demo](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://truthfit-resume-ai-vaos6czappyfazhugbyffub.streamlit.app/)

**Legacy public demo (Streamlit v1):** https://truthfit-resume-ai-vaos6czappyfazhugbyffub.streamlit.app/

| Product surface | Availability | Purpose |
| --- | --- | --- |
| Streamlit v1 | **Legacy public demo** | Portfolio-safe sample workflow, report views, export, chat, and local tracker during the product deployment transition. |
| Next.js + FastAPI | **Local product; not publicly hosted yet** | Authenticated accounts, persisted reviews, privacy controls, background analysis, and database-backed tracking. |

TruthFit compares a resume with a job description. It explains the match score, shows which requirements have supporting evidence, and suggests resume edits and next steps.

Suggested edits must stay grounded in the candidate's existing work, projects, education, or portfolio. Missing evidence is flagged for review.

The repository currently contains two interfaces:

- **Streamlit v1** is the deployed portfolio demo with no-API sample data, chat, PDF export, and a local job tracker.
- **Next.js + FastAPI** is the newer product interface with combined resume/JD review, persisted analyses, Apply Readiness, inline tailoring, and an API-backed Kanban tracker. It currently runs locally and is not yet publicly deployed.

### Phase 1 - Master resume and session management

In the authenticated Next.js app, open **Analyze**, upload a PDF, DOCX or TXT file and choose **Parse Resume**. Preview the original extracted text and the redacted version. **Analyze another job description** clears the job fields and keeps the same master resume. You can replace or delete it at any time.

- By default the master lives in page memory across in-app navigation. Reloading or signing out clears the session copy.
- **Save encrypted to my account** stores the extracted content and metadata, not the uploaded file. The encrypted copy expires on the completed-analysis retention schedule. Deleting the master leaves separate redacted analysis history intact. Use account data deletion to remove both.
- Apply migration `0007_master_resume` before starting the updated API. Configure Supabase authentication, server-side provider keys, the retention encryption key and scheduled cleanup as described in [Deployment](DEPLOYMENT.md).

The public Streamlit demo is separate. Hosted verification is pending.

### Phase 2 - Central evidence bank

Saving an encrypted master resume extracts source-backed lines from recognized sections into a private profile. Session-only uploads do not create a persistent evidence bank. The profile is separate from job analyses.

Under **Analyze > Additional profile details**, add a personal contribution, import a public GitHub repository description using `owner/repository`, or upload a readable PDF, DOCX or TXT certificate. Review, edit, confirm or remove your additions here. The extracted resume ledger stays on the backend.

- Imported descriptions and certificates need confirmation. They do not independently verify authorship or credentials. Editing a contribution resets confirmation in the interface.
- Replacing the master refreshes resume-derived facts and preserves separate contributions. Deleting the master or letting it expire removes access to both.
- The existing encrypted master record holds these facts. No additional database migration is required after Phase 1. Back up saved profiles before upgrading because the older reader cannot open the new encrypted payload format.

Application-specific rewriting and approval are described in Phase 6.

### Phase 3 - Multiple job descriptions

In **Analyze**, reuse one master resume for multiple postings. Completed reviews enter the tracker as **Saved**. Open **Dashboard > Compare applications** and select roles to compare mandatory requirements, preferred qualifications, supported skills and recurring gaps.

- Each account has one application per normalized posting URL. Without a link, matching uses company, title and description. Repeat submissions reopen the existing review without using another analysis credit. Failed analyses can be retried.
- Completed applications rank by supported skills divided by supported plus missing skills, with estimated match as the tie-breaker. A supported skill needs an evidence annotation and a text match in both documents. Scores are internal estimates, not employer ATS scores or hiring probabilities.
- Choose **Rewrite / edit** to review the snapshot, generate a rewrite or save a manual draft. Each version belongs to that application. Tracker status remains independent. Versions expire with their analysis.

Apply Alembic migrations through `0010_provider_usage` before starting the API and workers. The comparison includes new reviews created with `create_application: true` by the Next.js app. Earlier reviews remain in history. Use the version history to compare later drafts and approved exports.

### Phase 4 - Research before tailoring

In **Analyze**, enter the role title, select the target region and optionally add the industry and employer domain. New reviews build a role pack before generating suggestions. Open **Role research** on the analysis or tailoring page to inspect responsibilities, mandatory and preferred qualifications, JD keywords, suggested section order and ATS layout guidance. Expand **Sources and dates** to inspect references. Regional guidance covers India, the US, the UAE, GCC and Canada/Europe. The original JD determines requirements. Regional layout defaults are editorial suggestions, not legal rules. Research does not update the evidence bank or verify applicant claims.

For optional search, set `BRAVE_SEARCH_API_KEY` on the API and worker, enter a role title and opt in. Only public search labels (title, region, industry and optional employer domain) are sent to Brave. Supply the official domain for employer-specific searches. Results use search excerpts, not full-page verification. Without search access, the JD and built-in layout rules still work.

Public links, retrieval timestamps and topic labels are cached locally in `TRUTHFIT_RESEARCH_CACHE`. The next request refreshes entries older than seven days. Empty results expire after 15 minutes. Use persistent local storage per worker host. Existing applications keep their original research snapshot. Only controlled formatting choices enter generation, never search excerpts.

### Phase 5 - Evidence interview

In the Next.js app, open **Analyze**, parse a resume and extract the job requirements. Check the role, company and posting link before confirming answers. **Fill in missing details** is optional.

1. TruthFit compares the job description with resume text. If you saved an encrypted master, it checks confirmed additions on that profile for related evidence. Choose **Reuse this answer**, answer afresh or skip. Suggestions are opt-in and keyword-based. A related answer may still describe a limitation.
2. Follow-ups ask about tools, individual and team contributions, frequency, volume, performance, deployment, testing and business impact. Review the exact wording before confirming. For example, keep "Production verification is pending" alongside a claim about configuring a scheduled workflow.
3. The progress bar and completion summary track confirmed answers, skipped questions and unresolved prompts. An answer records a user statement and does not independently verify a qualification. Excluding an answer removes it from this review. Interview answers and project notes share a 5,000-character limit.
4. With a saved master, **Additional profile details** refreshes after confirmation. Each new interview entry keeps its original requirement, prompt and user-specific posting key in the encrypted profile. The key uses the normalized posting URL or the company, role and JD at confirmation time. These details can exist before a review is submitted. Reuse leaves the original source intact.

Drafts stay in page memory. Session-only confirmations apply to the current review. Included answers are redacted before provider processing and may appear in retained results. Removing a profile detail does not delete existing analysis history. The interview uses rules without a model call. Role research guides formatting and never supplies candidate evidence.

### Phase 6 - Evidence-based rewriting

In the Next.js **Dashboard > Compare applications**, choose **Rewrite / edit** on a completed application with a role pack. Rewrites start from the redacted application snapshot, confirmed answers included at analysis time and any confirmed follow-ups for this rewrite. Older reviews may lack interview snapshots. A manual draft never becomes evidence.

| Level | Effect |
| --- | --- |
| Conservative | Polish individual lines while preserving order. |
| Targeted | Prioritize job-relevant bullets within each role or project. |
| ATS-focused | Highlight supported terminology from the posting. |
| Complete rewrite | Apply the role pack's section order and rewrite eligible content. |
| Custom | Select sections to edit and preserve the other original lines. |

**Rewrite and verify** requires consent to use the application provider. The first request generates structured edits with evidence IDs. Server checks compare each proposed line with its own cited sources, including numbers, tools, employment wording, dates and qualifications. A separate call to the same provider checks meaning against the citations without the job description or research. Missing or malformed verifier output prevents approval. The role pack and job description guide presentation and relevance only.

The editor places the original snapshot beside the proposed version and stacks them on small screens. The status badge and count cards show which claims need review. Each flagged line shows one reason at a time. After a rewrite is saved, answered and skipped prompts stay dismissed for that application. Use **Revisit follow-ups** to bring them back.

The **Resume Integrity Report** counts claim lines, which can contain multiple assertions. Expand a line to compare its citations with the proposed text. Follow up on gaps, confirm only what you can support, or skip. Regenerate to check new answers. A clean report still needs human review. Strict checks can reject legitimate paraphrases and cannot guarantee accuracy.

Only a specifically approved, verified version can be downloaded. Manual drafts and blocked versions have no approval or export path. Version snapshots, cited evidence and follow-up answers follow application retention. The original master remains unchanged. The current limit is 200 evidence items and 40,000 evidence characters.

#### Checking rewrite quality

Run `python -m scripts.check_live_rewrite` from the repository root to exercise the configured providers using synthetic Python and SQL experience. Each configured provider can incur generation and verification charges. The check looks for unsupported AWS or 40% claims and loss of the local-testing caveat. It prints the proposed wording for human review. Exit code 2 means no provider was configured. The automated browser suite uses a simulated provider and cannot measure live writing quality.

### Phase 7 - Resume builder and downloads

From **Dashboard > Compare applications > Rewrite / edit**, approve a verified version to open **Resume builder**. Choose Professional, Data engineer, Software developer, Data analyst, Fresher or graduate, or Experienced professional. Each preset sets typography, spacing, accent color and section priorities. Choose **Save layout** to keep these settings for the current approved version. **Open full-page builder** opens the same version at `/builder/[id]/[version]`. You can reorder sections, adjust font size, font and spacing, and set a one- or two-page maximum. The original view uses the redacted snapshot from this application. Compare changes shows a line diff against that snapshot.

Approval freezes a structured section list. All downloads use those sections. PDF, DOCX and preview share an A4 layout plan. Word can reflow the file depending on installed fonts. If content does not fit, adjust the layout. No lines are cut to meet the limit. The plain text, Markdown and JSON Resume exports are independent of page limits. JSON includes a lossless `x-truthfit.sections` extension. The mapper recognizes explicit entries such as `Analyst | Example Ltd | 2020 - 2023` and labeled fields. Review the standard fields before importing elsewhere, especially for unconventional formats.

Downloads are generated in memory and read back before delivery. A mismatch in the extracted words blocks the download. This checks text extraction only. Review the file before applying. The check cannot predict how an employer will parse or rank a resume.

**Private contact header** lets you add a name, phone, email, city and portfolio link. The API reserves space and checks the approved body. The browser adds these fields to the preview, downloads and copied text. They are excluded from saved layouts and the server check. Clear the checkbox to discard them. Review inline redactions and contact line lengths before sending. Use DOCX if the PDF font cannot display your name.

Under **Application preparation**, select evidence for a cover letter or map evidence to Situation, Task, Action and Result. The letter uses the chosen evidence verbatim with an optional recipient and area of interest. **Suggest STAR matches** uses keyword cues to fill empty steps. Check that the selected facts describe the same project. Missing STAR entries stay marked and prevent copying a complete story. **Posting checks** flags possible seniority, availability, sponsorship and location issues. A flagged listing may still be active.

**Local-first mode** at `/local` accepts pasted facts, TXT and a saved local evidence JSON file. The evidence and job text stay in browser memory. Reload or clear the workspace to discard them. **Save encrypted backup** downloads only the facts as a JSON file encrypted with AES-GCM. Use the same passphrase (at least 12 characters) to reopen the file. The browser derives the key with PBKDF2-SHA-256 and a random salt. There is no passphrase recovery. Keep finished resumes and clipboard copies private because they are readable without a passphrase. Provider analysis, version approval and verified resume downloads require the regular workspace.

### Phase 8 - Company application question assistant

Open **Dashboard > Compare applications > Application assistant** on a completed posting. Choose from 29 examples, paste a form or read an English screenshot. For two equal columns, select the left-first option before opening the image. Tesseract runs locally with assets copied from npm. Review the extracted lines and remove instructions or filled values before mapping. Each form supports 25 fields and 12,000 characters.

**Prepare a response**

1. Select **Map questions**. Repeated questions with minor case, spacing or punctuation differences are combined. Check the suggested word and character limits against the portal.
2. Review matched facts. Matching uses the redacted application snapshot, confirmed analysis answers and follow-ups from the latest approved version. Duplicate facts keep their source IDs. You can include additional confirmed facts from a matching encrypted profile.
3. Select **Ask follow-up** to provide missing professional evidence. Only **Confirm and save evidence** sends the new fact to your saved master. Skipping leaves the bank unchanged. Company motivation needs your own reason. Select four facts from one event for STAR responses.
4. Choose professional, conversational, concise, technical or bullet-point wording. Review the citations and missing topics. Shortening preserves detected qualifications or asks you to adjust the limit. Tone changes retain your draft. Regenerating asks before replacing edited text.
5. Review warnings about unverified wording, missing requirements, numbers, tools or possible conflicts with the latest approved resume. Resolve or acknowledge the warnings before copying. Manually written declarations are self-reported. Keep optional disclosures blank if you prefer.

**Drafts and exports**

- **Keep drafts and close** retains answers in tab memory per application and signed-in workspace. **Close and clear**, a reload or sign-out discards them. Closing preferences clears their inputs. Save an optional encrypted preferences file with a separate passphrase of at least 12 characters to reuse personal details. Preferences never autofill declarations.
- Track ready answers, collapse completed cards, copy individual responses or download a plain-text question and answer sheet. Bulk output includes ready answers only. Manual fields require explicit inclusion. Citations stay out of copied text. Clipboard and text files can retain personal data. **Save encrypted answers** is a separate opt-in action that saves the included questions and responses to the selected application version.
- The authenticated GET and POST routes at `/applications/{run_id}/answer-sources` check application ownership and expiry. GET returns the owner's selected sources. POST requires explicit confirmation and a matching saved profile. Evidence IDs refer to the loaded set.

**Limits** — Matching, drafting and consistency checks use local rules and source text. They can miss paraphrases, complex contradictions, unrelated uses of a keyword and unusual portal formats. Matching an evidence line cannot prove it is true. Review the final wording and the employer's application rules. No form is submitted automatically.

See the [company application question guide](docs/application-questions.md) for examples and employer sources.

### Phase 9 - Resume version history

Open **Dashboard > Compare applications > Version history** or follow the resume link on a tracker card. History is scoped to a posting. **Original** is the redacted resume snapshot used for that analysis. Existing numbers stay stable, starting with v1 for the first saved change. The displayed score estimates fit at analysis time. It is never presented as a new score for an edited resume.

- Give any version a descriptive name, such as **Recruiter revision**. The name is optional and leaves the saved text and version number intact.
- Compare two snapshots in highlighted **Before** and **After** columns, search their evidence and review individual proposed changes. Rejecting a suggestion blocks approval of that version. Accept it after review or create a new rewrite. Approval accepts remaining verified suggestions.
- Restore a snapshot by appending a new version. Restored approved content requires approval again. Other restored text becomes a manual draft. The original history stays intact.
- An approved structured document drives DOCX, PDF, TXT, Markdown and JSON Resume. The server re-parses body text and blocks extraction mismatches. The browser adds any private header and fingerprints the finished bytes. A recorded download means the browser started a download, without confirming that a disk write finished.
- **Record the submitted resume** links a download or the fingerprint of a locally selected file to a version and tracker entry. No file is uploaded and no employer is contacted. This records a user declaration. A tracker status change alone cannot identify the submitted file. Select it again to compare fingerprints, especially after external edits.
- The history panel refreshes after edits, downloads and answer saves. All history timestamps include a UTC offset and display in local time. Recording the same file fingerprint against the same version again leaves a single submission record.
- Save encrypted answer sheets from **Application assistant** and encrypted interview notes under **Saved answers and interview preparation**. Open or delete individual entries there. Analysis expiry and account deletion also cover these records.

### Phase 10 - PostgreSQL and production controls

**Hosted verification pending. Use synthetic data until the [deployment checklist](docs/hosted-verification.md) is complete.** Production API startup requires an explicit operator acknowledgment and validates PostgreSQL configuration, Supabase settings, shared Redis rate limits, RQ and the encryption key.

Alembic revision `0009_history` backfills prior JSON history into relational version records and adds PostgreSQL full-text search on version evidence. Each version stores one structured document. Text and export views are derived from its sections. Redacted documents and searchable evidence remain readable to the trusted database role. Original retention, personal journal entries and production queue payloads use application-level encryption. Deployment still requires protected database storage, backups and transport.

```mermaid
erDiagram
    USERS ||--o{ RESUMES : owns
    USERS ||--o{ JOBS : tracks
    RESUMES ||--o{ ANALYSIS_RUNS : supports
    JOBS ||--o{ ANALYSIS_RUNS : evaluated
    JOBS ||--o{ JOB_RESEARCH : informs
    ANALYSIS_RUNS ||--o{ RESUME_VERSIONS : generates
    RESUME_VERSIONS ||--o{ VERSION_EVIDENCE : snapshots
    RESUME_VERSIONS ||--o{ CLAIMS : contains
    CLAIMS ||--o{ CLAIM_EVIDENCE : cites
    VERSION_EVIDENCE ||--o{ CLAIM_EVIDENCE : supports
    JOBS ||--o{ APPLICATION_ANSWERS : receives
    RESUME_VERSIONS ||--o{ APPLICATION_ANSWERS : groups
    RESUME_VERSIONS ||--o{ RESUME_EXPORTS : produces
    RESUME_VERSIONS ||--o{ RESUME_SUBMISSIONS : identifies
```

The comparison dashboard retrieves the latest version for each application in the listing query. Separate FastAPI modules handle history, rewriting, submissions and encrypted journals. The migration includes its own schema and parsing rules so future changes to the editor cannot change how old snapshots are imported.

#### Unsupported-claim rate

**0 of 34 unsupported proposals reached approval review (0%). All 16 supported controls passed.** Run `python -m scripts.evaluate_claims` to reproduce the [50 labeled cases](evaluations/v1/rewrite-claims.json). The numerator counts labeled unsupported proposals that pass verification. The denominator is all labeled unsupported proposals. Challenges include JD-only AWS experience, changed dates, invented metrics, lost caveats, swapped quantities and reassigned tools.

This offline regression test supplies fixed proposed edits and simulates a permissive reviewer. It measures the deterministic filter on known cases used during development. It does not estimate how often a live model invents claims, guarantee factual accuracy or measure hiring outcomes.


### Phase 11 - Resume intelligence and integrity

Review extraction warnings on upload, then open **Dashboard → Rewrite / edit**. The evidence checklist distinguishes confirmed answers, skipped questions and unresolved gaps. Removing an answer reopens its question. The integrity report highlights unsupported proposals and links changed lines to source IDs. Keyword coverage compares literal matches in the original and selected text. Added terms show the checked section and citations when available. Unverified edits do not establish qualifications.

### Phase 12 - Analysis reuse and provider budgets

Matching unexpired applications reuse the signed-in account's existing run. SHA-256 fingerprints include the normalized JD, posting, resume content, selected evidence, model configuration and analysis versions. Revised inputs keep prior snapshots accessible. Separate posting links retain separate histories. Public research metadata is cached per worker for seven days by default. Set `TRUTHFIT_COMPANY_CACHE_SECONDS` or `TRUTHFIT_ROLE_CACHE_SECONDS` to zero to disable that cache.

Run `python -m alembic upgrade head` before starting the API and workers. Revision `0010_provider_usage` adds the per-account usage ledger. Set the same environment variables on both services.

| Variable | Purpose |
|---|---|
| `TRUTHFIT_MODEL_PRICING_JSON` | Per-model `input_usd_per_million` and `output_usd_per_million` rates |
| `TRUTHFIT_DAILY_USD`, `TRUTHFIT_MONTHLY_USD` | Per-account UTC limits. Zero disables that limit |
| `TRUTHFIT_CALL_RESERVE_USD` | Default per-attempt reservation, initially $0.10 |
| `TRUTHFIT_MODEL_MAX_USD_JSON` | Estimated maximum reservation by requested model, for example `{"example-model":0.25}` |

Each API model attempt, including retries, reserves budget before dispatch. Reported tokens and the actual model's rates reconcile that reservation once. Failed or unpriced calls retain their hold. The dashboard reports overruns and unknown costs separately. Completed analysis reuses estimate avoided cost using the original recorded price. These are estimates. Use provider billing limits for hard caps. External search and standalone Streamlit calls are excluded. Account data deletion clears the ledger.

### Phase 13 - Interview and outreach

Open **Interview and outreach** beside an application. The recorded submission takes priority over later drafts. Without a recorded submission, the latest approved rewrite is used. Technical, project, behavioral and STAR prompts select relevant approved excerpts or request missing evidence. Original-only submissions support practice prompts without verified answer excerpts.

Choose an approved line to draft a cover letter, connection request, recruiter email or follow-up. Review the recipient and wording. Edits are local and require acknowledgment before using the copy button. Reset restores the generated text. Switching the source can discard edits. Nothing is sent automatically.

### Phase 14 - Career analytics

Open **Career analytics and AI spending** for seven-day, 30-day or custom inclusive date ranges. The cohort uses the most recent submitted revision's applied date or the latest analysis date when undated. Weekly and monthly trends require a dated application. Each posting counts once, with gaps from its latest analysis. Separate counts show analysis volume and reuse. The tracker and API share `apps/web/lib/stages.json`.

Recorded interviews and offers are independent milestones. An offer without an interview record is flagged without inventing an interview. Response delay uses the first recorded interview, rejection or offer date. Tracker update dates may differ from employer response dates. Revision numbers are local to each application. Outcomes do not establish causation. Provider spending uses its own UTC windows independent of application filters.

## Current Product Status

The following security and reliability features are implemented. Hosted deployment and live-service verification remain separate release checks:

| Phase | Status | Delivered |
| --- | --- | --- |
| Reliability Phase 0: containment | Complete | Production API URL validation, environment-driven CORS, recoverable client errors, removal of public development labels, and fail-fast production configuration. |
| Reliability Phase 1: authentication and ownership | Complete | Supabase email authentication, JWT verification in FastAPI, protected product routes, authenticated user mapping, user-scoped repositories, cross-account `404` responses, and ownership isolation tests. |
| Reliability Phase 2: analysis lifecycle | Complete | Durable pending, processing, completed, and failed states; `202 Accepted` analysis requests; client polling; typed provider errors; independently committed failure events; and Redis/RQ production dispatch. |
| Privacy Phase 3: retention and deletion | Complete | Redacted-only default persistence, optional AES-GCM encrypted originals, per-analysis and account-data deletion, configurable expiry, cleanup tooling, and server-managed FastAPI provider credentials. |
| LLM Phase 4: boundary and schema hardening | Complete | Strict nested Pydantic contracts, generated JSON Schema, fail-closed provider validation, untrusted-document delimiters, and malformed-output and prompt-injection tests. |
| API Phase 5: hardening and scale | Complete | Streamed upload limits, request deadlines, Redis-backed production rate limits, trusted hosts, security headers, bounded pagination, idempotent analysis creation, and SQL-backed skill-gap aggregation. |
| Verification Phase 6: production checks | Complete | PostgreSQL service-container tests, Playwright product journeys, bounded load scenarios, adversarial security tests, and versioned LLM evaluation fixtures. |
| Public-beta readiness | Controls implemented; hosted verification pending | Privacy and terms pages, password recovery, explicit provider-processing consent, support links, scheduled retention cleanup, uptime checks, and per-account daily analysis quotas. |

Supabase stores login identities in its managed `auth.users` table, visible under **Authentication > Users**. TruthFit stores its application user record and owned analyses in the database selected by `DATABASE_URL`. A local `DATABASE_URL` therefore keeps application tables in local PostgreSQL even though authentication is handled by Supabase.

## Streamlit v1 Screenshots

These screenshots show the currently deployed Streamlit demo. Updated Next.js product screenshots will replace this section when the new frontend is publicly deployed.

| Home | Analyze | Overview |
| --- | --- | --- |
| ![Landing](resources/landing.png)<br><sub>Landing page with provider settings, theme toggle, and product overview.</sub> | ![Analyze](resources/analyze.png)<br><sub>Privacy-first upload flow for resume, job description, job link, and project notes.</sub> | ![Dashboard](resources/dashboard.png)<br><sub>Overview tab with scores, privacy note, verdict, score drivers, and top fixes.</sub> |

| Skills & Requirements | Evidence & Risks | Improve Resume |
| --- | --- | --- |
| ![Skills and Requirements](resources/skills-requirements.png)<br><sub>Matched and missing skills, role details, and requirement-level evidence.</sub> | ![Evidence and Risks](resources/evidence-risks.png)<br><sub>Proof checks, unsupported claims, eligibility risks, and optional resume proof map.</sub> | ![Improve Resume](resources/improve-resume.png)<br><sub>Editable resume summary, rewrites, fixes, projects, certifications, and learning ideas.</sub> |

| Export & Track | Job Tracker |
| --- | --- |
| ![Export and Track](resources/export-track.png)<br><sub>PDF export, original posting link, and shortcut into job tracking.</sub> | ![Job Tracker](resources/tracker.png)<br><sub>Local tracker for role, company, link, status, salary expectation, score, priority, and notes.</sub> |

## Architecture

```mermaid
flowchart LR
    resume["Resume<br>PDF / DOCX / TXT"] --> loaders["Validation and text extraction"]
    jd["Job description<br>file, paste, or link"] --> loaders
    loaders --> redact["Privacy-aware redaction"]
    redact --> api["FastAPI services"]
    projects["Project evidence"] --> api
    web["Next.js product interface"] --> api
    streamlit["Streamlit v1 demo"] --> shared["Shared domain services"]
    api --> shared
    shared --> providers["Gemini / Claude / OpenAI / Perplexity"]
    providers --> schema["Structured validation and normalization"]
    schema --> db[("PostgreSQL / SQLite")]
    db --> gaps["SQL skill-gap summary"]
    schema --> review["Fit review and tailoring"]
    db --> history["Analysis history and job tracker"]
    sample["No-API sample analysis"] --> streamlit
```

The UI layers do not contain the core analysis logic. FastAPI routes call services, services call shared parsing and analysis modules, and persistence is isolated behind SQLAlchemy repositories. The same loaders, privacy rules, provider clients, structured schemas, evidence scoring, and cleanup services can support both interfaces.

- `apps/web/` contains the Next.js product interface.
- `apps/api/` contains FastAPI routes, application services, and SQLAlchemy repositories.
- Local analysis work uses FastAPI background tasks. Production uses Redis and RQ so provider calls do not hold request or database transactions open.
- Production API replicas share Redis-backed rate limits; local development uses an in-memory limiter.
- `source/ai/` contains prompts, provider clients, retry/fallback behavior, and structured schemas.
- `source/loaders/` contains upload validation and shared file extraction.
- `source/services/` contains evidence, scoring, reporting, privacy, tracker, URL, and observability logic.
- `source/pages/` and `source/ui/` contain the Streamlit v1 experience.

For the detailed current architecture, target v2 architecture, migration plan, and architecture decisions, see:

- [Architecture](docs/architecture.md)
- [Two-minute architecture walkthrough](docs/architecture-walkthrough.md)
- [FastAPI backend](docs/api.md)
- [Generated analysis schema](docs/analysis-result.schema.json)
- [Privacy and retention case study](docs/privacy-retention-case-study.md)
- [Portfolio pitch and GitHub pin copy](docs/portfolio-pitch.md)
- [Platform roadmap](docs/platform-roadmap.md)
- [v1 Streamlit baseline](docs/v1-baseline.md)
- [Architecture decision records](docs/adr/ADR-001-keep-streamlit-v1-as-baseline.md)

## What It Does

- Upload a resume as PDF, DOCX, or TXT.
- Upload or paste a job description on the same review screen.
- Add the original job posting link.
- Choose Gemini, Claude, OpenAI, or Perplexity with server-managed keys in FastAPI or a temporary key in Streamlit.
- Extract hard requirements, preferred signals, role metadata, and ATS formatting risks.
- Generate a structured fit review with explainable scores, evidence, risks, and priority fixes.
- Review Apply Readiness, score drivers, requirement coverage, missing proof, and unsupported claims.
- Accept, edit, reject, and copy evidence-grounded bullet rewrites in the Next.js tailoring workflow.
- Save completed analyses to an API-backed Kanban tracker with role, company, location, score, notes, status, and a link back to the review.
- Create an account or sign in with Supabase Auth; dashboard, analysis, tailoring, and tracker records are isolated by the verified account identity.
- Recover forgotten passwords through Supabase email recovery and review public Privacy and Terms pages before creating an account.
- Require explicit analysis consent before redacted resume and job text is sent to a selected provider.
- Enforce an atomic daily analysis allowance per account to protect server-managed provider usage under concurrent traffic.
- Use a no-API sample report so reviewers can explore the product without adding an API key.

Safe demo inputs are included in [`samples/sample_resume.txt`](samples/sample_resume.txt) and [`samples/sample_job_description.txt`](samples/sample_job_description.txt). They are fictional and safe to use when testing the deployed app.

## Fastest Demo Path

1. Open the [live app](https://truthfit-resume-ai-vaos6czappyfazhugbyffub.streamlit.app/).
2. Click **Try Demo** in the sidebar.
3. Review the dashboard sections in order: Overview, Skills & Requirements, Evidence & Risks, Improve Resume, and Export & Track.
4. Open **Tracker** to see how a completed analysis can be saved as an application record.

The demo uses synthetic data and does not call Gemini, Claude, OpenAI, or Perplexity.

## Core Features

### Privacy-Aware Review

TruthFit applies best-effort redaction before resume preview, proof mapping, and live provider calls. It currently targets common names, phone numbers, emails, URLs, and street-style addresses.

The Streamlit app does not save uploaded resume and job-description files. It uses session text for analysis and stores local tracker data when an entry is saved. Completed FastAPI analyses store redacted resume text by default, plus JD text, the structured result, evidence records, and operational events. Original resume text remains transient unless the account explicitly enables encrypted retention. Parse-only API requests are not persisted. See [API storage and access boundaries](docs/api.md#storage-and-access-boundaries).

The redaction heuristic is covered by tests against several realistic resume-header layouts across US, India, UK, and GCC-style contact formats. The current fixture set redacts all checked sensitive tokens, but this is still a test-sample result, not a guarantee for every resume design.

The Next.js product publishes plain-language [Privacy](apps/web/app/privacy/page.tsx) and [Terms](apps/web/app/terms/page.tsx) pages. The analysis form requires a separate consent acknowledgement before provider processing. Account settings show stored-data counts, retention information, and daily analysis usage.

### Resume Evidence Score

TruthFit does not only ask "does this keyword appear?" It also checks whether claims are backed by concrete proof:

- work experience
- project evidence
- tools and technologies
- measurable outcomes
- education or certification details

This helps separate strong resume evidence from unsupported or vague claims.

### Score Explanation

The fit review shows:

- overall match
- technical match
- requirement and keyword coverage
- resume evidence strength
- eligibility fit
- experience fit
- score drivers that explain what raised or lowered the final score
- Apply Readiness based on parser checks, requirement coverage, unsupported claims, and the top three fixes

## How Scoring Works

TruthFit uses structured model output plus local normalization checks. The score is not a real ATS simulation; it is a transparent review score designed to show fit, risk, and evidence quality.

- **Overall match** summarizes the role fit after technical skills, keyword coverage, experience, eligibility, and proof quality are considered.
- **Technical match** checks whether the resume supports the tools, systems, and workflows requested in the job description.
- **ATS coverage** measures keyword and requirement coverage, but it does not claim to reproduce any employer's ATS.
- **Resume evidence proof** checks whether important claims are backed by work, project, tool, metric, education, or certification evidence.
- **Eligibility and experience** flag location, authorization, salary, years-of-experience, or must-have requirement risks when the JD makes them visible.
- **Score drivers** explain what raised or lowered the final score so the result does not feel like a black box.

The prompt requires the model to write "Not found in resume" when evidence is missing. The UI also shows confidence, resume evidence, JD evidence, and what should be verified manually for major findings.

Before results are rendered, TruthFit validates the model response with Pydantic-backed schema checks. Missing sections are filled with safe defaults, score fields are clamped to 0-100, and malformed list/dictionary sections are normalized so the dashboard does not render raw or unstable model output.

### Skills and Requirements Review

The app compares the resume against must-have and nice-to-have job requirements, then shows matched and missing skills in a table with:

- skill
- status
- importance
- resume evidence
- suggested action

### Proof and Risk Checks

TruthFit flags gaps that could weaken an application:

- unsupported claims
- eligibility or location risks
- timeline issues
- missing requirement evidence
- claims that should be verified manually before rewriting the resume

### Resume Improvement Tools

The app can generate:

- tailored resume summary
- rewritten bullets grounded in existing evidence
- before/after bullet comparisons
- resume fix suggestions
- project suggestions
- certification suggestions
- optional cover letter

The Next.js tailoring page adds an inline bullet editor with accept, edit, reject, and copy actions. Those decisions currently remain in browser state and are not yet persisted or exported as a new resume file.

### Chat and Export

After an analysis is generated, the chat helper can answer follow-up questions, draft a cover letter, suggest recruiter outreach, or explain the score. The report can also be exported as a PDF.

### Basic Observability

TruthFit logs privacy-safe operational events for local and cloud debugging:

- provider/model used for live calls
- request duration and retry attempts
- JSON parsing failures
- file loading errors
- chat and analysis failures

Logs intentionally exclude API keys, prompts, resume text, job descriptions, and uploaded file contents.

Provider failures are stored as failed runs with a safe error category and message. They are not converted into successful zero-score analyses.

## Product Interfaces

### Next.js Product Interface

- **Analyze:** resume upload, redacted preview, ATS formatting checks, JD extraction, regional targeting, and provider setup on one page.
- **Dashboard:** recent saved analyses, average match score, recurring skill gaps, provider usage, and failed runs.
- **Fit Review:** five score dimensions, Apply Readiness, score drivers, requirement coverage, skills evidence, unsupported claims, and tracker actions.
- **Tailoring:** priority fixes, tailored summary, inline bullet editing, project ideas, certifications, learning steps, and optional cover letter.
- **Tracker:** API-backed Kanban columns for Saved, Applied, Interview, and Rejected opportunities.

### Streamlit v1 Demo

The deployed Streamlit interface remains available as a self-contained portfolio demo. It includes the no-API sample dashboard, five analysis sections, follow-up chat, PDF export, theme switching, and a local JSON-backed tracker.

## Tech Stack

- Python
- Streamlit
- Plotly
- pandas
- pypdf
- python-docx
- Google Gemini API
- Anthropic Claude API
- OpenAI API
- Perplexity API
- pytest
- GitHub Actions
- FastAPI
- SQLAlchemy
- Alembic
- PostgreSQL
- Next.js
- React
- TypeScript

## Setup

TruthFit is developed and tested with **Python 3.12.14**. The repository includes `.python-version`, `runtime.txt`, and a runtime check so local and CI environments use Python 3.12 rather than the system Python 3.14 installation.

### Python Environment

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python scripts/check_python_version.py
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

Copy `.env.example` to `.env` for local development, or enter a temporary provider key in the Streamlit interface:

```env
GEMINI_API_KEY=your_gemini_api_key_here
ANTHROPIC_API_KEY=your_anthropic_api_key_here
OPENAI_API_KEY=your_openai_api_key_here
PERPLEXITY_API_KEY=your_perplexity_api_key_here
```

### Streamlit v1

```powershell
streamlit run app.py
```

The Streamlit app opens at `http://127.0.0.1:8501`.

### Next.js + FastAPI Product Interface

Create a Supabase project and enable Email authentication. Add both `http://127.0.0.1:3000/auth/callback` and `http://localhost:3000/auth/callback` to the allowed redirect URLs in Supabase. Copy the project URL and publishable key into the API and frontend environments. For public account creation, create an hCaptcha site, add its site key to the frontend, and configure its secret under Supabase Authentication > Bot and Abuse Protection.

Root `.env`:

```env
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_JWT_AUDIENCE=authenticated
TRUTHFIT_ANALYSIS_QUEUE=background
```

For a public API deployment, use `TRUTHFIT_ANALYSIS_QUEUE=rq`, set `REDIS_URL`, and run an RQ worker. FastAPI rejects browser-provided keys in both queue modes and strips key fields before enqueueing; keep Redis private and encrypted because queued jobs still contain sensitive analysis metadata.

The current provider catalog is returned by `GET /providers` and is the source of truth for both interfaces. Retired model IDs are rejected before an analysis is created.

`apps/web/.env.local`:

```env
NEXT_PUBLIC_TRUTHFIT_API_URL=http://127.0.0.1:8000
NEXT_PUBLIC_SUPABASE_URL=https://your-project.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=your_publishable_key
NEXT_PUBLIC_HCAPTCHA_SITE_KEY=your_hcaptcha_site_key
```

Configure persistence and apply the database migration. PostgreSQL is recommended for deployment; without `DATABASE_URL`, development uses SQLite at `.truthfit/truthfit.db`.

```powershell
$env:DATABASE_URL = "postgresql+psycopg://user:password@localhost:5432/truthfit"
alembic upgrade head
```

Alembic reads the repository root `.env`; an explicitly exported `DATABASE_URL` takes precedence. If the URL points to `localhost`, tables are created in local PostgreSQL. To keep application records in Supabase Postgres, use the Supabase database connection string instead.

Start the API:

```powershell
py -3.12 -m uvicorn apps.api.app.main:app --reload --env-file .env
```

The Swagger UI is available at `http://127.0.0.1:8000/docs`. To seed safe sample records:

```powershell
py -3.12 scripts/seed_database.py
```

In another terminal, start the frontend:

```powershell
cd apps/web
npm ci
npm run dev
```

The frontend opens at `http://127.0.0.1:3000`. Sign in or create an account before opening dashboard, analysis, tailoring, or tracker routes. Production builds require explicit API and Supabase configuration.

```env
NEXT_PUBLIC_TRUTHFIT_API_URL=https://your-api-host
NEXT_PUBLIC_SUPABASE_URL=https://your-project.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=your_publishable_key
NEXT_PUBLIC_HCAPTCHA_SITE_KEY=your_hcaptcha_site_key
```

Production API deployments must also set `TRUTHFIT_ENV=production`, `SUPABASE_URL`, and a comma-separated `TRUTHFIT_ALLOWED_ORIGINS` value. FastAPI verifies Supabase JWT signatures and scopes every analysis, dashboard, and tracker query to the authenticated subject.

Runtime and development dependencies are pinned for repeatable local and cloud builds. See [database setup](docs/api.md#database) for additional PostgreSQL and migration guidance.

## Tests

Install the dev dependency and run the test suite:

```bash
pip install -r requirements-dev.txt
pytest -q
```

The test suite covers:

- resume and JD file loaders
- JSON extraction from messy LLM output
- job tracker normalization, save/load, and dedupe behavior
- PDF report generation
- UI text cleanup
- privacy-aware redaction
- resume proof map generation
- resume evidence scoring
- API authentication, cross-user ownership isolation, route contracts, database health, persisted analysis retrieval, dashboard summaries, tracker compatibility, and mocked provider responses

Validate the Next.js frontend separately:

```powershell
cd apps/web
npm run typecheck
npm run build
```

Run the additional verification layers when changing API, auth, or model behavior:

```powershell
python -m pytest -q -m security
python -m pytest -q -m evaluation
python scripts/run_llm_evaluations.py

cd apps\web
$env:TRUTHFIT_E2E_PYTHON = "C:\path\to\repo\.venv\Scripts\python.exe"
npx playwright install chromium
npm run test:e2e
```

The repository now includes unit/API tests, marked security and LLM-evaluation suites, an eight-case versioned evaluation baseline, a real PostgreSQL integration test, Playwright browser workflows, TypeScript validation, and a production Next.js build.

### Continuous Integration

GitHub Actions runs independent verification jobs on every push and pull request:

- **Python:** installs the pinned dependencies on Python 3.12.14, verifies the interpreter, runs unit, security, and LLM-evaluation suites, and checks the repository with Ruff.
- **Web:** installs the lockfile-pinned packages on Node.js 24, runs the TypeScript check, and creates a production Next.js build.
- **PostgreSQL:** applies Alembic migrations to PostgreSQL 17 and runs repository integration tests.
- **Browser:** installs Chromium and exercises upload, analysis, polling, tracker, and authorization workflows with Playwright.
- **Load smoke:** submits bounded concurrent parsing and analysis traffic against the isolated E2E API.

All verification jobs must pass before a product update is considered ready to merge.

## Deployment

The public Streamlit v1 demo is deployed on Streamlit Community Cloud. The Next.js product interface requires the frontend, API, and database to be deployed separately.

```mermaid
flowchart LR
    browser["Browser"] --> web["Next.js frontend<br>Vercel / Node host"]
    web --> auth["Supabase Auth"]
    web --> api["FastAPI API<br>container host"]
    api --> postgres[("Managed PostgreSQL")]
    api --> redis[("Private TLS Redis")]
    redis --> worker["RQ worker"]
    worker --> providers["LLM providers"]
    scheduler["Retention cleanup scheduler"] --> api
```

This diagram describes the **future public Next.js product deployment**, not the current Streamlit URL.

| Component | Recommended deployment |
| --- | --- |
| Streamlit v1 demo | Streamlit Community Cloud |
| Next.js frontend | Vercel, Netlify, or a Node-capable container host |
| FastAPI backend | Render, Railway, Fly.io, or a container platform |
| PostgreSQL | Neon, Supabase, Railway, or Render |
| Redis and RQ worker | Private managed Redis plus a separate worker process/container |

Keep provider keys out of the repository. The current portfolio flow supports user-provided keys; a production service should use controlled server-side keys with authentication, rate limits, and usage caps.

Durable API environments require the database to match the Alembic head revision and refuse to start on schema drift. Apply migrations before each release:

```bash
alembic upgrade head
```

Run the PostgreSQL backup/restore drill before production releases and after material schema changes:

```bash
python scripts/verify_backup_restore.py
```

The runtime database role should remain least-privileged. If it cannot create the isolated
verification database, provide a temporary administrative connection through
`TRUTHFIT_ADMIN_DATABASE_URL`, run the drill, and then remove that variable. Passwords are passed
to PostgreSQL tools through `PGPASSWORD` and are not included in command arguments.

See [DEPLOYMENT.md](DEPLOYMENT.md) for deployment steps.

## Limitations

- The ATS score is an approximation, not a real ATS simulation.
- ATS formatting checks are deterministic heuristics over extracted content and cannot reproduce every employer parser.
- Model output can be incomplete, inconsistent, or overconfident.
- PDF parsing can be messy for resumes with columns, tables, images, or unusual layouts.
- Privacy redaction is heuristic and should not be treated as legal or compliance-grade anonymization.
- Live analysis still sends redacted resume/JD text to the selected provider.
- Inline tailoring decisions are not persisted or exported as a new DOCX/PDF resume.
- Regional targeting is an initial prompt-based mode, not a validated market-specific rules engine.
- The Streamlit tracker is local; the Next.js tracker is authenticated and database-backed.
- The Next.js frontend is not yet publicly deployed.

## Roadmap

TruthFit now includes the Streamlit v1 baseline and a locally verified Next.js/FastAPI product with authenticated ownership, PostgreSQL persistence, asynchronous analysis, privacy controls, hardened schemas, API safeguards, and production verification suites. The detailed phased plan is tracked in [docs/platform-roadmap.md](docs/platform-roadmap.md).

### 1. Security and User-Scoped History

Phases 0-6 now cover production configuration, account ownership, durable analysis state, redacted-only storage, optional encrypted retention, user-controlled deletion, rate limits, hostile-input tests, and cross-account authorization checks. Public-beta controls add atomic per-account provider quotas, versioned consent records, prompt/schema provenance, scheduled cleanup, uptime checks, and recovery flows. The next security work is key rotation, centralized alerting, and an external security review before broad public use.

### 2. Persistent Resume Versions and Export

Persist accepted, edited, and rejected bullet decisions. Let each tracked job reference the exact tailored resume version used, then export that version to DOCX or PDF.

### 3. GitHub Evidence Extractor

Allow users to paste GitHub repository links and automatically extract project evidence from README files, tech stacks, commits, folder structure, and documentation. This would make project suggestions and resume proof scoring more grounded in real portfolio work.

### 4. Project Recommendation Model

Build a stronger recommendation layer that maps missing role evidence to specific portfolio projects, including scope, stack, difficulty, timeline, resume bullet examples, and the exact requirement each project would support.

### 5. Role and Region-Specific Review Modes

Replace the current regional prompt hints with tested India, GCC, and US rules for role titles, notice periods, location and visa realities, resume conventions, and hiring terminology. Add role-specific weighting for Data Engineering, Analytics, Software Engineering, and Machine Learning.

### 6. Production Provider Controls

Add managed provider quotas, rate limiting, abuse controls, per-account usage reporting, and security monitoring. Production RQ runs already use server-managed provider credentials and reject browser-provided keys.

### 7. Evaluation and Score Calibration

Expand the eight-case versioned evaluation baseline into a larger human-reviewed dataset for requirement extraction, evidence precision, unsupported-claim detection, redaction, score calibration, and tailoring safety. Add release-to-release drift reporting rather than relying only on pass/fail ranges.

### 8. Containerized Deployment and Observability

Containerize the Next.js, FastAPI, worker, and PostgreSQL product path. Production CORS and trusted-host controls are already configurable; add metrics, tracing, health monitoring, security scanning, staging promotion, and deployment automation.

## Privacy Note

TruthFit applies heuristic redaction before resume preview, proof mapping, and live analysis. Streamlit does not save uploaded files. FastAPI stores redacted resume text by default; users may explicitly retain an AES-GCM encrypted original when the server has a retention key configured. JD text and structured results remain persisted until the run expires or the user deletes them. Resume/JD text may still be sent to the selected provider during live analysis. Redaction is best-effort, not compliance-grade anonymization.

## Git Hygiene

The repo ignores local secrets, virtual environments, logs, tracker data, and generated reports. Do not commit `.env`, `.streamlit/secrets.toml`, real resumes, or private job application data.

## License

Copyright (c) 2026 Sarth.

This project is source-available for portfolio review only. Reuse, redistribution, sublicensing, or commercial use is not permitted without written permission. See [LICENSE](LICENSE).
