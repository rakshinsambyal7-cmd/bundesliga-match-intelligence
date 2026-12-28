-- Q1: Season Standings & Table Reconciliation
SELECT tv.league_shortcut, tv.season_start_year, dt.team_name, tv.official_points, tv.computed_points, tv.points_diff, tv.exception_note
FROM table_validation tv JOIN dim_team dt ON tv.team_id = dt.team_id
ORDER BY tv.league_shortcut, tv.season_start_year DESC, tv.official_points DESC;

-- Q2: Home Field Advantage Across Seasons
SELECT league_shortcut, season_start_year,
       COUNT(*) AS matches,
       ROUND(AVG(CASE WHEN home_goals_ft > away_goals_ft THEN 1.0 ELSE 0.0 END)*100, 1) AS home_win_pct,
       ROUND(AVG(CASE WHEN home_goals_ft = away_goals_ft THEN 1.0 ELSE 0.0 END)*100, 1) AS draw_pct,
       ROUND(AVG(CASE WHEN home_goals_ft < away_goals_ft THEN 1.0 ELSE 0.0 END)*100, 1) AS away_win_pct
FROM fact_match WHERE is_finished = TRUE
GROUP BY league_shortcut, season_start_year ORDER BY league_shortcut, season_start_year DESC;

-- Q3: Ghost Games COVID Impact (2019/20 & 2020/21 vs Normal Era)
SELECT CASE WHEN season_start_year IN (2019, 2020) THEN 'COVID Era' ELSE 'Normal Era' END AS era,
       league_shortcut, COUNT(*) AS matches,
       ROUND(AVG(home_goals_ft - away_goals_ft), 3) AS avg_home_gd,
       ROUND(AVG(CASE WHEN home_goals_ft > away_goals_ft THEN 1.0 ELSE 0.0 END)*100, 1) AS home_win_pct
FROM fact_match WHERE is_finished = TRUE GROUP BY 1, 2 ORDER BY 2, 1;

-- Q4: Highest Scoring Seasons & Goals per Match
SELECT league_shortcut, season_start_year, COUNT(*) AS matches,
       SUM(home_goals_ft + away_goals_ft) AS total_goals,
       ROUND(AVG(home_goals_ft + away_goals_ft), 2) AS goals_per_match
FROM fact_match WHERE is_finished = TRUE GROUP BY 1, 2 ORDER BY goals_per_match DESC LIMIT 10;

-- Q5: Goal Timing Distribution by 15-Minute Interval
SELECT CASE
         WHEN minute <= 15 THEN '01-15'
         WHEN minute <= 30 THEN '16-30'
         WHEN minute <= 45 THEN '31-45+'
         WHEN minute <= 60 THEN '46-60'
         WHEN minute <= 75 THEN '61-75'
         ELSE '76-90+'
       END AS interval_min,
       COUNT(*) AS goals,
       ROUND(COUNT(*)*100.0 / SUM(COUNT(*)) OVER (), 2) AS share_pct
FROM fact_goal WHERE minute IS NOT NULL GROUP BY 1 ORDER BY 1;

-- Q6: Top All-Time Goal Scorers (2010-2025)
SELECT scorer_name, COUNT(*) AS goals, SUM(CASE WHEN is_penalty THEN 1 ELSE 0 END) AS penalties
FROM fact_goal WHERE scorer_name IS NOT NULL AND is_own_goal = FALSE
GROUP BY scorer_name ORDER BY goals DESC LIMIT 20;

-- Q7: Halftime-to-Fulltime Comebacks (Trailing at HT, Won at FT)
SELECT m.league_shortcut, m.season_start_year, m.matchday,
       ht.team_name AS home_team, at.team_name AS away_team,
       m.home_goals_ht, m.away_goals_ht, m.home_goals_ft, m.away_goals_ft
FROM fact_match m
JOIN dim_team ht ON m.home_team_id = ht.team_id
JOIN dim_team at ON m.away_team_id = at.team_id
WHERE m.is_finished = TRUE
  AND ((m.home_goals_ht < m.away_goals_ht AND m.home_goals_ft > m.away_goals_ft)
    OR (m.away_goals_ht < m.home_goals_ht AND m.away_goals_ft > m.home_goals_ft))
ORDER BY m.season_start_year DESC, m.matchday DESC LIMIT 25;

-- Q8: Peak Historical Elo Ratings per Team
SELECT dt.team_name, MAX(e.rating_after) AS peak_elo, MIN(e.rating_after) AS lowest_elo
FROM elo_rating e JOIN dim_team dt ON e.team_id = dt.team_id
GROUP BY dt.team_name ORDER BY peak_elo DESC LIMIT 20;

-- Q9: Biggest Elo Upsets (Lowest Pre-Match Win Probability Winners)
WITH match_elo AS (
    SELECT m.match_id, m.league_shortcut, m.season_start_year, m.matchday,
           ht.team_name AS home_team, at.team_name AS away_team,
           m.home_goals_ft, m.away_goals_ft,
           eh.rating_before AS h_elo, ea.rating_before AS a_elo
    FROM fact_match m
    JOIN elo_rating eh ON m.match_id = eh.match_id AND m.home_team_id = eh.team_id
    JOIN elo_rating ea ON m.match_id = ea.match_id AND m.away_team_id = ea.team_id
    JOIN dim_team ht ON m.home_team_id = ht.team_id
    JOIN dim_team at ON m.away_team_id = at.team_id
    WHERE m.is_finished = TRUE
)
SELECT *, ROUND((a_elo - h_elo)::numeric, 1) AS elo_gap
FROM match_elo WHERE home_goals_ft > away_goals_ft AND (a_elo - h_elo) > 200
ORDER BY elo_gap DESC LIMIT 15;

-- Q10: Current Season (2025) Monte Carlo Title, Top-4 & Relegation Forecast
SELECT s.league_shortcut, s.as_of_matchday, dt.team_name,
       s.expected_points, ROUND(s.p_title*100, 1) AS title_pct,
       ROUND(s.p_top4*100, 1) AS top4_pct, ROUND(s.p_relegation*100, 1) AS relegation_pct
FROM sim_results s JOIN dim_team dt ON s.team_id = dt.team_id
ORDER BY s.league_shortcut, s.expected_points DESC;

-- Q11: Rolling 5-Match Points Form (Window Function)
WITH team_games AS (
    SELECT match_id, league_shortcut, season_start_year, kickoff_utc, home_team_id AS team_id,
           CASE WHEN home_goals_ft > away_goals_ft THEN 3 WHEN home_goals_ft = away_goals_ft THEN 1 ELSE 0 END AS pts
    FROM fact_match WHERE is_finished = TRUE
    UNION ALL
    SELECT match_id, league_shortcut, season_start_year, kickoff_utc, away_team_id AS team_id,
           CASE WHEN away_goals_ft > home_goals_ft THEN 3 WHEN away_goals_ft = home_goals_ft THEN 1 ELSE 0 END AS pts
    FROM fact_match WHERE is_finished = TRUE
)
SELECT dt.team_name, tg.season_start_year, tg.kickoff_utc, tg.pts,
       SUM(tg.pts) OVER (PARTITION BY tg.team_id, tg.season_start_year ORDER BY tg.kickoff_utc ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) AS rolling_5_pts
FROM team_games tg JOIN dim_team dt ON tg.team_id = dt.team_id
WHERE tg.season_start_year = 2025 ORDER BY tg.kickoff_utc DESC LIMIT 30;

-- Q12: Penalty & Own Goal Rates by League & Season
SELECT m.league_shortcut, m.season_start_year,
       COUNT(*) AS total_goals,
       SUM(CASE WHEN g.is_penalty THEN 1 ELSE 0 END) AS penalties,
       SUM(CASE WHEN g.is_own_goal THEN 1 ELSE 0 END) AS own_goals
FROM fact_goal g JOIN fact_match m ON g.match_id = m.match_id
GROUP BY 1, 2 ORDER BY 1, 2 DESC;

-- Q13: Promotion & Relegation Yo-Yo Clubs (Appearances in Both BL1 and BL2)
SELECT dt.team_name,
       COUNT(DISTINCT CASE WHEN m.league_shortcut = 'bl1' THEN m.season_start_year END) AS bl1_seasons,
       COUNT(DISTINCT CASE WHEN m.league_shortcut = 'bl2' THEN m.season_start_year END) AS bl2_seasons
FROM fact_match m JOIN dim_team dt ON m.home_team_id = dt.team_id
GROUP BY dt.team_name
HAVING COUNT(DISTINCT m.league_shortcut) = 2
ORDER BY (COUNT(DISTINCT m.season_start_year)) DESC;

-- Q14: Stoppage-Time Drama (Goals Scored >= 90th Minute)
SELECT m.league_shortcut, m.season_start_year, COUNT(*) AS late_goals
FROM fact_goal g JOIN fact_match m ON g.match_id = m.match_id
WHERE g.minute >= 90 GROUP BY 1, 2 ORDER BY late_goals DESC LIMIT 15;

-- Q15: Average Attendance by Stadium (Top 15)
SELECT v.stadium, v.city, COUNT(m.match_id) AS matches, ROUND(AVG(m.attendance)) AS avg_attendance
FROM fact_match m JOIN dim_venue v ON m.venue_id = v.venue_id
WHERE m.attendance IS NOT NULL AND m.attendance > 0
GROUP BY v.stadium, v.city HAVING COUNT(m.match_id) >= 10
ORDER BY avg_attendance DESC LIMIT 15;

-- Q16: Clean Sheet Leaders by Season
WITH cs AS (
    SELECT league_shortcut, season_start_year, home_team_id AS team_id, CASE WHEN away_goals_ft = 0 THEN 1 ELSE 0 END AS clean
    FROM fact_match WHERE is_finished = TRUE
    UNION ALL
    SELECT league_shortcut, season_start_year, away_team_id AS team_id, CASE WHEN home_goals_ft = 0 THEN 1 ELSE 0 END AS clean
    FROM fact_match WHERE is_finished = TRUE
)
SELECT cs.league_shortcut, cs.season_start_year, dt.team_name, SUM(cs.clean) AS clean_sheets
FROM cs JOIN dim_team dt ON cs.team_id = dt.team_id
GROUP BY 1, 2, 3 ORDER BY clean_sheets DESC LIMIT 15;

-- Q17: ETL Pipeline Run Audit Log
SELECT run_id, pipeline_step, status, rows_extracted, rows_loaded, watermark, started_at, finished_at
FROM etl_run_log ORDER BY run_id DESC LIMIT 10;

-- Q18: Data Quality Check Summary
SELECT rule_name, table_name, severity, passed, failed_rows, checked_at
FROM dq_results ORDER BY check_id DESC LIMIT 12;
