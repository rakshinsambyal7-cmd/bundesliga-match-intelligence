from datetime import datetime, timezone
import numpy as np
import pandas as pd
from sqlalchemy import text
from src.db import engine

def compute_elo_and_simulate(n_sims: int = 10000):
    df = pd.read_sql("SELECT * FROM fact_match ORDER BY kickoff_utc ASC, match_id ASC", engine)
    ratings = {}
    last_season = {}
    elo_rows = []

    K = 20.0
    HOME_ADV = 65.0

    for _, m in df.iterrows():
        if not m["is_finished"] or pd.isna(m["home_goals_ft"]) or pd.isna(m["away_goals_ft"]):
            continue
        h, a = int(m["home_team_id"]), int(m["away_team_id"])
        yr = int(m["season_start_year"])

        for tid in (h, a):
            if tid not in ratings:
                ratings[tid] = 1500.0
            elif last_season.get(tid) != yr:
                ratings[tid] = 0.75 * ratings[tid] + 0.25 * 1500.0
            last_season[tid] = yr

        rh_before, ra_before = ratings[h], ratings[a]
        eh = 1.0 / (1.0 + 10.0 ** ((ra_before - (rh_before + HOME_ADV)) / 400.0))
        ea = 1.0 - eh

        hg, ag = int(m["home_goals_ft"]), int(m["away_goals_ft"])
        sh = 1.0 if hg > ag else (0.5 if hg == ag else 0.0)
        sa = 1.0 - sh

        gd = abs(hg - ag)
        mult = 1.0 if gd <= 1 else (1.5 if gd == 2 else (1.75 + (gd - 3) / 8.0))
        k_eff = round(K * mult, 2)

        rh_after = round(rh_before + k_eff * (sh - eh), 2)
        ra_after = round(ra_before + k_eff * (sa - ea), 2)

        elo_rows.append({"team_id": h, "match_id": int(m["match_id"]), "rating_before": round(rh_before, 2), "rating_after": rh_after, "k_factor": k_eff})
        elo_rows.append({"team_id": a, "match_id": int(m["match_id"]), "rating_before": round(ra_before, 2), "rating_after": ra_after, "k_factor": k_eff})
        ratings[h], ratings[a] = rh_after, ra_after

    with engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE elo_rating;"))
        for r in elo_rows:
            conn.execute(text('''
                INSERT INTO elo_rating (team_id, match_id, rating_before, rating_after, k_factor)
                VALUES (:team_id, :match_id, :rating_before, :rating_after, :k_factor)
            '''), r)

    # Monte Carlo simulation for latest season (2025) in bl1 & bl2
    rng = np.random.default_rng(42)
    run_ts = datetime.now(timezone.utc)

    with engine.begin() as conn:
        for lg in ("bl1", "bl2"):
            sub = df[(df["league_shortcut"] == lg) & (df["season_start_year"] == 2025)].copy()
            if sub.empty:
                continue
            teams = sorted(set(sub["home_team_id"]).union(set(sub["away_team_id"])))
            t_idx = {t: i for i, t in enumerate(teams)}
            n_teams = len(teams)

            fin = sub[sub["is_finished"] & sub["home_goals_ft"].notnull()]
            rem = sub[~sub["is_finished"] | sub["home_goals_ft"].isnull()]
            as_of_md = int(fin["matchday"].max()) if not fin.empty else 0

            base_pts = np.zeros(n_teams, dtype=np.float64)
            base_gd = np.zeros(n_teams, dtype=np.float64)
            for _, r in fin.iterrows():
                hi, ai = t_idx[int(r["home_team_id"])], t_idx[int(r["away_team_id"])]
                hg, ag = int(r["home_goals_ft"]), int(r["away_goals_ft"])
                base_gd[hi] += (hg - ag)
                base_gd[ai] += (ag - hg)
                if hg > ag:
                    base_pts[hi] += 3
                elif hg == ag:
                    base_pts[hi] += 1
                    base_pts[ai] += 1
                else:
                    base_pts[ai] += 3

            sim_pts = np.tile(base_pts, (n_sims, 1))
            sim_gd = np.tile(base_gd, (n_sims, 1))

            for _, r in rem.iterrows():
                ht, at = int(r["home_team_id"]), int(r["away_team_id"])
                hi, ai = t_idx[ht], t_idx[at]
                rh, ra = ratings.get(ht, 1500.0), ratings.get(at, 1500.0)
                diff = (rh + HOME_ADV - ra) / 400.0
                lam_h = np.clip(1.55 * (10 ** (0.35 * diff)), 0.3, 4.2)
                lam_a = np.clip(1.20 * (10 ** (-0.35 * diff)), 0.25, 3.8)
                gh = rng.poisson(lam_h, size=n_sims)
                ga = rng.poisson(lam_a, size=n_sims)
                sim_gd[:, hi] += (gh - ga)
                sim_gd[:, ai] += (ga - gh)
                sim_pts[:, hi] += np.where(gh > ga, 3, np.where(gh == ga, 1, 0))
                sim_pts[:, ai] += np.where(ga > gh, 3, np.where(ga == gh, 1, 0))

            score = sim_pts + sim_gd * 1e-4 + rng.uniform(0, 1e-7, size=sim_pts.shape)
            order = np.argsort(-score, axis=1)
            ranks = np.empty_like(order)
            rows_idx = np.arange(n_sims)[:, None]
            ranks[rows_idx, order] = np.arange(1, n_teams + 1)

            for t, i in t_idx.items():
                exp_p = round(float(sim_pts[:, i].mean()), 1)
                p_title = round(float((ranks[:, i] == 1).mean()), 4)
                p_top4 = round(float((ranks[:, i] <= 4).mean()), 4)
                p_rel = round(float((ranks[:, i] >= (n_teams - 2)).mean()), 4)
                conn.execute(text('''
                    INSERT INTO sim_results (
                        league_shortcut, season_start_year, as_of_matchday, team_id,
                        expected_points, p_title, p_top4, p_relegation, n_sims, run_at
                    ) VALUES (:lg, 2025, :md, :tid, :ep, :pt, :p4, :pr, :ns, :ra)
                    ON CONFLICT (league_shortcut, season_start_year, as_of_matchday, team_id) DO UPDATE SET
                        expected_points = EXCLUDED.expected_points,
                        p_title = EXCLUDED.p_title,
                        p_top4 = EXCLUDED.p_top4,
                        p_relegation = EXCLUDED.p_relegation,
                        n_sims = EXCLUDED.n_sims,
                        run_at = EXCLUDED.run_at;
                '''), {"lg": lg, "md": as_of_md, "tid": t, "ep": exp_p, "pt": p_title, "p4": p_top4, "pr": p_rel, "ns": n_sims, "ra": run_ts})

    print(f"Computed {len(elo_rows)} Elo records and ran {n_sims} Monte Carlo simulations.")

if __name__ == "__main__":
    compute_elo_and_simulate()
