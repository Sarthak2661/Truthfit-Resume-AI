import fs from "node:fs";
import path from "node:path";

import { expect, test } from "@playwright/test";

const apiUrl = "http://127.0.0.1:8011";
const sampleResume = path.resolve(process.cwd(), "../../samples/sample_resume.txt");
const sampleJob = path.resolve(process.cwd(), "../../samples/sample_job_description.txt");

test("protected API rejects a request without an access token", async ({ request }) => {
  const response = await request.get(`${apiUrl}/analysis`);
  expect(response.status()).toBe(401);
});

test("resume upload, analysis, and tracker workflow", async ({ page }) => {
  await page.goto("/jobs");
  await expect(page.getByRole("heading", { name: "Review a resume against a job" })).toBeVisible();

  await page.getByLabel("Resume file").setInputFiles(sampleResume);
  await page.getByRole("button", { name: "Parse Resume" }).click();
  await expect(page.getByText(/Resume ready:/)).toBeVisible();

  await page.getByLabel("Paste JD").fill(fs.readFileSync(sampleJob, "utf8"));
  await page.getByRole("button", { name: "Extract Requirements" }).click();
  await expect(page.getByText(/JD ready:/)).toBeVisible();

  await page.getByRole("textbox", { name: "Role title", exact: true }).fill("Data Engineer");
  await page.getByLabel("Company").fill("Northstar Analytics");
  await page.getByLabel("Analysis consent").check();
  await page.getByRole("button", { name: "Run Analysis" }).click();

  await expect(page).toHaveURL(/\/analysis\/[a-f0-9]+/, { timeout: 20_000 });
  await expect(page.getByText("Overall match")).toBeVisible({ timeout: 20_000 });

  await expect(page.getByText(/Role research.*JD only/)).toBeVisible();
  await page.getByText(/Sources and dates/).click();
  await expect(page.getByText(/Job description.*UTC/)).toBeVisible();

  await page.getByLabel("Job status").selectOption("Applied");
  await expect(page.getByText("Saved to tracker.")).toBeVisible();

  await page.getByRole("link", { name: "Analyze", exact: true }).click();
  await expect(page.getByText(/Resume ready:/)).toBeVisible();
  await expect(page.getByLabel("Paste JD")).toHaveValue("");
  await page.reload();
  await expect(page.getByRole("button", { name: "Parse Resume" })).toBeEnabled();
  await expect(page.getByText(/Resume ready:/)).toHaveCount(0);
  await page.goto("/tracker");
  await expect(page.getByRole("heading", { name: "Tracked opportunities" })).toBeVisible();
  await expect(page.getByText("Data Engineer").first()).toBeVisible();
  await expect(page.getByText("Northstar Analytics").first()).toBeVisible();
});

test("privacy, terms, and password recovery are available before sign-in", async ({ page }) => {
  await page.goto("/privacy");
  await expect(page.getByRole("heading", { name: "How TruthFit handles your data" })).toBeVisible();

  await page.goto("/terms");
  await expect(page.getByRole("heading", { name: "Terms for using TruthFit" })).toBeVisible();

  await page.goto("/login");
  await page.getByRole("button", { name: "Forgot password?" }).click();
  await expect(page.getByRole("heading", { name: "Reset your password" })).toBeVisible();
});

test("interview keeps only confirmed answers for this review", async ({page}) => {
  await page.goto("/jobs");
  await page.getByLabel("Resume file").setInputFiles(sampleResume);
  await page.getByRole("button", {name:"Parse Resume"}).click();
  await expect(page.getByText(/Resume ready:/)).toBeVisible();
  await page.getByLabel("Paste JD").fill("Required: automated scheduling with Airflow. Preferred: AWS infrastructure.");
  await page.getByRole("button",{name:"Extract Requirements"}).click();
  const chat=page.getByRole("region",{name:"Evidence interview"});
  await chat.getByLabel("Your answer").fill("I configured scheduled workflows.");
  await chat.getByText("Continue",{exact:true}).click();
  await chat.getByLabel("Follow-up answer").fill("Production verification is pending.");
  await chat.getByText("Review answer").click();
  await chat.getByText("Edit",{exact:true}).click();
  await chat.getByLabel("Your answer").fill("I configured GitHub Actions.");
  await chat.getByText("Continue",{exact:true}).click();
  await chat.getByText("Review answer").click();
  await chat.getByText("Confirm evidence").click();
  await chat.getByLabel("Your answer").fill("Never include this draft.");
  await chat.getByText("Skip remaining").click();
  await expect(chat.getByText("I configured GitHub Actions. Production verification is pending.")).toBeVisible();
  await expect(chat.getByText(/Never include/)).toHaveCount(0);
  await chat.getByText("Exclude from review").click();
  await expect(chat.getByText(/Production verification/)).toHaveCount(0);
});

test("reuse confirmed details across jobs and enforce the shared limit", async ({ page }) => {
  await page.goto("/jobs");
  await page.getByLabel("Resume file").setInputFiles(sampleResume);
  await page.getByRole("button", { name: "Parse Resume" }).click();
  await page.getByText("Save encrypted to my account").click();
  await page.getByText("Additional profile details").click();
  const chat = page.getByRole("region", { name: "Evidence interview" });
  const parse = async (jd: string) => {
    await page.getByLabel("Paste JD").fill(jd);
    await page.getByText("Extract Requirements", {exact:true}).click();
  };
  await parse("Required: configure scheduled maintenance workflows for daily imports.");
  const answer = "I scheduled maintenance workflows using GitHub Actions.";
  await chat.getByLabel("Your answer").fill(answer);
  await chat.getByText("Continue", {exact:true}).click();
  await chat.getByText("Skip follow-up").click();
  await chat.getByText("Confirm evidence").click();
  await expect(page.locator("details").getByText(answer, {exact:true})).toBeVisible();
  await parse("Required: schedule batch workflows and validate pipeline outputs.");
  await chat.getByText("Reuse this answer").click();
  await chat.getByText("Skip remaining").click();
  await expect(chat.getByText(/Confirmed answers: 1/)).toBeVisible();
  await expect(chat.getByText("Unresolved requirements")).toBeVisible();
  await page.getByPlaceholder(/Paste project notes/).fill("x".repeat(5000));
  await expect(page.getByText(/Shorten your notes/)).toBeVisible();
  await chat.getByText("Exclude from review").click();
  await expect(page.getByText(/5,000 \/ 5,000 characters/)).toBeVisible();
  await expect(page.getByText(/Shorten your notes/)).toHaveCount(0);
});

test("only an approved rewrite can be downloaded", async ({page,request}) => {
  const res = await request.post(apiUrl + "/analysis/run", {
    headers:{ Authorization:"Bearer truthfit-e2e-token" },
    data:{create_application:true, resume_text:"Projects\nCreated Python reports.",
      job_description:"Required: Python reporting and SQL automation.", analysis_consent:true,
      company:"Rewrite Example", job_title:"Analyst"}
  });
  expect(res.status()).toBe(202);
  await page.goto("/dashboard");
  const row=page.getByRole("row").filter({hasText:"Rewrite Example"});
  await row.getByRole("button",{name:/Rewrite/}).click();
  await page.getByLabel(/Send redacted evidence/).check();
  await page.getByRole("button",{name:"Rewrite and verify"}).click();
  await expect(page.getByText("Resume Integrity Report")).toBeVisible();
  await expect(page.getByRole("textbox",{name:"Original snapshot"})).toHaveValue(/Created Python reports/);
  await expect(page.getByText(/^1\s*Source-backed$/)).toBeVisible();
  await expect(page.getByLabel("Application resume")).toHaveValue(/Developed Python reports/);
  await expect(page.getByText("Download approved TXT")).toHaveCount(0);
  await page.getByText("Approve this exact version").click();
  const builder=page.getByRole("region",{name:"Resume builder"});
  await expect(builder.getByRole("img",{name:"Resume preview page 1"})).toBeVisible();
  await builder.getByLabel("Template").selectOption("Data engineer");
  await builder.getByLabel("Page limit").selectOption("2");
  await builder.getByRole("combobox",{name:"Font",exact:true}).selectOption("Times New Roman");
  await builder.getByText("Compare changes").click();
  await expect(builder.getByLabel("Changes against master")).toContainText("+Developed Python reports.");
  const leaks:string[]=[];
  page.on("request",req=>{
    if((req.url()+(req.postData()||"")).includes("private-header"))leaks.push(req.url());
  });
  await builder.getByLabel(/Add private contact/).check();
  await builder.getByLabel("Full name").fill("Sample Person");
  await builder.getByLabel("Email address").fill("private-header@example.com");
  await builder.getByText("Save layout").click();
  await expect(builder.getByText(/Layout saved/)).toBeVisible();
  const href=await page.getByText("Open full-page builder").getAttribute("href");
  for(const [button,extension] of [["DOCX","docx"],["PDF","pdf"],["Markdown","md"],["JSON","json"]]){
    const download=page.waitForEvent("download");
    await builder.getByText("Download "+button,{exact:true}).click();
    const file=await download;
    expect(file.suggestedFilename()).toBe("resume-v1."+extension);
    const bytes=fs.readFileSync(await file.path());
    if(extension==="json")expect(JSON.parse(bytes.toString()).basics.email).toBe("private-header@example.com");
    if(extension==="docx"){
      const {unzipSync,strFromU8}=await import("fflate");
      expect(strFromU8(unzipSync(bytes)["word/document.xml"])).toContain("private-header@example.com");
    }
  }
  const pending = page.waitForEvent("download");
  await page.getByText("Download approved TXT").click();
  expect((await pending).suggestedFilename()).toBe("resume-v1.txt");
  await page.getByLabel("Application resume").fill("Invented claim");
  await expect(page.getByText("Download approved TXT")).toHaveCount(0);
  await page.goto(href!);
  await expect(builder.getByLabel("Template")).toHaveValue("Data engineer");
  await expect(builder.getByLabel(/Add private contact/)).not.toBeChecked();
  await builder.getByText("Section order").click();
  await builder.getByText("Reset template order").click();
  await expect(builder.getByText("Download PDF")).toBeEnabled();
  expect(leaks).toEqual([]);
});

test("blocked rewrite fits phones and remembers skipped prompts", async ({page,request}) => {
  const response=await request.post(apiUrl+"/analysis/run",{
    headers:{Authorization:"Bearer truthfit-e2e-token"},
    data:{create_application:true,resume_text:"Projects\nCreated SQL dashboards.",
      job_description:"Required: SQL reports and Python.",company:"Mobile Analytics",job_title:"Developer",analysis_consent:true}
  });
  expect(response.status()).toBe(202);
  await page.setViewportSize({width:390,height:844});
  await page.goto("/dashboard");
  const open=page.getByRole("row").filter({hasText:"Mobile Analytics"}).getByRole("button",{name:/Rewrite/});
  await open.click();
  const run=async()=>{
    await page.getByLabel(/Send redacted evidence/).check();
    await page.getByText("Rewrite and verify",{exact:true}).click();
  };
  await run();
  const report=page.getByRole("region",{name:"Resume Integrity Report"});
  await expect(report.getByText("Blocked",{exact:true})).toBeVisible();
  await expect(report.locator("summary")).toContainText("Unverified technology");
  await expect(page.getByText("Approve this exact version")).toHaveCount(0);
  for (const width of [320,390,768,1280]){
    await page.setViewportSize({width,height:844});
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  const prompt=page.locator("summary").filter({hasText:/Evidence follow-up.*E001/});
  await expect(prompt).toBeVisible();
  await page.getByRole("button",{name:"Skip",exact:true}).click();
  await run();
  await expect(page.getByRole("combobox",{name:"Resume version",exact:true})).toHaveValue("2");
  await page.reload();
  await open.click();
  await expect(page.getByText("Revisit follow-ups")).toBeVisible();
  await expect(prompt).toHaveCount(0);
  await page.getByText("Revisit follow-ups").click();
  await expect(prompt).toBeVisible();
});

test("local bank, posting flags and evidence-only preparation stay on device", async ({page})=>{
  const outbound:string[]=[];
  page.on("request",r=>{if(r.url().startsWith(apiUrl)||r.postData()?.includes("Private example"))outbound.push(r.url());});
  await page.goto("/local");
  await page.getByLabel("Evidence, one fact per line").fill("Private example\nBuilt Python tests.\nBuilt Python tests.");
  await page.getByText("Confirm local facts").click();
  await expect(page.getByText("2 local facts")).toBeVisible();
  await page.getByRole("textbox",{name:"Job description",exact:true}).fill("Junior developer, 8 years experience, on-site, no visa sponsorship. Talent pool.\nLocation: Dubai");
  await page.getByLabel("Preferred city or country").fill("Pune");
  await page.getByLabel("I need visa sponsorship").check();
  await page.getByLabel("Remote only").check();
  for(const warning of ["junior level","hiring now","eligibility","office attendance","preferred location is missing"]){
    await expect(page.getByText(warning).first()).toBeVisible();
  }
  await page.getByText("Grounded cover letter").click();
  await page.getByRole("checkbox",{name:/E002/}).check();
  await expect(page.locator("pre").first()).toContainText("Built Python tests.");
  await expect(page.locator("pre").first()).not.toContainText("Private example");
  await page.getByText("STAR interview practice").click();
  await expect(page.getByRole("combobox",{name:"Action",exact:true})).toHaveValue("");
  await expect(page.getByText("Copy STAR story")).toBeDisabled();
  await page.getByText("Suggest STAR matches").click();
  await expect(page.getByRole("combobox",{name:"Action",exact:true})).toHaveValue("E002");
  await page.getByRole("textbox",{name:"Job description",exact:true}).fill("Junior, 3-5 years. 6 years preferred. On-site optional. Visa sponsorship available.");
  await expect(page.getByText("No matching warning signals",{exact:false})).toBeVisible();
  const password=page.getByLabel("Backup passphrase");
  await password.fill("sample-only-backup");
  const saved=page.waitForEvent("download");
  await page.getByText("Save encrypted backup").click();
  const file=await (await saved).path();
  expect(fs.readFileSync(file,"utf8")).not.toContain("Private example");
  await page.getByText("Clear workspace").click();
  const open=page.getByLabel(/Open TXT/);
  const backup={name:"backup.json",mimeType:"application/json",buffer:fs.readFileSync(file)};
  await password.fill("wrong-passphrase");
  await open.setInputFiles(backup);
  await expect(page.getByText(/Check your passphrase/)).toBeVisible();
  await expect(page.getByText("0 local facts")).toBeVisible();
  await password.fill("sample-only-backup");
  await open.setInputFiles(backup);
  await expect(page.getByText("2 local facts")).toBeVisible();
  await page.getByText("Clear workspace").click();
  await expect(page.getByText("0 local facts")).toBeVisible();
  expect(outbound).toEqual([]);
});
