# AWS Lambda - Daily NBA ETL

Automated daily NBA data updates using AWS Lambda + EventBridge.

## 🏗️ Architecture

```
EventBridge (cron: daily 9:05 AM ET)
    ↓
Lambda Function (Python 3.11)
    ↓
NBA Live API → Fetch yesterday's final games
    ↓
BoxScoreTraditionalV3 → Get player stats
    ↓
Supabase PostgreSQL → Store data
```

## 📁 Files

- **`handler.py`** - Lambda entry point (called by AWS)
- **`backfill_lambda.py`** - Core ETL logic optimized for Lambda
- **`requirements.txt`** - Python dependencies (for Lambda Layer)
- **`deploy.md`** - Complete deployment guide
- **`package.ps1`** - Package script for Windows

## 🚀 Quick Start

1. **Read `deploy.md`** for full step-by-step instructions
2. **Build Lambda Layer** with dependencies
3. **Package function**: Run `.\package.ps1`
4. **Deploy to AWS Lambda**
5. **Create EventBridge rule** (cron: `5 14 * * ? *` for 9:05 AM ET)

## 🔧 Environment Variables (Lambda)

Set these in Lambda Configuration → Environment variables:

```
PG_URL=postgresql://postgres.[PROJECT]:[PASSWORD]@aws-0-us-east-1.pooler.supabase.com:6543/postgres
```

## ⚙️ Lambda Configuration

- **Runtime**: Python 3.11
- **Memory**: 512 MB (or 1024 MB if needed)
- **Timeout**: 5 minutes (300 seconds)
- **Handler**: `handler.lambda_handler`

## 📊 What It Does

Every day at 9:05 AM ET, the Lambda:

1. Fetches yesterday's final games from NBA Live API
2. Gets box scores for each completed game
3. Computes rolling stats (L3, L5, L10)
4. Updates team context (pace, defensive rating)
5. Stores everything in Supabase

## 💰 Estimated Costs

- **Lambda**: ~$0.20/month (daily execution)
- **EventBridge**: Free
- **CloudWatch Logs**: ~$0.50/month
- **Total**: **< $1/month**

## 🧪 Local Testing

Test the Lambda code locally before deploying:

```bash
cd etl/lambda
python backfill_lambda.py
```

## 📝 Logs

View execution logs in **CloudWatch** → **Log groups** → `/aws/lambda/nba-daily-etl`

## 🔄 Manual Trigger

You can manually invoke the Lambda anytime:
- AWS Console → Lambda → Test
- AWS CLI: `aws lambda invoke --function-name nba-daily-etl output.json`

## ⚠️ Important Notes

- Lambda runs in UTC timezone
- Cron expression `5 14 * * ? *` = 9:05 AM ET (during daylight saving)
- Adjust to `5 15 * * ? *` for standard time (winter months)
- Make sure Supabase allows Lambda IP connections (usually OK with pooler)


