import sys
from pathlib import Path

# Add api-route-navigator directories to path so we can import the tools
AGENT_ROOT = Path(__file__).parent.parent.parent / "agents" / "api-route-navigator"

# Save original sys.path and sys.modules
orig_sys_path = list(sys.path)
orig_src_modules = {}
for k in list(sys.modules.keys()):
    if k == "src" or k.startswith("src."):
        orig_src_modules[k] = sys.modules.pop(k)

# Set path priority for this agent's structure
sys.path = [str(AGENT_ROOT), str(AGENT_ROOT / "src")] + orig_sys_path

try:
    from src.route_analyzer import ALL_ROUTES, ROUTERS, get_routes_with_fallback
    from tools import answer_faq, format_json, format_route_table, search_routes
finally:
    # Always restore original sys.path and sys.modules to prevent cross-test pollution
    sys.path = orig_sys_path
    # Clear the temporary agent's src module from cache
    for k in list(sys.modules.keys()):
        if k == "src" or k.startswith("src."):
            sys.modules.pop(k, None)
    # Restore original src modules
    for k, mod in orig_src_modules.items():
        sys.modules[k] = mod


# ── tools.py Tests ────────────────────────────────────────────────────────────

def test_format_json():
    assert format_json(None) == ""
    assert format_json({"a": 1}) == '{\n  "a": 1\n}'


def test_format_route_table_empty():
    assert format_route_table([]) == "No routes found."


def test_format_route_table_normal():
    routes = [
        {"router": "Test", "method": "GET", "path": "/test", "description": "Test endpoint", "auth": "None"}
    ]
    table = format_route_table(routes)
    assert "| Method | Endpoint | Description | Auth |" in table
    assert "| **GET** | `/test` | Test endpoint | None |" in table


def test_search_routes():
    # Search for something known in routes structure (e.g. "auth")
    results = search_routes("auth")
    assert isinstance(results, list)
    # Check that search results match the query
    for r in results:
        match = (
            "auth" in r["path"].lower()
            or "auth" in r["description"].lower()
            or "auth" in r["router"].lower()
        )
        assert match


def test_answer_faq():
    # Test a few predefined QA keys
    ans1 = answer_faq("How do I get all students in a section?")
    assert "/api/v1/sections/{section}/students" in ans1

    ans2 = answer_faq("I need to submit attendance manually for a session")
    assert "/api/v1/attendance/manual" in ans2

    ans3 = answer_faq("How does an edge node send attendance events?")
    assert "/api/v1/webhook/attendance" in ans3

    ans4 = answer_faq("unknown question")
    assert "Try one of the dropdown questions" in ans4



# ── route_analyzer.py Tests ───────────────────────────────────────────────────

def test_routers_structure():
    assert len(ROUTERS) > 0
    for name, data in ROUTERS.items():
        assert "file" in data
        assert "routes" in data
        assert "examples" in data


def test_all_routes_flattened():
    assert len(ALL_ROUTES) > 0
    for r in ALL_ROUTES:
        assert "router" in r
        assert "method" in r
        assert "path" in r
        assert "description" in r
        assert "auth" in r


def test_get_routes_with_fallback(monkeypatch):
    # Simulate server offline to test fallback to static ROUTERS dictionary
    import requests
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: (_ for _ in ()).throw(requests.RequestException("Offline")))
    res = get_routes_with_fallback()
    assert len(res) > 0
    assert "Auth" in res or "Authentication" in res
