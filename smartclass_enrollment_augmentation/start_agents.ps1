# SmartClass Enrollment Augmentation - Agent Launcher
# PowerShell script to start both agents in separate windows

param(
    [switch]$FaceQuality,
    [switch]$Enrollment,
    [switch]$Both
)

$ErrorActionPreference = "Stop"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host " SmartClass Agent Launcher" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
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

# Function to start an agent
function Start-Agent {
    param(
        [string]$Name,
        [string]$Path,
        [int]$Port
    )
    
    Write-Host "Starting $Name..." -ForegroundColor Green
    Write-Host "  Path: $Path" -ForegroundColor Gray
    Write-Host "  Port: $Port" -ForegroundColor Gray
    Write-Host "  URL: http://localhost:$Port" -ForegroundColor Cyan
    Write-Host ""
    
    # Start in new PowerShell window
    Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Path'; python app.py"
}

# Determine what to start
$startFaceQuality = $FaceQuality -or $Both -or (-not $FaceQuality -and -not $Enrollment -and -not $Both)
$startEnrollment = $Enrollment -or $Both -or (-not $FaceQuality -and -not $Enrollment -and -not $Both)

if ($startFaceQuality) {
    Start-Agent -Name "Face Quality Agent" `
                -Path "$PSScriptRoot\agents\smart-attendance-face-quality-agent" `
                -Port 7860
    Start-Sleep -Seconds 2
}

if ($startEnrollment) {
    Start-Agent -Name "Student Enrollment Agent" `
                -Path "$PSScriptRoot\agents\student-enrollment-agent" `
                -Port 7860
}

Write-Host "========================================" -ForegroundColor Cyan
Write-Host " Agents Started Successfully!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Access the agents at:" -ForegroundColor White

if ($startFaceQuality) {
    Write-Host "  • Face Quality Agent: http://localhost:7860" -ForegroundColor Cyan
    Write-Host "    Health Check: http://localhost:8862/health" -ForegroundColor Gray
}

if ($startEnrollment) {
    Write-Host "  • Enrollment Agent: http://localhost:7860" -ForegroundColor Cyan
    Write-Host "    Health Check: http://localhost:8861/health" -ForegroundColor Gray
}

Write-Host ""
Write-Host "Press Ctrl+C in each window to stop the agents" -ForegroundColor Yellow
Write-Host ""

# Usage examples
Write-Host "Usage Examples:" -ForegroundColor White
Write-Host "  .\start_agents.ps1              # Start both agents" -ForegroundColor Gray
Write-Host "  .\start_agents.ps1 -FaceQuality # Start Face Quality Agent only" -ForegroundColor Gray
Write-Host "  .\start_agents.ps1 -Enrollment  # Start Enrollment Agent only" -ForegroundColor Gray
Write-Host "  .\start_agents.ps1 -Both        # Start both agents" -ForegroundColor Gray
Write-Host ""
