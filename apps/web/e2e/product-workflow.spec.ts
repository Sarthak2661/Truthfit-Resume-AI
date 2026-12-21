import {checkAnswer,dedupe,draft,fields,kind,limits,matches,missing} from "../lib/application-answers";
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
  await row.getByText("Version history").click();
  const history=page.getByRole("group",{name:/Version history/});
  await history.getByText("Compare versions").click();
  await expect(history.getByLabel("Version differences")).toContainText("+Developed Python reports.");
  await history.getByText("Reject suggestion").click();
  await expect(history.getByText(/E001 .* rejected/)).toBeVisible();
  await page.getByText("Approve this exact version").click();
  await expect(page.getByText(/Resolve rejected suggestions/)).toBeVisible();
  await history.getByText("Accept suggestion").click();
  await expect(history.getByText(/E001 .* accepted/)).toBeVisible();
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
  await expect(builder.getByText(/TXT body text check passed/)).toBeVisible();
  await history.getByLabel("Version name").fill("Final application");
  await history.getByText("Save name").click();
  await expect(history.getByText(/· Final application/)).toBeVisible();
  await expect(history.getByRole("row").filter({hasText:"Final application"}).getByRole("cell",{name:"5",exact:true})).toBeVisible();
  await history.getByText("Record the submitted resume").click();
  await history.getByLabel("Submitted download").selectOption({index:1});
  await history.getByText("Record submission",{exact:true}).click();
  await expect(history.getByText(/Submission recorded/)).toBeVisible();
  await history.getByText("Saved answers and interview preparation").click();
  await history.getByLabel("Interview notes").fill("Review SQL validation.");
  await history.getByText("Save interview notes").click();
  await history.getByText(/Open interview/).click();
  await expect(history.getByText("Review SQL validation.",{exact:true})).toBeVisible();
  await history.getByText("Restore as new version").click();
  await expect(history.getByText(/Restored as a new version/)).toBeVisible();
  await row.getByText("Interview and outreach").click();
  await expect(page.getByText(/Recorded submission · v1/)).toBeVisible();
  await page.getByText("Recruiter email",{exact:true}).click();
  const email=page.getByLabel("Recruiter email draft");
  await expect(email).toHaveValue(/I developed Python reports/);
  await email.fill("Personal draft");
  await expect(page.getByRole("button",{name:"Copy draft",exact:true})).toBeDisabled();
  await page.getByRole("button",{name:"Reset draft",exact:true}).click();
  await expect(email).toHaveValue(/I developed Python reports/);
  await page.getByText("Career analytics and AI spending").click();
  await expect(page.getByText("AI spending · USD")).toBeVisible();
  await page.getByLabel("Through",{exact:true}).fill("2000-01-01");
  await page.getByText("Apply dates",{exact:true}).click();
  await expect(page.getByText("No postings in this period.")).toBeVisible();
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


test("portal assistant reads screenshots locally and keeps declarations manual",async ({page,request,context})=>{
  test.setTimeout(60000);
  const res=await request.post(apiUrl+"/analysis/run",{
    headers:{Authorization:"Bearer truthfit-e2e-token"},
    data:{create_application:true,analysis_consent:true,company:"Portal Example",job_title:"Data Engineer",
      resume_text:"Projects\nBuilt SQL reports.\nTested SQL transformations.\nCreated Python tools.\nReduced manual checks.",
      job_description:"SQL, AWS, Python and data validation required for reporting."}
  });
  expect(res.status()).toBe(202);
  await context.grantPermissions(["clipboard-read","clipboard-write"]);
  await page.goto("/dashboard");
  await page.getByRole("row").filter({hasText:"Portal Example"}).getByText("Application assistant").click();
  const panel=page.getByRole("region",{name:"Application assistant"});
  const form=panel.getByRole("textbox",{name:/Paste a question/});
  const leaked:string[]=[];
  page.on("request",r=>{
    if(r.method()==="POST"&&r.url().startsWith(apiUrl)||/PrivateSalary|Explain your SQL/.test(r.url()+(r.postData()||"")))leaked.push(r.url());
  });
  const image=await page.evaluate(()=>{
    const canvas=document.createElement("canvas");
    canvas.width=850;canvas.height=120;
    const c=canvas.getContext("2d")!;
    c.fillStyle="white";c.fillRect(0,0,850,120);
    c.font="36px Arial";c.fillStyle="black";c.fillText("Explain your SQL experience",30,72);
    return canvas.toDataURL().split(",")[1];
  });
  await panel.getByLabel("Read screenshot").setInputFiles({name:"portal.png",mimeType:"image/png",buffer:Buffer.from(image,"base64")});
  await expect(form).toHaveValue(/SQL experience/i,{timeout:25000});
  await form.fill((await form.inputValue())+"\nExpected salary\nExplain your AWS experience\nWhy do you want to join our company?\nVoluntary disclosure\nGive a STAR example.");
  await panel.getByText("Map questions").click();
  const cards=panel.getByRole("article");
  await expect(cards).toHaveCount(6);
  const sql=cards.first();
  await sql.getByText("Generate answer").click();
  await expect(sql.locator("pre")).toContainText("I built SQL reports and tested SQL transformations.");
  await expect(sql.getByText(/Evidence used/)).toContainText("E001");
  await sql.getByText("Shorten").click();
  await expect(sql.locator("pre")).not.toContainText("transformations");
  await sql.getByRole("button",{name:"Regenerate"}).click();
  await sql.getByText("Edit",{exact:true}).click();
  await sql.getByLabel("Your answer").fill("I tested SQL transformations.");
  await sql.getByText("Copy answer").click();
  await expect(sql.getByRole("status")).toContainText("Copied");
  await sql.getByLabel("Maximum words").fill("2");
  await expect(sql.getByText("Copy answer")).toBeDisabled();
  for(const i of [1,4])await expect(cards.nth(i).getByText("Generate answer")).toHaveCount(0);
  await cards.nth(1).getByLabel("Your answer").fill("PrivateSalary");
  await expect(cards.nth(2).getByText("Generate answer")).toBeDisabled();
  await expect(cards.nth(3).getByText("Generate answer")).toBeDisabled();
  await cards.nth(3).getByLabel("Your reason for applying").fill("I enjoy reporting.");
  await cards.nth(3).getByText("Generate answer").click();
  await expect(cards.nth(3).locator("pre")).toContainText("I enjoy reporting.");
  const star=cards.last();
  await expect(star.getByText("Generate answer")).toBeDisabled();
  for(const [i,name] of ["Situation","Task","Action","Result"].entries()){
    await star.getByRole("combobox",{name,exact:true}).selectOption("E00"+(i+1));
  }
  await star.getByText("Generate answer").click();
  await expect(star.locator("pre")).toContainText("Result: Reduced manual checks.");
  expect(leaked).toEqual([]);
  await panel.getByText("Save answers for this application").click();
  await panel.getByText("Save encrypted answers").click();
  await expect(panel.getByText(/Answers saved/)).toBeVisible();
  await panel.getByText("Close and clear").click();
  await expect(panel).toHaveCount(0);
  await page.getByRole("row").filter({hasText:"Portal Example"}).getByText("Version history").click();
  await page.getByText("Saved answers and interview preparation").click();
  await page.getByText(/Open answers/).click();
  await expect(page.locator(".version-log pre").filter({hasText:"I enjoy reporting."})).toBeVisible();
  await expect(page.locator(".version-log")).not.toContainText("PrivateSalary");
});


test("portal assistant protects edited drafts, tracks gaps and exports reviewed answers",async ({page,request})=>{
  test.setTimeout(60000);
  const headers={Authorization:"Bearer truthfit-e2e-token"};
  const text="Projects\nBuilt SQL reports.\nCreated a star schema.\nDeployed ETL pipelines in production.";
  const parsed=await request.post(apiUrl+"/resumes/parse",{headers,multipart:{
    file:{name:"test.txt",mimeType:"text/plain",buffer:Buffer.from(text)}}});
  const master=await parsed.json();
  expect((await request.put(apiUrl+"/resumes/master",{headers,data:master})).ok()).toBeTruthy();
  const run=await request.post(apiUrl+"/analysis/run",{headers,data:{
    create_application:true,analysis_consent:true,company:"Draft Example",job_title:"Data Engineer",
    resume_text:master.text,job_description:"SQL reporting and data pipelines.",confirmed_answers:["Built SQL reports."]}});
  expect(run.status()).toBe(202);
  await page.goto("/dashboard");
  const open=page.getByRole("row").filter({hasText:"Draft Example"}).getByText("Application assistant");
  await open.click();
  const panel=page.getByRole("region",{name:"Application assistant"});
  const form=panel.getByRole("textbox",{name:/Paste a question/});
  const png=await page.evaluate(()=>{
    const canvas=document.createElement("canvas");
    canvas.width=1200;canvas.height=140;
    const c=canvas.getContext("2d")!;
    c.fillStyle="white";c.fillRect(0,0,1200,140);c.fillStyle="black";c.font="34px Arial";
    c.fillText("SQL experience",30,80);c.fillText("Notice period",640,80);
    return canvas.toDataURL().split(",")[1];
  });
  await panel.getByLabel(/Read two equal/).check();
  await panel.getByLabel("Read screenshot").setInputFiles({name:"two.png",mimeType:"image/png",buffer:Buffer.from(png,"base64")});
  await expect(form).toHaveValue(/SQL experience\s*\nNotice period/i,{timeout:20000});
  await form.fill("Explain SQL and AWS (30 words, 200 characters)\nExpected CTC\nExplain production ETL pipelines.\nExplain production ETL pipelines\nDescribe a star schema.");
  await panel.getByText("Map questions").click();
  const cards=panel.getByRole("article");
  await expect(cards).toHaveCount(4);
  const sql=cards.first();
  await expect(sql.getByLabel("Maximum words")).toHaveValue("30");
  await expect(sql.getByLabel("Maximum characters")).toHaveValue("200");
  await sql.getByText("Generate answer").click();
  await expect(sql.locator("pre")).toHaveText("I built SQL reports.");
  await expect(sql.getByText(/Evidence used/)).toContainText("E001, E004");
  await expect(sql.getByText(/Not covered in this answer/)).toContainText("AWS");
  await expect(sql.getByText("Copy answer")).toBeDisabled();
  await sql.getByText("Edit",{exact:true}).click();
  const answer=sql.getByLabel("Your answer");
  await answer.fill("My own SQL draft");
  await sql.getByLabel("Tone").selectOption("Technical");
  await expect(answer).toHaveValue("My own SQL draft");
  page.once("dialog",dialog=>dialog.dismiss());
  await sql.getByRole("button",{name:"Regenerate"}).click();
  await expect(answer).toHaveValue("My own SQL draft");
  await panel.getByText("Keep drafts and close").click();
  await open.click();
  await expect(answer).toHaveValue("My own SQL draft");
  await expect(sql.getByText(/Unverified wording/)).toBeVisible();
  await sql.getByText("Ask follow-up").click();
  await sql.getByLabel(/What did you personally do/).fill("I tested AWS locally.");
  await sql.getByText("Confirm and save evidence").click();
  await expect(sql.getByRole("checkbox",{name:/I tested AWS/})).toBeVisible();
  await expect(answer).toHaveValue("My own SQL draft");
  await cards.nth(1).getByLabel("Your answer").fill("Private salary");
  await cards.nth(2).getByText("Generate answer").click();
  await expect(cards.nth(2).locator("pre")).toContainText("I deployed ETL pipelines in production.");
  await expect(cards.nth(3).getByLabel("Tone")).toBeVisible();
  const download=page.waitForEvent("download");
  await panel.getByText("Download answer sheet").click();
  const sheet=fs.readFileSync(await (await download).path(),"utf8");
  expect(sheet).toContain("I deployed ETL");
  expect(sheet).not.toMatch(/Private salary|My own SQL draft|E003/);
  await panel.getByText("Collapse completed").click();
  await expect(cards.nth(2).getByText("Expand")).toBeVisible();
  await panel.getByText("Private preferences (optional)").click();
  const pref=panel.getByLabel("Preferred location",{exact:true});
  await pref.fill("Private city");
  await panel.getByLabel("Preferences passphrase").fill("sample-test-passphrase");
  const file=page.waitForEvent("download");
  await panel.getByText("Save encrypted preferences").click();
  const bytes=fs.readFileSync(await (await file).path());
  expect(bytes.toString()).not.toContain("Private city");
  await panel.getByText("Clear preferences from memory").click();
  await panel.getByLabel("Preferences passphrase").fill("sample-test-passphrase");
  await panel.getByLabel("Open encrypted preferences").setInputFiles({name:"prefs.json",mimeType:"application/json",buffer:bytes});
  await expect(pref).toHaveValue("Private city");
});


test("portal rules preserve caveats, check claims and distinguish technical questions",()=>{
  const bank=dedupe({skills:[],approved:"Built SQL pipelines. Production verification pending.",
    facts:{
      E001:{text:"Built SQL pipelines.",source:"resume",section:"Relevant Projects"},
      E002:{text:"Built SQL pipelines.",source:"confirmed",section:"Additional contributions"},
      E003:{text:"I tested locally. Production verification is pending.",source:"confirmed",section:"Additional contributions"},
      E004:{text:"Deployed Python workflows in production.",source:"resume",section:"Relevant Projects"},
    }});
  expect(fields("Explain SQL.\n  explain  sql?\nExpected CTC")).toEqual(["Explain SQL.","Expected CTC"]);
  expect(limits("Max 30 words, 1,500 characters")).toEqual({words:30,chars:1500});
  expect(kind("Describe your star schema.")).toBe("experience");
  expect(kind("Explain your high error rate")).toBe("experience");
  expect(kind("Expected hourly rate?")).toBe("manual");
  expect(kind("Salary expectations and SQL experience")).toBe("manual");
  expect(matches("Describe production Python workflows",bank)).toEqual(["E004"]);
  expect(matches("Describe a production failure",bank)).toEqual([]);
  expect(missing("SQL and AWS",bank.facts.E001.text)).toContain("AWS");
  const original=draft(["E001","E003"],bank,"Professional",150,0,"",0);
  expect(original.claims[0].ids).toEqual(["E001","E002"]);
  expect(draft(["E001","E003"],bank,"Concise",5,0,"",0).text).toBe("");
  expect(draft(["E001","E003"],bank,"Concise",30,0,"",0).text).toContain("pending");
  const changes=checkAnswer("I deployed AWS in production at 40% lower cost.",bank,original,"");
  expect(changes.warnings.join(" ")).toMatch(/40%/);
  expect(changes.warnings.join(" ")).toMatch(/production status/);
  expect(changes.warnings.join(" ")).toMatch(/Unverified/);
  expect(changes.warnings.join(" ")).toMatch(/qualification/);
});
