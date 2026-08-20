# Automated PowerShell Script to commit each file separately with multi-line commit messages

$commits = [ordered]@{
    "frontend/src/api/adapters/studentAdapter.ts" = @{
        Title = "feat(api): add data adapters for student portal API response transformation"
        Body  = "Transforms raw API payloads for student profile, academic records, attendance history, exam hall tickets, fees structure, and support services into structured frontend state models."
    }
    "frontend/src/api/endpoints.ts" = @{
        Title = "feat(api): define REST API endpoint constants for student portal modules"
        Body  = "Adds endpoint path definitions for student profile, attendance logs, exam hall tickets, fee transactions, certificates, OD requests, and mentor details."
    }
    "frontend/src/components/charts/AttendanceDonut.tsx" = @{
        Title = "refactor(ui): update AttendanceDonut chart with custom styling and legend"
        Body  = "Enhances the donut chart visualization with responsive sizing, custom tooltips, dark mode glow effects, and percentage text overlay."
    }
    "frontend/src/components/charts/RadialGauge.tsx" = @{
        Title = "style(ui): adjust RadialGauge chart properties and indicator styling"
        Body  = "Refines radial progress gauge rendering for attendance thresholds and visual status indicators."
    }
    "frontend/src/components/layout/AppLayout.tsx" = @{
        Title = "refactor(layout): update AppLayout with glassmorphism backdrop and drawer state"
        Body  = "Improves responsive sidebar toggle, main content container padding, ambient background mesh support, and dark/light theme integration."
    }
    "frontend/src/components/layout/Header.tsx" = @{
        Title = "refactor(layout): enhance Header with user profile menu and theme toggle"
        Body  = "Adds user profile menu, quick notifications trigger, theme switcher integration, and responsive mobile navigation controls."
    }
    "frontend/src/components/layout/Sidebar.tsx" = @{
        Title = "refactor(layout): reorganize Sidebar navigation links and dynamic active styles"
        Body  = "Updates menu item grouping, icons, active route highlight indicators, and collapsible drawer behavior for student and admin roles."
    }
    "frontend/src/components/ui/GlassCard.tsx" = @{
        Title = "style(ui): polish GlassCard container borders and background opacity"
        Body  = "Adjusts glassmorphism card component with backdrop-blur tokens and border highlight properties."
    }
    "frontend/src/components/ui/PageHeader.tsx" = @{
        Title = "fix(ui): fix conflicting margin and border styling in PageHeader"
        Body  = "Removes redundant bottom border and margin overrides to ensure clean alignment across layout viewports."
    }
    "frontend/src/index.css" = @{
        Title = "style(css): update global design system tokens, gradients, and scrollbars"
        Body  = "Refines CSS variables for navy dark mode, ambient mesh glow layers, custom scrollbar styling, and typography utility classes."
    }
    "frontend/src/pages/student/StudentPortal.tsx" = @{
        Title = "feat(student): overhaul StudentPortal with modular navigation and BLE modal"
        Body  = "Refactors main student dashboard view to support multi-tab routing (Overview, Attendance, Academics, Exams, Finance, Requests, Support), integrated BLE proximity check-in trigger, and responsive layout reflow."
    }
    "frontend/src/pages/student/components/AcademicsSection.tsx" = @{
        Title = "refactor(student): remove monolithic AcademicsSection component"
        Body  = "Deletes legacy flat AcademicsSection in favor of modular subfolder architecture under academics/ directory."
    }
    "frontend/src/pages/student/components/AttendanceSection.tsx" = @{
        Title = "refactor(student): remove monolithic AttendanceSection component"
        Body  = "Deletes legacy flat AttendanceSection in favor of modular subfolder architecture under attendance/ directory."
    }
    "frontend/src/pages/student/components/CertificatesSection.tsx" = @{
        Title = "refactor(student): remove monolithic CertificatesSection component"
        Body  = "Deletes legacy flat CertificatesSection in favor of modular subfolder architecture under requests/ directory."
    }
    "frontend/src/pages/student/components/EligibilityBadge.tsx" = @{
        Title = "refactor(student): remove monolithic EligibilityBadge component"
        Body  = "Deletes legacy flat EligibilityBadge component in favor of attendance/ subfolder location."
    }
    "frontend/src/pages/student/components/ODRequestsSection.tsx" = @{
        Title = "refactor(student): remove monolithic ODRequestsSection component"
        Body  = "Deletes legacy flat ODRequestsSection in favor of requests/ subfolder location."
    }
    "frontend/src/pages/student/components/OverviewSection.tsx" = @{
        Title = "refactor(student): remove monolithic OverviewSection component"
        Body  = "Deletes legacy flat OverviewSection in favor of overview/ subfolder location."
    }
    "frontend/src/pages/student/components/PerformanceSection.tsx" = @{
        Title = "refactor(student): remove monolithic PerformanceSection component"
        Body  = "Deletes legacy flat PerformanceSection in favor of academics/ subfolder location."
    }
    "frontend/src/pages/student/components/index.ts" = @{
        Title = "refactor(student): update components index barrel export for modular subdirectories"
        Body  = "Re-exports section components from organized subdirectories (overview, academics, attendance, exams, finance, requests, support, widgets)."
    }
    "frontend/src/pages/student/types.ts" = @{
        Title = "feat(student): expand TypeScript interfaces for student portal data structures"
        Body  = "Adds type definitions for student profile, academic metrics, fee transactions, exam tickets, circulars, mentor records, and BLE check-in status."
    }
    "frontend/src/pages/student/components/academics/AcademicsSection.tsx" = @{
        Title = "feat(student): add modular AcademicsSection component"
        Body  = "Displays current semester courses, credit breakdown, grade achievements, and subject-wise performance breakdown."
    }
    "frontend/src/pages/student/components/academics/PerformanceSection.tsx" = @{
        Title = "feat(student): add modular PerformanceSection component"
        Body  = "Provides GPA trend visualizations, semester score distributions, and academic standing statistics."
    }
    "frontend/src/pages/student/components/attendance/AttendanceSection.tsx" = @{
        Title = "feat(student): add modular AttendanceSection component"
        Body  = "Includes interactive attendance calendar, monthly course logs, percentage metrics, and subject breakdown."
    }
    "frontend/src/pages/student/components/attendance/EligibilityBadge.tsx" = @{
        Title = "feat(student): add modular EligibilityBadge status indicator"
        Body  = "Renders color-coded status badge indicating exam eligibility based on minimum attendance threshold rules."
    }
    "frontend/src/pages/student/components/exams/HallTicketSection.tsx" = @{
        Title = "feat(student): add HallTicketSection component for exam management"
        Body  = "Renders upcoming exam timetables, venue allocations, seat numbers, and downloadable hall ticket passes."
    }
    "frontend/src/pages/student/components/finance/FeesSection.tsx" = @{
        Title = "feat(student): add FeesSection component for fee tracking and payments"
        Body  = "Displays fee breakdown, payment deadlines, transaction history, and online payment modal integration."
    }
    "frontend/src/pages/student/components/overview/OverviewSection.tsx" = @{
        Title = "feat(student): add modular OverviewSection dashboard summary"
        Body  = "Consolidates key metrics, quick attendance stats, upcoming classes timeline, and urgent notifications into a unified overview."
    }
    "frontend/src/pages/student/components/requests/CertificatesSection.tsx" = @{
        Title = "feat(student): add modular CertificatesSection for official document requests"
        Body  = "Enables students to apply for bonafide certificates, official transcripts, and track request status."
    }
    "frontend/src/pages/student/components/requests/ODRequestsSection.tsx" = @{
        Title = "feat(student): add modular ODRequestsSection for leave and duty applications"
        Body  = "Provides application forms and tracking table for On-Duty (OD) leave approvals, event participation, and medical excuses."
    }
    "frontend/src/pages/student/components/support/AIAssistantSection.tsx" = @{
        Title = "feat(student): add AIAssistantSection for automated student query resolution"
        Body  = "Integrates interactive AI assistance chatbot interface for campus FAQs, timetable queries, and academic support."
    }
    "frontend/src/pages/student/components/support/CircularsSection.tsx" = @{
        Title = "feat(student): add CircularsSection for college announcements and notices"
        Body  = "Renders searchable noticeboard feed with categories, attachment downloads, and publish dates."
    }
    "frontend/src/pages/student/components/support/MentorSection.tsx" = @{
        Title = "feat(student): add MentorSection for faculty advisor contacts"
        Body  = "Displays assigned faculty mentor details, office hours, appointment booking triggers, and direct messaging links."
    }
    "frontend/src/pages/student/components/widgets/BleCheckInModal.tsx" = @{
        Title = "feat(student): add BleCheckInModal for automated proximity attendance"
        Body  = "Implements BLE beacon scanning UI, signal verification status, and classroom attendance check-in workflow."
    }
    "package-lock.json" = @{
        Title = "build(deps): update package-lock.json lockfile"
        Body  = "Updates lockfile metadata to align with installed dependency versions."
    }
    "commit_files.ps1" = @{
        Title = "chore(git): add commit_files.ps1 automated multi-line commit script"
        Body  = "Adds PowerShell utility script to automatically iterate over all modified, deleted, and untracked files and execute individual multi-line commits for each file."
    }
}

Write-Host "Starting individual multi-line file commits..." -ForegroundColor Cyan

foreach ($filePath in $commits.Keys) {
    if (Test-Path $filePath -PathType Leaf -ErrorAction SilentlyContinue -or (git status --porcelain | Select-String -Pattern [regex]::Escape($filePath))) {
        Write-Host "Processing: $filePath" -ForegroundColor Yellow
        git add $filePath
        $entry = $commits[$filePath]
        $title = $entry.Title
        $body = $entry.Body
        
        git commit -m "$title" -m "$body"
        Write-Host "✓ Committed $filePath" -ForegroundColor Green
    }
}

# Catch any remaining modified or untracked files dynamic check
$remaining = git status -uall --porcelain
if ($remaining) {
    Write-Host "Checking remaining files..." -ForegroundColor Yellow
    foreach ($line in $remaining) {
        $status = $line.Substring(0,2).Trim()
        $file = $line.Substring(3).Trim()
        if ($file -and (Test-Path $file -PathType Leaf -ErrorAction SilentlyContinue)) {
            Write-Host "Committing remaining file: $file" -ForegroundColor Yellow
            git add $file
            $leaf = Split-Path $file -Leaf
            $t = "update: commit changes to $leaf"
            $b = "Updates $file to synchronize application state."
            git commit -m "$t" -m "$b"
            Write-Host "✓ Committed $file" -ForegroundColor Green
        }
    }
}

Write-Host "All files committed successfully!" -ForegroundColor Green