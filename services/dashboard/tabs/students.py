"""
SmartClass v2.1 — Students Tab for Streamlit Dashboard.

Displays student roster with filters, bulk XLSX/CSV import,
and individual face enrollment with camera or file upload.
"""

import pandas as pd
import streamlit as st

from api_client import get_api


def render():
    """Render the Students tab content."""

    st.header("👥 Students")

    api = get_api()

    # ── Filters ──────────────────────────────────────────────────────────
    filter_cols = st.columns([2, 1, 1, 3])
    with filter_cols[0]:
        dept_filter = st.selectbox(
            "Department", ["All", "AIML", "CS", "IOT", "DS", "CSBS", "IT"],
            index=0, key="stu_dept",
        )
    with filter_cols[1]:
        year_filter = st.selectbox(
            "Year", ["All", 1, 2, 3, 4], index=0, key="stu_year",
        )
    with filter_cols[2]:
        sec_filter = st.selectbox(
            "Section", ["All", "A", "B", "C", "D", "E", "F", "G"],
            index=0, key="stu_sec",
        )
    with filter_cols[3]:
        search_q = st.text_input("Search (name or ID)", key="stu_search")

    # ── Stats Row ────────────────────────────────────────────────────────
    stats = api.get("/api/v1/students/stats")
    if stats:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total Students", stats["total_students"])
        m2.metric("Face Enrolled", stats["with_face_enrolled"])
        m3.metric("Not Enrolled", stats["without_face_enrolled"])
        active_depts = ", ".join(f"{k}: {v}" for k, v in stats.get("by_department", {}).items())
        m4.metric("Departments", len(stats.get("by_department", {})))
        if active_depts:
            st.caption(f"Breakdown: {active_depts}")

    st.markdown("---")

    # ── Student Table ────────────────────────────────────────────────────
    params: dict = {"limit": 200, "offset": 0}
    if dept_filter != "All":
        params["department"] = dept_filter
    if year_filter != "All":
        params["year"] = int(year_filter)
    if sec_filter != "All":
        params["section"] = sec_filter
    if search_q:
        params["search"] = search_q

    students = api.get("/api/v1/students", params)

    if students is not None:
        if students:
            df = pd.DataFrame(students)
            # Map boolean to emoji for face enrollment status
            if "has_face_enrolled" in df.columns:
                df["Face"] = df["has_face_enrolled"].map({True: "✅", False: "❌"})
            display_cols = ["id", "name", "department", "year", "section", "Face"]
            display_cols = [c for c in display_cols if c in df.columns]
            st.write(f"**{len(df)} students** found")
            st.dataframe(
                df[display_cols],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "id": st.column_config.TextColumn("Reg No"),
                    "name": st.column_config.TextColumn("Name"),
                    "department": st.column_config.TextColumn("Dept"),
                    "year": st.column_config.NumberColumn("Year", format="%d"),
                    "section": st.column_config.TextColumn("Section"),
                    "Face": st.column_config.TextColumn("Face Enrolled"),
                },
            )
        else:
            st.info("No students match the current filters.")

    st.markdown("---")

    # ── Import Students ──────────────────────────────────────────────────
    with st.expander("📥 Import Students (Bulk)", expanded=False):
        uploaded = st.file_uploader(
            "Choose XLSX or CSV file",
            type=["xlsx", "csv"],
            key="stu_import_file",
        )
        format_choice = st.radio(
            "File format",
            ["AIML Attendance XLSX", "Generic CSV"],
            index=0,
            key="stu_import_format",
            horizontal=True,
        )

        if st.button("Import", key="stu_import_btn", use_container_width=True):
            if uploaded is None:
                st.warning("Please select a file first.")
            else:
                fmt = "xlsx" if "XLSX" in format_choice else "csv"
                result = api.post(
                    "/api/v1/students/import",
                    files={"file": (uploaded.name, uploaded.getvalue(), uploaded.type)},
                    data={"format": fmt},
                    timeout=60,
                )
                if result:
                    st.success(
                        f"✅ Import complete: {result['inserted']} inserted, "
                        f"{result['updated']} updated, {result['skipped']} skipped "
                        f"({result['total_processed']} total)"
                    )
                    if result.get("sections_found"):
                        st.info(f"Sections: {', '.join(result['sections_found'])}")
                    if result.get("warnings"):
                        with st.expander("Warnings", expanded=False):
                            for w in result["warnings"][:20]:
                                st.text(w)
                    st.rerun()

    # ── Enroll Face ──────────────────────────────────────────────────────
    with st.expander("📷 Enroll Face (Single Student)", expanded=False):
        enroll_id = st.text_input(
            "Student ID (Reg No)",
            placeholder="e.g. 241FA18002",
            key="stu_enroll_id",
        )

        photo_source = st.radio(
            "Photo source",
            ["Upload Image", "Take Photo"],
            index=0,
            key="stu_photo_source",
            horizontal=True,
        )

        photo = None
        if photo_source == "Take Photo":
            photo = st.camera_input("Take a photo", key="stu_camera")
        else:
            photo = st.file_uploader(
                "Upload face photo",
                type=["jpg", "jpeg", "png"],
                key="stu_photo_upload",
            )

        if st.button("Enroll Face", key="stu_enroll_btn", use_container_width=True):
            if not enroll_id:
                st.warning("Enter a Student ID.")
            elif photo is None:
                st.warning("Provide a photo (upload or camera).")
            else:
                photo_bytes = photo.getvalue()
                result = api.post(
                    f"/api/v1/students/{enroll_id}/enroll-face",
                    files={"photo": ("photo.jpg", photo_bytes, "image/jpeg")},
                    timeout=30,
                )
                if result:
                    st.success(
                        f"✅ Face enrolled for {result['student_id']}! "
                        f"Embedding dim: {result['embedding_dim']}, "
                        f"FAISS updated: {result['faiss_index_updated']}"
                    )
                    st.rerun()