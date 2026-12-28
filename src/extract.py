import json, time
from pathlib import Path
import requests

BASE_URL = "https://" + "api.openligadb.de"
HEADERS = {"User-Agent": "BundesligaMatchIntelligence/1.0"}
RAW_DIR = Path("data/raw")
RAW_DIR.mkdir(parents=True, exist_ok=True)
LEAGUES = ["bl1", "bl2"]
SEASONS = list(range(2010, 2026))

def fetch_json(url: str, retries: int = 5):
    for attempt in range(retries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=25)
            if r.status_code == 429:
                wait = int(r.headers.get("Retry-After", 12))
                print(f"Rate limited (429), waiting {wait}s...")
                time.sleep(wait)
                continue
            r.raise_for_status()
            if not r.text.strip():
                raise ValueError(f"Empty body from {url}")
            return r.json()
        except Exception as e:
            if attempt == retries - 1:
                print(f"FAILED URL: {url} -> {e}")
                raise
            time.sleep(3 * (attempt + 1))

def extract_all(force: bool = False):
    total_matches = 0
    for lg in LEAGUES:
        for yr in SEASONS:
            m_path = RAW_DIR / f"matches_{lg}_{yr}.json"
            t_path = RAW_DIR / f"table_{lg}_{yr}.json"
            if force or not m_path.exists():
                data = fetch_json(f"{BASE_URL}/getmatchdata/{lg}/{yr}")
                m_path.write_text(json.dumps(data), encoding="utf-8")
                time.sleep(0.45)
            else:
                data = json.loads(m_path.read_text(encoding="utf-8"))
            total_matches += len(data)
            if force or not t_path.exists():
                tdata = fetch_json(f"{BASE_URL}/getbltable/{lg}/{yr}")
                t_path.write_text(json.dumps(tdata), encoding="utf-8")
                time.sleep(0.45)
    print(f"Extracted {total_matches} matches across 32 league-seasons.")
    return total_matches

if __name__ == "__main__":
    extract_all()
