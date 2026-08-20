# PowerShell Script to commit every modified student portal component separately with multi-line messages

$commits = [ordered]@{
    "frontend/src/api/adapters/studentAdapter.ts" = @{
        Title = "feat(api): expand StudentODRequest interface with event_date, reason, and duration"
        Body  = "Extends StudentODRequest adapter interface and schema with optional event_date, reason, and duration fields for rich OD event tracking."
    }
    "frontend/src/components/ui/GlassCard.tsx" = @{
        Title = "refactor(ui): enhance GlassCard with automatic cursor-pointer on onClick prop"
        Body  = "Implements automatic cursor-pointer styling when onClick handler is present, strengthening UI accessibility across light and dark themes."
    }
    "frontend/src/components/ui/MetricCard.tsx" = @{
        Title = "refactor(ui): update MetricCard text contrast and theme tokens for light and dark modes"
        Body  = "Replaces hardcoded dark theme text colors with responsive slate tokens (text-slate-900 dark:text-white) to ensure high contrast in all themes."
    }
    "frontend/src/pages/student/ProfilePage.tsx" = @{
        Title = "feat(student): upgrade ProfilePage with academic summary bar, device session manager, and DPDP vector export"
        Body  = "Implements comprehensive student profile page featuring CGPA/Credits summary cards, editable contact details, active device session manager with termination triggers, DPDP 2023 vector export, and vector purge danger zone modal."
    }
    "frontend/src/pages/student/components/academics/AcademicsSection.tsx" = @{
        Title = "style(student): optimize AcademicsSection theme contrast and fallback data"
        Body  = "Updates Continuous Internal Evaluation (CIE) tables, semester results, backlog ledgers, and SGPA simulator for light and dark theme text legibility."
    }
    "frontend/src/pages/student/components/academics/PerformanceSection.tsx" = @{
        Title = "feat(student): add Recharts monthly trend area chart and radar matrix to PerformanceSection"
        Body  = "Integrates semester progression area chart, performance donut weightage, radar skill matrix, and detailed subject breakdown ledger into PerformanceSection."
    }
    "frontend/src/pages/student/components/activities/CoCurricularModule.tsx" = @{
        Title = "refactor(student): enforce strict TypeScript union types in CoCurricularModule"
        Body  = "Replaces implicit 'any' type casting in activity category and event level select handlers with strict union type guards."
    }
    "frontend/src/pages/student/components/attendance/AttendanceSection.tsx" = @{
        Title = "feat(student): add Day-of-Week attendance pattern bar chart to AttendanceSection"
        Body  = "Integrates Recharts day-of-week present vs absent bar chart, subject attendance threshold bars, and R22 L/T/P breakdown into AttendanceSection."
    }
    "frontend/src/pages/student/components/exams/HallTicketSection.tsx" = @{
        Title = "style(student): optimize HallTicketSection for print and theme readability"
        Body  = "Implements official printable hall ticket layout with student barcode, QR code verification, exam schedule table, and candidate instructions."
    }
    "frontend/src/pages/student/components/finance/FeesSection.tsx" = @{
        Title = "feat(student): add fee clearance split donut chart to FeesSection"
        Body  = "Integrates Recharts payment clearance donut chart, online fee payment modal with gateway selection, and payment history ledger."
    }
    "frontend/src/pages/student/components/requests/CertificatesSection.tsx" = @{
        Title = "style(student): update CertificatesSection with responsive theme styling"
        Body  = "Updates MOOC course ledgers, NPTEL credit eligibility table, and offline certificate vault file uploader for theme contrast."
    }
    "frontend/src/pages/student/components/requests/ODRequestsSection.tsx" = @{
        Title = "feat(student): update ODRequestsSection with request form and status ledger"
        Body  = "Implements on-duty request submission form, status counts, OD request history table, and policy guidelines card."
    }
    "frontend/src/pages/student/components/support/AIAssistantSection.tsx" = @{
        Title = "style(student): optimize AIAssistantSection chat UI for light and dark themes"
        Body  = "Updates SmartClass AI conversational assistant interface with responsive theme message bubbles, quick suggestion chips, and PII masking badges."
    }
    "frontend/src/pages/student/components/support/CircularsSection.tsx" = @{
        Title = "style(student): update CircularsSection with notice search and filter tabs"
        Body  = "Updates official circulars notice board with category filter chips, search input, and modal detailed notice reader."
    }
    "frontend/src/pages/student/components/support/MentorSection.tsx" = @{
        Title = "style(student): update MentorSection with faculty advisor profile card and message box"
        Body  = "Updates assigned mentor banner, email/phone contact triggers, and direct faculty message composer with responsive theme styling."
    }
    "frontend/src/pages/student/components/widgets/BleCheckInModal.tsx" = @{
        Title = "style(student): update BleCheckInModal with theme-aware text contrast"
        Body  = "Updates edge BLE check-in modal with classroom session OTP input, Bluetooth beacon handshake status, and responsive light/dark theme styling."
    }
}

Write-Host "Starting individual multi-line file commits..." -ForegroundColor Cyan

foreach ($filePath in $commits.Keys) {
    if (Test-Path $filePath) {
        Write-Host "Processing file: $filePath" -ForegroundColor Yellow
        git add $filePath 2>$null
        $entry = $commits[$filePath]
        $title = $entry.Title
        $body = $entry.Body
        
        git commit -m "$title" -m "$body"
        Write-Host "✓ Committed $filePath" -ForegroundColor Green
    } else {
        Write-Host "Skipping missing file: $filePath" -ForegroundColor Red
    }
}

Write-Host "All specified files committed successfully!" -ForegroundColor Green
