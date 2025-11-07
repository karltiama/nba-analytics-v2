# PowerShell script to package Lambda function for deployment
# Run this from the etl/lambda directory

Write-Host "Packaging Lambda function..." -ForegroundColor Green

# Create deployment package
if (Test-Path "function.zip") {
    Remove-Item "function.zip"
}

# Zip the handler files
Compress-Archive -Path handler.py, backfill_lambda.py -DestinationPath function.zip

Write-Host "`n[SUCCESS] Lambda function packaged!" -ForegroundColor Green
Write-Host "File: function.zip" -ForegroundColor Cyan
Write-Host "`nNext steps:" -ForegroundColor Yellow
Write-Host "  1. Go to AWS Lambda console" -ForegroundColor White
Write-Host "  2. Upload function.zip to your Lambda function" -ForegroundColor White
Write-Host "  3. Make sure your Lambda Layer with dependencies is attached" -ForegroundColor White
Write-Host "`nSee deploy.md for full deployment guide" -ForegroundColor Cyan


