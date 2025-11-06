import os
from pathlib import Path
from sqlalchemy import create_engine, text
from datetime import date

# Load environment variables from etl/.env
try:
    from dotenv import load_dotenv
    env_path = Path(__file__).parent / '.env'
    load_dotenv(dotenv_path=env_path)
except ImportError:
    print("Warning: python-dotenv not installed.")

PG_URL = os.environ["PG_URL"]
ENGINE = create_engine(PG_URL, future=True, pool_pre_ping=True)

def check_tables():
    """Check which tables exist and their row counts"""
    print("=" * 60)
    print("DATABASE VERIFICATION")
    print("=" * 60)
    
    tables = ["games", "player_game", "player_rolling", "team_context"]
    
    with ENGINE.connect() as con:
        for table in tables:
            try:
                # Check if table exists and get row count
                result = con.execute(text(f"""
                    SELECT COUNT(*) as count 
                    FROM {table}
                """))
                count = result.scalar()
                print(f"\n[OK] {table:20} {count:,} rows")
                
                # Get date range for tables with dates
                if table == "games":
                    result = con.execute(text("""
                        SELECT 
                            MIN(game_date) as min_date,
                            MAX(game_date) as max_date,
                            COUNT(DISTINCT game_date) as unique_dates
                        FROM games
                    """))
                    row = result.fetchone()
                    if row and row.min_date:
                        print(f"   Date range: {row.min_date} to {row.max_date}")
                        print(f"   Unique dates: {row.unique_dates}")
                
                elif table == "player_game":
                    result = con.execute(text("""
                        SELECT 
                            MIN(game_date) as min_date,
                            MAX(game_date) as max_date,
                            COUNT(DISTINCT player_id) as unique_players,
                            COUNT(DISTINCT game_id) as unique_games
                        FROM player_game
                    """))
                    row = result.fetchone()
                    if row and row.min_date:
                        print(f"   Date range: {row.min_date} to {row.max_date}")
                        print(f"   Unique players: {row.unique_players}")
                        print(f"   Unique games: {row.unique_games}")
                
                elif table == "player_rolling":
                    result = con.execute(text("""
                        SELECT 
                            MIN(as_of_date) as min_date,
                            MAX(as_of_date) as max_date,
                            COUNT(DISTINCT player_id) as unique_players
                        FROM player_rolling
                    """))
                    row = result.fetchone()
                    if row and row.min_date:
                        print(f"   Date range: {row.min_date} to {row.max_date}")
                        print(f"   Unique players: {row.unique_players}")
                
                elif table == "team_context":
                    result = con.execute(text("""
                        SELECT 
                            COUNT(DISTINCT team_id) as unique_teams,
                            COUNT(DISTINCT as_of_date) as unique_dates
                        FROM team_context
                    """))
                    row = result.fetchone()
                    if row:
                        print(f"   Unique teams: {row.unique_teams}")
                        print(f"   Unique dates: {row.unique_dates}")
                
            except Exception as e:
                print(f"\n[ERROR] {table:20} {e}")
    
    print("\n" + "=" * 60)
    print("SAMPLE DATA CHECK")
    print("=" * 60)
    
    # Show sample of recent player game data
    with ENGINE.connect() as con:
        try:
            result = con.execute(text("""
                SELECT 
                    game_date,
                    player_id,
                    team_id,
                    opp_team_id,
                    pts,
                    reb,
                    ast,
                    minutes
                FROM player_game
                ORDER BY game_date DESC
                LIMIT 5
            """))
            rows = result.fetchall()
            
            if rows:
                print("\nRecent player games (last 5):")
                print(f"{'Date':<12} {'Player':<10} {'Team':<8} {'vs':<8} {'PTS':<5} {'REB':<5} {'AST':<5} {'MIN':<6}")
                print("-" * 70)
                for row in rows:
                    print(f"{str(row.game_date):<12} {row.player_id:<10} {row.team_id:<8} {row.opp_team_id:<8} {row.pts:<5} {row.reb:<5} {row.ast:<5} {row.minutes:<6.1f}")
        except Exception as e:
            print(f"\n[ERROR] Error fetching sample data: {e}")
    
    print("\n" + "=" * 60)
    print("Verification complete!")
    print("=" * 60)

if __name__ == "__main__":
    check_tables()

