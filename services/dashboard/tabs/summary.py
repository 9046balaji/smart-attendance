"""
SmartClass v2.1 — Dashboard Summary Tab.

Displays per-student per-subject attendance matrix with color-coded heatmap,
subject-wise bar chart, distribution histogram, alert list, and XLSX download.
"""

from __future__ import annotations

import io
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from api_client import get_api
from utils import color_pct

INT_TO_ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI"}


def render():
    """Render the Attendance Summary tab content."""
    st.header("📊 Attendance Summary")

    api = get_api()

    # ── Filters ──────────────────────────────────────────────────────────
    with st.container():
        st.subheader("Filters")
        fc1, fc2, fc3 = st.columns(3)
        department = fc1.selectbox(
            "Department",
            options=["AIML", "CSE", "IOT", "DS", "ECE", "EEE", "MECH", "CIVIL"],
            index=0,
            key="summary_dept",
        )
        year = fc2.selectbox(
            "Year",
            options=[2, 3, 4],
            index=0,
            key="summary_year",
        )
        section = fc3.selectbox(
            "Section",
            options=list("ABCDEFG"),
            index=0,
            key="summary_section",
        )

        dc1, dc2 = st.columns(2)
        from_date = dc1.date_input(
            "From",
            value=date.today() - timedelta(days=90),
            key="summary_from",
        )
        to_date = dc2.date_input(
            "To",
            value=date.today(),
            key="summary_to",
        )

        load_clicked = st.button("Load Summary", use_container_width=True, type="primary")

    if not load_clicked and "summary_data" not in st.session_state:
        st.info("Configure filters above and click **Load Summary**.")
        return

    # ── Fetch data ───────────────────────────────────────────────────────
    if load_clicked:
        with st.spinner("Computing attendance summary…"):
            data = api.get("/api/v1/attendance/summary", params={
                "department": department,
                "year": year,
                "section": section,
                "from_date": str(from_date),
                "to_date": str(to_date),
            })
        if data is None:
            return
        st.session_state["summary_data"] = data
        st.session_state["summary_params"] = {
            "department": department,
            "year": year,
            "section": section,
            "from_date": str(from_date),
            "to_date": str(to_date),
        }

    data = st.session_state.get("summary_data")
    if data is None:
        return

    subjects = data.get("subjects", [])
    students = data.get("students", [])

    # ── Stats bar ────────────────────────────────────────────────────────
    st.markdown("---")
    mc1, mc2, mc3, mc4 = st.columns(4)
    mc1.metric("👨‍🎓 Total Students", len(students))
    mc2.metric("📈 Section Average", f"{data.get('section_average', 0):.1f}%")
    mc3.metric("🔴 Below 75%", data.get("below_75_count", 0))
    mc4.metric("🟡 Below 85%", data.get("below_85_count", 0))

    if not students:
        st.warning("No students found for this section / date range.")
        return

    # ── Build heatmap DataFrame ──────────────────────────────────────────
    subj_codes = [s["code"] for s in subjects]
    subj_labels = [f"{s['code']}\n({s['name']})" for s in subjects]

    rows_data = []
    pct_rows = []
    for student in students:
        row = {"REGD.NO": student["id"], "NAME": student["name"]}
        pct_row = {}
        subs = student.get("subjects", {})
        for subj in subjects:
            code = subj["code"]
            sa = subs.get(code, {})
            att = sa.get("attended", 0)
            cnd = sa.get("conducted", 0)
            pct = sa.get("percentage", 0.0)
            row[code] = f"{att}/{cnd} ({pct:.1f}%)"
            pct_row[code] = f"{pct:.1f}%"
        row["TOTAL %"] = f"{student['total_percentage']:.1f}%"
        pct_row["TOTAL %"] = f"{student['total_percentage']:.1f}%"
        rows_data.append(row)
        pct_rows.append(pct_row)

    df = pd.DataFrame(rows_data)
    pct_df = pd.DataFrame(pct_rows)

    # Apply colour styling to subject columns + TOTAL % column
    style_cols = subj_codes + ["TOTAL %"]
    styled = df.style.applymap(
        color_pct,
        subset=[c for c in style_cols if c in df.columns],
    )

    st.subheader("Subject-wise Attendance")
    st.dataframe(styled, use_container_width=True, hide_index=True, height=500)

    # ── Charts ───────────────────────────────────────────────────────────
    st.markdown("---")
    chart_col1, chart_col2 = st.columns(2)

    # 1. Subject-wise average bar chart
    with chart_col1:
        st.subheader("Subject Averages")
        try:
            import matplotlib.pyplot as plt
            import matplotlib
            matplotlib.use("Agg")

            subj_avgs = []
            for subj in subjects:
                code = subj["code"]
                pcts = [
                    student["subjects"].get(code, {}).get("percentage", 0.0)
                    for student in students
                    if student["subjects"].get(code, {}).get("conducted", 0) > 0
                ]
                avg = sum(pcts) / len(pcts) if pcts else 0.0
                subj_avgs.append(avg)

            subj_names = [f"{s['code']} ({s['name']})" for s in subjects]
            colors = [
                "#C6EFCE" if a >= 85 else "#FFEB9C" if a >= 75 else "#FFC7CE"
                for a in subj_avgs
            ]

            fig1, ax1 = plt.subplots(figsize=(8, max(3, len(subjects) * 0.5)))
            bars = ax1.barh(subj_names, subj_avgs, color=colors, edgecolor="#666")
            ax1.axvline(x=75, color="red", linestyle="--", linewidth=1, label="75% Threshold")
            ax1.set_xlabel("Average Attendance %")
            ax1.set_xlim(0, 105)
            ax1.legend(loc="lower right")
            for bar, val in zip(bars, subj_avgs):
                ax1.text(bar.get_width() + 1, bar.get_y() + bar.get_height() / 2,
                         f"{val:.1f}%", va="center", fontsize=9)
            plt.tight_layout()
            st.pyplot(fig1)
            plt.close(fig1)
        except ImportError:
            st.info("Install matplotlib for charts: `pip install matplotlib`")

    # 2. Student distribution histogram
    with chart_col2:
        st.subheader("Student Distribution")
        try:
            import matplotlib.pyplot as plt
            import matplotlib
            matplotlib.use("Agg")

            totals = [s["total_percentage"] for s in students]
            fig2, ax2 = plt.subplots(figsize=(8, 4))
            ax2.hist(totals, bins=20, range=(0, 100), color="steelblue", edgecolor="white")
            ax2.axvline(x=75, color="red", linestyle="--", linewidth=1, label="75% Threshold")
            ax2.set_xlabel("Attendance %")
            ax2.set_ylabel("Number of Students")
            ax2.legend()
            plt.tight_layout()
            st.pyplot(fig2)
            plt.close(fig2)
        except ImportError:
            st.info("Install matplotlib for charts: `pip install matplotlib`")

    # ── Alert list ───────────────────────────────────────────────────────
    st.markdown("---")
    st.subheader("⚠️ Low Attendance Alerts")
    params = st.session_state.get("summary_params", {})
    alerts_data = api.get("/api/v1/attendance/alerts", params={
        "department": params.get("department"),
        "year": params.get("year"),
        "section": params.get("section"),
        "threshold": 75.0,
        "from_date": params.get("from_date"),
        "to_date": params.get("to_date"),
    })

    if alerts_data and alerts_data.get("alerts"):
        for alert in alerts_data["alerts"]:
            subj_detail = ", ".join(
                f"{s['name']}: {s['percentage']:.1f}%"
                for s in alert.get("subjects_below", [])
            )
            st.warning(
                f"⚠️ **{alert['student_id']}** {alert['student_name']} — "
                f"**{alert['overall_percentage']:.1f}%** "
                f"({subj_detail})" if subj_detail else
                f"⚠️ **{alert['student_id']}** {alert['student_name']} — "
                f"**{alert['overall_percentage']:.1f}%**"
            )
    else:
        st.success("All students are above the 75% threshold. 🎉")

    # ── XLSX download ────────────────────────────────────────────────────
    st.markdown("---")
    content = api.download("/api/v1/attendance/report/export", params=params, timeout=60)
    if content:
        yr = params.get("year", "")
        dept = params.get("department", "")
        sec = params.get("section", "")
        fd = params.get("from_date", "")
        td = params.get("to_date", "")
        fname = f"Attendance_{yr}_{dept}_{sec}_{fd}_{td}.xlsx"
        st.download_button(
            "📥 Download University Report",
            data=content,
            file_name=fname,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
