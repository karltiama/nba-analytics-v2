# AWS Lambda Deployment Guide

## Architecture

```
EventBridge Rule (cron) → Lambda Function → NBA API → Supabase
```

## Prerequisites

- AWS Account with access to Lambda, EventBridge, and CloudWatch
- Supabase PostgreSQL connection string

---

## Step 1: Create Lambda Layer (Dependencies)

Lambda has a 50MB deployment limit. Since our dependencies are large, we'll use a **Lambda Layer**.

### Option A: Build Locally (Recommended)

```bash
# Create a directory for the layer
mkdir -p lambda-layer/python

# Install dependencies into the layer
pip install \
  nba_api \
  pandas \
  sqlalchemy \
  psycopg2-binary \
  tenacity \
  python-dateutil \
  -t lambda-layer/python

# Zip the layer
cd lambda-layer
zip -r ../nba-deps-layer.zip python/
cd ..
```

### Option B: Use Docker (if above fails due to OS differences)

```bash
docker run --rm \
  -v "$PWD":/var/task \
  public.ecr.aws/lambda/python:3.11 \
  bash -c "pip install nba_api pandas sqlalchemy psycopg2-binary tenacity python-dateutil -t /var/task/lambda-layer/python && cd /var/task/lambda-layer && zip -r /var/task/nba-deps-layer.zip python/"
```

### Upload Layer to AWS

1. Go to **AWS Lambda** → **Layers**
2. Click **Create layer**
3. Name: `nba-deps-layer`
4. Upload: `nba-deps-layer.zip`
5. Runtime: **Python 3.11**
6. Create

---

## Step 2: Create Lambda Function

### Via AWS Console:

1. **Go to Lambda** → **Create function**
2. **Function name**: `nba-daily-etl`
3. **Runtime**: Python 3.11
4. **Architecture**: x86_64
5. **Execution role**: Create new role with basic Lambda permissions
6. **Create function**

### Configure the Function:

1. **Add Layer**:
   - Layers → Add a layer
   - Custom layers → Select `nba-deps-layer`
   - Add

2. **Upload Code**:
   - Create a zip with `handler.py` and `backfill_lambda.py`:
   ```bash
   cd etl/lambda
   zip -r ../lambda-function.zip handler.py backfill_lambda.py
   ```
   - In Lambda console → Code → Upload from → .zip file
   - Upload `lambda-function.zip`

3. **Set Environment Variables**:
   - Configuration → Environment variables → Edit
   - Add:
     - Key: `PG_URL`
     - Value: `postgresql://postgres.[YOUR_PROJECT]:[PASSWORD]@aws-0-us-east-1.pooler.supabase.com:6543/postgres`

4. **Increase Timeout**:
   - Configuration → General configuration → Edit
   - Timeout: **5 minutes** (300 seconds)
   - Memory: **512 MB** (or 1024 MB if needed)

5. **Set Entry Point**:
   - Runtime settings → Edit
   - Handler: `handler.lambda_handler`

---

## Step 3: Create EventBridge Rule (Cron)

1. **Go to EventBridge** → **Rules** → **Create rule**
2. **Name**: `nba-daily-etl-trigger`
3. **Rule type**: Schedule
4. **Schedule pattern**: Cron expression
5. **Cron**: `5 14 * * ? *`
   - This is **9:05 AM ET** (14:05 UTC during daylight saving)
   - Adjust for standard time: `5 15 * * ? *` (9:05 AM EST)
6. **Target**: AWS Lambda function
7. **Function**: Select `nba-daily-etl`
8. **Create rule**

### Cron Expression Explained:

```
5 14 * * ? *
│ │  │ │ │ │
│ │  │ │ │ └─ Year (any)
│ │  │ │ └─── Day of week (any)
│ │  │ └───── Month (any)
│ │  └─────── Day of month (any)
│ └────────── Hour (14 = 2 PM UTC = 9 AM ET during DST)
└──────────── Minute (5)
```

**Note**: AWS EventBridge uses UTC time. ET is UTC-5 (EST) or UTC-4 (EDT).

---

## Step 4: Test the Lambda

### Manual Test:

1. Go to your Lambda function
2. **Test** tab → Create new test event
3. Name: `test-event`
4. Event JSON:
```json
{
  "source": "aws.events",
  "detail-type": "Scheduled Event"
}
```
5. **Test** → Check logs in CloudWatch

### Expected Output:

```
Lambda triggered at: 2025-11-05...
Processing games for: 2025-11-04
Found X games in Live API
Processing Y final games
Success: {'games': X, 'final_games': Y, 'player_stats': Z, ...}
```

---

## Step 5: Monitor with CloudWatch

1. **Lambda** → Your function → **Monitor**
2. View **CloudWatch Logs** to see execution history
3. Check for errors or timeouts

---

## Alternative: Use AWS Secrets Manager (More Secure)

Instead of storing `PG_URL` in environment variables:

1. **Create Secret in Secrets Manager**:
   - Name: `nba-etl/database`
   - Secret type: Other
   - Key: `PG_URL`
   - Value: Your connection string

2. **Update IAM Role**:
   - Lambda execution role needs `secretsmanager:GetSecretValue`

3. **Update Lambda code** to fetch secret:
```python
import boto3
import json

def get_secret(secret_name):
    client = boto3.client('secretsmanager')
    response = client.get_secret_value(SecretId=secret_name)
    return json.loads(response['SecretString'])

# Use in code
secrets = get_secret('nba-etl/database')
PG_URL = secrets['PG_URL']
```

---

## Costs (Approximate)

- **Lambda**: ~$0.20/month (daily runs, 1-2 min execution)
- **EventBridge**: Free (1M free invocations/month)
- **CloudWatch Logs**: ~$0.50/month (retention)
- **Secrets Manager**: $0.40/month (optional)

**Total: < $1/month**

---

## Troubleshooting

### Lambda Timeout:
- Increase timeout to 5-10 minutes
- Increase memory to 1024 MB

### Import Errors:
- Verify Layer is attached
- Check Runtime is Python 3.11

### Connection Errors:
- Verify `PG_URL` is correct
- Check Supabase allows connections from Lambda IPs
- Use Supabase pooler connection string

### Rate Limiting:
- NBA API may throttle requests
- Increase `SLEEP_SECS` in code
- Lambda might need multiple retries

---

## Testing Locally First

Before deploying to AWS, test the Lambda code locally:

```bash
cd etl/lambda
python backfill_lambda.py
```

This runs the same logic Lambda will execute.


