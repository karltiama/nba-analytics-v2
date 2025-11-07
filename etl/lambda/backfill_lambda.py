"""
Lambda-optimized backfill logic
Reuses logic from backfill_season.py but optimized for Lambda execution
"""
import os, time, math
from datetime import date, datetime, timedelta
from pathlib import Path
import pandas as pd
from dateutil import tz
from tenacity import retry, wait_exponential, stop_after_attempt
from sqlalchemy import create_engine, text
from nba_api.stats.endpoints import leaguegamelog, boxscoretraditionalv3, leaguedashteamstats
from nba_api.live.nba.endpoints import scoreboard as live_scoreboard

# Load environment variables (for local testing only, Lambda uses env vars)
try:
    from dotenv import load_dotenv
    # Look for .env in parent directory (etl/.env)
    env_path = Path(__file__).parent.parent / '.env'
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)
        print(f"Loaded .env from: {env_path}")
except ImportError:
    pass  # In Lambda, dotenv won't be available (uses Lambda env vars)

# ---------- Config ----------
PG_URL = os.environ["PG_URL"]
ENGINE = create_engine(PG_URL, future=True, pool_pre_ping=True)
LOCAL_TZ = tz.gettz("America/New_York")  # ET timezone
SLEEP_SECS = 0.8

# ---------- Helpers ----------
def season_str(d: date) -> str:
    y = d.year
    if d.month >= 10:
        return f"{y}-{(y+1)%100:02d}"
    else:
        return f"{y-1}-{y%100:02d}"

def to_decimal_minutes(mmss: str | float | int | None) -> float:
    if mmss is None or (isinstance(mmss, float) and math.isnan(mmss)):
        return 0.0
    if isinstance(mmss, (int, float)):
        return float(mmss)
    if isinstance(mmss, str):
        try:
            parts = mmss.strip().split(":")
            if len(parts) == 2:  # MM:SS
                mins, secs = int(parts[0]), int(parts[1])
                return float(mins + secs / 60.0)
            elif len(parts) == 3:  # HH:MM:SS
                hrs, mins, secs = int(parts[0]), int(parts[1]), int(parts[2])
                return float(hrs * 60 + mins + secs / 60.0)
        except Exception:
            return 0.0
    return 0.0

def upsert_df(df: pd.DataFrame, table: str, keys: list[str]):
    if df is None or df.empty:
        return
    cols = list(df.columns)
    updates = ", ".join([f"{c}=EXCLUDED.{c}" for c in cols if c not in keys])
    with ENGINE.begin() as con:
        df.to_sql(f"_tmp_{table}", con, if_exists="replace", index=False)
        con.execute(text(f"""
          INSERT INTO {table} ({",".join(cols)})
          SELECT {",".join(cols)} FROM _tmp_{table}
          ON CONFLICT ({",".join(keys)}) DO UPDATE SET {updates};
          DROP TABLE _tmp_{table};
        """))

def normalize_player_game(players_df: pd.DataFrame, game_row: dict) -> pd.DataFrame:
    if players_df.empty: return pd.DataFrame()
    
    colmap = {
        "gameId":"game_id",
        "personId":"player_id",
        "teamId":"team_id",
        "minutes":"minutes",
        "points":"pts",
        "reboundsTotal":"reb",
        "assists":"ast",
    }
    
    existing_colmap = {k: v for k, v in colmap.items() if k in players_df.columns}
    df = players_df.rename(columns=existing_colmap)
    df = df[list(existing_colmap.values())].copy()
    
    if "minutes" in df.columns:
        df["minutes"] = df["minutes"].apply(to_decimal_minutes)
        df = df[df["minutes"] > 0].copy()
    
    if df.empty:
        return df
    
    df["game_date"] = game_row["game_date"]
    home = int(game_row["home_team_id"])
    away = int(game_row["away_team_id"])
    df["opp_team_id"] = df["team_id"].apply(lambda t: away if int(t)==home else home)
    df["is_home"] = df["team_id"].apply(lambda t: True if int(t)==home else False)
    return df

def normalize_team_context(df_season: pd.DataFrame, df_l10: pd.DataFrame | None, as_of: date) -> pd.DataFrame:
    if df_season is None or df_season.empty: return pd.DataFrame()
    base = df_season.rename(columns={"TEAM_ID":"team_id","PACE":"pace_season","DEF_RATING":"defrtg_season"})[
        ["team_id","pace_season","defrtg_season"]
    ].copy()
    base["as_of_date"] = as_of
    if df_l10 is not None and not df_l10.empty:
        l10 = df_l10.rename(columns={"TEAM_ID":"team_id","PACE":"pace_l10","DEF_RATING":"defrtg_l10"})[
            ["team_id","pace_l10","defrtg_l10"]
        ]
        base = base.merge(l10, on="team_id", how="left")
    else:
        base["pace_l10"] = None
        base["defrtg_l10"] = None
    base["team_id"] = base["team_id"].astype(int)
    return base

def compute_player_rolling(hist_df: pd.DataFrame, as_of: date) -> pd.DataFrame:
    if hist_df is None or hist_df.empty: return pd.DataFrame()
    g = hist_df.sort_values(["player_id","game_date"])
    out = []
    for pid, grp in g.groupby("player_id"):
        h = grp[grp["game_date"] <= as_of]
        if h.empty: continue
        def avg_last(n, col):
            return float(h.tail(n)[col].mean()) if len(h) else None
        out.append({
            "player_id": int(pid),
            "as_of_date": as_of,
            "g3_pts":  avg_last(3,"pts"),
            "g5_pts":  avg_last(5,"pts"),
            "g10_pts": avg_last(10,"pts"),
            "g5_min":  avg_last(5,"minutes"),
        })
    return pd.DataFrame(out)

@retry(wait=wait_exponential(multiplier=0.8, max=8), stop=stop_after_attempt(5))
def boxscore_players(game_id: str) -> pd.DataFrame:
    bs = boxscoretraditionalv3.BoxScoreTraditionalV3(game_id=game_id)
    return bs.player_stats.get_data_frame()

@retry(wait=wait_exponential(multiplier=0.8, max=8), stop=stop_after_attempt(5))
def team_advanced_for_season(season: str, last_n: int | None = None) -> pd.DataFrame:
    kwargs = dict(season=season, season_type_all_star="Regular Season", measure_type_detailed_defense="Advanced")
    if last_n:
        kwargs["last_n_games"] = last_n
    t = leaguedashteamstats.LeagueDashTeamStats(**kwargs)
    return t.get_data_frames()[0]

# ---------- Main Lambda Function ----------
def backfill_yesterday():
    """
    Backfill yesterday's games using Live API
    This is called daily by Lambda
    """
    # Get yesterday's date in ET
    yesterday = (datetime.now(LOCAL_TZ) - timedelta(days=1)).date()
    print(f"Processing games for: {yesterday}")
    
    try:
        # Use Live API to get recent games
        sb = live_scoreboard.ScoreBoard()
        data = sb.get_dict()
        games = data.get("scoreboard", {}).get("games", [])
        
        if not games:
            print("No games found in Live API")
            return {"games": 0, "player_stats": 0}
        
        print(f"Found {len(games)} games in Live API")
        
        # Filter for final games only
        final_games = []
        for g in games:
            status_final = (g.get("gameStatus", 0) == 3) or ("final" in g.get("gameStatusText","").lower())
            if status_final:
                final_games.append({
                    "game_id": g["gameId"],
                    "game_date": yesterday,
                    "season": season_str(yesterday),
                    "home_team_id": int(g["homeTeam"]["teamId"]),
                    "away_team_id": int(g["awayTeam"]["teamId"]),
                })
        
        if not final_games:
            print("No final games yet")
            return {"games": len(games), "final_games": 0, "player_stats": 0}
        
        print(f"Processing {len(final_games)} final games")
        
        # Upsert games
        games_df = pd.DataFrame(final_games)
        upsert_df(games_df[['game_id', 'game_date', 'season', 'home_team_id', 'away_team_id']], 
                  "games", ["game_id"])
        
        # Fetch box scores
        all_player_rows = []
        for game in final_games:
            game_id = game['game_id']
            try:
                pdf = boxscore_players(game_id)
                pg = normalize_player_game(pdf, game)
                if not pg.empty:
                    all_player_rows.append(pg)
                time.sleep(SLEEP_SECS)
            except Exception as e:
                print(f"Error fetching game {game_id}: {e}")
        
        if not all_player_rows:
            return {"games": len(games), "final_games": len(final_games), "player_stats": 0}
        
        # Upsert player stats
        player_game_df = pd.concat(all_player_rows, ignore_index=True)
        upsert_df(player_game_df, "player_game", ["game_id", "player_id"])
        
        # Compute rolling stats
        pids = player_game_df["player_id"].astype(int).unique().tolist()
        with ENGINE.begin() as con:
            hist = pd.read_sql(text("""
                select player_id, game_date, minutes, pts, reb, ast
                from player_game
                where player_id = any(:pids)
                order by player_id, game_date
            """), con, params={"pids": pids})
        
        roll = compute_player_rolling(hist, yesterday)
        upsert_df(roll, "player_rolling", ["player_id", "as_of_date"])
        
        # Update team context
        season = season_str(yesterday)
        t_season = team_advanced_for_season(season, last_n=None)
        time.sleep(SLEEP_SECS)
        t_l10 = team_advanced_for_season(season, last_n=10)
        time.sleep(SLEEP_SECS)
        tc = normalize_team_context(t_season, t_l10, yesterday)
        upsert_df(tc, "team_context", ["team_id", "as_of_date"])
        
        result = {
            "games": len(games),
            "final_games": len(final_games),
            "player_stats": len(player_game_df),
            "rolling_stats": len(roll),
            "date": str(yesterday)
        }
        print(f"Success: {result}")
        return result
        
    except Exception as e:
        print(f"Error in backfill_yesterday: {e}")
        import traceback
        traceback.print_exc()
        raise

# For local testing
if __name__ == "__main__":
    result = backfill_yesterday()
    print(f"\nResult: {result}")


