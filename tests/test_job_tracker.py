import pandas as pd

from source.services import job_tracker


def sample_analysis(score=82):
    return {
        "job_details": {
            "company_name": "Northstar Analytics",
            "job_title": "Data Engineer",
            "job_link": "https://example.com/job",
            "location_or_work_policy": "Hybrid",
            "salary_range": "$100k-$130k",
        },
        "scores": {
            "overall_match_score": score,
            "match_label": "Good Match",
        },
        "match_summary": {
            "apply_recommendation": "Apply after tailoring",
            "headline": "Strong data fit",
        },
        "eligibility_risks": [],
        "jd_red_flags": [],
    }


def test_normalize_tracker_df_adds_missing_columns_and_removes_empty_rows():
    df = pd.DataFrame([{"Company": "Northstar Analytics"}, {"Company": ""}])

    normalized = job_tracker.normalize_tracker_df(df)

    assert list(normalized.columns) == job_tracker.TRACKER_COLUMNS
    assert len(normalized) == 1
    assert normalized.loc[0, "Company"] == "Northstar Analytics"


def test_new_job_from_analysis_fills_score_priority_notes():
    row = job_tracker.new_job_from_analysis(sample_analysis())

    assert row["Company"] == "Northstar Analytics"
    assert row["Role"] == "Data Engineer"
    assert row["Match Score"] == 82
    assert row["Priority"] == "Important"
    assert "Match score: 82/100" in row["Notes"]


def test_upsert_job_from_analysis_dedupes_same_company_and_role():
    df, message = job_tracker.upsert_job_from_analysis(job_tracker.empty_tracker_df(), sample_analysis(72))
    updated_df, updated_message = job_tracker.upsert_job_from_analysis(df, sample_analysis(91))

    assert message.startswith("Added")
    assert updated_message.startswith("Updated")
    assert len(updated_df) == 1
    assert updated_df.loc[0, "Match Score"] == 91


def test_save_and_load_job_tracker_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(job_tracker, "TRACKER_DIR", tmp_path / ".truthfit")
    monkeypatch.setattr(job_tracker, "TRACKER_PATH", tmp_path / ".truthfit" / "jobs.json")

    df, _ = job_tracker.upsert_job_from_analysis(job_tracker.empty_tracker_df(), sample_analysis())
    job_tracker.save_job_tracker(df)

    loaded = job_tracker.load_job_tracker()

    assert len(loaded) == 1
    assert loaded.loc[0, "Company"] == "Northstar Analytics"


def test_repeat_save_preserves_application_details():
    df, _ = job_tracker.upsert_job_from_analysis(job_tracker.empty_tracker_df(), sample_analysis())
    edits = {"Status": "Applied", "Notes": "Referral confirmed", "Applied Date": "2026-12-09",
             "Follow-up Date": "2026-12-16", "Priority": "Nice to have", "Salary Expectation": "Negotiable"}
    for column, value in edits.items():
        df.loc[0, column] = value
    updated, _ = job_tracker.upsert_job_from_analysis(df, sample_analysis(95))
    assert len(updated) == 1
    assert updated.loc[0, "Match Score"] == 95
    for column, value in edits.items():
        assert updated.loc[0, column] == value


def test_distinct_posting_urls_are_not_merged():
    first = sample_analysis()
    first["job_details"]["job_link"] = "https://example.com/job?id=1"
    second = sample_analysis()
    second["job_details"]["job_link"] = "https://example.com/job?id=2"
    df, _ = job_tracker.upsert_job_from_analysis(job_tracker.empty_tracker_df(), first)
    updated, _ = job_tracker.upsert_job_from_analysis(df, second)
    assert len(updated) == 2


def test_url_tracking_parameters_do_not_duplicate_a_posting():
    first = sample_analysis()
    first["job_details"]["job_link"] = "https://EXAMPLE.com:443/job/?id=7&utm_source=email"
    second = sample_analysis(91)
    second["job_details"]["job_link"] = "https://example.com/job?id=7&fbclid=tracking"
    df, _ = job_tracker.upsert_job_from_analysis(job_tracker.empty_tracker_df(), first)
    updated, _ = job_tracker.upsert_job_from_analysis(df, second)
    assert len(updated) == 1
    assert updated.loc[0, "Match Score"] == 91


def test_no_link_identity_uses_location_and_normalized_company_role():
    first = sample_analysis()
    first["job_details"]["job_link"] = ""
    df, _ = job_tracker.upsert_job_from_analysis(job_tracker.empty_tracker_df(), first)
    second = sample_analysis(91)
    second["job_details"].update(job_link="", company_name="  NORTHSTAR   ANALYTICS  ")
    df, _ = job_tracker.upsert_job_from_analysis(df, second)
    assert len(df) == 1
    second["job_details"]["location_or_work_policy"] = "London"
    df, _ = job_tracker.upsert_job_from_analysis(df, second)
    assert len(df) == 2


def test_linked_and_unlinked_postings_do_not_merge_ambiguously():
    df, _ = job_tracker.upsert_job_from_analysis(job_tracker.empty_tracker_df(), sample_analysis())
    unlinked = sample_analysis()
    unlinked["job_details"]["job_link"] = ""
    df, _ = job_tracker.upsert_job_from_analysis(df, unlinked)
    assert len(df) == 2


def test_saved_edits_survive_disk_round_trip_and_repeat_save(tmp_path, monkeypatch):
    monkeypatch.setattr(job_tracker, "TRACKER_DIR", tmp_path)
    monkeypatch.setattr(job_tracker, "TRACKER_PATH", tmp_path / "jobs.json")
    df, _ = job_tracker.upsert_job_from_analysis(job_tracker.empty_tracker_df(), sample_analysis())
    df.loc[0, "Notes"] = ""
    df.loc[0, "Status"] = "Interview"
    job_tracker.save_job_tracker(df)
    updated, _ = job_tracker.upsert_job_from_analysis(job_tracker.load_job_tracker(), sample_analysis(99))
    assert updated.loc[0, "Notes"] == ""
    assert updated.loc[0, "Status"] == "Interview"
