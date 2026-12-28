# Bundesliga Match Intelligence (2010–2025)

End-to-end Sports Data Engineering & Analytics Capstone covering **1. Bundesliga (l1)** and **2. Bundesliga (l2)** across **16 seasons (2010/11–2025/26)** using the OpenLigaDB REST API, PostgreSQL, Elo Rating modeling, Monte Carlo season simulation (10,000 trials), automated Data Quality checks, and a 7-page Streamlit application.

## Architecture & Data Model
* **Star-Schema PostgreSQL Warehouse (sql/01_schema.sql):** dim_league, dim_team, dim_venue, act_match (9,792 matches), act_goal (27,983 goals), 	able_validation, elo_rating (19,584 ratings), sim_results, etl_run_log, and dq_results.
* **Elo + Monte Carlo Engine (src/model_elo_sim.py):** Margin-adjusted Elo ratings (K=20, +65 home advantage, 75%/25% off-season mean reversion) paired with 10,000 Poisson Monte Carlo season simulations.
* **Analytical SQL Suite (sql/03_analysis_queries.sql):** 18 queries covering standings reconciliation, home-field advantage & COVID ghost-game impact, 15-minute goal distributions, halftime comebacks, rolling 5-match form, and promotion/relegation yo-yo clubs.

## Quickstart
1. **Database Setup:** Run sql/01_schema.sql and sql/02_indexes.sql against PostgreSQL (DATABASE_URL in .env).
2. **Run Full Pipeline:** python -m src.pipeline
3. **Run Automated Tests (10/10):** pytest -v
4. **Launch Streamlit Dashboard:** streamlit run app/app.py
"@ | Set-Content README.md

# 5. Run pytest and verify all 10 tests pass!
pytest -v

