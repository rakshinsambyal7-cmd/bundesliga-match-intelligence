CREATE INDEX IF NOT EXISTS idx_fact_match_league_season ON fact_match(league_shortcut, season_start_year, matchday);
CREATE INDEX IF NOT EXISTS idx_fact_match_kickoff ON fact_match(kickoff_utc);
CREATE INDEX IF NOT EXISTS idx_fact_match_teams ON fact_match(home_team_id, away_team_id);
CREATE INDEX IF NOT EXISTS idx_fact_goal_match ON fact_goal(match_id);
CREATE INDEX IF NOT EXISTS idx_elo_match ON elo_rating(match_id);
