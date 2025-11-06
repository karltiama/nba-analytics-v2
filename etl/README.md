# NBA Analytics ETL

This directory contains the Python ETL scripts for backfilling and processing NBA data.

## Setup

1. **Install Python dependencies:**
   ```bash
   pip install -r etl/requirements.txt
   ```

2. **Create the database schema in Supabase:**
   - Go to your Supabase project → SQL Editor
   - Copy the contents of `etl/schema.sql`
   - Paste and run it to create all required tables with proper constraints

3. **Create your `.env` file:**
   ```bash
   # Copy the example and fill in your values
   cp env.example .env
   ```

4. **Edit `etl/.env` with your actual values:**
   - `PG_URL`: Your Supabase PostgreSQL connection string
     - Get from: Supabase Dashboard → Settings → Database → Connection string (URI)
     - Use the **pooler** or **direct connection** URL (starts with `postgresql://`)
   - `TZ`: Your timezone (default: America/Detroit)
   - Other optional variables (see `env.example`)

## Usage

### Backfill Script

Backfills historical NBA game data into your database.

**With defaults (current season from Oct 1 to today):**
```bash
python etl/backfill.py
```

**Custom date range using environment variables:**
```bash
# Windows PowerShell
$env:BACKFILL_START="2024-10-22"
$env:BACKFILL_END="2024-11-04"
python etl/backfill.py
```

**Or set in `.env` file:**
```
BACKFILL_START=2024-10-22
BACKFILL_END=2024-11-04
```

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `PG_URL` | ✅ Yes | - | PostgreSQL connection string |
| `TZ` | No | America/Detroit | Timezone for "today" calculation |
| `NBA_API_DELAY` | No | 0.8 | Delay between NBA API calls (seconds) |
| `BACKFILL_START` | No | Oct 1 of current season | Start date (YYYY-MM-DD) |
| `BACKFILL_END` | No | Today | End date (YYYY-MM-DD) |

## Notes

- The `.env` file is gitignored for security (contains DB credentials)
- Share `env.example` instead of your actual `.env`
- The script will work with both `etl/.env` AND a root-level `.env` for API keys

