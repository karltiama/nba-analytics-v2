# PowerShell script to build Lambda Layer locally
# This creates a zip file with all Python dependencies

Write-Host "`n========================================" -ForegroundColor Cyan
Write-Host "Building Lambda Layer for Dependencies" -ForegroundColor Cyan
Write-Host "========================================`n" -ForegroundColor Cyan

# Clean up old builds
if (Test-Path "layer") {
    Write-Host "Cleaning old layer directory..." -ForegroundColor Yellow
    Remove-Item -Recurse -Force "layer"
}

if (Test-Path "nba-deps-layer.zip") {
    Write-Host "Removing old layer zip..." -ForegroundColor Yellow
    Remove-Item "nba-deps-layer.zip"
}

# Create layer structure
Write-Host "Creating layer directory structure..." -ForegroundColor Green
New-Item -ItemType Directory -Path "layer/python" -Force | Out-Null

# Install dependencies
Write-Host "`nInstalling dependencies (this may take 2-3 minutes)..." -ForegroundColor Green
pip install `
  nba_api `
  pandas `
  sqlalchemy `
  psycopg2-binary `
  tenacity `
  python-dateutil `
  -t layer/python `
  --upgrade `
  --no-user `
  --quiet

if ($LASTEXITCODE -ne 0) {
    Write-Host "`n[ERROR] Failed to install dependencies!" -ForegroundColor Red
    exit 1
}

# Create zip file
Write-Host "`nCreating zip file..." -ForegroundColor Green
Set-Location layer
Compress-Archive -Path python -DestinationPath ../nba-deps-layer.zip -Force
Set-Location ..

# Check file size
$fileSize = (Get-Item "nba-deps-layer.zip").Length / 1MB
Write-Host "`n[SUCCESS] Layer created!" -ForegroundColor Green
Write-Host "File: nba-deps-layer.zip" -ForegroundColor Cyan
Write-Host "Size: $([math]::Round($fileSize, 2)) MB" -ForegroundColor Cyan

if ($fileSize -gt 50) {
    Write-Host "`n[WARNING] Layer is larger than 50MB!" -ForegroundColor Yellow
    Write-Host "You may need to upload to S3 first, then create layer from S3" -ForegroundColor Yellow
}

Write-Host "`nNext: Upload this file to AWS Lambda Layers" -ForegroundColor White
Write-Host "See deploy.md for detailed instructions`n" -ForegroundColor White

