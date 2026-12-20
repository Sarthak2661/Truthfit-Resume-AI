"use client";

import type { PortalSession } from "../lib/portal-session";
import { usePathname } from "next/navigation";
import type { AuthChangeEvent, Session } from "@supabase/supabase-js";
import { createContext, useContext, useEffect, useState } from "react";
import { authenticatedFetch } from "../lib/authenticated-fetch";
import { createClient } from "../lib/supabase/client";
import { e2eAuthBypassEnabled } from "../lib/e2e-auth";

export type ResumeParseResult = {
  request_id: string;
  filename: string;
  text: string;
  redacted_text: string;
  redacted_char_count: number;
  sections: Record<string, string>;
  ats_formatting_checks: AtsFormattingCheck[];
};

type AtsFormattingCheck = {
  check: string;
  status: string;
  severity: string;
  detail: string;
  recommendation: string;
};

type Master = {
  portals: Map<string,PortalSession>;
  resume: ResumeParseResult | null;
  setResume: (value: ResumeParseResult | null) => void;
  expires: string;
  setExpires: (value: string) => void;
  ready: boolean;
};

const Context = createContext<Master | null>(null);
export function useMaster() { return useContext(Context)!; }

export function MasterSession({ children }: { children: React.ReactNode }) {
  const local=usePathname()==="/local";
  const [owner, setOwner] = useState<string | null>(null);
  useEffect(() => {
    if (e2eAuthBypassEnabled()) { setOwner("test"); return; }
    const { data } = createClient().auth.onAuthStateChange((_: AuthChangeEvent, session: Session | null) => {
      setOwner(session?.user.id ?? "");
    });
    return () => data.subscription.unsubscribe();
  }, []);
  if(local && owner===null)return <p>Opening private workspace...</p>;
  if(local)return <div key={"local-"+owner}>{children}</div>;
  return <Workspace key={owner} owner={owner??""}>{children}</Workspace>;
}

function Workspace({ owner, children }: { owner: string; children: React.ReactNode }) {
  const [portals]=useState(()=>new Map<string,PortalSession>());
  const [resume, setResume] = useState<ResumeParseResult | null>(null);
  const [expires, setExpires] = useState("");
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!owner) return;
    const controller = new AbortController();
    authenticatedFetch("/resumes/master", { cache: "no-store", signal: controller.signal })
      .then(async response => {
        if (!response.ok) throw new Error();
        const saved = await response.json();
        if (controller.signal.aborted) return;
        setResume(saved?.resume ?? null);
        setExpires(saved?.expires_at ?? "");
        setReady(true);
      }).catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [owner]);
  return <Context.Provider value={{ portals, resume, setResume, expires, setExpires, ready }}>
    {failed && <p role="alert">Saved resume unavailable. Refresh to retry.</p>}
    {children}
  </Context.Provider>;
}
