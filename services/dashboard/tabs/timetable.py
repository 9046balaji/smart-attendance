"""
SmartClass v2.1 — Timetable dashboard tab (Doc 07).

Provides:
  - Department / Year / Section selectors
  - XLSX timetable import with effective_from date picker
  - Timetable grid view (day x period matrix)
  - One-click session sync for today
  - Today's sessions status table
"""

from datetime import date

import pandas as pd
import streamlit as st

from api_client import get_api

DAY_LABELS = {0: "MON", 1: "TUE", 2: "WED", 3: "THU", 4: "FRI", 5: "SAT"}
PERIOD_LABELS = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII"}

STATUS_ICONS = {
    "active": "\U0001f7e2 Active",
    "ended": "\u2705 Ended",
    "pending": "\u23f3 Pending",
}


def render():
    """Render the Timetable tab content."""
    st.header("\U0001f4c5 Timetable")

    api = get_api()

    # ── Selectors row ────────────────────────────────────────────────────
    col_dept, col_year, col_sec, col_import = st.columns([2, 1, 1, 2])

    # Fetch filter options from API
    departments = api.get("/api/v1/filters/departments") or []
    dept = col_dept.selectbox(
        "Department",
        departments if departments else ["AIML", "CS", "IOT", "DS", "CSBS"],
        key="tt_dept",
    )

    years = api.get("/api/v1/filters/years", {"dept": dept}) or []
    year = col_year.selectbox(
        "Year",
        years if years else [2, 3, 4],
        key="tt_year",
    )

    sections = api.get("/api/v1/filters/sections", {"dept": dept, "year": year}) or []
    section = col_sec.selectbox(
        "Section",
        sections if sections else ["A", "B", "C", "D", "E", "F", "G"],
        key="tt_sec",
    )

    # ── XLSX Import expander ─────────────────────────────────────────────
    with col_import:
        with st.expander("\u2B06 Import XLSX"):
            uploaded = st.file_uploader(
                "Timetable file", type=["xlsx"], key="tt_upload"
            )
            effective = st.date_input("Effective From", value=date.today(), key="tt_eff")
            if st.button("Import", key="tt_import_btn", use_container_width=True):
                if uploaded is not None:
                    data = api.post(
                        "/api/v1/timetable/import",
                        files={"file": (uploaded.name, uploaded.getvalue(), uploaded.type)},
                        data={"effective_from": str(effective)},
                        timeout=60,
                    )
                    if data:
                        st.success(
                            f"Imported {data['slots_created']} slots "
                            f"from {data['sheets_processed']} sheets"
                        )
                        if data.get("warnings"):
                            with st.expander("Warnings"):
                                for w in data["warnings"]:
                                    st.warning(w)
                else:
                    st.warning("Please upload an .xlsx file first")

    st.markdown("---")

    # ── Timetable grid ───────────────────────────────────────────────────
    timetable = api.get("/api/v1/timetable", {
        "department": dept, "year": year, "section": section
    })

    if timetable:
        df = pd.DataFrame(timetable)

        # Build display column: "subject / room"
        df["display"] = df.apply(
            lambda r: f"{r['subject_name']}" + (f" / {r['room_id']}" if r.get("room_id") else ""),
            axis=1,
        )
        df["day_label"] = df["day_of_week"].map(DAY_LABELS)
        df["period_label"] = df["period"].map(PERIOD_LABELS)

        # Pivot: rows = day, columns = period
        pivot = df.pivot_table(
            index="day_label",
            columns="period_label",
            values="display",
            aggfunc="first",
        )

        # Reorder rows and columns
        day_order = [d for d in DAY_LABELS.values() if d in pivot.index]
        period_order = [p for p in PERIOD_LABELS.values() if p in pivot.columns]
        pivot = pivot.reindex(index=day_order, columns=period_order).fillna("")

        st.subheader("Weekly Grid")
        st.dataframe(pivot, use_container_width=True, height=280)
    else:
        st.info("No timetable data found for the selected filters. Import an XLSX to get started.")

    st.markdown("---")

    # ── Sync sessions button ─────────────────────────────────────────────
    col_sync, col_spacer = st.columns([1, 3])
    with col_sync:
        if st.button("\U0001f504 Sync Sessions for Today", use_container_width=True, key="tt_sync"):
            result = api.post("/api/v1/timetable/sync-sessions", json={
                "date": str(date.today()),
                "department": dept,
                "year": year,
                "section": section,
            })
            if result:
                st.success(
                    f"Created {result['sessions_created']} sessions "
                    f"({result['sessions_skipped']} already existed)"
                )

    # ── Today's sessions table ───────────────────────────────────────────
    st.subheader("Today's Sessions")
    schedule = api.get("/api/v1/timetable/today", {
        "department": dept, "year": year, "section": section,
    })

    if schedule and schedule.get("periods"):
        rows = []
        for p in schedule["periods"]:
            rows.append({
                "Period": PERIOD_LABELS.get(p["period"], str(p["period"])),
                "Time": f"{p['start_time']}–{p['end_time']}",
                "Subject": p["subject"],
                "Room": p.get("room_id") or "—",
                "Session ID": (p.get("session_id") or "—")[:8] + "…" if p.get("session_id") else "—",
                "Status": STATUS_ICONS.get(p.get("session_status", ""), p.get("session_status") or "—"),
            })
        st.dataframe(
            pd.DataFrame(rows),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No schedule for today (weekend or no timetable loaded).")
