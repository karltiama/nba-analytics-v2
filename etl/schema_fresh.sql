-- NBA Analytics Database Schema - Fresh Install
-- This will DROP existing tables and recreate them properly
-- ⚠️ WARNING: This will delete any existing data!

-- Drop tables in reverse dependency order
DROP TABLE IF EXISTS player_props CASCADE;
DROP TABLE IF EXISTS team_context CASCADE;
DROP TABLE IF EXISTS player_rolling CASCADE;
DROP TABLE IF EXISTS player_game CASCADE;
DROP TABLE IF EXISTS games CASCADE;

-- 1. Games table - metadata about each game
CREATE TABLE games (
    game_id TEXT PRIMARY KEY,
    game_date DATE NOT NULL,
    season TEXT NOT NULL,
    home_team_id INTEGER NOT NULL,
    away_team_id INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_games_date ON games(game_date);
CREATE INDEX idx_games_season ON games(season);

-- 2. Player game stats - box score data
CREATE TABLE player_game (
    game_id TEXT NOT NULL,
    player_id BIGINT NOT NULL,
    team_id BIGINT NOT NULL,
    opp_team_id BIGINT NOT NULL,
    game_date DATE NOT NULL,
    is_home BOOLEAN NOT NULL,
    minutes NUMERIC NOT NULL DEFAULT 0,
    pts INTEGER NOT NULL DEFAULT 0,
    reb INTEGER NOT NULL DEFAULT 0,
    ast INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT NOW(),
    PRIMARY KEY (game_id, player_id)
);

CREATE INDEX idx_player_game_player ON player_game(player_id, game_date);
CREATE INDEX idx_player_game_date ON player_game(game_date);
CREATE INDEX idx_player_game_team ON player_game(team_id);

-- 3. Player rolling stats - precomputed rolling averages
CREATE TABLE player_rolling (
    player_id BIGINT NOT NULL,
    as_of_date DATE NOT NULL,
    g3_pts NUMERIC,
    g5_pts NUMERIC,
    g10_pts NUMERIC,
    g5_min NUMERIC,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    PRIMARY KEY (player_id, as_of_date)
);

CREATE INDEX idx_player_rolling_date ON player_rolling(as_of_date);

-- 4. Team context - pace and defensive rating snapshots
CREATE TABLE team_context (
    team_id BIGINT NOT NULL,
    as_of_date DATE NOT NULL,
    pace_season NUMERIC,
    defrtg_season NUMERIC,
    pace_l10 NUMERIC,
    defrtg_l10 NUMERIC,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    PRIMARY KEY (team_id, as_of_date)
);

CREATE INDEX idx_team_context_date ON team_context(as_of_date);

-- 5. Player props table (for future use - storing odds/lines)
CREATE TABLE player_props (
    prop_id SERIAL PRIMARY KEY,
    player_id BIGINT NOT NULL,
    game_date DATE NOT NULL,
    prop_type TEXT NOT NULL, -- e.g., 'pts', 'reb', 'ast'
    line NUMERIC NOT NULL,
    sportsbook TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_player_props_player_date ON player_props(player_id, game_date);
CREATE INDEX idx_player_props_date ON player_props(game_date);

-- Add comments for documentation
COMMENT ON TABLE games IS 'NBA game metadata';
COMMENT ON TABLE player_game IS 'Player box score stats per game';
COMMENT ON TABLE player_rolling IS 'Rolling averages (L3, L5, L10) computed as of specific dates';
COMMENT ON TABLE team_context IS 'Team-level advanced stats (pace, defensive rating) snapshots';
COMMENT ON TABLE player_props IS 'Player prop lines from sportsbooks (future use)';

