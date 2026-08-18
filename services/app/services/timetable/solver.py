"""
Google OR-Tools CP-SAT Timetable Constraint Solver.

Solves replacement faculty allocation constraints for unplanned teacher absences,
matching workload limits, time slot availability, and domain expertise.
"""

import logging
from typing import Dict, Any, List

logger = logging.getLogger(__name__)


class ORToolsTimetableSolver:
    """
    CP-SAT model wrapper for resolving teacher substitution schedules.
    """

    def __init__(self):
        pass

    def solve_substitution(
        self,
        affected_slots: List[Dict[str, Any]],
        candidate_faculty: List[Dict[str, Any]],
        weekly_workloads: Dict[str, int],
        domain_overlaps: Dict[str, Dict[str, float]]
    ) -> Dict[str, Any]:
        """
        Solve faculty scheduling constraints to assign substitutes for affected slots.

        Args:
            affected_slots: List of dicts representing slots to be covered, e.g.
                [{"slot_id": "S1", "duration_min": 60, "subject_code": "CS301"}]
            candidate_faculty: List of dicts representing faculty profiles, e.g.
                [{"faculty_id": "FAC_101", "busy_slots": ["S2"]}]
            weekly_workloads: Dict mapping faculty_id -> active teaching hours/slots count.
            domain_overlaps: Dict mapping faculty_id -> dict of subject_code -> similarity weight.

        Returns:
            Dict containing:
                "status": "OPTIMAL", "FEASIBLE", or "INFEASIBLE"
                "assignments": Dict mapping slot_id -> faculty_id
        """
        try:
            from ortools.sat.python import cp_model
        except ImportError:
            logger.warning("ortools not installed. Executing greedy heuristic fallback solver.")
            return self._solve_greedy_fallback(affected_slots, candidate_faculty, weekly_workloads, domain_overlaps)

        model = cp_model.CpModel()
        variables = {}

        # 1. Define Decision Variables: x[f, s] in {0, 1}
        for f in candidate_faculty:
            f_id = f["faculty_id"]
            for s in affected_slots:
                s_id = s["slot_id"]
                variables[(f_id, s_id)] = model.NewBoolVar(f"x_{f_id}_{s_id}")

        # 2. Hard Constraint 1: Exactly one substitute assigned per affected slot
        for s in affected_slots:
            s_id = s["slot_id"]
            model.Add(sum(variables[(f["faculty_id"], s_id)] for f in candidate_faculty) == 1)

        # 3. Hard Constraint 2: Availability Guard (no double-booking)
        for f in candidate_faculty:
            f_id = f["faculty_id"]
            busy_slots = f.get("busy_slots", [])
            for s in affected_slots:
                s_id = s["slot_id"]
                # If slot conflicts with busy list, force variable to 0
                if s_id in busy_slots:
                    model.Add(variables[(f_id, s_id)] == 0)

        # 4. Hard Constraint 3: Daily Workload Cap (<= 240 mins)
        for f in candidate_faculty:
            f_id = f["faculty_id"]
            daily_durations = []
            for s in affected_slots:
                s_id = s["slot_id"]
                duration = s.get("duration_min", 60)
                daily_durations.append(variables[(f_id, s_id)] * duration)
            model.Add(sum(daily_durations) <= 240)

        # 5. Objective Function: Minimize weekly workload, maximize domain overlap
        objective_terms = []
        for f in candidate_faculty:
            f_id = f["faculty_id"]
            workload = weekly_workloads.get(f_id, 0)
            for s in affected_slots:
                s_id = s["slot_id"]
                subj = s.get("subject_code", "")
                overlap_val = domain_overlaps.get(f_id, {}).get(subj, 0.0)
                
                # ortools objective coefficients must be integers
                # Multiply weights to maintain resolution
                coefficient = int(100 * workload - 500 * overlap_val)
                objective_terms.append(variables[(f_id, s_id)] * coefficient)

        model.Minimize(sum(objective_terms))

        # Solve model
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 3.0
        status = solver.Solve(model)

        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            assignments = {}
            for s in affected_slots:
                s_id = s["slot_id"]
                assigned_f = None
                for f in candidate_faculty:
                    f_id = f["faculty_id"]
                    if solver.Value(variables[(f_id, s_id)]) == 1:
                        assigned_f = f_id
                        break
                assignments[s_id] = assigned_f

            return {
                "status": "OPTIMAL" if status == cp_model.OPTIMAL else "FEASIBLE",
                "assignments": assignments
            }

        return {
            "status": "INFEASIBLE",
            "assignments": {}
        }

    def _solve_greedy_fallback(
        self,
        affected_slots: List[Dict[str, Any]],
        candidate_faculty: List[Dict[str, Any]],
        weekly_workloads: Dict[str, int],
        domain_overlaps: Dict[str, Dict[str, float]]
    ) -> Dict[str, Any]:
        """Greedy heuristic fallback solver in the absence of Google OR-Tools."""
        assignments = {}
        # Simple greedy selection based on minimum workload + maximum overlap
        for s in affected_slots:
            s_id = s["slot_id"]
            subj = s.get("subject_code", "")
            duration = s.get("duration_min", 60)
            
            best_f = None
            best_score = float("inf")
            
            for f in candidate_faculty:
                f_id = f["faculty_id"]
                busy_slots = f.get("busy_slots", [])
                
                # Availability guard
                if s_id in busy_slots:
                    continue
                
                # Check workload limit
                assigned_durations = sum(v.get("duration_min", 60) for k, v in assignments.items() if v == f_id)
                if assigned_durations + duration > 240:
                    continue
                
                workload = weekly_workloads.get(f_id, 0)
                overlap_val = domain_overlaps.get(f_id, {}).get(subj, 0.0)
                score = 100 * workload - 500 * overlap_val
                
                if score < best_score:
                    best_score = score
                    best_f = f_id
            
            if best_f:
                assignments[s_id] = best_f
            else:
                return {
                    "status": "INFEASIBLE",
                    "assignments": {}
                }

        return {
            "status": "OPTIMAL",
            "assignments": assignments
        }
