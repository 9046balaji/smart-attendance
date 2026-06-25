"""End-to-end integration test exercising the full attendance workflow."""

import requests

BASE = "http://localhost:8000"


def run():
    # 1. Health check
    r = requests.get(f"{BASE}/health")
    assert r.status_code == 200, r.text
    print("✅ Health check passed")

    # 2. Create students
    students = [
        {
            "id": "2024CS001",
            "name": "Alice",
            "section": "AIML-3-A",
            "branch": "CS",
            "semester": "S3",
            "email": "alice@test.com",
        },
        {
            "id": "2024CS002",
            "name": "Bob",
            "section": "AIML-3-A",
            "branch": "CS",
            "semester": "S3",
        },
        {
            "id": "2024CS003",
            "name": "Charlie",
            "section": "AIML-3-A",
            "branch": "CS",
            "semester": "S3",
        },
    ]
    for s in students:
        r = requests.post(f"{BASE}/students/", json=s)
        assert r.status_code in (200, 400), r.text
    print("✅ Students created")

    # 3. Create subjects
    subjects = [
        {
            "code": "CS201",
            "name": "Data Structures",
            "credits": 4,
            "branch": "CS",
            "semester": "S3",
        },
        {
            "code": "CS202",
            "name": "Algorithms",
            "credits": 4,
            "branch": "CS",
            "semester": "S3",
        },
    ]
    for s in subjects:
        r = requests.post(f"{BASE}/subjects/", json=s)
        assert r.status_code in (200, 400), r.text
    print("✅ Subjects created")

    # 4. Create timetable slots
    slots = [
        {
            "day_of_week": 0,
            "start_time": "09:00",
            "end_time": "09:50",
            "subject_code": "CS201",
            "session_type": "L",
            "section": "AIML-3-A",
            "faculty_id": "FAC001",
            "room_id": "A101",
            "effective_from": "2026-01-01",
            "effective_to": "2026-05-31",
        },
        {
            "day_of_week": 2,
            "start_time": "10:00",
            "end_time": "10:50",
            "subject_code": "CS201",
            "session_type": "T",
            "section": "AIML-3-A",
            "faculty_id": "FAC001",
            "room_id": "A102",
            "effective_from": "2026-01-01",
            "effective_to": "2026-05-31",
        },
        {
            "day_of_week": 1,
            "start_time": "09:00",
            "end_time": "09:50",
            "subject_code": "CS202",
            "session_type": "L",
            "section": "AIML-3-A",
            "faculty_id": "FAC002",
            "room_id": "B101",
            "effective_from": "2026-01-01",
            "effective_to": "2026-05-31",
        },
    ]
    for slot in slots:
        r = requests.post(f"{BASE}/timetable/slots", json=slot)
        assert r.status_code in (200, 400), r.text
    print("✅ Timetable slots created")

    # 5. Generate sessions for Jan 5 (Mon) and Jan 6 (Tue)
    r = requests.post(
        f"{BASE}/timetable/generate-sessions/2026-01-05", params={"section": "AIML-3-A"}
    )
    assert r.status_code == 200, r.text
    day1_sessions = r.json()["sessions"]
    print(f"✅ Generated {len(day1_sessions)} sessions for 2026-01-05")

    r = requests.post(
        f"{BASE}/timetable/generate-sessions/2026-01-06", params={"section": "AIML-3-A"}
    )
    assert r.status_code == 200, r.text
    day2_sessions = r.json()["sessions"]
    print(f"✅ Generated {len(day2_sessions)} sessions for 2026-01-06")

    # 6. Mark attendance
    for sess in day1_sessions + day2_sessions:
        requests.post(
            f"{BASE}/attendance/mark",
            json={
                "session_id": sess["id"],
                "student_id": "2024CS001",
                "status": "present",
                "marked_by": "FAC001",
            },
        )
        requests.post(
            f"{BASE}/attendance/mark",
            json={
                "session_id": sess["id"],
                "student_id": "2024CS002",
                "status": "absent",
                "marked_by": "FAC001",
            },
        )

    for sess in day1_sessions:
        requests.post(
            f"{BASE}/attendance/mark",
            json={
                "session_id": sess["id"],
                "student_id": "2024CS003",
                "status": "present",
                "marked_by": "FAC001",
            },
        )
    for sess in day2_sessions:
        requests.post(
            f"{BASE}/attendance/mark",
            json={
                "session_id": sess["id"],
                "student_id": "2024CS003",
                "status": "absent",
                "marked_by": "FAC001",
            },
        )

    print("✅ Attendance marked")

    # 7. Calculate attendance
    r = requests.post(
        f"{BASE}/attendance/calculate",
        json={
            "student_id": "2024CS001",
            "subject_code": "CS201",
            "start_date": "2026-01-01",
            "end_date": "2026-01-31",
        },
    )
    alice = r.json()
    print(f"✅ Alice attendance: {alice['percentage']}% ({alice['status']})")
    assert alice["percentage"] == 100.0 and alice["status"] == "eligible"

    r = requests.post(
        f"{BASE}/attendance/calculate",
        json={
            "student_id": "2024CS002",
            "subject_code": "CS201",
            "start_date": "2026-01-01",
            "end_date": "2026-01-31",
        },
    )
    bob = r.json()
    print(f"✅ Bob attendance: {bob['percentage']}% ({bob['status']})")
    assert bob["percentage"] == 0.0 and bob["status"] == "not_eligible"

    # 8. Defaulters
    r = requests.get(
        f"{BASE}/attendance/defaulters/AIML-3-A",
        params={"start_date": "2026-01-01", "end_date": "2026-01-31"},
    )
    assert len(r.json()) > 0
    print(f"✅ Defaulters: {len(r.json())} students")

    # 9. OD workflow
    r = requests.post(
        f"{BASE}/od/",
        json={
            "student_id": "2024CS002",
            "date": "2026-01-05",
            "reason": "sports event",
        },
    )
    od_id = r.json()["id"]
    requests.post(f"{BASE}/od/{od_id}/approve-faculty", params={"faculty_id": "FAC001"})
    r = requests.post(f"{BASE}/od/{od_id}/approve-hod", params={"hod_id": "HOD001"})
    assert r.json()["status"] == "approved"
    print("✅ OD approved")

    # 10. Holiday
    r = requests.post(
        f"{BASE}/holidays/",
        json={
            "date": "2026-01-12",
            "name": "University Holiday",
            "type": "university_holiday",
            "affects_sections": "all",
        },
    )
    assert r.status_code == 200
    print("✅ Holiday added")

    # 11. Condonation
    r = requests.post(
        f"{BASE}/condonation/",
        json={
            "student_id": "2024CS002",
            "subject_code": "CS201",
            "attendance_percent": 68.5,
            "semester": "S3",
            "fee_paid": False,
        },
    )
    cond_id = r.json()["id"]
    requests.post(f"{BASE}/condonation/{cond_id}/pay-fee")
    r = requests.post(f"{BASE}/condonation/{cond_id}/approve")
    assert r.json()["status"] == "approved"
    print("✅ Condonation approved")

    # 12. Reports
    for rtype in [
        "subject_wise_summary",
        "defaulter_report",
        "od_report",
        "condonation_report",
    ]:
        r = requests.post(
            f"{BASE}/reports/",
            json={
                "report_type": rtype,
                "section": "AIML-3-A",
                "date_range": {"start": "2026-01-01", "end": "2026-01-31"},
                "output_format": "json",
            },
        )
        assert r.status_code == 200
        print(f"✅ {rtype} report generated")

    # CSV export
    r = requests.post(
        f"{BASE}/reports/",
        json={
            "report_type": "subject_wise_summary",
            "section": "AIML-3-A",
            "date_range": {"start": "2026-01-01", "end": "2026-01-31"},
            "output_format": "csv",
        },
    )
    assert r.status_code == 200 and "text/csv" in r.headers.get("content-type", "")
    print("✅ CSV export works")

    # XLSX export
    r = requests.post(
        f"{BASE}/reports/",
        json={
            "report_type": "subject_wise_summary",
            "section": "AIML-3-A",
            "date_range": {"start": "2026-01-01", "end": "2026-01-31"},
            "output_format": "xlsx",
        },
    )
    assert r.status_code == 200 and len(r.content) > 0
    print("✅ XLSX export works")

    print("\n🎉 ALL INTEGRATION TESTS PASSED!")


if __name__ == "__main__":
    run()
