import sys
from pathlib import Path

import gradio as gr
from src.route_analyzer import (
    ACCESS_HEADERS,
    ACCESS_MATRIX,
    ROUTERS,
    get_routes_with_fallback,
)
from tools import answer_faq, format_json, format_route_table, search_routes

# Add root to path for smartclass_common imports
sys.path.append(str(Path(__file__).parent.parent))
from smartclass_common.logging import setup_agent_logging

__version__ = "1.1.0"
logger = setup_agent_logging("api_route_navigator")

# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# 3. PRE-COMPUTED INITIAL VALUES (helpers are now defined)
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

# Try to get live routes, fallback to static
LIVE_ROUTERS = get_routes_with_fallback()

INIT_EX_ROUTER = "Authentication"
INIT_EX_KEY = "login"
INIT_EX_DATA = LIVE_ROUTERS.get(INIT_EX_ROUTER, ROUTERS[INIT_EX_ROUTER])[
    "examples"
].get(INIT_EX_KEY, {})
INIT_EX_TITLE = INIT_EX_DATA.get("title", "")
INIT_EX_REQ = format_json(INIT_EX_DATA.get("request"))
INIT_EX_RESP = format_json(INIT_EX_DATA.get("response", {}))
INIT_EX_HDR = format_json(INIT_EX_DATA.get("headers", {}))
INIT_EX_QRY = INIT_EX_DATA.get("query_params", "")

INIT_RT_DATA = LIVE_ROUTERS.get(INIT_EX_ROUTER, ROUTERS[INIT_EX_ROUTER])
INIT_RT_TABLE = format_route_table(
    [
        {"router": INIT_EX_ROUTER, "method": m, "path": p, "description": d, "auth": a}
        for m, p, d, a in INIT_RT_DATA["routes"]
    ]
)
INIT_RT_FILE = INIT_RT_DATA["file"]

INIT_ANSWER = answer_faq("How do I get all students in a section?")


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# 4. UI
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

with gr.Blocks(title="API Route Navigator", theme=gr.themes.Soft()) as demo:
    gr.Markdown(
        """
    # API Route Navigator Agent
    **Quick navigation & documentation for the VFSTR Attendance API (100+ endpoints)**
    """
    )

    with gr.Tabs():

        # Tab 1: Route Explorer
        with gr.TabItem("Route Explorer"):
            gr.Markdown(
                "Browse all endpoints by router module. Use the search box to filter across all routes."
            )

            with gr.Row():
                search_box = gr.Textbox(
                    label="Search routes",
                    placeholder="e.g. 'attendance', 'bulk', 'section', 'POST'...",
                    scale=3,
                )
                search_btn = gr.Button("Search", scale=1, variant="primary")

            search_results = gr.Markdown()

            def do_search(q):
                routes = search_routes(q)
                return format_route_table(routes)

            search_btn.click(do_search, inputs=search_box, outputs=search_results)
            search_box.submit(do_search, inputs=search_box, outputs=search_results)

            gr.Markdown("---\n### Browse by Router")

            router_dropdown = gr.Dropdown(
                choices=list(ROUTERS.keys()),
                value=INIT_EX_ROUTER,
                label="Select Router",
            )
            router_table = gr.Markdown(value=INIT_RT_TABLE)
            router_file = gr.Textbox(
                label="Source Files", value=INIT_RT_FILE, interactive=False
            )

            def show_router(name):
                data = ROUTERS[name]
                file_info = data["file"]
                routes = data["routes"]
                md = format_route_table(
                    [
                        {
                            "router": name,
                            "method": m,
                            "path": p,
                            "description": d,
                            "auth": a,
                        }
                        for m, p, d, a in routes
                    ]
                )
                return md, file_info

            router_dropdown.change(
                show_router, inputs=router_dropdown, outputs=[router_table, router_file]
            )

        # Tab 2: Endpoint Finder (Q&A)
        with gr.TabItem("Endpoint Finder"):
            gr.Markdown(
                "Ask a natural-language question and get the exact endpoint, method, auth requirements, and a copy-paste curl snippet."
            )

            faq_dropdown = gr.Dropdown(
                label="Common Questions",
                choices=[
                    "How do I get all students in a section?",
                    "I need to submit attendance manually for a session",
                    "How does an edge node send attendance events?",
                    "How do I bulk import students?",
                    "How do I check system health?",
                    "How do I get dashboard statistics?",
                    "How do I login and get a token?",
                    "How do I export an attendance report?",
                    "How do I submit an OD request as a student?",
                    "How do I list timetable slots?",
                ],
                value="How do I get all students in a section?",
            )

            answer_md = gr.Markdown(value=INIT_ANSWER)
            faq_dropdown.change(answer_faq, inputs=faq_dropdown, outputs=answer_md)

        # â"€â"€ Tab 3: Auth & Roles â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
        with gr.TabItem("Auth & Roles"):
            gr.Markdown(
                """
            ## Authentication Flow
            1. **Login** â†' `POST /api/v1/auth/login` â†' receive `access_token` + `refresh_token`
            2. **Use token** â†' Include `Authorization: Bearer <access_token>` in every request
            3. **Refresh** â†' `POST /api/v1/auth/refresh` when token expires
            4. **Logout** â†' `POST /api/v1/auth/logout`

            ### Role Hierarchy
            ```
            superadmin > admin > hod > faculty > student
            ```
            """
            )

            gr.DataFrame(
                value=ACCESS_MATRIX,
                headers=ACCESS_HEADERS,
                label="Role-Based Access Matrix",
                interactive=False,
            )

            gr.Markdown(
                """
            ### Required Header
            ```
            Authorization: Bearer <access_token>
            ```
            ### Edge Node Webhooks
            ```
            X-Device-ID: <device_id>
            X-API-Key: <device_key>
            ```
            """
            )

        # â"€â"€ Tab 4: Request / Response Examples â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
        with gr.TabItem("Examples"):
            example_router = gr.Dropdown(
                choices=[k for k, v in ROUTERS.items() if v.get("examples")],
                value=INIT_EX_ROUTER,
                label="Select Router",
            )
            example_key = gr.Dropdown(
                label="Select Example",
                choices=list(ROUTERS[INIT_EX_ROUTER]["examples"].keys()),
                value=INIT_EX_KEY,
            )

            example_title = gr.Textbox(
                label="Example", value=INIT_EX_TITLE, interactive=False
            )
            example_request = gr.Code(
                label="Request Body",
                language="json",
                value=INIT_EX_REQ,
                interactive=False,
            )
            example_response = gr.Code(
                label="Response", language="json", value=INIT_EX_RESP, interactive=False
            )
            example_headers = gr.Code(
                label="Headers", language="json", value=INIT_EX_HDR, interactive=False
            )
            example_query = gr.Textbox(
                label="Query / Path Info", value=INIT_EX_QRY, interactive=False
            )

            def update_example_keys(router_name):
                examples = ROUTERS.get(router_name, {}).get("examples", {})
                return gr.Dropdown(choices=list(examples.keys()))

            def show_example(router_name, key):
                ex = ROUTERS.get(router_name, {}).get("examples", {}).get(key, {})
                return (
                    ex.get("title", ""),
                    format_json(ex.get("request")),
                    format_json(ex.get("response", {})),
                    format_json(ex.get("headers", {})),
                    ex.get("query_params", ""),
                )

            example_router.change(
                update_example_keys, inputs=example_router, outputs=example_key
            )
            example_key.change(
                show_example,
                inputs=[example_router, example_key],
                outputs=[
                    example_title,
                    example_request,
                    example_response,
                    example_headers,
                    example_query,
                ],
            )

        # â"€â"€ Tab 5: Full Route Map â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
        with gr.TabItem("Full Route Map"):
            gr.Markdown("Complete listing of every endpoint across all routers.")
            _full_md = "\n\n".join(
                [
                    f"### {name}\n*Source: {data['file']}*\n\n"
                    + format_route_table(
                        [
                            {
                                "router": name,
                                "method": m,
                                "path": p,
                                "description": d,
                                "auth": a,
                            }
                            for m, p, d, a in data["routes"]
                        ]
                    )
                    for name, data in ROUTERS.items()
                ]
            )
            gr.Markdown(value=_full_md)

    gr.Markdown(
        """
    ---
    *Built for the VFSTR Attendance System API v2.1.0 — FastAPI backend with JWT auth & role-based access control.*
    """
    )

if __name__ == "__main__":
    import os

    # Get auth credentials from environment
    auth_user = os.environ.get("AGENT_UI_USER", "admin")
    auth_password = os.environ.get("AGENT_UI_PASSWORD")

    if not auth_password:
        logger.warning("No AGENT_UI_PASSWORD set - agent will be unprotected!")
        auth = None
    else:
        auth = (auth_user, auth_password)
        logger.info(f"Starting API navigator with authentication for user: {auth_user}")

    demo.launch(auth=auth)
