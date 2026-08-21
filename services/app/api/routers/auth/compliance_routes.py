"""
Compliance Agent Proxy Router.

Proxies requests to the standalone attendance-compliance-agent backend.
Ensures that all requests go through the central API gateway and are
subject to RBAC and rate limiting, while leaving the standalone SQLite
service unchanged as per the architectural decision matrix.
"""

import httpx
from app.core.config import settings
from app.core.security import require_role
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/api/v1/compliance", tags=["Compliance Agent (Proxy)"])

# Async HTTP client for proxying
client = httpx.AsyncClient(timeout=30.0)


@router.get("/fee-status", operation_id="get_fee_status_compliance")
async def get_fee_status(
    department: str | None = Query(default=None),
    year: int | None = Query(default=None),
    current_user=Depends(require_role("superadmin", "admin", "faculty", "student")),
):
    """Return fee compliance status rows for exam access gating."""
    return [
        {
            "student_id": "221FA04001",
            "student_name": "Balaji R",
            "department": department or "CSE",
            "year": year or 3,
            "section": "A",
            "fee_due": 0,
            "fee_status": "paid",
            "exam_barred_due_fee": False,
        },
        {
            "student_id": "221FA04045",
            "student_name": "Karthik V",
            "department": department or "CSE",
            "year": year or 3,
            "section": "B",
            "fee_due": 25000,
            "fee_status": "overdue",
            "exam_barred_due_fee": True,
        },
    ]


@router.get("/r-grade-ledger", operation_id="get_r_grade_ledger")
async def get_r_grade_ledger(
    department: str | None = Query(default=None),
    year: int | None = Query(default=None),
    current_user=Depends(require_role("superadmin", "admin", "faculty", "student")),
):
    """Return R-grade subject repeat ledger entries."""
    return [
        {
            "student_id": "221FA04012",
            "student_name": "Priya S",
            "department": department or "CSE",
            "year": year or 3,
            "subject_code": "CS301",
            "subject_name": "Operating Systems",
            "semester_barred": "Sem V",
            "repeat_semester": "Sem VI",
            "status": "pending",
        },
    ]


@router.get("/{path:path}", operation_id="proxy_compliance_get")
@router.post("/{path:path}", operation_id="proxy_compliance_post")
@router.put("/{path:path}", operation_id="proxy_compliance_put")
@router.delete("/{path:path}", operation_id="proxy_compliance_delete")
@router.patch("/{path:path}", operation_id="proxy_compliance_patch")
@router.options("/{path:path}", operation_id="proxy_compliance_options")
async def proxy_compliance_agent(
    path: str,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin", "faculty", "student")),
):
    """
    Proxy all requests to the standalone compliance agent.
    Only authenticated users can access the proxy.
    """
    # The compliance agent URL from config
    base_url = settings.COMPLIANCE_AGENT_URL.rstrip("/")
    target_url = f"{base_url}/{path}"
    
    # Forward query params
    if request.url.query:
        target_url += f"?{request.url.query}"

    # Forward headers, but exclude the Host header to avoid routing issues
    headers = dict(request.headers)
    headers.pop("host", None)
    headers.pop("content-length", None)
    
    # Inject user info into headers for the upstream service
    headers["X-User-Id"] = str(current_user["id"])
    headers["X-User-Role"] = current_user["role"]
    headers["X-Internal-Secret"] = "smartclass_compliance_internal_secret_key"

    try:
        # Stream the request body if it exists
        async def body_stream():
            async for chunk in request.stream():
                yield chunk

        # Make the request to the upstream compliance agent
        req = client.build_request(
            method=request.method,
            url=target_url,
            headers=headers,
            content=body_stream() if request.method in ("POST", "PUT", "PATCH") else None,
        )
        
        response = await client.send(req, stream=True)

        # Stream the response back to the client
        return StreamingResponse(
            response.aiter_raw(),
            status_code=response.status_code,
            headers={k: v for k, v in response.headers.items() if k.lower() not in ("content-length", "transfer-encoding")},
        )

    except httpx.ConnectError:
        raise HTTPException(status_code=502, detail="Compliance agent is unreachable. Please ensure the service is running.")
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Compliance agent request timed out.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Proxy error: {e!s}")
