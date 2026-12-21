"use client";

import { useRouter } from "next/navigation";
import { useMaster, type ResumeParseResult } from "../../components/MasterSession";
import { ProfileDetails } from "../../components/ProfileDetails";
import { PostingChecks } from "../../components/PostingChecks";
import { EvidenceInterview } from "../../components/EvidenceInterview";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { authenticatedFetch } from "../../lib/authenticated-fetch";
import type { ProviderInfo } from "../../lib/api-types";

type JobParseResult = {
  text: string;
  char_count: number;
  job_link: string;
  job_title: string;
  company: string;
  hard_requirements: string[];
  preferred_requirements: string[];
};

export function JobAnalysisClient({ providers }: { providers: ProviderInfo[] }) {
  const [revision,setRevision] = useState(0);
  const [interviewLength,setInterviewLength] = useState(0);
  const [confirming,setConfirming] = useState(false);
  const [notesLength,setNotesLength] = useState(0);
  const total = notesLength + interviewLength + Number(notesLength>0 && interviewLength>0);
  const resumeFormRef = useRef<HTMLFormElement>(null);
  const jobFormRef = useRef<HTMLFormElement>(null);
  const analysisFormRef = useRef<HTMLFormElement>(null);
  const analysisRequestRef = useRef<{ fingerprint: string; key: string } | null>(null);
  const [job, setJob] = useState<JobParseResult | null>(null);
  const router = useRouter();
  const { resume, setResume, expires, setExpires, ready } = useMaster();
  const resumeText = resume?.text ?? "";
  const resumeFileName = resume?.filename ?? "";
  const [saving, setSaving] = useState(false);

  async function updateMaster(remove: boolean) {
    if (remove && !window.confirm("Delete the master resume and all additional profile details? Existing analysis history is separate.")) return;
    setSaving(true);
    setError("");
    try {
      if (!remove || expires) {
        const response = await authenticatedFetch("/resumes/master", remove ? { method: "DELETE" } : {
          method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(resume),
        });
        if (!response.ok) throw new Error();
        if (!remove) setExpires((await response.json()).expires_at);
      }
      if (remove) {
        setResume(null);
        setExpires("");
        resumeFormRef.current?.reset();
        analysisRequestRef.current = null;
        setAnalysisConsent(false);
      }
    } catch {
      setError("Could not update encrypted storage. Your current resume is unchanged.");
    } finally {
      setSaving(false);
    }
  }

  const [jobTextInput, setJobTextInput] = useState("");
  const [jobLinkInput, setJobLinkInput] = useState("");
  const [jobTitleInput, setJobTitleInput] = useState("");
  const [companyInput, setCompanyInput] = useState("");
  const [targetRegion, setTargetRegion] = useState("US");
  const [provider, setProvider] = useState(providers[0]?.name ?? "Gemini");
  const [model, setModel] = useState(providers[0]?.default_model ?? "");
  const [analysisConsent, setAnalysisConsent] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [parsingResume, setParsingResume] = useState(false);
  const [parsingJob, setParsingJob] = useState(false);

  const providerModels = providers.find((item) => item.name === provider)?.models ?? [];

  useEffect(() => {
    clearLegacyReviewStorage();
    setProvider(sessionStorage.getItem("truthfit.provider") ?? providers[0]?.name ?? "Gemini");
    setModel(sessionStorage.getItem("truthfit.model") ?? providers[0]?.default_model ?? "");
  }, []);

  useEffect(() => {
    const savedModel = sessionStorage.getItem("truthfit.model");
    if (savedModel && providerModels.includes(savedModel)) {
      setModel(savedModel);
      return;
    }

    setModel(providerModels[0] ?? "");
  }, [provider]);

  useEffect(() => {
    sessionStorage.setItem("truthfit.provider", provider);
  }, [provider]);

  useEffect(() => {
    sessionStorage.setItem("truthfit.model", model);
  }, [model]);

  async function parseResume() {
    if (!resumeFormRef.current) {
      return;
    }

    const fileInput = resumeFormRef.current.elements.namedItem("file") as HTMLInputElement | null;
    if (!fileInput?.files?.length) {
      setError("Choose a resume file before parsing.");
      return;
    }

    setError("");
    setParsingResume(true);

    try {
      const form = new globalThis.FormData();
      form.set("file", fileInput.files[0]);
      const response = await authenticatedFetch("/resumes/parse", { method: "POST", body: form });

      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        setError(body.detail ?? "Resume parsing failed.");
        return;
      }

      const parsed = (await response.json()) as ResumeParseResult;
      if (expires) {
        if (!window.confirm("Replace your encrypted master with this resume?")) return;
        const saved = await authenticatedFetch("/resumes/master", {
          method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(parsed),
        });
        if (!saved.ok) { setError("Replacement failed. Your saved resume is unchanged."); return; }
        setExpires((await saved.json()).expires_at);
      }
      setResume(parsed);
      setAnalysisConsent(false);
      analysisRequestRef.current = null;
      resumeFormRef.current?.reset();
    } catch {
      setError("Resume parsing could not start in this browser. Refresh the page and try again.");
    } finally {
      setParsingResume(false);
    }
  }

  async function parseJob() {
    if (!jobFormRef.current) {
      return;
    }

    setError("");
    setParsingJob(true);

    try {
      const fileInput = jobFormRef.current.elements.namedItem("file") as HTMLInputElement | null;
      const pastedTextInput = jobFormRef.current.elements.namedItem("pasted_text") as HTMLTextAreaElement | null;
      const jobLinkField = jobFormRef.current.elements.namedItem("job_link") as HTMLInputElement | null;
      const pastedText = pastedTextInput?.value ?? jobTextInput;
      const jobLink = jobLinkField?.value ?? jobLinkInput;
      const hasFile = Boolean(fileInput?.files?.length);
      const body = hasFile ? new globalThis.FormData() : new URLSearchParams();

      if (hasFile && body instanceof globalThis.FormData && fileInput?.files?.[0]) {
        body.set("file", fileInput.files[0]);
      }

      body.set("pasted_text", pastedText);
      body.set("job_link", jobLink);

      const response = await authenticatedFetch("/jobs/parse", { method: "POST", body });

      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        setError(body.detail ?? "Job parsing failed.");
        return;
      }

      const parsed = (await response.json()) as JobParseResult;
      setJob(parsed);
      setJobTextInput(parsed.text);
      setJobLinkInput(parsed.job_link);
      setJobTitleInput(parsed.job_title);
      setCompanyInput(parsed.company);
    } catch {
      setError("Requirements extraction could not start in this browser. Refresh the page and try again.");
    } finally {
      setParsingJob(false);
    }
  }

  async function runAnalysis() {
    if (!analysisFormRef.current) {
      return;
    }
    if (!analysisConsent) {
      setError("Confirm the analysis consent before sending documents to the selected provider.");
      return;
    }

    setLoading(true);
    setError("");

    try {
      const form = new FormData(analysisFormRef.current);
      const jobDescription = job?.text || String(form.get("job_description") ?? "");
      const jobLink = job?.job_link || String(form.get("job_link") ?? "");

      const payload = {
        create_application: true,
        resume_text: resumeText,
        resume_file_name: resumeFileName,
        job_description: jobDescription,
        job_link: jobLink,
        job_title: form.get("job_title"),
        company: form.get("company"),
        include_cover_letter: form.get("include_cover_letter") === "on",
        user_projects: String(form.get("user_projects") ?? "").trim(),
        confirmed_answers: JSON.parse(String(form.get("interview_text") || "[]")),
        interview_ids: JSON.parse(String(form.get("interview_ids") || "[]")),
        provider,
        model,
        retain_original_resume: false,
        analysis_consent: analysisConsent,
        consent_version: "2026-11-04",
        resume_formatting_checks: resume?.ats_formatting_checks ?? [],
        target_region: targetRegion,
        industry: form.get("industry"),
        employer_domain: form.get("employer_domain"),
        external_research: form.get("external_research") === "on",
      };
      const fingerprint = JSON.stringify(payload);
      if (analysisRequestRef.current?.fingerprint !== fingerprint) {
        analysisRequestRef.current = { fingerprint, key: crypto.randomUUID() };
      }

      const response = await authenticatedFetch("/analysis/run", {
        method: "POST",
        headers: {
          "content-type": "application/json",
          "idempotency-key": analysisRequestRef.current.key,
        },
        body: fingerprint,
      });

      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail ?? "Analysis failed.");
      }

      const created = await response.json();
      analysisRequestRef.current=null;
      router.push(`/analysis/${created.run_id}`);
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Analysis could not start. Check the API connection and try again.",
      );
    } finally {
      setLoading(false);
    }
  }

  if (!ready) return <p>Checking saved resume...</p>;

  return (
    <div className="grid two">
      <form className="card form" ref={resumeFormRef} onSubmit={(event) => event.preventDefault()}>
        <span className="section-label">Resume</span>
        <h3>My resume</h3>
        <Link href="/local">Use local-first mode before uploading</Link>
        <p className="muted">Reuse this resume across jobs. Session copies clear on reload or sign-out. Analysis history keeps redacted text separately.</p>
        {resume && <>
          {expires && <ProfileDetails revision={revision} key={expires} />}
          <strong>{resume.filename} · Active</strong>
          <small>{expires ? "Encrypted copy expires " + new Date(expires).toLocaleDateString() : "Session only"}</small>
          <details><summary>Preview extracted text</summary>
            {[
              resume.text.trim().length<150&&"Very little text extracted. Check for scanned pages or missing sections.",
              /[\uFFFD\u0000]/.test(resume.text)&&"Unreadable characters detected. Try a text-based export.",
              /\S[ \t]{5,}\S/.test(resume.text)&&"Wide gaps may indicate columns. Check the reading order.",
              resume.text.split("\n").some(line=>line.length>500)&&"Long lines detected. Check paragraph and bullet breaks."
            ].map(msg=>msg&&<p className="alert" key={msg}>{msg}</p>)}
            <textarea className="textarea" readOnly value={resume.text} aria-label="Original resume text" />
            <p>Redacted preview</p>
            <textarea className="textarea" readOnly value={resume.redacted_text} aria-label="Redacted resume text" />
          </details>
          {!expires && <button type="button" className="button secondary" disabled={saving || parsingResume} onClick={() => updateMaster(false)}>Save encrypted to my account</button>}
          <button type="button" className="button secondary" disabled={saving || parsingResume} onClick={() => updateMaster(true)}>Delete master resume</button>
          <button type="button" className="button" onClick={() => {
            setJob(null); setJobTextInput(""); setJobLinkInput(""); setCompanyInput(""); setJobTitleInput("");
            setAnalysisConsent(false); setError(""); analysisRequestRef.current = null;
            jobFormRef.current?.reset(); analysisFormRef.current?.reset(); setNotesLength(0);
            jobFormRef.current?.scrollIntoView();
          }}>Analyze another job description</button>
        </>}
        <label className="field">
          <span>Resume file</span>
          <input className="input" name="file" type="file" accept=".pdf,.docx,.txt" required />
        </label>
        <button className="button secondary" type="button" onClick={parseResume} disabled={!ready || saving || parsingResume}>
          {parsingResume ? "Parsing resume..." : resume ? "Replace resume" : "Parse Resume"}
        </button>
        {resume || resumeText ? (
          <div className="success">
            Resume ready: {resume?.filename ?? resumeFileName}. Personal details are hidden before review.
          </div>
        ) : (
          <p className="muted">Start here. Upload a PDF, DOCX, or TXT resume and review the redacted evidence before running analysis.</p>
        )}
        {resume ? (
          <div>
            <span className="section-label">Detected sections</span>
            {Object.entries(resume.sections).slice(0, 4).map(([name, value]) => (
              <p className="muted" key={name}>
                <strong>{name}</strong>: {value.slice(0, 180)}
              </p>
            ))}
          </div>
        ) : null}
        {resume?.ats_formatting_checks?.length ? (
          <div>
            <span className="section-label">ATS formatting checks</span>
            <table className="table compact">
              <tbody>
                {resume.ats_formatting_checks.slice(0, 4).map((item) => (
                  <tr key={item.check}>
                    <td>
                      <strong>{item.check}</strong>
                      <br />
                      <span className="muted">{item.detail}</span>
                    </td>
                    <td>
                      <span className={`status ${statusClass(item.status)}`}>{item.status}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </form>

      <form className="card form" ref={jobFormRef} onSubmit={(event) => event.preventDefault()}>
        <span className="section-label">Job description</span>
        <h3>Extract requirements</h3>
        <label className="field">
          <span>Job file</span>
          <input className="input" name="file" type="file" accept=".pdf,.docx,.txt" onChange={() => { setJob(null); setAnalysisConsent(false); }} />
        </label>
        <label className="field">
          <span>Paste JD</span>
          <textarea
            className="textarea"
            name="pasted_text"
            onChange={(event) => { setJob(null); setAnalysisConsent(false); setJobTextInput(event.target.value); }}
            placeholder="Paste the job description here..."
            value={jobTextInput}
          />
        </label>
        <label className="field">
          <span>Job link</span>
          <input
            className="input"
            name="job_link"
            onChange={(event) => { setJob(null); setAnalysisConsent(false); setJobLinkInput(event.target.value); }}
            placeholder="https://company.com/careers/job-id"
            value={jobLinkInput}
          />
        </label>
        <button className="button secondary" type="button" onClick={parseJob} disabled={parsingJob}>
          {parsingJob ? "Extracting requirements..." : "Extract Requirements"}
        </button>
        {job ? (
          <div className="success">
            JD ready: {job.char_count} characters. Found {job.hard_requirements.length} hard requirement(s) and{" "}
            {job.preferred_requirements.length} preferred signal(s).
          </div>
        ) : (
          <p className="muted">Paste the JD or upload a file, then extract the role signals before running the review.</p>
        )}
      </form>

      <form className="card form span-full" ref={analysisFormRef} onSubmit={(event) => event.preventDefault()}>
        <span className="section-label">Review setup</span>
        <h3>Run analysis</h3>
        <p>Each posting creates an application. Repeat postings reopen the existing review. <Link href="/dashboard">Compare applications</Link></p>
        {job && <PostingChecks jd={job.text}/>}
        {!resumeText ? <div className="alert">Upload and parse a resume above first.</div> : null}
        {!job ? <div className="alert">Extract the job description above before running the review.</div> : null}
        {job ? (
          <div className="grid two">
            <div>
              <span className="section-label">Hard requirements</span>
              {job.hard_requirements.slice(0, 5).map((item, index) => (
                <p className="muted" key={index}>{item}</p>
              ))}
            </div>
            <div>
              <span className="section-label">Preferred skills</span>
              {job.preferred_requirements.slice(0, 5).map((item, index) => (
                <p className="muted" key={index}>{item}</p>
              ))}
            </div>
          </div>
        ) : null}
        <div className="grid three">
          <label className="field">
            <span>Role title</span>
            <input
              className="input"
              name="job_title"
              onChange={(event) => setJobTitleInput(event.target.value)}
              placeholder="Data Engineer"
              value={jobTitleInput}
            />
          </label>
          <label className="field">
            <span>Company</span>
            <input
              className="input"
              name="company"
              onChange={(event) => setCompanyInput(event.target.value)}
              placeholder="Company name"
              value={companyInput}
            />
          </label>
          <label className="field">
            <span>Regional targeting</span>
            <select className="select" value={targetRegion} onChange={(event) => setTargetRegion(event.target.value)}>
              <option>US</option>
              <option>India</option>
              <option>UAE</option>
              <option>GCC</option>
              <option>Canada/Europe</option>
            </select>
          </label>
        </div>
        {job && resume && <EvidenceInterview key={resume.request_id + ":" + expires}
          origin={{job_link:job.job_link,company:companyInput,job_title:jobTitleInput}}
          refresh={()=>setRevision(n=>n+1)} onLength={setInterviewLength} onBusy={setConfirming}
          resume={resume.text} jd={job.text} saved={!!expires} changed={() => setAnalysisConsent(false)} />}
        <label className="field">
          <span>Industry (optional)</span>
          <input className="input" name="industry" maxLength={100} placeholder="Financial services" />
        </label>
        <label className="field">
          <span>Official employer domain (optional)</span>
          <input className="input" name="employer_domain" maxLength={253} placeholder="example.com" pattern="([a-zA-Z0-9-]+[.])+[a-zA-Z]{2,}" />
        </label>
        <label><input name="external_research" type="checkbox" /> Research this role with Brave Search when available. Only the role title, region, industry and optional domain are sent. Check these fields first. Without a title or search access, the review uses the JD alone.</label>
        <label className="field">
          <span>Provider</span>
          <select className="select" value={provider} onChange={(event) => setProvider(event.target.value)}>
            {providers.map((item) => (
              <option key={item.name}>{item.name}</option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Model</span>
          <select className="select" value={model} onChange={(event) => setModel(event.target.value)}>
            {providerModels.map((item) => (
              <option key={item}>{item}</option>
            ))}
          </select>
        </label>
        <label className="privacy-retention-option analysis-consent">
          <input
            aria-label="Analysis consent"
            checked={analysisConsent}
            onChange={(event) => setAnalysisConsent(event.target.checked)}
            type="checkbox"
          />
          <span>
            <strong>I understand that redacted resume, included answers, project notes and job-description content will be sent to the selected analysis provider.</strong>
            <small className="muted">
              The redacted resume and job description will be sent to the selected provider. Review the <Link href="/privacy">Privacy Notice</Link>.
            </small>
          </span>
        </label>
        <Link className="settings-link" href="/settings/providers">
          Advanced model settings
        </Link>
        <label className="field">
          <span>Project evidence</span>
          <small aria-live="polite">{total.toLocaleString("en-US")} / 5,000 characters including interview answers</small>
          {total>5000 && <span role="alert">Shorten your notes or exclude an answer before running analysis.</span>}
          <textarea className="textarea" name="user_projects" onChange={e=>{setNotesLength(Array.from(e.target.value.trim()).length);setAnalysisConsent(false);}} placeholder="Paste project notes or public GitHub links..." />
        </label>
        <label>
          <input name="include_cover_letter" type="checkbox" /> Include cover letter
        </label>
        <input name="job_description" type="hidden" value={job?.text ?? ""} />
        <input name="job_link" type="hidden" value={job?.job_link ?? ""} />
        <button className="button" type="button" onClick={runAnalysis} disabled={confirming || total>5000 || loading || saving || parsingResume || !resumeText || !job || !analysisConsent}>
          {loading ? "Running analysis..." : "Run Analysis"}
        </button>
        {error ? <div className="alert">{error}</div> : null}
      </form>
    </div>
  );
}

function clearLegacyReviewStorage() {
  [
    "truthfit.resumeParse",
    "truthfit.resumeText",
    "truthfit.resumeFileName",
    "truthfit.jobParse",
    "truthfit.jobText",
    "truthfit.jobLink",
    "truthfit.jobTitle",
    "truthfit.company",
  ].forEach((key) => localStorage.removeItem(key));
}

function statusClass(value: unknown): string {
  const normalized = String(value ?? "").toLowerCase();
  if (normalized.includes("pass") || normalized.includes("supported") || normalized.includes("good")) {
    return "good";
  }
  if (normalized.includes("fail") || normalized.includes("risk") || normalized.includes("missing")) {
    return "bad";
  }
  return "warn";
}
