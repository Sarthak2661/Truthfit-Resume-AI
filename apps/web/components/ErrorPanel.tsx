"use client";

import { useRouter } from "next/navigation";

export function ErrorPanel({ message }: { message: string }) {
  const router = useRouter();
  const needsLogin = message === "Authentication is required.";
  return (
    <div className="alert" role="alert">
      <strong>Could not load this view.</strong>
      <p>{needsLogin ? "Your session may have expired. Sign in again to continue." : "The service is temporarily unavailable. Try again in a moment."}</p>
      {needsLogin ? <a className="button" href="/login">Sign in</a> : <button className="button" type="button" onClick={() => router.refresh()}>Try again</button>}
      <p className="muted">If the problem continues, <a href="https://github.com/Sarthak2661/Truthfit-Resume-AI/issues">report an issue</a>. Please do not include your resume or API keys.</p>
    </div>
  );
}
