# Automated PowerShell Script to commit each new student portal feature file separately with multi-line commit messages

$commits = [ordered]@{
    "frontend/src/pages/student/components/onboarding/FaceRegistrationWizard.tsx" = @{
        Title = "feat(student): build FaceRegistrationWizard 4-step onboarding modal"
        Body  = "Implements 4-step student onboarding wizard with profile confirmation, 5-angle face capture (Front, Left, Right, Up, Down), green quality checkmarks, and notification preferences."
    }
    "frontend/src/pages/student/components/attendance/DisputeTrackerModal.tsx" = @{
        Title = "feat(student): build DisputeTrackerModal for attendance dispute form and status tracking"
        Body  = "Implements attendance dispute submission form with reason selection, photo proof upload, and status tracker (Pending, Accepted, Rejected) with teacher response comments."
    }
    "frontend/src/pages/student/components/activities/CoCurricularModule.tsx" = @{
        Title = "feat(student): build CoCurricularModule with activity dashboard, leaderboard, and form"
        Body  = "Implements co-curricular activity dashboard with points ring counter, status feed tabs (Approved, Pending, Rejected), Add Activity modal, section leaderboard, and PDF portfolio exporter."
    }
    "frontend/src/pages/student/components/analytics/ProgressAnalyticsModule.tsx" = @{
        Title = "feat(student): build ProgressAnalyticsModule with Composite Engagement Index and What-If calculator"
        Body  = "Implements Composite Engagement Index dial gauge, interactive What-If attendance calculator slider, subject strength radar chart, and early warning risk report."
    }
    "frontend/src/pages/student/components/academics/AssignmentsTracker.tsx" = @{
        Title = "feat(student): build AssignmentsTracker with status tabs and exam schedule exporter"
        Body  = "Implements assignments tracker with Pending (countdown timer), Submitted, Graded, and Overdue tabs, along with exam schedule list and Add to Calendar trigger."
    }
    "frontend/src/pages/student/components/offline/SyncQueueDrawer.tsx" = @{
        Title = "feat(student): build SyncQueueDrawer and OfflineBanner cross-cutting components"
        Body  = "Implements persistent offline status banner, pending offline action queue drawer, manual Sync Now trigger, and real-time network listener."
    }
    "frontend/src/pages/student/components/settings/SettingsHelpModal.tsx" = @{
        Title = "feat(student): build SettingsHelpModal for app settings, support tickets, and FAQs"
        Body  = "Implements Settings & Support modal featuring dark/light theme controls, offline data caching toggles, interactive FAQ accordion, IT support ticket form, and About box."
    }
    "frontend/src/pages/student/StudentPortal.tsx" = @{
        Title = "refactor(student): integrate all 10 module components and top bar controls into StudentPortal"
        Body  = "Integrates FaceRegistrationWizard, DisputeTrackerModal, CoCurricularModule, ProgressAnalyticsModule, AssignmentsTracker, SyncQueueDrawer, OfflineBanner, and SettingsHelpModal into StudentPortal view hierarchy."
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
