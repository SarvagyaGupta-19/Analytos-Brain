<#
.SYNOPSIS
Sets up the Analytos Brain environment on Windows.
#>

Write-Host "Setting up Analytos Brain environment..."

# 1. Pipeline requirements
Write-Host "`n[1/3] Installing pipeline requirements..."
cd pipeline
pip install -r requirements.txt
cd ..

# 2. Server requirements
Write-Host "`n[2/3] Installing server requirements..."
cd server
pip install -r requirements.txt
cd ..

# 3. Dashboard dependencies
Write-Host "`n[3/3] Installing dashboard dependencies..."
cd dashboard
npm install
cd ..

Write-Host "`nSetup complete! You can now run the pipeline and start the servers."
Write-Host "To run the ingestion pipeline: cd pipeline; python ingest.py --seed-dir ../seed-data"
