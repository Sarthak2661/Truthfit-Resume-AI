import Link from "next/link";

export default function PrivacyPage() {
  return (
    <article className="legal-page">
      <span className="section-label">Privacy notice</span>
      <h1>How TruthFit handles your data</h1>
      <p className="legal-updated">Last updated: November 3, 2026</p>

      <section><h2>What we process</h2><p>TruthFit processes account details, resumes, job descriptions, analysis results, and tracker notes needed to provide the service. Resume and job text may contain personal or sensitive information, so only upload content you are authorized to use.</p></section>
      <section><h2>What is redacted</h2><p>Before live analysis, TruthFit attempts to remove common names, email addresses, phone numbers, profile URLs, and street-style addresses. Redaction is best-effort and may not detect every personal detail or unusual resume layout.</p></section>
      <section><h2>Analysis providers</h2><p>When you start an analysis, redacted resume text and the job description are sent to the provider you select: Gemini, Claude, OpenAI, or Perplexity. The selected provider is shown beside the Analyze button. Provider handling is also governed by that provider&apos;s terms and privacy policy.</p></section>
      <section><h2>Storage and retention</h2><p>TruthFit stores redacted resume text, job details, results, and operational events for your account. Original resume text is discarded unless you explicitly enable encrypted retention. The default retention periods are 30 days for completed runs, 7 days for failed runs, and 1 day for pending runs; a deployment may configure different periods.</p></section>
      <section><h2>Local preparation and downloads</h2><p>Local-first mode keeps evidence and job text in browser memory. Clear the workspace or reload to discard them. Local evidence backups are encrypted in your browser with your passphrase. Private contact headers are added on this device after verification. Finished resumes contain readable personal information. In the regular workspace, approved resume downloads are rendered and checked on the server. Your browser and clipboard may retain copies after you delete an application.</p></section>
      <section><h2>Resume rewrites</h2><p>Confirmed interview answers included in a review are retained with that application in redacted form. With your consent, the application provider receives job context and redacted evidence for rewriting. A separate request checks the proposed wording against its citations. Versions, cited evidence and confirmed follow-ups remain in application history until deletion or expiry.</p></section>
      <section><h2>API keys</h2><p>Provider keys are managed by the server. Master resumes stay in page memory until reload or sign-out unless you save an encrypted copy. Interview drafts stay in memory until confirmation. Confirmed answers included in a review are sent to the provider and can appear in saved results. Saving a master also stores extracted facts and any profile additions encrypted until expiry or deletion. GitHub imports request public repository metadata from GitHub. Deleting a master removes these additions and leaves separate analysis history intact.</p></section>
      <section><h2>Your choices</h2><p>You can inspect stored-data counts and delete an individual analysis or all TruthFit application data in Settings. Deleting application data does not delete the Supabase authentication identity. For account-identity deletion or support, use the repository support link below.</p></section>
      <section><h2>Security and limitations</h2><p>TruthFit uses account isolation, encrypted transport on deployed services, request limits, and structured validation. No system is risk-free, and TruthFit is not a compliance-grade anonymization service.</p></section>
      <p className="legal-contact">Questions or deletion help: <a href="https://github.com/Sarthak2661/Truthfit-Resume-AI/issues">open a support issue</a>. Also review the <Link href="/terms">Terms of Use</Link>.</p>
    </article>
  );
}
