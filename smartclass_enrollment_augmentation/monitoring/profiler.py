"""
Performance Profiling

Per-tier and per-student profiling to identify bottlenecks.
Tracks latency distribution, success rates, and resource consumption.
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Optional, List, Dict
from collections import defaultdict
import statistics


logger = logging.getLogger(__name__)


@dataclass
class LatencyBucket:
    """Histogram bucket for latency distribution."""
    min_ms: float
    max_ms: float
    count: int = 0


@dataclass
class TierProfile:
    """Performance profile for a single augmentation tier."""
    tier_name: str
    call_count: int = 0
    success_count: int = 0
    fail_count: int = 0
    
    # Latency (seconds)
    latencies: List[float] = field(default_factory=list)
    min_latency: float = float('inf')
    max_latency: float = 0.0
    
    # Output variants
    variant_counts: List[int] = field(default_factory=list)
    total_variants: int = 0
    
    # Percentiles (computed on finalize)
    p50_latency: float = 0.0
    p95_latency: float = 0.0
    p99_latency: float = 0.0
    mean_latency: float = 0.0
    
    def record_call(self, latency: float, variant_count: int, success: bool = True):
        """Record a tier invocation."""
        self.call_count += 1
        if success:
            self.success_count += 1
        else:
            self.fail_count += 1
        
        self.latencies.append(latency)
        self.min_latency = min(self.min_latency, latency)
        self.max_latency = max(self.max_latency, latency)
        self.variant_counts.append(variant_count)
        self.total_variants += variant_count
    
    def finalize(self):
        """Compute percentiles and derived statistics."""
        if not self.latencies:
            return
        
        sorted_latencies = sorted(self.latencies)
        self.mean_latency = statistics.mean(self.latencies)
        
        def percentile(data, p):
            n = len(data)
            if n == 0:
                return 0.0
            idx = int((p / 100.0) * n)
            return data[min(idx, n - 1)]
        
        self.p50_latency = percentile(sorted_latencies, 50)
        self.p95_latency = percentile(sorted_latencies, 95)
        self.p99_latency = percentile(sorted_latencies, 99)
    
    def success_rate(self) -> float:
        return self.success_count / self.call_count if self.call_count > 0 else 0.0
    
    def mean_variants_per_call(self) -> float:
        return self.total_variants / self.call_count if self.call_count > 0 else 0.0
    
    def to_dict(self) -> Dict:
        return {
            "tier_name": self.tier_name,
            "call_count": self.call_count,
            "success_count": self.success_count,
            "fail_count": self.fail_count,
            "success_rate": round(self.success_rate(), 4),
            "min_latency_sec": round(self.min_latency, 3),
            "max_latency_sec": round(self.max_latency, 3),
            "mean_latency_sec": round(self.mean_latency, 3),
            "p50_latency_sec": round(self.p50_latency, 3),
            "p95_latency_sec": round(self.p95_latency, 3),
            "p99_latency_sec": round(self.p99_latency, 3),
            "total_variants": self.total_variants,
            "mean_variants_per_call": round(self.mean_variants_per_call(), 2),
        }


@dataclass
class StudentProfile:
    """Performance profile for a single student's enrollment."""
    student_id: str
    name: str
    
    # Tier timings
    tier_profiles: Dict[str, TierProfile] = field(default_factory=dict)
    
    # End-to-end timing
    start_time: float = 0.0
    end_time: float = 0.0
    total_time: float = 0.0
    
    # Variant output
    total_variants_generated: int = 0
    total_variants_accepted: int = 0
    
    # Status
    enrollment_status: str = "PENDING"
    error_message: str = ""
    
    def record_tier_call(
        self,
        tier_name: str,
        latency: float,
        variant_count: int,
        success: bool = True,
    ):
        """Record a tier invocation for this student."""
        if tier_name not in self.tier_profiles:
            self.tier_profiles[tier_name] = TierProfile(tier_name=tier_name)
        
        self.tier_profiles[tier_name].record_call(latency, variant_count, success)
    
    def finalize(self):
        """Compute profile summary."""
        self.total_time = self.end_time - self.start_time
        for profile in self.tier_profiles.values():
            profile.finalize()


class Profiler:
    """Central profiling hub.
    
    Collects performance profiles for all tiers and students during
    batch enrollment. Supports percentile analysis and bottleneck detection.
    """
    
    def __init__(self):
        self.tier_profiles: Dict[str, TierProfile] = {}
        self.student_profiles: List[StudentProfile] = []
        self.current_student: Optional[StudentProfile] = None
    
    def start_student_profile(self, student_id: str, name: str) -> None:
        """Start profiling a new student."""
        self.current_student = StudentProfile(
            student_id=student_id,
            name=name,
            start_time=time.time(),
        )
    
    def end_student_profile(self, status: str = "SUCCESS", error: str = "") -> None:
        """End profiling for the current student."""
        if self.current_student is None:
            return
        
        self.current_student.end_time = time.time()
        self.current_student.finalize()
        self.current_student.enrollment_status = status
        self.current_student.error_message = error
        self.student_profiles.append(self.current_student)
        self.current_student = None
    
    def record_tier_call(
        self,
        tier_name: str,
        latency: float,
        variant_count: int,
        success: bool = True,
    ) -> None:
        """Record a tier invocation."""
        # Global tier profile
        if tier_name not in self.tier_profiles:
            self.tier_profiles[tier_name] = TierProfile(tier_name=tier_name)
        self.tier_profiles[tier_name].record_call(latency, variant_count, success)
        
        # Per-student profile
        if self.current_student is not None:
            self.current_student.record_tier_call(
                tier_name, latency, variant_count, success
            )
    
    def finalize(self) -> None:
        """Finalize all profiles."""
        for profile in self.tier_profiles.values():
            profile.finalize()
    
    def get_tier_profiles(self) -> Dict[str, Dict]:
        """Return all tier profiles as dictionaries."""
        return {
            name: profile.to_dict()
            for name, profile in self.tier_profiles.items()
        }
    
    def get_bottleneck_tiers(self, top_n: int = 3) -> List[tuple]:
        """Return the N slowest tiers by mean latency.
        
        Returns:
            List of (tier_name, mean_latency_sec) tuples, sorted descending.
        """
        tiers = [
            (name, profile.mean_latency)
            for name, profile in self.tier_profiles.items()
        ]
        tiers.sort(key=lambda x: x[1], reverse=True)
        return tiers[:top_n]
    
    def get_high_failure_tiers(self) -> List[tuple]:
        """Return tiers with success rate < 95%.
        
        Returns:
            List of (tier_name, success_rate) tuples.
        """
        return [
            (name, profile.success_rate())
            for name, profile in self.tier_profiles.items()
            if profile.success_rate() < 0.95
        ]
    
    def export_summary(self) -> Dict:
        """Export profiling summary as dictionary."""
        self.finalize()
        
        total_students = len(self.student_profiles)
        successful = sum(1 for s in self.student_profiles if s.enrollment_status == "SUCCESS")
        
        # Compute student time stats
        student_times = [s.total_time for s in self.student_profiles if s.total_time > 0]
        
        return {
            "total_students_processed": total_students,
            "successful_enrollments": successful,
            "student_time_stats": {
                "min_sec": round(min(student_times), 2) if student_times else 0.0,
                "max_sec": round(max(student_times), 2) if student_times else 0.0,
                "mean_sec": round(statistics.mean(student_times), 2) if student_times else 0.0,
                "median_sec": round(statistics.median(student_times), 2) if student_times else 0.0,
            },
            "tier_profiles": self.get_tier_profiles(),
            "bottleneck_tiers": [
                {"tier": name, "mean_latency_sec": round(lat, 2)}
                for name, lat in self.get_bottleneck_tiers(top_n=5)
            ],
        }
