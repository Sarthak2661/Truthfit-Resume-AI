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
