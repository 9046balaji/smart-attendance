$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

Write-Host "Creating CSV in root..."
$csvPath = "students_test.csv"
"student_id,name,roll_number,branch,year,section,photo_path" | Out-File -FilePath $csvPath -Encoding utf8

$photos = Get-ChildItem -Path "photos" -Include "*.png", "*.jpg", "*.jpeg" -Recurse
$i = 1
foreach ($photo in $photos) {
    # Make relative path using regex or replace
    $relPath = $photo.FullName.Substring((Get-Location).Path.Length + 1).Replace('\', '/')
    # Extract section from folder if possible, default to A
    $section = "A"
    if ($relPath -match "sec-([a-zA-Z0-9]+)") {
        $section = $matches[1].ToUpper()
    }
    $line = "S$( '{0:D3}' -f $i ),Test Student $i,R$( '{0:D3}' -f $i ),CSE,2026,$section,$relPath"
    $line | Out-File -FilePath $csvPath -Append -Encoding utf8
    $i++
}
Write-Host "CSV created. Total students: $( $i - 1 )"

Write-Host "Starting lightweight stateful services (hub-db)..."
docker compose -f docker-compose.hybrid.yml up -d hub-db

Write-Host "Waiting 15 seconds for DB to initialize and be healthy..."
Start-Sleep -Seconds 15

Write-Host "Creating output directories..."
New-Item -ItemType Directory -Force -Path "faiss_bundle_local" | Out-Null
New-Item -ItemType Directory -Force -Path "variants_output_local" | Out-Null

Write-Host "Running Native Enrollment E2E batch (with Local GPU via Conda)..."
$env:DATABASE_URL="postgresql://eap_admin:admin123@localhost:5432/eap_hub"
# Ensure we don't block on prompts and push logs
conda run -n attendance python enroll.py --input students_test.csv --output faiss_bundle_local/ --gpu

if ($LASTEXITCODE -ne 0) {
    Write-Host "Native Enrollment failed with exit code $LASTEXITCODE" -ForegroundColor Red
} else {
    Write-Host "Native Enrollment succeeded!" -ForegroundColor Green
}

Write-Host "Tearing down hybrid stack..."
docker compose -f docker-compose.hybrid.yml down

Write-Host "E2E Test Script Complete!"
