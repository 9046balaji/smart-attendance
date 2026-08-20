# Student Portal — Complete Feature Specification

Based on your problem statement, the student portal has one core job: **give every student a clear, honest picture of where they stand** — attendance, academics, activities, and risk — so they can take ownership before it's too late. Here's every screen, feature, and sub-feature in detail.

---

## 1. 🔐 Authentication & Onboarding

### Screen 1.1 — Login
- Email / Roll Number + Password login
- **Face Recognition Login** — camera opens, detects face, authenticates automatically
- "Remember this device" toggle (saves session for 30 days on trusted devices)
- Offline login fallback — if no internet, authenticate using locally cached credentials + face embedding stored on edge device
- Forgot password → OTP to registered email/phone
- First-time login flag → redirects to onboarding flow

### Screen 1.2 — First-Time Onboarding Wizard
Step 1 — **Profile Setup**: Confirm name, roll number, semester, branch, section, email, phone number. Upload profile photo.

Step 2 — **Face Registration**: Camera opens, student captures 5 face angles (front, left, right, up, down). Each capture shows a green checkmark when quality is acceptable. Shows a progress bar (1/5, 2/5...). Face embeddings stored locally on edge device + synced to server.

Step 3 — **Notification Preferences**: Toggle alerts for low attendance, upcoming assessments, assignment due dates, achievement approvals.

Step 4 — **Done Screen**: Summary of setup + "Go to Dashboard" CTA.

---

## 2. 🏠 Dashboard (Home)

The single most important screen. Everything relevant at a glance, no navigation needed for daily use.

### Section 2.1 — Greeting & Status Bar
- Personalized greeting with first name and time of day ("Good morning, Balaji")
- Current date, day, semester label
- Sync status chip: "Synced 2 mins ago" or "Offline — 3 records pending sync" (with a sync icon that animates when syncing)
- Network status indicator (online/offline badge, changes color in real time)

### Section 2.2 — Quick Stats Row (4 cards)
Each card shows a number with a trend arrow (↑↓) comparing to last week:

**Card 1 — Overall Attendance %**
- Circular progress ring (green/yellow/red depending on threshold)
- Shows: current % vs required % (e.g., 71% / 75%)
- If below threshold: card border pulses red, tooltip says "You need to attend X more classes"

**Card 2 — Today's Classes**
- How many classes today, how many attended so far
- Live indicator if a class is currently in session

**Card 3 — Pending Assignments**
- Count of assignments not yet submitted
- Nearest due date shown below

**Card 4 — Co-curricular Points**
- Total points earned this semester
- Rank within section (e.g., "#3 in your section")

### Section 2.3 — Today's Schedule (Timeline)
- Vertical timeline of today's classes in order (Period 1 → Period 6)
- Each item: subject name, teacher name, room number, time slot
- Status per period:
  - ✅ Present (green, face-verified badge if face recognition confirmed)
  - ❌ Absent (red)
  - 🕐 Upcoming (grey, with countdown "in 45 mins")
  - 🔄 Ongoing (glowing border, "Class in progress")
- If a class was cancelled: strikethrough with "Cancelled" chip
- Tap any period → mini detail card slides up (teacher contact, any notes left by teacher)

### Section 2.4 — Attendance Health Bar
- Subject-wise horizontal bars showing attendance % per subject
- Color coded: ≥75% green, 65–74% yellow, <65% red
- Each bar: subject name, attended/total classes, percentage
- "At Risk" badge on subjects below 75%
- Tap a subject → goes to Attendance Detail screen for that subject

### Section 2.5 — Upcoming Deadlines Widget
- Next 3 upcoming events in a card: assignment due, test date, activity deadline
- Each item: title, subject, due date, days remaining chip ("2 days left" in orange, "Today" in red)
- "View All" → goes to Academic Calendar screen

### Section 2.6 — Recent Activity Feed
- Last 5 events logged: "Attendance marked for DBMS," "Assignment 2 submitted," "Activity approved by HOD"
- Timestamp for each
- Each item is tappable → goes to the relevant detail screen

### Section 2.7 — Early Warning Banner (conditional)
- Appears only when student has a risk flag
- Full-width banner in amber/red: "⚠️ Your attendance in 2 subjects is below 75%. Action needed."
- CTA button: "See Details" → goes to Risk Report screen
- Dismissible but reappears on next login if flag still active

---

## 3. 📅 Attendance Module

### Screen 3.1 — Attendance Overview
- Semester-level summary: total classes held, attended, absent, attendance %
- Donut chart: Present vs Absent vs Late
- Month-wise bar chart: attendance trend over the semester (January through current month)
- Condonation status: "You are eligible to apply for condonation in 1 subject" (if institution has this rule)

### Screen 3.2 — Subject-wise Attendance
- List of all enrolled subjects with:
  - Subject name and code
  - Teacher name
  - Classes held / classes attended
  - Attendance % with colored pill (green/yellow/red)
  - Required classes to reach 75% (if below): "Attend next 8 consecutive classes to reach 75%"
  - Predicted end-of-semester % based on current trend
- Tap a subject → goes to Screen 3.3

### Screen 3.3 — Subject Attendance Detail
- Full attendance log for that subject (date, period, status, verification method)
- Calendar heatmap view: month grid, each date colored by attendance status
- List view toggle: date-wise log with ✅ / ❌ / ⏰ icons
- Verification method badge: "Face ✓" or "Manual" or "Proxy Flagged ⚠️"
- Ability to **raise a dispute**: if a class shows Absent but student was present, tap "Raise Dispute" → form with reason + optional photo proof → submitted to teacher for review

### Screen 3.4 — Attendance Calendar (Full Calendar View)
- Full monthly calendar view
- Each date: colored dot(s) representing that day's attendance health
- Tap a date → shows all classes for that day with individual statuses
- Toggle between month view and week view
- Show holidays, exam dates, and events from academic calendar in the same view

### Screen 3.5 — Dispute Tracker
- List of all disputes raised with current status:
  - Pending (sent to teacher, awaiting response)
  - Resolved — Accepted (attendance corrected)
  - Resolved — Rejected (with teacher's reason)
- Each dispute: subject, date, reason submitted, status pill, teacher's response
- Cannot raise another dispute for the same class if one is already pending

---

## 4. 📝 Academic & Assessment Module

### Screen 4.1 — Academic Overview
- GPA / CGPA display (if institution uses grade system)
- Semester-wise marks summary (current and past semesters)
- Bar chart: marks per subject comparison
- Performance trend: "Your average improved by 4% vs last semester"

### Screen 4.2 — Subjects & Marks
- List of current semester subjects
- Each subject card:
  - Subject name, code, credits
  - Internal marks: Component 1, Component 2, Component 3 (whatever the institution uses — tests, assignments, quizzes)
  - Maximum marks vs obtained marks for each component
  - Total internal / maximum internal
  - Grade prediction based on current internals (if institution provides externals weightage)
- Tap subject → Screen 4.3

### Screen 4.3 — Subject Academic Detail
- Full breakdown of all assessment components for that subject:

**Continuous Assessments (CAs/Tests):**
- Test name, date, marks obtained, max marks, class average
- Comparison bar: your score vs class average vs topper score (anonymized)
- "Above average" / "Below average" pill

**Assignments:**
- Assignment name, given date, due date, submission status
- Marks awarded (if graded) or "Awaiting evaluation"
- Late submission flag if applicable
- Tap → view assignment details/feedback from teacher

**Quizzes:**
- Same structure as assignments

**Lab Externals / Practicals:**
- Record of practical sessions, marks awarded per experiment

### Screen 4.4 — Assignments
- All assignments across all subjects in one view
- Tabs: Pending | Submitted | Graded | Overdue
- Each card: subject, assignment title, given date, due date, status
- **Pending**: shows a countdown timer, "Due in 2 days"
- **Overdue**: red badge, "Overdue by 3 days" (cannot submit anymore — view only)
- **Graded**: shows marks + teacher feedback text
- Filter by subject, sort by due date or subject

### Screen 4.5 — Tests & Exam Schedule
- Upcoming tests/exams in a card list sorted by date
- Each: subject, test name, date, time, venue, syllabus topics covered
- "Add to Calendar" option (exports to device calendar)
- Past tests: date, marks obtained, status (Pass/Fail if applicable)
- Semester exam schedule when released: full exam timetable with hall ticket link

---

## 5. 🎯 Co-Curricular Activity Module

### Screen 5.1 — Activity Dashboard
- Total points accumulated this semester with a progress ring
- Points required for activity credit (if institution has minimum requirement)
- Categories breakdown (pie chart): Technical | Cultural | Sports | Social Service | Others
- Recent approved activities (last 3)
- "Add New Activity" floating button

### Screen 5.2 — My Activities
- All activities logged by the student, in three tabs:

**Tab — Approved**: Activities verified and approved by teacher/admin
- Activity name, category, date, points awarded, approved by (teacher name)
- Certificate download button if uploaded by teacher

**Tab — Pending**: Submitted, awaiting approval
- Submitted date, what proof was attached, status "Awaiting teacher review"

**Tab — Rejected**: Rejected with reason
- Teacher's rejection reason shown
- "Resubmit" option if student has additional proof

### Screen 5.3 — Add New Activity
- Form with fields:
  - Activity Name (text)
  - Category (dropdown: Technical / Cultural / Sports / Social Service / NSS / NCC / Others)
  - Event Name / Organizer
  - Date of participation
  - Level: College / District / State / National / International
  - Achievement: Participant / Winner / Runner-up / Organizer / Volunteer
  - Description (text area)
  - Proof upload: certificate image, photo, or document (supports JPG, PNG, PDF)
- Preview before submit
- Submit → goes to Pending tab

### Screen 5.4 — Activity Leaderboard
- Points leaderboard within student's section/department (anonymized ranks except student's own)
- Student's own rank highlighted
- Filter by category (top students in Technical, Cultural, etc.)
- This motivates healthy competition

### Screen 5.5 — Achievements & Certificates
- Gallery of all approved certificates/achievements
- Each certificate: event name, date, achievement level, download/share button
- Exportable as a PDF portfolio ("Download My Activity Portfolio")

---

## 6. 📊 Progress & Analytics Module

### Screen 6.1 — My Progress Report
- Holistic student score card combining:
  - Attendance score (weight: e.g., 30%)
  - Academic score (weight: 50%)
  - Activity score (weight: 20%)
- Overall Engagement Index (composite score, shown as a dial/gauge 0–100)
- Compared to section average (your score: 72 | section avg: 65)
- Trend line: month-by-month engagement index over the semester

### Screen 6.2 — Attendance Trend
- Line graph: weekly attendance % over the semester
- Highlight weeks where attendance dropped significantly
- Projected attendance at end of semester based on current trend
- "What-if" calculator: "If I attend all remaining X classes, my attendance will be Y%"

### Screen 6.3 — Academic Trend
- Bar chart: marks per test over time for each subject
- Shows if student is improving or declining
- Subject-wise performance radar chart (spider chart) — shows strength and weakness areas

### Screen 6.4 — Comparative Analytics
- Section-level anonymized comparison:
  - Where does the student rank in attendance within the section
  - Where does the student rank academically
  - Activity points rank
- No other student's name visible — only "You are in Top 30% of your section"

### Screen 6.5 — Risk Report (Early Warning)
- Only shown when system flags the student
- Risk level: Low / Medium / High (color coded green/amber/red)
- Which factors triggered the risk: low attendance in Subject X, declining marks in Subject Y, no activities submitted
- Recommended actions listed:
  - "Attend next 5 classes of DBMS to move out of risk zone"
  - "Submit pending Assignment 3 in CN before deadline"
  - "Log at least 1 co-curricular activity this month"
- Option to message teacher directly from this screen for guidance
- Risk history: when was student previously flagged, when resolved

---

## 7. 🔔 Notifications & Alerts

### Screen 7.1 — Notification Center
- All notifications in a unified feed, sorted by latest
- **Categories with filter chips:**
  - 🔴 Attendance Alerts (absent, low attendance warning)
  - 📋 Assessment (marks released, test scheduled, assignment posted)
  - 🏆 Activities (approved, rejected, new event announced)
  - ⚠️ Risk Alerts (early warning flags from system)
  - 📢 Announcements (from teacher/admin — general notices)
  - 🔄 Sync (offline data synced, disputes resolved)

- Each notification: icon, title, message preview, time ago
- Unread: bold + colored left border
- Tap → goes to the relevant screen
- Swipe left → mark as read / delete
- "Mark All as Read" button at top
- Badge count on bell icon in all screens

### Screen 7.2 — Notification Settings
- Toggle per category: on/off
- Push notification preference
- Email digest: daily/weekly/never
- "Quiet Hours" setting: no notifications between X PM and Y AM

---

## 8. 👤 Profile Module

### Screen 8.1 — My Profile
- Profile photo (tap to change — camera or gallery)
- Personal info: name, roll number, branch, section, semester, batch
- Contact info: email, phone (editable)
- Parent/Guardian contact (editable — used for emergency alerts)
- Academic info: regulation, program, college name

### Screen 8.2 — Face Registration Management
- Current face registration status: "3 photos registered ✓"
- Quality score of each registered angle
- Option to re-register face (useful if appearance changed significantly — beard, glasses, etc.)
- Re-registration requires teacher/admin approval before the old data is replaced
- History: when was face last registered/updated

### Screen 8.3 — Academic Record Summary
- Downloadable semester-wise academic record
- Current semester: all subjects, credits, internal marks
- Past semesters: grades/marks if available in system
- CGPA / GPA trend

### Screen 8.4 — My Documents
- Hall ticket download (when exam season active)
- Bonafide certificate request (generates request to admin)
- Activity portfolio PDF export
- Attendance report PDF (downloadable for a date range — useful for scholarship, visa applications)

### Screen 8.5 — Security & Account
- Change password
- Active device sessions (see logged-in devices, revoke access)
- Biometric/Face lock for app itself
- Delete account / deactivate request (goes to admin)

---

## 9. 📡 Offline Mode Behavior (Cross-cutting, all screens)

This is critical given the problem statement. Every screen needs to handle offline gracefully:

- **Offline banner**: persistent top banner "You are offline. Viewing cached data."
- **Attendance**: Today's schedule loads from local cache. If a class period is being marked, it writes to local SQLite/IndexedDB queue and shows "Pending sync" badge.
- **Assessments**: Marks and assignment info loaded from last cached fetch.
- **Activity submission**: Form can be filled and submitted offline — stored locally and synced when connection restores.
- **Disputes**: Cannot be submitted offline (requires real-time server validation) — disabled with tooltip explaining why.
- **Sync Queue Screen** (accessible from dashboard sync chip):
  - Shows all pending offline actions: "3 attendance records waiting to sync," "1 activity submission queued"
  - Auto-syncs when internet detected
  - Manual "Sync Now" button
  - Sync history: last successful sync timestamp

---

## 10. ⚙️ Settings & Help

### Screen 10.1 — App Settings
- Theme: Dark / Light / System default
- Language: English / Regional (if supported)
- Font size: Normal / Large
- Data usage: "Download data for offline use" toggle (pre-caches next week's schedule, marks, etc.)
- Clear cache

### Screen 10.2 — Help & Support
- FAQ accordion (most common student questions)
- "Contact Teacher" — quick message to class advisor
- "Raise a Support Ticket" — for technical issues (wrong marks, face not recognized, etc.)
- App version, last sync time, device ID (for support reference)

### Screen 10.3 — About
- Platform name, version
- Institution name and logo
- Privacy policy, terms of use
- Data deletion request

---

## Summary — Screen & Feature Count

| Module | Screens | Key Features |
|---|---|---|
| Auth & Onboarding | 2 | Face login, offline auth, face registration wizard |
| Dashboard | 1 (7 sections) | Today's schedule, stats, risk banner, deadlines |
| Attendance | 5 | Subject-wise, calendar, disputes, heatmap |
| Academic | 5 | Marks, assignments, tests, detailed subject view |
| Co-curricular | 5 | Add activity, leaderboard, certificates, portfolio |
| Progress & Analytics | 5 | Risk report, trends, radar chart, what-if calculator |
| Notifications | 2 | Categorized alerts, settings |
| Profile | 5 | Face management, documents, security |
| Offline Mode | Cross-cutting | Sync queue, cached views, pending actions |
| Settings & Help | 3 | Support tickets, data settings, cache |
| **Total** | **~33 screens** | **Full self-contained student portal** |

The key philosophy throughout: **students should never be surprised by a failing grade or shortage**. Every risk should be visible at least 2–3 weeks before it becomes irreversible. That's what separates this from a simple attendance app.