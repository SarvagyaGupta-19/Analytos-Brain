<#
.SYNOPSIS
Runs the end-to-end demo for Analytos Brain.
#>

Write-Host "Starting Analytos Brain Demo..." -ForegroundColor Cyan

Write-Host "`n[1/4] Running Ingestion Pipeline..." -ForegroundColor Yellow
cd pipeline
python ingest.py --seed-dir ../seed-data --auto-merge
cd ..

Write-Host "`n[2/4] Testing Content Agent..." -ForegroundColor Yellow
cd agents
python content_agent.py "inventory management"
cd ..

Write-Host "`n[3/4] Testing GTM Agent..." -ForegroundColor Yellow
cd agents
python gtm_agent.py "Stockly"
cd ..

Write-Host "`nDemo complete! Check the 'agents/output' directory for the generated content." -ForegroundColor Green
