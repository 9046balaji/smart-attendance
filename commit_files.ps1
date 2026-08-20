# Automated PowerShell Script to commit each file separately with multi-line commit messages

$commits = [ordered]@{
    "frontend/tailwind.config.ts" = @{
        Title = "style(config): add darkMode class mode and deep space dark theme tokens"
        Body  = "Configures Tailwind darkMode class mode, adds background and color tokens (#0A0E1A, #6C63FF, #00D4FF, #FF6B6B, #00E896), and keyframe animation utilities."
    }
    "frontend/src/index.css" = @{
        Title = "style(css): import Inter & JetBrains Mono fonts and add light/dark theme variables"
        Body  = "Configures font imports, custom scrollbar styling, risk border pulse animations, and theme background rules for light (#f8fafc) and dark (#070a14) modes."
    }
    "frontend/src/store/uiStore.ts" = @{
        Title = "feat(store): add theme mode state management (dark vs light) to uiStore"
        Body  = "Adds theme state persistence (dark/light) to Zustand UI store with toggleTheme and setTheme helper actions updating document DOM class list."
    }
    "frontend/src/components/ui/Button.tsx" = @{
        Title = "refactor(ui): update Button component with hover shimmer and box-shadow glow"
        Body  = "Adds gradient hover shimmer, custom box-shadow glow (0 0 20px rgba(108,99,255,0.5)), deep space theme variants, and explicit cursor-pointer styling."
    }
    "frontend/src/components/ui/GlassCard.tsx" = @{
        Title = "refactor(ui): update GlassCard component with responsive dark and light theme borders"
        Body  = "Improves GlassCard container styling with 16px border-radius, backdrop-blur-xl (20px), responsive light and dark border highlights, and attendance risk pulse indicator."
    }
    "frontend/src/components/ui/Badge.tsx" = @{
        Title = "feat(ui): add face-verified teal badge and attendance risk threshold indicators"
        Body  = "Renders color-coded status badges including teal Face Verified ✓ indicator, risk levels (High, Medium, Safe), and icon integration."
    }
    "frontend/src/components/ui/Modal.tsx" = @{
        Title = "refactor(ui): update Modal component with 24px border radius and frosted backdrop"
        Body  = "Adjusts Modal container with 24px border-radius (rounded-3xl), backdrop-blur-2xl, spring entry animations, and keyboard ESC closure listener."
    }
    "frontend/src/components/ui/DataTable.tsx" = @{
        Title = "refactor(ui): update DataTable component to support light and dark theme modes"
        Body  = "Enhances DataTable to dynamically adjust header background, row hover states, empty state messages, and pagination controls for light and dark themes."
    }
    "frontend/src/components/features/AttendanceRow.tsx" = @{
        Title = "feat(features): add AttendanceRow component for filterable history tables"
        Body  = "Renders formatted table rows with subject details, timestamps, location tags, status pills, and teal Face Verified badge."
    }
    "frontend/src/components/features/FaceScanButton.tsx" = @{
        Title = "feat(features): add FaceScanButton component with pulsing ring and live AI camera scanner modal"
        Body  = "Provides CTA button for face recognition login with pulsing ring animation, camera trigger, and simulated AdaFace 512-D vector match scan overlay."
    }
    "frontend/src/components/features/ScheduleItem.tsx" = @{
        Title = "feat(features): add ScheduleItem component for vertical timeline stepper"
        Body  = "Displays today's class schedule items with vertical stepper connector line, active class left-border highlight, and live status pulse."
    }
    "frontend/src/components/charts/HeatmapCalendar.tsx" = @{
        Title = "feat(charts): add HeatmapCalendar component for 3-month attendance activity matrix"
        Body  = "Generates GitHub-style 90-day attendance heatmap calendar with color intensity squares, status breakdown legend, and semester consistency stats."
    }
    "frontend/src/components/charts/SubjectBars.tsx" = @{
        Title = "feat(charts): add SubjectBars component for horizontal risk-coded attendance progress"
        Body  = "Renders horizontal subject attendance bars with 75% minimum threshold marker line, risk badges (Safe ≥75%, Warning 65-74%, At Risk <65%), and animated fills."
    }
    "frontend/src/hooks/useSchedule.ts" = @{
        Title = "feat(hooks): add useSchedule hook for student class timetable queries"
        Body  = "Fetches today's student class schedule with automatic fallback to structured mock data for offline and development environments."
    }
    "frontend/src/services/api.ts" = @{
        Title = "feat(services): add services/api.ts module re-exporting axios instance and helpers"
        Body  = "Re-exports centralized axios client, token management functions, download, and upload helpers."
    }
    "frontend/src/services/auth.ts" = @{
        Title = "feat(services): add services/auth.ts helper module for authentication state"
        Body  = "Provides authorization helper functions for token retrieval, session checks, and user authentication management."
    }
    "frontend/src/pages/auth/Login.tsx" = @{
        Title = "feat(auth): overhaul Login page with split layout, AI camera visual, and FaceScanButton CTA"
        Body  = "Redesigns login page with left-side animated AI face scanner graphic, right-side auth form, FaceScanButton integration, and deep space glass theme."
    }
    "frontend/src/pages/student/DashboardPage.tsx" = @{
        Title = "feat(student): build DashboardPage with greeting banner, count-up stats, heatmap, and schedule"
        Body  = "Implements main dashboard landing page featuring Good Morning greeting banner, animated count-up stat cards, 3-month heatmap, timeline schedule stepper, and subject risk bars."
    }
    "frontend/src/pages/student/HistoryPage.tsx" = @{
        Title = "feat(student): build HistoryPage with summary donut chart, filterable table, and XLSX export"
        Body  = "Implements Attendance History view with header donut summary chart, multi-criteria filtering, search inputs, pagination, and Excel/CSV export."
    }
    "frontend/src/pages/student/ProfilePage.tsx" = @{
        Title = "feat(student): build ProfilePage with student hero card, face embedding registration, and danger zone"
        Body  = "Renders student profile hero card, registered face embeddings counter, contact update form, security sessions list, and DPDP Act face vector purge danger zone."
    }
    "frontend/src/pages/student/NotificationsPage.tsx" = @{
        Title = "feat(student): build NotificationsPage with timeline alerts, filter chips, and mark read controls"
        Body  = "Displays timeline notification feed categorized into Warnings, System, and Classes, with read/unread indicators and mark-all-read functionality."
    }
    "frontend/src/pages/student/components/overview/OverviewSection.tsx" = @{
        Title = "refactor(student): update OverviewSection with deep space glass cards and count-up stats"
        Body  = "Refactors OverviewSection component with student hero card, key attendance indicators, 3-month heatmap, and timeline schedule stepper."
    }
    "frontend/src/pages/student/components/attendance/AttendanceSection.tsx" = @{
        Title = "refactor(student): update AttendanceSection with daily session log table and LTP breakdown"
        Body  = "Refactors AttendanceSection component with daily session logs, filter inputs, subject performance bars, and R22 L/T/P split breakdown."
    }
    "frontend/src/pages/student/StudentPortal.tsx" = @{
        Title = "refactor(student): overhaul StudentPortal with collapsible sidebar menu, top bar controls, and Light Mode toggle"
        Body  = "Updates main StudentPortal container with toggleable collapsible sidebar navigation, top bar menu controls, Sun/Moon light mode toggle, and smooth section switching."
    }
    "frontend/src/pages/student/index.ts" = @{
        Title = "refactor(student): re-export student page views in index.ts"
        Body  = "Exports StudentPortal, DashboardPage, HistoryPage, ProfilePage, and NotificationsPage from the student pages barrel module."
    }
    "studenportelfeatures..md" = @{
        Title = "docs(spec): add complete Student Portal feature specification document"
        Body  = "Documents complete 33-screen feature specification for Student Portal across 10 modules including Auth, Dashboard, Attendance, Academics, Co-curricular, Analytics, Notifications, Profile, Offline Mode, and Settings."
    }
    "commit_files.ps1" = @{
        Title = "chore(git): update commit_files.ps1 script for individual multi-line commits"
        Body  = "Updates PowerShell utility script to execute individual multi-line commits for all modified and new student portal files."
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
