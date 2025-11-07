# AWS Lambda Setup - Complete Step-by-Step Guide

Follow these steps **in order** to deploy your daily NBA ETL to AWS Lambda.

---

## 📋 **Overview - What You're Building:**

```
┌─────────────────┐
│  EventBridge    │  ← Cron schedule (9:05 AM ET daily)
│  (Trigger)      │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Lambda         │  ← Your Python code (handler.py)
│  Function       │
└────────┬────────┘
         │
         ├──→ Lambda Layer (dependencies: pandas, nba_api, etc.)
         │
         ├──→ NBA Live API (fetch yesterday's games)
         │
         └──→ Supabase PostgreSQL (store data)
```

---

## 🚀 **STEP 1: Build Dependencies Locally (5 minutes)**

Open PowerShell in your project directory and run:

```powershell
cd etl/lambda
.\build_layer.ps1
```

**What this does:**
- Installs Python packages (nba_api, pandas, etc.)
- Creates `nba-deps-layer.zip` (~40-60 MB)

**Output:** You'll have a file called `nba-deps-layer.zip` in `etl/lambda/`

---

## 🌐 **STEP 2: Upload Layer to AWS (3 minutes)**

### 2.1 Sign in to AWS Console

1. Go to https://console.aws.amazon.com/
2. Sign in to your AWS account
3. **Make sure region is set to `us-east-1`** (top-right corner)

### 2.2 Upload Layer to S3 (Required - file is >50MB)

Since `nba-deps-layer.zip` is 50.28 MB, we need to upload to S3 first:

1. Search for **"S3"** in AWS Console → Click **S3**
2. Click **Create bucket**
3. Fill out:
   ```
   Bucket name: nba-etl-lambda-layers-[YOUR_NAME]  (must be globally unique)
   Region: us-east-1
   
   Block all public access: ✓ Keep checked (default)
   ```
4. Click **Create bucket**
5. Click your new bucket name
6. Click **Upload**
7. Click **Add files** → Select `nba-deps-layer.zip`
8. Click **Upload**
9. Once uploaded, **click the file name** → Copy the **S3 URI**:
   ```
   s3://nba-etl-lambda-layers-[YOUR_NAME]/nba-deps-layer.zip
   ```

### 2.3 Create Lambda Layer from S3

1. Search for **"Lambda"** in the top search bar → Click **Lambda**
2. In the left sidebar, click **Layers**
3. Click **Create layer** (orange button)
4. Fill out the form:
   ```
   Name: nba-deps-layer
   Description: NBA API dependencies (pandas, nba_api, sqlalchemy, etc.)
   
   Upload: Choose "Upload a file from Amazon S3"
   Amazon S3 link URL: Paste your S3 URI from step 9 above
   
   Compatible runtimes: Python 3.11
   Compatible architectures: x86_64
   ```
5. Click **Create** (bottom right)

**Result:** You'll see "Successfully created layer nba-deps-layer version 1"

---

## 📦 **STEP 3: Package Your Function Code (1 minute)**

Back in PowerShell:

```powershell
cd etl/lambda
.\package.ps1
```

**What this does:**
- Zips `handler.py` + `backfill_lambda.py`
- Creates `function.zip` (~10 KB)

**Output:** You'll have `function.zip` in `etl/lambda/`

---

## ⚙️ **STEP 4: Create Lambda Function (5 minutes)**

### 4.1 Create the Function

1. Back in **AWS Lambda Console**
2. Click **Functions** (left sidebar)
3. Click **Create function** (orange button)
4. Choose **Author from scratch**
5. Fill out the form:
   ```
   Function name: nba-daily-etl
   
   Runtime: Python 3.11
   
   Architecture: x86_64
   
   Permissions: 
   ✓ Create a new role with basic Lambda permissions (default)
   ```
6. Click **Create function**

### 4.2 Upload Your Code

1. In the **Code** tab, scroll to **Code source**
2. Click **Upload from** → **`.zip file`**
3. Click **Upload** → Choose `function.zip`
4. Click **Save**

You should see `handler.py` and `backfill_lambda.py` in the file browser

### 4.3 Add the Layer

1. Scroll down to **Layers** section
2. Click **Add a layer**
3. Choose **Custom layers**
4. Select:
   ```
   Custom layers: nba-deps-layer
   Version: 1
   ```
5. Click **Add**

You should now see "Layers (1)" under your function

### 4.4 Configure Environment Variables

1. Click **Configuration** tab (top)
2. Click **Environment variables** (left sidebar)
3. Click **Edit**
4. Click **Add environment variable**
5. Add:
   ```
   Key: PG_URL
   Value: postgresql://postgres.[YOUR_PROJECT]:[PASSWORD]@aws-0-us-east-1.pooler.supabase.com:6543/postgres
   ```
6. Click **Save**

### 4.5 Increase Timeout & Memory

1. Still in **Configuration** tab
2. Click **General configuration** (left sidebar)
3. Click **Edit**
4. Change:
   ```
   Memory: 512 MB
   Timeout: 5 min 0 sec
   ```
5. Click **Save**

---

## 🧪 **STEP 5: Test Your Lambda (3 minutes)**

### 5.1 Create Test Event

1. Go back to **Code** tab
2. Click **Test** (top right, dropdown next to Deploy)
3. Click **Create new event**
4. Fill out:
   ```
   Event name: test-daily-run
   
   Event JSON:
   {
     "source": "aws.events",
     "detail-type": "Scheduled Event"
   }
   ```
5. Click **Save**

### 5.2 Run the Test

1. Click **Test** button
2. Wait 1-2 minutes for execution
3. Check the results:
   - ✅ Green banner = Success!
   - ❌ Red banner = Error (check logs below)

### 5.3 Check Execution Results

In the **Execution results** section you'll see:
```json
{
  "statusCode": 200,
  "body": "{\"message\": \"ETL completed successfully\", \"result\": {...}}"
}
```

And in the **Logs** tab, you'll see detailed output like:
```
Lambda triggered at: 2025-11-05...
Processing games for: 2025-11-04
Found 11 games in Live API
Processing 3 final games
Success: {'games': 11, 'final_games': 3, 'player_stats': 65, ...}
```

---

## ⏰ **STEP 6: Set Up Daily Schedule (3 minutes)**

### 6.1 Add EventBridge Trigger

1. In your Lambda function page
2. Click **Add trigger** (in the Function overview diagram)
3. Select trigger:
   ```
   Source: EventBridge (CloudWatch Events)
   
   Rule: Create a new rule
   
   Rule name: nba-daily-etl-schedule
   Rule description: Run NBA ETL daily at 9:05 AM ET
   
   Rule type: Schedule expression
   
   Schedule expression: cron(5 14 * * ? *)
   ```
   
   **Note:** `cron(5 14 * * ? *)` = 9:05 AM ET during daylight saving (14:00 UTC = 9:00 AM ET + 5 min)
   
4. Click **Add**

### 6.2 Verify Schedule

You'll see **EventBridge (CloudWatch Events)** in your Function overview diagram with `nba-daily-etl-schedule`

---

## ✅ **STEP 7: Monitor & Verify (Ongoing)**

### Check Logs:

1. Lambda function → **Monitor** tab
2. Click **View CloudWatch logs**
3. See all execution logs, errors, and output

### Verify Data:

After first automated run, check your database:
```powershell
python etl/check_data.py
```

---

## 🎯 **Summary - What You Just Built:**

✅ **Lambda Layer** - Reusable dependencies (40-60 MB)  
✅ **Lambda Function** - Your ETL code (runs in AWS)  
✅ **EventBridge Rule** - Triggers daily at 9:05 AM ET  
✅ **CloudWatch Logs** - Monitor execution  
✅ **Environment Variables** - Secure DB connection  

**Cost: $0.00/month** (within free tier!)

---

## 🔧 **Cron Expression Cheat Sheet:**

```
cron(5 14 * * ? *)
     │ │  │ │ │ │
     │ │  │ │ │ └─ Year (any)
     │ │  │ │ └─── Day of week (any - use ? for "no specific value")
     │ │  │ └───── Month (any)
     │ │  └─────── Day (any)
     │ └────────── Hour (14 = 2 PM UTC)
     └──────────── Minute (5)
```

**Time Zone Conversion:**
- ET (Eastern Time) = UTC - 4 (daylight saving) or UTC - 5 (standard)
- 9:05 AM ET = 14:05 UTC (summer) or 15:05 UTC (winter)
- Use `cron(5 14 * * ? *)` for now, adjust in winter

---

## ❓ **Common Issues & Fixes:**

### "Module not found" error:
- ✅ **Fix:** Make sure Layer is attached to Function

### "Connection timeout" to Supabase:
- ✅ **Fix:** Use Supabase **pooler** connection string (port 6543)

### "Task timed out after 3.00 seconds":
- ✅ **Fix:** Increase timeout to 5 minutes (we did this in Step 4.5)

---

## 🚀 **Ready to Start?**

Let's begin with **Step 1** - building the layer. Run this now:

```powershell
cd C:\Users\tiama\Desktop\Coding\nba-analytics-v2\etl\lambda
.\build_layer.ps1
```

Let me know once that completes and we'll move to the AWS Console steps!
