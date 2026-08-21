import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

# Add root to path for smartclass_common imports
sys.path.append(str(Path(__file__).parent.parent.parent))
from smartclass_common.logging import setup_agent_logging

__version__ = "1.1.0"
logger = setup_agent_logging("attendance_compliance_agent")

from .models import init_db
from .routers import (
    attendance,
    condonation_routes,
    holidays_routes,
    od_routes,
    reports_routes,
    students,
    subjects,
    timetable_routes,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting Attendance Compliance Agent...")
    init_db()
    logger.info("Database initialized")
    yield
    # Shutdown
    logger.info("Shutting down Attendance Compliance Agent...")


from .auth import ComplianceAuthMiddleware

app = FastAPI(
    title="Attendance Compliance Agent",
    description="VFSTR R22 Attendance Tracking System",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(ComplianceAuthMiddleware)

app.include_router(students.router)
app.include_router(subjects.router)
app.include_router(timetable_routes.router)
app.include_router(attendance.router)
app.include_router(od_routes.router)
app.include_router(condonation_routes.router)
app.include_router(holidays_routes.router)
app.include_router(reports_routes.router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def root():
    return {
        "message": "Attendance Compliance Agent",
        "docs": "/docs",
        "version": "1.0.0",
    }
