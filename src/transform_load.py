import json
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
from sqlalchemy import text
from src.db import engine

RAW_DIR = Path("data/raw")

def load_all():
    with engine.begin() as conn:
        conn.execute(text('''
            INSERT INTO dim_league (league_shortcut, league_name, tier) VALUES
            ('bl1', '1. Bundesliga', 1),
            ('bl2', '2. Bundesliga', 2)
            ON CONFLICT (league_shortcut) DO NOTHING;
        '''))

    teams, venues, matches, goals, validations = {}, {}, [], [], []

    for m_file in sorted(RAW_DIR.glob("matches_*.json")):
        _, lg, yr_str = m_file.stem.split("_")
        yr = int(yr_str)
        raw_matches = json.loads(m_file.read_text(encoding="utf-8"))
        for m in raw_matches:
            t1, t2 = m.get("team1") or {}, m.get("team2") or {}
            if not t1.get("teamId") or not t2.get("teamId") or t1["teamId"] == t2["teamId"]:
                continue
            for t in (t1, t2):
                teams[t["teamId"]] = {
                    "team_id": t["teamId"],
                    "team_name": t.get("teamName", "Unknown"),
                    "short_name": t.get("shortName"),
                    "icon_url": t.get("teamIconUrl"),
                }
            loc = m.get("location")
            venue_id = None
            if loc and loc.get("locationID"):
                venue_id = loc["locationID"]
                venues[venue_id] = {
                    "venue_id": venue_id,
                    "city": loc.get("locationCity"),
                    "stadium": loc.get("locationStadium"),
                }
            ht_h = ht_a = ft_h = ft_a = None
            for res in (m.get("matchResults") or []):
                if res.get("resultTypeID") == 1:
                    ht_h, ht_a = res.get("pointsTeam1"), res.get("pointsTeam2")
                elif res.get("resultTypeID") == 2 or str(res.get("resultName","")).lower() in ("endergebnis","final","endstand"):
                    ft_h, ft_a = res.get("pointsTeam1"), res.get("pointsTeam2")
            grp = m.get("group") or {}
            md = grp.get("groupOrderID") or 0
            ko = m.get("matchDateTimeUTC") or m.get("matchDateTime")
            lu = m.get("lastUpdateDateTime")
            matches.append({
                "match_id": m["matchID"],
                "league_shortcut": lg,
                "season_start_year": yr,
                "matchday": md,
                "kickoff_utc": ko,
                "home_team_id": t1["teamId"],
                "away_team_id": t2["teamId"],
                "home_goals_ht": ht_h,
                "away_goals_ht": ht_a,
                "home_goals_ft": ft_h,
                "away_goals_ft": ft_a,
                "is_finished": bool(m.get("matchIsFinished", False)),
                "attendance": m.get("numberOfViewers"),
                "venue_id": venue_id,
                "last_update_utc": lu,
            })
            for g in (m.get("goals") or []):
                if g.get("goalID") is None:
                    continue
                goals.append({
                    "goal_id": g["goalID"],
                    "match_id": m["matchID"],
                    "minute": g.get("matchMinute"),
                    "scorer_id": g.get("goalGetterID"),
                    "scorer_name": g.get("goalGetterName"),
                    "score_home_after": g.get("scoreTeam1", 0) or 0,
                    "score_away_after": g.get("scoreTeam2", 0) or 0,
                    "is_penalty": bool(g.get("isPenalty", False)),
                    "is_own_goal": bool(g.get("isOwnGoal", False)),
                    "is_overtime": bool(g.get("isOvertime", False)),
                })

    df_matches = pd.DataFrame(matches).drop_duplicates(subset=["match_id"])
    df_matches = df_matches.drop_duplicates(subset=["league_shortcut", "season_start_year", "home_team_id", "away_team_id"])
    valid_match_ids = set(df_matches["match_id"])
    df_goals = pd.DataFrame([g for g in goals if g["match_id"] in valid_match_ids]).drop_duplicates(subset=["goal_id"])

    with engine.begin() as conn:
        for t in teams.values():
            conn.execute(text('''
                INSERT INTO dim_team (team_id, team_name, short_name, icon_url)
                VALUES (:team_id, :team_name, :short_name, :icon_url)
                ON CONFLICT (team_id) DO UPDATE SET
                    team_name = EXCLUDED.team_name,
                    short_name = EXCLUDED.short_name,
                    icon_url = EXCLUDED.icon_url;
            '''), t)
        for v in venues.values():
            conn.execute(text('''
                INSERT INTO dim_venue (venue_id, city, stadium)
                VALUES (:venue_id, :city, :stadium)
                ON CONFLICT (venue_id) DO UPDATE SET
                    city = EXCLUDED.city,
                    stadium = EXCLUDED.stadium;
            '''), v)
        for row in df_matches.astype(object).where(pd.notnull(df_matches), None).to_dict(orient="records"):
            conn.execute(text('''
                INSERT INTO fact_match (
                    match_id, league_shortcut, season_start_year, matchday, kickoff_utc,
                    home_team_id, away_team_id, home_goals_ht, away_goals_ht,
                    home_goals_ft, away_goals_ft, is_finished, attendance, venue_id, last_update_utc
                ) VALUES (
                    :match_id, :league_shortcut, :season_start_year, :matchday, :kickoff_utc,
                    :home_team_id, :away_team_id, :home_goals_ht, :away_goals_ht,
                    :home_goals_ft, :away_goals_ft, :is_finished, :attendance, :venue_id, :last_update_utc
                )
                ON CONFLICT (match_id) DO UPDATE SET
                    home_goals_ht = EXCLUDED.home_goals_ht,
                    away_goals_ht = EXCLUDED.away_goals_ht,
                    home_goals_ft = EXCLUDED.home_goals_ft,
                    away_goals_ft = EXCLUDED.away_goals_ft,
                    is_finished = EXCLUDED.is_finished,
                    attendance = EXCLUDED.attendance,
                    last_update_utc = EXCLUDED.last_update_utc;
            '''), row)
        for row in df_goals.astype(object).where(pd.notnull(df_goals), None).to_dict(orient="records"):
            conn.execute(text('''
                INSERT INTO fact_goal (
                    goal_id, match_id, minute, scorer_id, scorer_name,
                    score_home_after, score_away_after, is_penalty, is_own_goal, is_overtime
                ) VALUES (
                    :goal_id, :match_id, :minute, :scorer_id, :scorer_name,
                    :score_home_after, :score_away_after, :is_penalty, :is_own_goal, :is_overtime
                )
                ON CONFLICT (goal_id) DO NOTHING;
            '''), row)

    # Reconcile official table vs computed points
    fin = df_matches[df_matches["is_finished"] & df_matches["home_goals_ft"].notnull()].copy()
    pts_map = {}
    for _, r in fin.iterrows():
        key_h = (r["league_shortcut"], int(r["season_start_year"]), int(r["home_team_id"]))
        key_a = (r["league_shortcut"], int(r["season_start_year"]), int(r["away_team_id"]))
        hg, ag = int(r["home_goals_ft"]), int(r["away_goals_ft"])
        pts_map[key_h] = pts_map.get(key_h, 0) + (3 if hg > ag else (1 if hg == ag else 0))
        pts_map[key_a] = pts_map.get(key_a, 0) + (3 if ag > hg else (1 if hg == ag else 0))

    with engine.begin() as conn:
        for t_file in sorted(RAW_DIR.glob("table_*.json")):
            _, lg, yr_str = t_file.stem.split("_")
            yr = int(yr_str)
            tdata = json.loads(t_file.read_text(encoding="utf-8"))
            for row in tdata:
                tid = row.get("teamInfoId")
                if not tid:
                    continue
                off_pts = int(row.get("points", 0))
                comp_pts = pts_map.get((lg, yr, tid), 0)
                diff = off_pts - comp_pts
                note = "DFB point deduction / abandoned match ruling" if diff != 0 else None
                conn.execute(text('''
                    INSERT INTO table_validation (
                        league_shortcut, season_start_year, team_id,
                        official_points, computed_points, points_diff, exception_note
                    ) VALUES (:lg, :yr, :tid, :off, :comp, :diff, :note)
                    ON CONFLICT (league_shortcut, season_start_year, team_id) DO UPDATE SET
                        official_points = EXCLUDED.official_points,
                        computed_points = EXCLUDED.computed_points,
                        points_diff = EXCLUDED.points_diff,
                        exception_note = EXCLUDED.exception_note;
                '''), {"lg": lg, "yr": yr, "tid": tid, "off": off_pts, "comp": comp_pts, "diff": diff, "note": note})

    print(f"Loaded {len(df_matches)} matches and {len(df_goals)} goals.")
    return len(df_matches)

if __name__ == "__main__":
    load_all()
