from datetime import datetime, timezone
from sqlalchemy import text
from src.db import engine
from src.extract import extract_all
from src.transform_load import load_all
from src.model_elo_sim import compute_elo_and_simulate
from src.quality import run_dq_checks

def run_pipeline():
    with engine.begin() as conn:
        run_id = conn.execute(text('''
            INSERT INTO etl_run_log (pipeline_step, status)
            VALUES ('full_bundesliga_pipeline', 'RUNNING') RETURNING run_id;
        ''')).scalar()
    try:
        n_ext = extract_all(force=False)
        n_load = load_all()
        compute_elo_and_simulate(n_sims=10000)
        run_dq_checks(run_id=run_id)
        with engine.begin() as conn:
            conn.execute(text('''
                UPDATE etl_run_log
                SET finished_at = :fin, status = 'SUCCESS', rows_extracted = :re, rows_loaded = :rl, watermark = '2025-34'
                WHERE run_id = :rid;
            '''), {"fin": datetime.now(timezone.utc), "re": n_ext, "rl": n_load, "rid": run_id})
        print("PIPELINE COMPLETE!")
    except Exception as e:
        with engine.begin() as conn:
            conn.execute(text('''
                UPDATE etl_run_log
                SET finished_at = :fin, status = 'FAILED', error_message = :err
                WHERE run_id = :rid;
            '''), {"fin": datetime.now(timezone.utc), "err": str(e), "rid": run_id})
        raise

if __name__ == "__main__":
    run_pipeline()
