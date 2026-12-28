from sqlalchemy import text
from src.db import engine

DQ_CHECKS = [
    ("DQ-01_no_self_play", "fact_match", "ERROR", "SELECT COUNT(*) FROM fact_match WHERE home_team_id = away_team_id"),
    ("DQ-02_valid_matchday_range", "fact_match", "ERROR", "SELECT COUNT(*) FROM fact_match WHERE matchday < 1 OR matchday > 34"),
    ("DQ-03_finished_has_ft_goals", "fact_match", "ERROR", "SELECT COUNT(*) FROM fact_match WHERE is_finished = TRUE AND (home_goals_ft IS NULL OR away_goals_ft IS NULL)"),
    ("DQ-04_non_negative_goals", "fact_match", "ERROR", "SELECT COUNT(*) FROM fact_match WHERE home_goals_ft < 0 OR away_goals_ft < 0"),
    ("DQ-05_valid_goal_minutes", "fact_goal", "WARN", "SELECT COUNT(*) FROM fact_goal WHERE minute IS NOT NULL AND (minute < 1 OR minute > 130)"),
    ("DQ-06_goal_score_non_negative", "fact_goal", "ERROR", "SELECT COUNT(*) FROM fact_goal WHERE score_home_after < 0 OR score_away_after < 0"),
    ("DQ-07_elo_positive_bounds", "elo_rating", "ERROR", "SELECT COUNT(*) FROM elo_rating WHERE rating_after < 500 OR rating_after > 2500"),
    ("DQ-08_sim_probabilities_bounded", "sim_results", "ERROR", "SELECT COUNT(*) FROM sim_results WHERE p_title < 0 OR p_title > 1 OR p_top4 < 0 OR p_top4 > 1"),
    ("DQ-09_table_validation_populated", "table_validation", "ERROR", "SELECT CASE WHEN COUNT(*) > 0 THEN 0 ELSE 1 END FROM table_validation"),
    ("DQ-10_season_count_32", "fact_match", "WARN", "SELECT CASE WHEN COUNT(DISTINCT (league_shortcut, season_start_year)) = 32 THEN 0 ELSE 1 END FROM fact_match"),
    ("DQ-11_no_orphan_goals", "fact_goal", "ERROR", "SELECT COUNT(*) FROM fact_goal g LEFT JOIN fact_match m ON g.match_id = m.match_id WHERE m.match_id IS NULL"),
    ("DQ-12_attendance_non_negative", "fact_match", "WARN", "SELECT COUNT(*) FROM fact_match WHERE attendance IS NOT NULL AND attendance < 0"),
]

def run_dq_checks(run_id: int | None = None):
    results = []
    with engine.begin() as conn:
        for name, tbl, sev, sql in DQ_CHECKS:
            failed = int(conn.execute(text(sql)).scalar() or 0)
            passed = (failed == 0)
            conn.execute(text('''
                INSERT INTO dq_results (run_id, rule_name, table_name, severity, passed, failed_rows)
                VALUES (:rid, :rn, :tn, :sv, :ps, :fr)
            '''), {"rid": run_id, "rn": name, "tn": tbl, "sv": sev, "ps": passed, "fr": failed})
            results.append((name, sev, passed, failed))
            if sev == "ERROR" and not passed:
                raise RuntimeError(f"Blocking DQ check failed: {name} ({failed} rows)")
    print(f"All {len(results)} DQ checks executed successfully.")
    return results

if __name__ == "__main__":
    run_dq_checks()
