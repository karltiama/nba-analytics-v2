# Lambda Files - Simple Explanation

## 🎯 **Quick Summary**

You have **5 files** for AWS Lambda deployment. Here's what each one does:

---

## 1. **`handler.py`** (15 lines)
**What AWS calls when Lambda runs**

```python
def lambda_handler(event, context):
    # This is the "main" function for AWS
    # AWS triggers THIS, which then calls your ETL code
    
    result = backfill_yesterday()  # Does the actual work
    return {'statusCode': 200, 'body': ...}
```

**Purpose:** AWS Lambda entry point  
**When used:** Every time Lambda executes  
**You edit this?** Rarely (it's just a wrapper)

---

## 2. **`backfill_lambda.py`** (250 lines)
**Your actual ETL code that runs in AWS**

```python
def backfill_yesterday():
    # 1. Get yesterday's date
    # 2. Fetch games from NBA Live API
    # 3. Get box scores
    # 4. Process & normalize data
    # 5. UPSERT to Supabase
    # 6. Compute rolling stats
    # 7. Update team context
```

**Purpose:** The real work (same logic as your local scripts)  
**When used:** Called by `handler.py`  
**You edit this?** Yes, if you want to change ETL logic

**Key difference from local scripts:**
- ✅ Self-contained (no imports from other files)
- ✅ Uses Live API only (for yesterday's games)
- ✅ Optimized for Lambda timeout limits

---

## 3. **`requirements.txt`** (6 lines)
**List of Python packages Lambda needs**

```
nba_api>=1.4.1
pandas>=2.0.0
sqlalchemy>=2.0.0
psycopg2-binary>=2.9.0
tenacity>=8.2.0
python-dateutil>=2.8.0
```

**Purpose:** Tells pip what to install  
**When used:** When building the Lambda Layer  
**You edit this?** Only if you need more packages

---

## 4. **`build_layer.ps1`** (PowerShell Script)
**Builds the dependencies package locally**

```powershell
# 1. Creates layer/python/ folder
# 2. Runs: pip install [packages] -t layer/python
# 3. Zips it: nba-deps-layer.zip
```

**Purpose:** Automates dependency packaging  
**When used:** Once before deploying (or when updating packages)  
**You edit this?** No (unless you change requirements)

**Output:** `nba-deps-layer.zip` (~50 MB) - upload this to AWS

---

## 5. **`package.ps1`** (PowerShell Script)
**Zips your function code**

```powershell
# Zips handler.py + backfill_lambda.py
# Creates: function.zip (~10 KB)
```

**Purpose:** Packages your code for AWS upload  
**When used:** After editing handler.py or backfill_lambda.py  
**You edit this?** No

**Output:** `function.zip` (small, ~10 KB) - upload this to Lambda

---

## 📚 **Documentation Files:**

### **`SETUP_GUIDE.md`** (This file you're reading)
Complete step-by-step instructions for AWS Console

### **`deploy.md`**
Detailed deployment reference with troubleshooting

### **`README.md`**
Quick reference and overview

---

## 🎬 **The Deployment Process (High Level):**

```
Step 1: Run build_layer.ps1 → Creates nba-deps-layer.zip
          ↓
Step 2: Upload to S3 (because >50MB)
          ↓
Step 3: Create Lambda Layer from S3
          ↓
Step 4: Run package.ps1 → Creates function.zip
          ↓
Step 5: Create Lambda Function
          ↓
Step 6: Upload function.zip to Lambda
          ↓
Step 7: Attach the Layer to Function
          ↓
Step 8: Set PG_URL environment variable
          ↓
Step 9: Create EventBridge cron trigger
          ↓
Done! Lambda runs daily at 9:05 AM ET
```

---

## 🔄 **How Data Flows:**

### **In AWS (Automated Daily):**

```
9:05 AM ET every day
    ↓
EventBridge triggers Lambda
    ↓
handler.py → backfill_lambda.py
    ↓
Fetches NBA games (Live API)
    ↓
Processes data (pandas, normalize)
    ↓
Saves to Supabase (SQLAlchemy)
    ↓
Returns success/failure
    ↓
CloudWatch logs everything
```

### **Locally (Manual When Needed):**

```
You run: python etl/backfill_season.py
    ↓
Fetches ENTIRE season (LeagueGameLog)
    ↓
Processes ALL games
    ↓
Saves to Supabase
    ↓
Use for: Initial backfill or catching up
```

---

## 🤔 **Why Two Approaches?**

| Use Case | Tool | Frequency |
|----------|------|-----------|
| **Initial setup** | `backfill_season.py` (local) | Once |
| **Daily updates** | Lambda (automated) | Daily |
| **Catch up** | `backfill_season.py` (local) | As needed |
| **Full refresh** | `backfill_season.py` (local) | Weekly/Monthly |

---

## ✅ **You're Ready When:**

- [x] `nba-deps-layer.zip` exists in `etl/lambda/` ✅ (Done!)
- [ ] You've uploaded it to S3
- [ ] You've created Lambda Layer in AWS
- [ ] You've packaged function code (`function.zip`)
- [ ] You've created Lambda Function in AWS
- [ ] You've set up EventBridge cron

**Next:** Follow `SETUP_GUIDE.md` step-by-step to deploy to AWS!

---

## 📞 **Need Help?**

- Stuck on AWS Console? → Check `SETUP_GUIDE.md`
- Technical details? → Check `deploy.md`
- Quick reference? → Check `README.md`


