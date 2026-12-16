# 3-Minute Mentor Review Demonstration Script for crs-proxyguard (PowerShell)
$ErrorActionPreference = "Stop"

Write-Host "=== 1. Validate OSS-CRS Manifest (oss-crs/crs.yaml) ===" -ForegroundColor Cyan
python -m crs validate-crs-yaml

Write-Host "`n=== 2. Run Automated Test Suite (pytest) ===" -ForegroundColor Cyan
python -m pytest -v

Write-Host "`n=== 3. Generate Deterministic HTTP/2 + HPACK Corpus (seed=42) ===" -ForegroundColor Cyan
python -m crs generate --seed 42 --output-dir reports/demo-corpus

Write-Host "`n=== 4. Check Local Isolated NGINX Docker Target ===" -ForegroundColor Cyan
python -m crs check-target --config configs/default.yaml
if ($LASTEXITCODE -eq 0) {
    Write-Host "Docker is available. Running live local NGINX campaign..." -ForegroundColor Green
    python -m crs run --config configs/default.yaml
} else {
    Write-Host "Docker daemon is not running; skipping live NGINX container run." -ForegroundColor Yellow
    Write-Host "Saved Phase 4 RFC 9113 fixture evidence is available under reports/." -ForegroundColor Yellow
}

Write-Host "`n=== 5. Start Read-Only Demo Viewer (Optional) ===" -ForegroundColor Cyan
Write-Host "Run: python -m crs demo-server --host 127.0.0.1 --port 8000"
