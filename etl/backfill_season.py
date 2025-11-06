"""
Backfill entire season using LeagueGameLog
This works better for current season data than ScoreboardV2
"""
import os, time, math
from datetime import date, datetime, timedelta
from pathlib import Path
import pandas as pd
from dateutil import tz
from tenacity import retry, wait_exponential, stop_after_attempt
from sqlalchemy import create_engine, text
from nba_api.stats.endpoints import leaguegamelog, boxscoretraditionalv3, leaguedashteamstats

# Load environment variables from etl/.env
try:
    from dotenv import load_dotenv
    env_path = Path(__file__).parent / '.env'
    load_dotenv(dotenv_path=env_path)
except ImportError:
    print("Warning: python-dotenv not installed.")

# Import helper functions from backfill.py
import sys
sys.path.append(str(Path(__file__).parent))
from backfill import (
    PG_URL, ENGINE, LOCAL_TZ, SLEEP_SECS,
    season_str, to_decimal_minutes, upsert_df,
    normalize_player_game, normalize_team_context,
    compute_player_rolling, boxscore_players, team_advanced_for_season
)

def backfill_season(season: str = "2025-26"):
    """
    Backfill entire season using LeagueGameLog
    
    Args:
        season: NBA season string (e.g., "2025-26")
    """
    print(f"Backfilling {season} season using LeagueGameLog...")
    
    try:
        # 1) Get ALL games from the season
        print(f"\n[1/4] Fetching all games from {season} season...")
        game_log = leaguegamelog.LeagueGameLog(
            season=season,
            season_type_all_star='Regular Season'
        )
        df = game_log.get_data_frames()[0]
        
        if df.empty:
            print(f"No games found for {season} season")
            return
        
        # Convert to game metadata
        df['GAME_DATE'] = pd.to_datetime(df['GAME_DATE']).dt.date
        
        # Get unique games (each game appears twice, once per team)
        unique_games = df.groupby('GAME_ID').first().reset_index()
        print(f"Found {len(unique_games)} unique games")
        print(f"Date range: {df['GAME_DATE'].min()} to {df['GAME_DATE'].max()}")
        
        # Build games table data
        games_data = []
        for _, row in unique_games.iterrows():
            # Parse matchup to get home/away teams
            matchup = row['MATCHUP']  # Format: "LAL vs. GSW" or "GSW @ LAL"
            game_id = row['GAME_ID']
            game_date = row['GAME_DATE']
            
            # Get both team records for this game
            game_teams = df[df['GAME_ID'] == game_id]
            
            if len(game_teams) == 2:
                # Determine home/away from matchup
                team1 = game_teams.iloc[0]
                team2 = game_teams.iloc[1]
                
                if ' vs. ' in team1['MATCHUP']:
                    home_team_id = team1['TEAM_ID']
                    away_team_id = team2['TEAM_ID']
                else:
                    home_team_id = team2['TEAM_ID']
                    away_team_id = team1['TEAM_ID']
                
                games_data.append({
                    'game_id': game_id,
                    'game_date': game_date,
                    'season': season,
                    'home_team_id': int(home_team_id),
                    'away_team_id': int(away_team_id)
                })
        
        # 2) Upsert games metadata
        print(f"\n[2/4] Upserting {len(games_data)} games to database...")
        games_df = pd.DataFrame(games_data)
        upsert_df(games_df[['game_id', 'game_date', 'season', 'home_team_id', 'away_team_id']], 
                  "games", ["game_id"])
        
        # 3) Fetch box scores for each game
        print(f"\n[3/4] Fetching box scores for {len(games_data)} games...")
        all_player_rows = []
        
        for i, game in enumerate(games_data, 1):
            game_id = game['game_id']
            try:
                print(f"  [{i}/{len(games_data)}] Game {game_id}...", end='')
                pdf = boxscore_players(game_id)
                pg = normalize_player_game(pdf, game)
                
                if not pg.empty:
                    all_player_rows.append(pg)
                    print(f" {len(pg)} players")
                else:
                    print(f" no players")
                
                time.sleep(SLEEP_SECS)
            except Exception as e:
                print(f" ERROR: {e}")
                continue
        
        # 4) Upsert all player game data
        if all_player_rows:
            print(f"\n[4/4] Upserting player game data...")
            player_game_df = pd.concat(all_player_rows, ignore_index=True)
            print(f"Total player-game records: {len(player_game_df)}")
            upsert_df(player_game_df, "player_game", ["game_id", "player_id"])
            
            # 5) Compute rolling stats for all players
            print(f"\nComputing rolling stats...")
            pids = player_game_df["player_id"].astype(int).unique().tolist()
            
            with ENGINE.begin() as con:
                hist = pd.read_sql(text("""
                    select player_id, game_date, minutes, pts, reb, ast
                    from player_game
                    where player_id = any(:pids)
                    order by player_id, game_date
                """), con, params={"pids": pids})
            
            # Compute rolling stats for each date
            all_rolling = []
            for game_date in sorted(player_game_df['game_date'].unique()):
                roll = compute_player_rolling(hist, game_date)
                if not roll.empty:
                    all_rolling.append(roll)
            
            if all_rolling:
                rolling_df = pd.concat(all_rolling, ignore_index=True)
                print(f"Upserting {len(rolling_df)} rolling stat records...")
                upsert_df(rolling_df, "player_rolling", ["player_id", "as_of_date"])
        
        # 6) Update team context
        print(f"\nUpdating team context for {season}...")
        t_season = team_advanced_for_season(season, last_n=None)
        time.sleep(SLEEP_SECS)
        t_l10 = team_advanced_for_season(season, last_n=10)
        time.sleep(SLEEP_SECS)
        
        # Use latest game date
        latest_date = df['GAME_DATE'].max()
        tc = normalize_team_context(t_season, t_l10, latest_date)
        upsert_df(tc, "team_context", ["team_id", "as_of_date"])
        
        print(f"\n[SUCCESS] Backfill complete!")
        print(f"   Season: {season}")
        print(f"   Games: {len(games_data)}")
        print(f"   Player records: {len(all_player_rows) if all_player_rows else 0}")
        
    except Exception as e:
        print(f"\n[ERROR] Error during backfill: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    # Get season from environment or use default
    season = os.getenv("SEASON", "2025-26")
    print(f"Starting season backfill for {season}")
    backfill_season(season)

