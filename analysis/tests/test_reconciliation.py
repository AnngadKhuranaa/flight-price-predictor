"""Our pipeline from the RAW files must reproduce Kaggle's cleaned CSV."""


def test_every_kaggle_row_is_matched(scalar):
    assert scalar("SELECT count(*) FROM recon_row_match WHERE match_status = 'kaggle_only'") == 0
    assert scalar("SELECT sum(matched) FROM recon_row_counts") == 300_153


def test_every_extra_raw_row_is_explained(con):
    reasons = dict(
        con.execute(
            """SELECT ours_only_reason, count(*) FROM recon_row_match
               WHERE match_status = 'ours_only' GROUP BY 1"""
        ).fetchall()
    )
    assert reasons == {
        "small airline (Star Air)": 61,
        "small airline (TruJet)": 41,
        "exact duplicate": 2,
        "malformed duration (we recovered it)": 4,
    }


def test_non_key_fields_agree_with_kaggle(con):
    # Airline names, both time-of-day buckets and stops on every matched row.
    for field, matched, agree in con.execute("SELECT * FROM recon_field_agreement").fetchall():
        assert agree == matched, f"{field}: {matched - agree} rows disagree"


def test_price_summary_matches_kaggle_by_class(con):
    rows = con.execute(
        """SELECT dataset, cabin_class, min_price, median_price, max_price
           FROM recon_price_by_class
           WHERE dataset IN ('Kaggle clean CSV', 'Ours: include_in_analysis')"""
    ).fetchall()
    summary = {(dataset, cls): stats for dataset, cls, *stats in rows}
    for cls in ("Economy", "Business"):
        assert summary[("Ours: include_in_analysis", cls)] == summary[("Kaggle clean CSV", cls)]
