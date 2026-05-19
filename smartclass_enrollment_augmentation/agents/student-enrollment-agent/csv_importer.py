"""
CSV Importer - Bulk Student Import
===================================
Handles bulk import of student records from CSV files.
Validates format, checks for duplicates, and prepares data
for enrollment processing.
"""

import os
import csv
import json
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime


@dataclass
class StudentRecord:
    """Student record from CSV."""
    student_id: str
    name: str
    branch: str
    section: str
    roll_number: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    semester: Optional[str] = None
    year: Optional[str] = None
    row_number: int = 0


@dataclass
class ImportResult:
    """Result of CSV import operation."""
    success: bool
    total_rows: int
    valid_students: int
    errors: List[str]
    warnings: List[str]
    students: List[StudentRecord]
    file_path: str


class CSVImporter:
    """
    CSV importer for bulk student enrollment.
    
    Expected CSV format:
    - Student_ID (required)
    - Name (required)
    - Branch (required)
    - Section (required)
    - Roll_Number (optional)
    - Email (optional)
    - Phone (optional)
    - Semester (optional)
    - Year (optional)
    """
    
    REQUIRED_COLUMNS = ["Student_ID", "Name", "Branch", "Section"]
    OPTIONAL_COLUMNS = ["Roll_Number", "Email", "Phone", "Semester", "Year"]
    
    def __init__(self):
        """Initialize CSV importer."""
        pass
    
    def validate_format(self, file_path: str) -> Tuple[bool, List[str]]:
        """
        Validate CSV file format.
        
        Args:
            file_path: Path to CSV file
            
        Returns:
            Tuple of (is_valid, error_messages)
        """
        errors = []
        
        if not os.path.exists(file_path):
            return False, [f"File not found: {file_path}"]
        
        if not file_path.lower().endswith('.csv'):
            errors.append("File must have .csv extension")
        
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                reader = csv.DictReader(f)
                columns = reader.fieldnames or []
                
                # Check required columns
                missing = [col for col in self.REQUIRED_COLUMNS if col not in columns]
                if missing:
                    errors.append(f"Missing required columns: {', '.join(missing)}")
                
                # Check if file is empty
                try:
                    first_row = next(reader)
                except StopIteration:
                    errors.append("CSV file is empty (no data rows)")
        
        except Exception as e:
            errors.append(f"Error reading CSV: {str(e)}")
        
        return len(errors) == 0, errors
    
    def import_csv(
        self,
        file_path: str,
        check_duplicates: bool = True,
        existing_ids: Optional[set] = None,
    ) -> ImportResult:
        """
        Import students from CSV file.
        
        Args:
            file_path: Path to CSV file
            check_duplicates: Check for duplicate Student_IDs
            existing_ids: Set of existing student IDs to check against
            
        Returns:
            ImportResult with students and validation info
        """
        # Validate format first
        is_valid, format_errors = self.validate_format(file_path)
        if not is_valid:
            return ImportResult(
                success=False,
                total_rows=0,
                valid_students=0,
                errors=format_errors,
                warnings=[],
                students=[],
                file_path=file_path,
            )
        
        students = []
        errors = []
        warnings = []
        seen_ids = set()
        
        if existing_ids is None:
            existing_ids = set()
        
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                total_rows = len(rows)
                
                for i, row in enumerate(rows, start=2):  # Start at 2 (header is row 1)
                    # Extract and validate required fields
                    student_id = row.get("Student_ID", "").strip()
                    name = row.get("Name", "").strip()
                    branch = row.get("Branch", "").strip()
                    section = row.get("Section", "").strip()
                    
                    # Validate required fields
                    if not student_id:
                        errors.append(f"Row {i}: Missing Student_ID")
                        continue
                    
                    if not name:
                        errors.append(f"Row {i} ({student_id}): Missing Name")
                        continue
                    
                    if not branch:
                        errors.append(f"Row {i} ({student_id}): Missing Branch")
                        continue
                    
                    if not section:
                        errors.append(f"Row {i} ({student_id}): Missing Section")
                        continue
                    
                    # Check for duplicates within file
                    if check_duplicates and student_id in seen_ids:
                        errors.append(f"Row {i}: Duplicate Student_ID '{student_id}'")
                        continue
                    
                    # Check against existing IDs
                    if student_id in existing_ids:
                        warnings.append(f"Row {i}: Student_ID '{student_id}' already exists in database")
                        continue
                    
                    seen_ids.add(student_id)
                    
                    # Extract optional fields
                    roll_number = row.get("Roll_Number", "").strip() or None
                    email = row.get("Email", "").strip() or None
                    phone = row.get("Phone", "").strip() or None
                    semester = row.get("Semester", "").strip() or None
                    year = row.get("Year", "").strip() or None
                    
                    # Validate email format (basic)
                    if email and "@" not in email:
                        warnings.append(f"Row {i} ({student_id}): Invalid email format")
                    
                    # Create student record
                    student = StudentRecord(
                        student_id=student_id,
                        name=name,
                        branch=branch,
                        section=section,
                        roll_number=roll_number,
                        email=email,
                        phone=phone,
                        semester=semester,
                        year=year,
                        row_number=i,
                    )
                    
                    students.append(student)
                
                return ImportResult(
                    success=len(errors) == 0,
                    total_rows=total_rows,
                    valid_students=len(students),
                    errors=errors,
                    warnings=warnings,
                    students=students,
                    file_path=file_path,
                )
        
        except Exception as e:
            return ImportResult(
                success=False,
                total_rows=0,
                valid_students=0,
                errors=[f"Error reading CSV: {str(e)}"],
                warnings=[],
                students=[],
                file_path=file_path,
            )
    
    def get_existing_ids(self, student_map_path: str = "data/student_map.json") -> set:
        """
        Get existing student IDs from FAISS student map.
        
        Args:
            student_map_path: Path to student map JSON
            
        Returns:
            Set of existing student IDs
        """
        if not os.path.exists(student_map_path):
            return set()
        
        try:
            with open(student_map_path, 'r') as f:
                student_map = json.load(f)
            
            students = student_map.get("students", [])
            return {s.get("id") for s in students if s.get("id")}
        
        except Exception:
            return set()
    
    def export_to_json(
        self,
        students: List[StudentRecord],
        output_path: str,
    ) -> bool:
        """
        Export student records to JSON format.
        
        Args:
            students: List of student records
            output_path: Output JSON file path
            
        Returns:
            True if successful
        """
        try:
            data = {
                "export_date": datetime.now().isoformat(),
                "total_students": len(students),
                "students": [
                    {
                        "student_id": s.student_id,
                        "name": s.name,
                        "branch": s.branch,
                        "section": s.section,
                        "roll_number": s.roll_number,
                        "email": s.email,
                        "phone": s.phone,
                        "semester": s.semester,
                        "year": s.year,
                    }
                    for s in students
                ]
            }
            
            with open(output_path, 'w') as f:
                json.dump(data, f, indent=2)
            
            return True
        
        except Exception:
            return False
    
    def get_statistics(self, students: List[StudentRecord]) -> Dict:
        """
        Get statistics about imported students.
        
        Args:
            students: List of student records
            
        Returns:
            Dict with statistics
        """
        stats = {
            "total": len(students),
            "by_branch": {},
            "by_section": {},
            "by_year": {},
            "with_email": 0,
            "with_phone": 0,
            "with_roll_number": 0,
        }
        
        for student in students:
            # By branch
            stats["by_branch"][student.branch] = stats["by_branch"].get(student.branch, 0) + 1
            
            # By section
            stats["by_section"][student.section] = stats["by_section"].get(student.section, 0) + 1
            
            # By year
            if student.year:
                stats["by_year"][student.year] = stats["by_year"].get(student.year, 0) + 1
            
            # Optional fields
            if student.email:
                stats["with_email"] += 1
            if student.phone:
                stats["with_phone"] += 1
            if student.roll_number:
                stats["with_roll_number"] += 1
        
        return stats
    
    def generate_report(self, result: ImportResult) -> str:
        """
        Generate a human-readable import report.
        
        Args:
            result: ImportResult from import operation
            
        Returns:
            Formatted report string
        """
        lines = [
            "=" * 60,
            "CSV Import Report",
            "=" * 60,
            "",
            f"File: {os.path.basename(result.file_path)}",
            f"Status: {'SUCCESS' if result.success else 'FAILED'}",
            "",
            "Summary:",
            f"  - Total rows: {result.total_rows}",
            f"  - Valid students: {result.valid_students}",
            f"  - Errors: {len(result.errors)}",
            f"  - Warnings: {len(result.warnings)}",
            "",
        ]
        
        if result.errors:
            lines.append("Errors:")
            for error in result.errors[:20]:  # Limit to first 20
                lines.append(f"  - {error}")
            if len(result.errors) > 20:
                lines.append(f"  - ... and {len(result.errors) - 20} more errors")
            lines.append("")
        
        if result.warnings:
            lines.append("Warnings:")
            for warning in result.warnings[:20]:
                lines.append(f"  - {warning}")
            if len(result.warnings) > 20:
                lines.append(f"  - ... and {len(result.warnings) - 20} more warnings")
            lines.append("")
        
        if result.students:
            stats = self.get_statistics(result.students)
            lines.append("Statistics:")
            lines.append(f"  - Total students: {stats['total']}")
            lines.append("")
            
            lines.append("  By Branch:")
            for branch, count in sorted(stats["by_branch"].items()):
                lines.append(f"    - {branch}: {count}")
            lines.append("")
            
            lines.append("  By Section:")
            for section, count in sorted(stats["by_section"].items())[:10]:
                lines.append(f"    - {section}: {count}")
            if len(stats["by_section"]) > 10:
                lines.append(f"    - ... and {len(stats['by_section']) - 10} more sections")
            lines.append("")
            
            lines.append("  Optional Fields:")
            lines.append(f"    - With email: {stats['with_email']}")
            lines.append(f"    - With phone: {stats['with_phone']}")
            lines.append(f"    - With roll number: {stats['with_roll_number']}")
            lines.append("")
            
            lines.append("Sample Students (first 5):")
            for student in result.students[:5]:
                lines.append(f"  - {student.student_id}: {student.name} ({student.branch}-{student.section})")
        
        lines.append("")
        lines.append("=" * 60)
        
        return "\n".join(lines)
