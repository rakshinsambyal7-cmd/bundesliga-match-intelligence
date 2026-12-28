import pandas as pd
from sqlalchemy import text
from src.db import engine

def test_db_connection():
    with engine.connect() as conn:
        assert conn.execute(text("SELECT 1")).scalar() == 1

def test_dim_league_seeded():
    cnt = pd.read_sql("SELECT COUNT(*) c FROM dim_league", engine)["c"].iloc[0]
    assert cnt == 2

def test_32_seasons_loaded():
    cnt = pd.read_sql("SELECT COUNT(DISTINCT (league_shortcut, season_start_year)) c FROM fact_match", engine)["c"].iloc[0]
    assert cnt == 32

def test_no_self_play_matches():
    bad = pd.read_sql("SELECT COUNT(*) c FROM fact_match WHERE home_team_id = away_team_id", engine)["c"].iloc[0]
    assert bad == 0

def test_finished_matches_have_scores():
    bad = pd.read_sql("SELECT COUNT(*) c FROM fact_match WHERE is_finished = TRUE AND (home_goals_ft IS NULL OR away_goals_ft IS NULL)", engine)["c"].iloc[0]
    assert bad == 0

def test_goals_referential_integrity():
    orphans = pd.read_sql("SELECT COUNT(*) c FROM fact_goal g LEFT JOIN fact_match m ON g.match_id = m.match_id WHERE m.match_id IS NULL", engine)["c"].iloc[0]
    assert orphans == 0

def test_elo_ratings_populated_and_bounded():
    df = pd.read_sql("SELECT MIN(rating_after) mn, MAX(rating_after) mx, COUNT(*) c FROM elo_rating", engine)
    assert df["c"].iloc[0] > 10000
    assert 800 <= df["mn"].iloc[0] <= 1500
    assert 1500 <= df["mx"].iloc[0] <= 2300

def test_sim_results_probabilities_valid():
    df = pd.read_sql("SELECT * FROM sim_results", engine)
    assert not df.empty
    assert (df["p_title"].between(0, 1)).all()
    assert (df["p_top4"].between(0, 1)).all()
    assert (df["p_relegation"].between(0, 1)).all()

def test_table_validation_populated():
    cnt = pd.read_sql("SELECT COUNT(*) c FROM table_validation", engine)["c"].iloc[0]
    assert cnt >= 500

def test_dq_checks_all_passed():
    failed = pd.read_sql("SELECT COUNT(*) c FROM dq_results WHERE severity='ERROR' AND passed = FALSE", engine)["c"].iloc[0]
    assert failed == 0
