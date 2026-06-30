# SmartClass Enrollment Augmentation - Local GPU Services Launcher
# PowerShell script to start heavy GPU services natively on the Windows host

param(
    [switch]$ModelCache,
    [switch]$Enrollment,
    [switch]$Both
)

$ErrorActionPreference = "Stop"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host " SmartClass Local GPU Services Launcher" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Running these services locally ensures your pre-installed Windows packages" -ForegroundColor Gray
Write-Host "(like PyTorch with CUDA) and GPU are utilized without bloating Docker images." -ForegroundColor Gray
Write-Host ""

# Check if .env exists
if (-not (Test-Path ".env")) {
    Write-Host "⚠️  Warning: .env file not found!" -ForegroundColor Yellow
    Write-Host "   Creating from .env.example..." -ForegroundColor Yellow
    Copy-Item ".env.example" ".env"
    Write-Host "   ✓ Created .env file" -ForegroundColor Green
    Write-Host "   Please edit .env to configure API keys if needed" -ForegroundColor Yellow
    Write-Host ""
}

# Function to start a service
function Start-ServiceScript {
    param(
        [string]$Name,
        [string]$Path,
        [string]$Command
    )
    
    Write-Host "Starting $Name..." -ForegroundColor Green
    Write-Host "  Command: $Command" -ForegroundColor Gray
    Write-Host ""
    
    # Start in new PowerShell window
    Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Path'; $Command"
}

# Determine what to start
$startModelCache = $ModelCache -or $Both -or (-not $ModelCache -and -not $Enrollment -and -not $Both)
$startEnrollment = $Enrollment -or $Both

if ($startModelCache) {
    Start-ServiceScript -Name "Model Cache Server" `
                -Path $PSScriptRoot `
                -Command "python -m uvicorn models.cache_server:app --host 127.0.0.1 --port 7000 --log-level info"
    Start-Sleep -Seconds 2
}

if ($startEnrollment) {
    Start-ServiceScript -Name "Enrollment Processing" `
                -Path $PSScriptRoot `
                -Command "python enroll.py"
}

Write-Host "========================================" -ForegroundColor Cyan
Write-Host " Services Started Successfully!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

if ($startModelCache) {
    Write-Host "  • Model Cache Server is running on: http://127.0.0.1:7000" -ForegroundColor Cyan
}

if ($startEnrollment) {
    Write-Host "  • Enrollment Process is running natively." -ForegroundColor Cyan
}

Write-Host ""
Write-Host "Usage Examples:" -ForegroundColor White
Write-Host "  .\start_gpu_services.ps1              # Start Model Cache Server" -ForegroundColor Gray
Write-Host "  .\start_gpu_services.ps1 -Enrollment  # Start Enrollment Process" -ForegroundColor Gray
Write-Host "  .\start_gpu_services.ps1 -Both        # Start both Model Cache and Enrollment" -ForegroundColor Gray
Write-Host ""
