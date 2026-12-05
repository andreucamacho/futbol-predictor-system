import os, requests
from dotenv import load_dotenv
load_dotenv()

h = {'X-Auth-Token': os.getenv('FOOTBALL_API_TOKEN')}
for s in (2025, 2024, 2023):
    r = requests.get('https://api.football-data.org/v4/competitions/PD/matches',
                     headers=h, params={'season': s}, timeout=30)
    print(s, r.status_code, len(r.json().get('matches', [])) if r.ok else r.text[:120])
    