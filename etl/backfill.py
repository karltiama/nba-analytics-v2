import os, time, math
from datetime import date, datetime, timedelta
from pathlib import Path
import pandas as pd
from dateutil import tz
from tenacity import retry, wait_exponential, stop_after_attempt
from sqlalchemy import create_engine, text
from nba_api.stats.endpoints import scoreboardv2, boxscoretraditionalv3, leaguedashteamstats
from nba_api.live.nba.endpoints import scoreboard as live_scoreboard

# Load environment variables from etl/.env
try:
    from dotenv import load_dotenv
    env_path = Path(__file__).parent / '.env'
    load_dotenv(dotenv_path=env_path)
except ImportError:
    print("Warning: python-dotenv not installed. Using system environment variables only.")
    print("Install with: pip install python-dotenv")

# ---------- Config ----------
PG_URL = os.environ["PG_URL"]
ENGINE = create_engine(PG_URL, future=True, pool_pre_ping=True)
LOCAL_TZ = tz.gettz(os.getenv("TZ", "America/Detroit"))
SLEEP_SECS = float(os.getenv("NBA_API_DELAY", "0.8"))

# ---------- Helpers ----------
def season_str(d: date) -> str:
    # NBA season string like "2025-26"
    y = d.year
    if d.month >= 10:  # Oct-Dec belongs to new season (e.g., 2025-26)
        return f"{y}-{(y+1)%100:02d}"
    else:              # Jan-Sep belongs to prior season (e.g., 2024-25)
        return f"{y-1}-{y%100:02d}"

def parse_date_env(name: str, default: date) -> date:
    v = os.getenv(name, "")
    return datetime.strptime(v, "%Y-%m-%d").date() if v else default

def daterange(d0: date, d1: date):
    d = d0
    while d <= d1:
        yield d
        d += timedelta(days=1)

def est_today() -> date:
    return datetime.now(LOCAL_TZ).date()

def to_decimal_minutes(mmss: str | float | int | None) -> float:
    if mmss is None or (isinstance(mmss, float) and math.isnan(mmss)):
        return 0.0
    if isinstance(mmss, (int, float)):
        return float(mmss)
    # Handle string formats: "MM:SS" or "HH:MM:SS"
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
          CREATE TABLE IF NOT EXISTS {table} (LIKE _tmp_{table} INCLUDING ALL);
          INSERT INTO {table} ({",".join(cols)})
          SELECT {",".join(cols)} FROM _tmp_{table}
          ON CONFLICT ({",".join(keys)}) DO UPDATE SET {updates};
          DROP TABLE _tmp_{table};
        """))

# ---------- NBA API fetchers ----------
@retry(wait=wait_exponential(multiplier=0.8, max=8), stop=stop_after_attempt(5))
def games_for_date(d: date):
    """
    Fetch games for a given date. Uses Live API for recent dates (current season),
    falls back to ScoreboardV2 for historical data.
    """
    # Calculate days ago
    days_ago = (datetime.now(LOCAL_TZ).date() - d).days
    
    # Try Live API first for recent games (within last 2 days)
    # Note: Live API only shows "today's" games, so only use for very recent dates
    if days_ago <= 1:
        try:
            print(f"  Trying Live API for {d}...")
            sb = live_scoreboard.ScoreBoard()
            data = sb.get_dict()
            games = data.get("scoreboard", {}).get("games", [])
            
            if not games:
                print(f"  Live API returned 0 games, trying Stats API...")
            else:
                out = []
                for g in games:
                    # Status 3 = Final (per live API)
                    status_final = (g.get("gameStatus", 0) == 3) or ("final" in g.get("gameStatusText","").lower())
                    out.append({
                        "game_id": g["gameId"],
                        "game_date": d,  # Use the requested date
                        "season": season_str(d),
                        "home_team_id": int(g["homeTeam"]["teamId"]),
                        "away_team_id": int(g["awayTeam"]["teamId"]),
                        "is_final": status_final
                    })
                
                print(f"  Live API found {len(out)} games")
                return pd.DataFrame(out)
        except Exception as e:
            print(f"  Live API failed ({e}), trying Stats API...")
    
    # Fall back to Stats API ScoreboardV2 for historical data
    sb = scoreboardv2.ScoreboardV2(game_date=d.strftime("%m/%d/%Y"))
    games_df = sb.game_header.get_data_frame()
    
    if games_df.empty:
        return pd.DataFrame()
    
    out = []
    for _, g in games_df.iterrows():
        # GAME_STATUS_TEXT: "Final" or "PPD" (postponed) etc.
        status_final = "final" in str(g.get("GAME_STATUS_TEXT", "")).lower()
        out.append({
            "game_id": str(g["GAME_ID"]),
            "game_date": d,
            "season": season_str(d),
            "home_team_id": int(g["HOME_TEAM_ID"]),
            "away_team_id": int(g["VISITOR_TEAM_ID"]),
            "is_final": status_final
        })
    return pd.DataFrame(out)

@retry(wait=wait_exponential(multiplier=0.8, max=8), stop=stop_after_attempt(5))
def boxscore_players(game_id: str) -> pd.DataFrame:
    bs = boxscoretraditionalv3.BoxScoreTraditionalV3(game_id=game_id)
    return bs.player_stats.get_data_frame()

@retry(wait=wait_exponential(multiplier=0.8, max=8), stop=stop_after_attempt(5))
def team_advanced_for_season(season: str, last_n: int | None = None) -> pd.DataFrame:
    # Advanced team metrics (PACE/DEF_RATING). SeasonType defaults to Regular Season.
    kwargs = dict(season=season, season_type_all_star="Regular Season", measure_type_detailed_defense="Advanced")
    if last_n:
        kwargs["last_n_games"] = last_n
    t = leaguedashteamstats.LeagueDashTeamStats(**kwargs)
    return t.get_data_frames()[0]

# ---------- Normalizers ----------
def normalize_games(df_games: pd.DataFrame) -> pd.DataFrame:
    if df_games.empty: return df_games
    keep = ["game_id","game_date","season","home_team_id","away_team_id"]
    return df_games[keep].drop_duplicates().reset_index(drop=True)

def normalize_player_game(players_df: pd.DataFrame, game_row: dict) -> pd.DataFrame:
    if players_df.empty: return pd.DataFrame()
    
    # BoxScoreTraditionalV3 uses lowercase column names
    colmap = {
        "gameId":"game_id",
        "personId":"player_id",
        "teamId":"team_id",
        "minutes":"minutes",
        "points":"pts",
        "reboundsTotal":"reb",
        "assists":"ast",
    }
    
    # Only map columns that exist in the DataFrame
    existing_colmap = {k: v for k, v in colmap.items() if k in players_df.columns}
    
    df = players_df.rename(columns=existing_colmap)
    
    # Select only the mapped columns
    df = df[list(existing_colmap.values())].copy()
    
    # Convert minutes to decimal; filter out players with no minutes (DNP/Did Not Play)
    if "minutes" in df.columns:
        df["minutes"] = df["minutes"].apply(to_decimal_minutes)
        # Filter out players who didn't play (0 minutes or null)
        df = df[df["minutes"] > 0].copy()
    
    if df.empty:
        return df
    
    df["game_date"] = game_row["game_date"]
    
    # Derive opponent + home
    home = int(game_row["home_team_id"])
    away = int(game_row["away_team_id"])
    df["opp_team_id"] = df["team_id"].apply(lambda t: away if int(t)==home else home)
    df["is_home"] = df["team_id"].apply(lambda t: True if int(t)==home else False)
    return df

def normalize_team_context(df_season: pd.DataFrame, df_l10: pd.DataFrame | None, as_of: date) -> pd.DataFrame:
    if df_season is None or df_season.empty: return pd.DataFrame()
    # The team frames usually contain TEAM_ID, PACE, DEF_RATING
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
    # Ensure ints
    base["team_id"] = base["team_id"].astype(int)
    return base

# ---------- Rolling features ----------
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

# ---------- Main backfill ----------
def backfill(from_date: date, to_date: date):
    total_days = (to_date - from_date).days + 1
    current = from_date
    while current <= to_date:
        day_num = (current - from_date).days + 1
        print(f"\n[{current}] Day {day_num}/{total_days}")
        try:
            # 1) Scoreboard for the day
            day_games_df = games_for_date(current)
            time.sleep(SLEEP_SECS)
            if day_games_df.empty:
                print(f"[{current}] no games")
                current += timedelta(days=1)
                continue

            # Upsert games (metadata)
            upsert_df(normalize_games(day_games_df), "games",
                      ["game_id"])

            finals = day_games_df[day_games_df["is_final"]]
            if finals.empty:
                print(f"[{current}] no final games")
                current += timedelta(days=1)
                continue

            # 2) For each final game → box score → upsert player_game
            all_rows = []
            for _, g in finals.iterrows():
                gid = g["game_id"]
                pdf = boxscore_players(gid)
                pg = normalize_player_game(pdf, g.to_dict())
                if not pg.empty:
                    all_rows.append(pg)
                time.sleep(SLEEP_SECS)
            if all_rows:
                player_game_df = pd.concat(all_rows, ignore_index=True)
                upsert_df(player_game_df, "player_game", ["game_id","player_id"])

                # 3) Recompute rolling only for players who played that day
                pids = player_game_df["player_id"].astype(int).unique().tolist()
                if pids:
                    with ENGINE.begin() as con:
                        hist = pd.read_sql(text("""
                          select player_id, game_date, minutes, pts, reb, ast
                          from player_game
                          where player_id = any(:pids)
                          order by player_id, game_date
                        """), con, params={"pids": pids})
                    roll = compute_player_rolling(hist, current)
                    upsert_df(roll, "player_rolling", ["player_id","as_of_date"])

            # 4) Team context snapshot (season + L10) for this date
            season = season_str(current)
            t_season = team_advanced_for_season(season, last_n=None)
            time.sleep(SLEEP_SECS)
            t_l10    = team_advanced_for_season(season, last_n=10)
            time.sleep(SLEEP_SECS)
            tc = normalize_team_context(t_season, t_l10, current)
            upsert_df(tc, "team_context", ["team_id", "as_of_date"])

            print(f"[{current}] games={len(day_games_df)} finals={len(finals)} rows={sum(len(x) for x in all_rows) if all_rows else 0}")
        except Exception as e:
            import traceback
            print(f"[{current}] ERROR: {e}")
            traceback.print_exc()
        finally:
            current += timedelta(days=1)

if __name__ == "__main__":
    today = est_today()
    # Defaults: backfill current season starting Oct 1 of the right year
    default_start = date(today.year, 10, 1) if today.month >= 10 else date(today.year-1, 10, 1)
    start = parse_date_env("BACKFILL_START", default_start)
    end   = parse_date_env("BACKFILL_END", today)
    print(f"Backfilling from {start} to {end} (TZ={os.getenv('TZ','America/Detroit')})")
    backfill(start, end)
