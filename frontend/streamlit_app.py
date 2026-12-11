import html
import os
import re
from pathlib import Path

import requests
import streamlit as st


API_URL = os.getenv("BRAINBOX_API_URL", "http://127.0.0.1:8000")
FRONTEND_DIR = Path(__file__).resolve().parent
dashboard_css = (FRONTEND_DIR / "dashboard.css").read_text(encoding="utf-8")

st.set_page_config(page_title="BrainBox AI", page_icon="🧠", layout="wide")

BRAND_ICON = """
<span class="bb-brand-mark" aria-hidden="true">
  <svg viewBox="0 0 24 24">
    <path d="M12 4.5a3 3 0 0 0-5.7 1.2A3.5 3.5 0 0 0 5 12a3.5 3.5 0 0 0 2.4 5.9A3 3 0 0 0 12 19.5"/>
    <path d="M12 4.5a3 3 0 0 1 5.7 1.2A3.5 3.5 0 0 1 19 12a3.5 3.5 0 0 1-2.4 5.9 3 3 0 0 1-4.6 1.6"/>
    <path d="M12 4.5v15M8.2 9.2c1.7 0 2.7 1 3.8 2.2m3.8-2.2c-1.7 0-2.7 1-3.8 2.2"/>
  </svg>
</span>
"""

def api_error(response):
    try:
        body = response.json()
        detail = body.get("detail", body)
        if isinstance(detail, dict) and "error" in detail:
            return detail["error"]["message"]
        if isinstance(detail, dict):
            return detail.get("message", detail.get("msg", response.text))
        if isinstance(detail, list):
            messages = [
                item.get("msg", "Invalid input")
                for item in detail
                if isinstance(item, dict)
            ]
            return "; ".join(messages) or response.text
        return str(detail) if detail else response.text
    except ValueError:
        return "The server returned an unexpected response."


def api_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _submit_login() -> None:
    email = str(st.session_state.get("login_email", "")).strip()
    password = st.session_state.get("login_password", "")
    try:
        response = requests.post(
            f"{API_URL}/auth/login",
            json={"email": email, "password": password},
            timeout=15,
        )
        if response.ok:
            result = response.json()
            st.session_state["auth_token"] = result["token"]
            st.session_state.pop("demo_token", None)
            st.session_state["auth_notice"] = ("success", "Welcome back to BrainBox.")
            st.session_state["pending_auth_view"] = "dashboard"
            st.session_state["messages"] = []
        else:
            st.session_state["auth_notice"] = ("error", api_error(response))
    except requests.RequestException:
        st.session_state["auth_notice"] = (
            "error",
            "Could not connect to the BrainBox server. Please try again.",
        )
    finally:
        st.session_state.pop("login_password", None)


def _submit_registration() -> None:
    try:
        response = requests.post(
            f"{API_URL}/auth/register",
            json={
                "full_name": st.session_state.get("signup_full_name", ""),
                "email": st.session_state.get("signup_email", ""),
                "password": st.session_state.get("signup_password", ""),
                "confirm_password": st.session_state.get(
                    "signup_confirm_password", ""
                ),
            },
            timeout=15,
        )
        if response.ok:
            result = response.json()
            st.session_state["auth_token"] = result["token"]
            st.session_state.pop("demo_token", None)
            st.session_state["auth_notice"] = (
                "success",
                f"Your account is ready. Welcome, {result['user']['full_name']}!",
            )
            st.session_state["pending_auth_view"] = "dashboard"
            st.session_state["messages"] = []
        else:
            st.session_state["auth_notice"] = ("error", api_error(response))
    except requests.RequestException:
        st.session_state["auth_notice"] = (
            "error",
            "Could not connect to the BrainBox server. Please try again.",
        )
    finally:
        st.session_state.pop("signup_password", None)
        st.session_state.pop("signup_confirm_password", None)


def render_auth_page(mode: str) -> None:
    st.markdown(f"<style>{dashboard_css}</style>", unsafe_allow_html=True)
    promo_heading = (
        "Start Building Your Brain."
        if mode == "signup"
        else "Welcome Back to Your Brain."
    )
    promo_message = (
        "Create a private workspace for your documents and the answers they hold."
        if mode == "signup"
        else "Your documents, insights, and knowledge are just one login away."
    )
    st.markdown(
        '<div class="bb-auth-back"><a href="?view=home">← Back to BrainBox</a></div>',
        unsafe_allow_html=True,
    )
    promo_column, form_column = st.columns([1.05, 0.95], gap="large")
    with promo_column:
        st.markdown(
            f'<div class="bb-auth-promo">{BRAND_ICON}'
            '<div class="bb-auth-kicker">YOUR PERSONAL AI BRAIN</div>'
            f'<h1>{promo_heading}</h1>'
            f'<p>{promo_message}</p>'
            '<div class="bb-auth-preview"><div class="bb-auth-preview-file">'
            '<span>PDF</span> Research_Report.pdf</div>'
            '<div class="bb-auth-preview-question">What are the key findings?</div>'
            '<div class="bb-auth-preview-answer">BrainBox searches your documents '
            'and shows the sources behind its answer.</div></div></div>',
            unsafe_allow_html=True,
        )
    with form_column:
        with st.container(border=True, key="auth_form_card"):
            if mode == "login":
                st.markdown(
                    '<div class="bb-auth-title">Welcome Back</div>'
                    '<p class="bb-auth-subtitle">Log in to continue exploring your knowledge.</p>',
                    unsafe_allow_html=True,
                )
                email = st.text_input(
                    "Email Address",
                    placeholder="Enter your email address",
                    key="login_email",
                )
                show_password = st.checkbox(
                    "Show password", key="login_show_password"
                )
                password = st.text_input(
                    "Password",
                    placeholder="Enter your password",
                    type="default" if show_password else "password",
                    key="login_password",
                )
                st.button(
                    "Log In →",
                    type="primary",
                    use_container_width=True,
                    disabled=not email.strip() or not password,
                    on_click=_submit_login,
                )
                st.markdown(
                    '<div class="bb-auth-switch">Don’t have an account? '
                    '<a href="?view=signup">Create one</a></div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    '<div class="bb-auth-title">Create Your BrainBox Account</div>'
                    '<p class="bb-auth-subtitle">Build your personal knowledge workspace '
                    'and make your documents smarter.</p>',
                    unsafe_allow_html=True,
                )
                full_name = st.text_input(
                    "Full Name",
                    placeholder="Enter your full name",
                    key="signup_full_name",
                )
                email = st.text_input(
                    "Email Address",
                    placeholder="Enter your email address",
                    key="signup_email",
                )
                show_password = st.checkbox(
                    "Show passwords", key="signup_show_password"
                )
                password = st.text_input(
                    "Password",
                    placeholder="Create a strong password",
                    type="default" if show_password else "password",
                    key="signup_password",
                )
                confirm_password = st.text_input(
                    "Confirm Password",
                    placeholder="Re-enter your password",
                    type="default" if show_password else "password",
                    key="signup_confirm_password",
                )
                character_classes = (
                    any(char.islower() for char in password),
                    any(char.isupper() for char in password),
                    any(char.isdigit() for char in password),
                    any(not char.isalnum() for char in password),
                )
                password_valid = len(password) >= 8 and sum(character_classes) >= 3
                email_valid = bool(
                    re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip())
                )
                if password:
                    st.caption(
                        "Strong password"
                        if password_valid
                        else "Use at least 8 characters and 3 character types."
                    )
                if confirm_password and password != confirm_password:
                    st.error("The passwords do not match.")
                valid_registration = (
                    bool(full_name.strip())
                    and email_valid
                    and password_valid
                    and password == confirm_password
                )
                st.button(
                    "Create My Account →",
                    type="primary",
                    use_container_width=True,
                    disabled=not valid_registration,
                    on_click=_submit_registration,
                )
                st.markdown(
                    '<div class="bb-auth-switch">Already have an account? '
                    '<a href="?view=login">Log in</a></div>',
                    unsafe_allow_html=True,
                )

        notice = st.session_state.pop("auth_notice", None)
        if notice and st.query_params.get("view") in ("login", "signup"):
            if notice[0] == "error":
                st.error(notice[1])
            else:
                st.success(notice[1])

    st.markdown(
        '<div class="bb-auth-demo">Just visiting? '
        '<a href="?view=demo">Try the live demo</a></div>',
        unsafe_allow_html=True,
    )


def queue_question(question: str) -> None:
    st.session_state["pending_question"] = question


def render_sources(sources) -> None:
    if not sources:
        return

    st.markdown('<div class="bb-source-heading">Sources</div>', unsafe_allow_html=True)
    for source in sources:
        filename = str(source.get("filename", "Source document"))
        extension = Path(filename).suffix.lstrip(".").upper() or "FILE"
        safe_filename = html.escape(filename)
        with st.container(border=True):
            source_file, source_page = st.columns([5, 1])
            with source_file:
                st.markdown(
                    f'<span class="bb-file-badge">{html.escape(extension)}</span> '
                    f'<span class="bb-doc-name">{safe_filename}</span>',
                    unsafe_allow_html=True,
                )
            with source_page:
                page_number = source.get("page_number")
                if page_number is not None:
                    st.caption(f"Page {page_number}")


def send_question(question: str, document_id, token: str) -> None:
    st.session_state.messages.append({"role": "user", "content": question})
    try:
        response = requests.post(
            f"{API_URL}/chat/ask",
            json={"question": question, "document_id": document_id},
            headers=api_headers(token),
            timeout=60,
        )
        if response.ok:
            result = response.json()
            st.session_state.messages.append(
                {
                    "role": "assistant",
                    "content": result["answer"],
                    "sources": result.get("sources", []),
                }
            )
        else:
            st.session_state.messages.append(
                {
                    "role": "assistant",
                    "content": api_error(response),
                    "sources": [],
                }
            )
    except requests.RequestException as exc:
        st.session_state.messages.append(
            {
                "role": "assistant",
                "content": f"Could not reach the backend: {exc}",
                "sources": [],
            }
        )

pending_view = st.session_state.pop("pending_auth_view", None)
if pending_view:
    st.query_params["view"] = pending_view
    st.rerun()

view = st.query_params.get("view", "home")
if view in ("login", "signup"):
    render_auth_page(view)
    st.stop()

if view not in ("dashboard", "demo"):
    st.markdown(
        """
        <style>
        .stApp { background: #ffffff; }
        div[data-testid="stMainBlockContainer"] {
            max-width: 100%;
            padding: 0 !important;
        }
        div[data-testid="stToolbar"],
        header[data-testid="stHeader"],
        .stDeployButton,
        section[data-testid="stSidebar"] {
            display: none !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    landing_page = (FRONTEND_DIR / "landing_page.html").read_text(encoding="utf-8")
    style_block, page_body = landing_page.split("</style>", maxsplit=1)
    page_body = "\n".join(
        line.lstrip() for line in page_body.splitlines() if line.strip()
    )
    st.markdown(f"{style_block}</style>\n{page_body}", unsafe_allow_html=True)
    st.stop()

st.markdown(f"<style>{dashboard_css}</style>", unsafe_allow_html=True)

if view == "demo":
    previous_user_token = st.session_state.pop("auth_token", None)
    if previous_user_token:
        try:
            logout_response = requests.post(
                f"{API_URL}/auth/logout",
                headers=api_headers(previous_user_token),
                timeout=10,
            )
            if not logout_response.ok:
                st.session_state["auth_notice"] = (
                    "warning",
                    "Your previous account session could not be revoked; it has been removed from this browser.",
                )
        except requests.RequestException:
            st.session_state["auth_notice"] = (
                "warning",
                "The server could not revoke your previous session, but its token has been removed from this browser.",
            )
        st.session_state.pop("messages", None)
        st.session_state.pop("active_principal_id", None)
    token = st.session_state.get("demo_token")
    profile_response = None
    if token:
        try:
            profile_response = requests.get(
                f"{API_URL}/auth/me",
                headers=api_headers(token),
                timeout=10,
            )
        except requests.RequestException:
            st.error("Could not connect to the BrainBox server.")
            st.stop()
        if not profile_response.ok:
            token = None
            st.session_state.pop("demo_token", None)
    if not token:
        try:
            response = requests.post(f"{API_URL}/auth/demo", timeout=120)
        except requests.RequestException:
            st.error("Could not connect to the BrainBox server.")
            st.stop()
        if not response.ok:
            st.error(api_error(response))
            st.stop()
        token = response.json()["token"]
        st.session_state["demo_token"] = token
        try:
            profile_response = requests.get(
                f"{API_URL}/auth/me",
                headers=api_headers(token),
                timeout=10,
            )
        except requests.RequestException:
            st.error("Could not connect to the BrainBox server.")
            st.stop()
else:
    token = st.session_state.get("auth_token")
    if not token:
        st.query_params["view"] = "login"
        st.rerun()
    try:
        profile_response = requests.get(
            f"{API_URL}/auth/me",
            headers=api_headers(token),
            timeout=10,
        )
    except requests.RequestException:
        st.error("Could not connect to the BrainBox server.")
        st.stop()
    if not profile_response.ok:
        st.session_state.pop("auth_token", None)
        st.session_state["auth_notice"] = (
            "error",
            "Your session expired. Please log in again.",
        )
        st.query_params["view"] = "login"
        st.rerun()

if profile_response is None or not profile_response.ok:
    st.session_state.pop("demo_token", None)
    st.error("The demo session expired. Please open the demo again.")
    st.stop()

profile = profile_response.json()
principal = profile["user"]
is_demo = profile["kind"] == "demo"
if st.session_state.get("active_principal_id") != principal["id"]:
    st.session_state["messages"] = []
    st.session_state.pop("search_scope", None)
    st.session_state.pop("pending_question", None)
    st.session_state["active_principal_id"] = principal["id"]
if "messages" not in st.session_state:
    st.session_state.messages = []


documents = []
documents_error = None
config = {}
try:
    document_response = requests.get(
        f"{API_URL}/documents",
        headers=api_headers(token),
        timeout=10,
    )
    if document_response.ok:
        documents = document_response.json().get("documents", [])
    else:
        documents_error = api_error(document_response)
except requests.RequestException:
    documents_error = "FastAPI backend is offline."

try:
    config_response = requests.get(f"{API_URL}/config", timeout=10)
    if config_response.ok:
        config = config_response.json()
except requests.RequestException:
    pass

searchable_documents = [
    document for document in documents if document["status"] == "indexed"
]
filename_counts = {}
for document in searchable_documents:
    filename = document["filename"]
    filename_counts[filename] = filename_counts.get(filename, 0) + 1

scope_options = {"All documents": None}
for document in searchable_documents:
    filename = document["filename"]
    label = filename
    if filename_counts[filename] > 1:
        label = f"{filename} ({document['document_id'][-6:]})"
    scope_options[label] = document["document_id"]

if st.session_state.get("search_scope") not in scope_options:
    st.session_state.pop("search_scope", None)

with st.sidebar:
    st.markdown(
        f'<div class="bb-brand">{BRAND_ICON}<span class="bb-brand-name">BrainBox AI</span></div>'
        '<p class="bb-side-tagline">Your Personal AI Brain</p>',
        unsafe_allow_html=True,
    )

    if st.button("+ New Chat", type="primary", use_container_width=True):
        st.session_state.messages = []
        st.session_state.pop("pending_question", None)

    dashboard_href = "?view=demo" if is_demo else "?view=dashboard"
    st.markdown(
        f"""
        <nav class="bb-side-nav" aria-label="Workspace navigation">
          <a class="bb-active" href="{dashboard_href}"><span class="bb-nav-mark">▦</span>Dashboard</a>
          <a href="#documents"><span class="bb-nav-mark">▤</span>My Documents</a>
        </nav>
        <div id="documents" class="bb-side-label">YOUR KNOWLEDGE</div>
        """,
        unsafe_allow_html=True,
    )
    if is_demo:
        st.markdown(
            '<div class="bb-demo-badge">DEMO MODE</div>'
            '<p class="bb-upload-note">Explore the sample workspace and add '
            'temporary documents. No account is required.</p>'
            '<a class="bb-sidebar-upload" href="#upload-document">↑ Upload Document</a>',
            unsafe_allow_html=True,
        )
        if st.button("Create Your Free Account", use_container_width=True):
            st.query_params["view"] = "signup"
            st.rerun()
    else:
        st.markdown('<p class="bb-side-label">ADD DOCUMENTS</p>', unsafe_allow_html=True)
        st.markdown(
            '<p class="bb-upload-note">Add PDF or TXT files to your personal workspace.</p>'
            '<a class="bb-sidebar-upload" href="#upload-document">↑ Upload Document</a>',
            unsafe_allow_html=True,
        )
        legacy_claim = profile.get("legacy_claim", {})
        if legacy_claim.get("eligible"):
            st.markdown('<p class="bb-side-label">EXISTING DOCUMENTS</p>', unsafe_allow_html=True)
            st.caption(
                "Verify your email to add files from the earlier workspace to this account."
            )
            if st.button("Email me a verification code", use_container_width=True):
                try:
                    response = requests.post(
                        f"{API_URL}/auth/legacy-documents/request-code",
                        headers=api_headers(token),
                        timeout=20,
                    )
                    if response.ok:
                        st.session_state["legacy_claim_code_sent"] = True
                        st.success(response.json()["message"])
                    else:
                        st.error(api_error(response))
                except requests.RequestException:
                    st.error("Could not connect to the BrainBox server.")
            if st.session_state.get("legacy_claim_code_sent"):
                claim_code = st.text_input(
                    "Verification code",
                    key="legacy_claim_code",
                    type="password",
                )
                if st.button(
                    "Verify and claim documents",
                    disabled=not claim_code,
                    use_container_width=True,
                ):
                    try:
                        response = requests.post(
                            f"{API_URL}/auth/legacy-documents/claim",
                            json={"code": claim_code},
                            headers=api_headers(token),
                            timeout=20,
                        )
                        if response.ok:
                            st.session_state.pop("legacy_claim_code", None)
                            st.session_state.pop("legacy_claim_code_sent", None)
                            st.toast(response.json()["message"])
                            st.rerun()
                        else:
                            st.error(api_error(response))
                    except requests.RequestException:
                        st.error("Could not connect to the BrainBox server.")

    st.markdown(
        f'<div class="bb-side-label">INDEXED DOCUMENTS '
        f'<span style="float:right;color:#2563eb">{len(searchable_documents)}</span>'
        "</div>",
        unsafe_allow_html=True,
    )

    if documents_error:
        st.warning(documents_error)
    elif not documents:
        st.caption("No documents indexed yet.")

    for document in documents:
        filename = str(document.get("filename", "Untitled document"))
        extension = str(document.get("file_type", Path(filename).suffix)).upper()
        status = str(document.get("status", "failed")).lower()
        status_label = {
            "indexed": "Ready",
            "processing": "Processing",
            "failed": "Failed",
        }.get(status, status.title())

        with st.container(border=True):
            row_label, row_action = st.columns([5, 1])
            with row_label:
                st.markdown(
                    f'<span class="bb-file-badge">{html.escape(extension)}</span> '
                    f'<span class="bb-doc-name" title="{html.escape(filename, quote=True)}">'
                    f"{html.escape(filename)}</span>",
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f'<span class="bb-status bb-status-{html.escape(status)}">'
                    f"{html.escape(status_label)}</span>",
                    unsafe_allow_html=True,
                )
                if status == "failed" and document.get("error_message"):
                    st.caption(document["error_message"])
            with row_action:
                if st.button(
                    "Delete",
                    key=f"delete_{document['document_id']}",
                    help=f"Delete {filename}",
                ):
                    try:
                        response = requests.delete(
                            f"{API_URL}/documents/{document['document_id']}",
                            headers=api_headers(token),
                            timeout=30,
                        )
                        if response.ok:
                            st.toast(f"{filename} deleted.")
                            st.rerun()
                        else:
                            st.error(api_error(response))
                    except requests.RequestException as exc:
                        st.error(f"Could not delete document: {exc}")

with st.sidebar:
    if st.button("Clear conversation", use_container_width=True):
        st.session_state.messages = []
        st.session_state.pop("pending_question", None)

st.markdown(
    '<div style="padding: 0.25rem 0 0.5rem;">'
    '<a href="?view=home" style="color:#64748b;font-size:12px;text-decoration:none">'
    "← Back to BrainBox home</a></div>",
    unsafe_allow_html=True,
)

title_column, scope_column, account_column = st.columns([4.3, 1.8, 2])
with title_column:
    st.markdown(
        '<div class="bb-workspace-title">BrainBox Workspace</div>'
        '<p class="bb-workspace-subtitle">Ask questions. Discover knowledge.</p>',
        unsafe_allow_html=True,
    )
    if is_demo:
        st.markdown(
            '<div class="bb-demo-banner"><strong>DEMO MODE</strong> '
            'You are exploring a sample BrainBox workspace. No account is required.</div>',
            unsafe_allow_html=True,
        )
with scope_column:
    st.markdown('<p class="bb-scope-label">Search in</p>', unsafe_allow_html=True)
    selected_label = st.selectbox(
        "Search in",
        list(scope_options.keys()),
        label_visibility="collapsed",
        key="search_scope",
    )
selected_document_id = scope_options[selected_label]

with account_column:
    if is_demo:
        if st.button(
            "Create Your Free Account",
            key="demo_create_account_header",
            use_container_width=True,
        ):
            st.query_params["view"] = "signup"
            st.rerun()
    else:
        st.markdown(
            f'<div class="bb-account-name">{html.escape(principal["full_name"] or "")}</div>'
            f'<div class="bb-account-email">{html.escape(principal["email"] or "")}</div>',
            unsafe_allow_html=True,
        )
        if st.button("Log out", key="logout", use_container_width=True):
            try:
                response = requests.post(
                    f"{API_URL}/auth/logout",
                    headers=api_headers(token),
                    timeout=10,
                )
            except requests.RequestException:
                st.error("Could not connect to BrainBox to end your session.")
            else:
                if response.ok:
                    for key in (
                        "auth_token",
                        "demo_token",
                        "messages",
                        "active_principal_id",
                        "search_scope",
                        "pending_question",
                        "legacy_claim_code_sent",
                        "legacy_claim_code",
                    ):
                        st.session_state.pop(key, None)
                    st.query_params["view"] = "home"
                    st.rerun()
                st.error(api_error(response))

auth_notice = st.session_state.pop("auth_notice", None)
if auth_notice:
    if auth_notice[0] == "success" and not is_demo:
        st.success(auth_notice[1])
    elif auth_notice[0] == "warning":
        st.warning(auth_notice[1])

max_upload_mb = config.get("max_upload_mb")
upload_note = (
    f"PDF and TXT · Up to {max_upload_mb} MB per file"
    if max_upload_mb
    else "PDF and TXT files"
)
upload_description = (
    "Add a PDF or TXT file to your temporary demo workspace."
    if is_demo
    else "Add a PDF or TXT file to your personal knowledge workspace."
)
st.markdown(
    '<div id="upload-document" class="bb-upload-card">'
    '<div class="bb-upload-icon" aria-hidden="true">↑</div>'
    '<div><div class="bb-upload-title">Upload Document</div>'
    f"<p>{upload_description}</p></div></div>",
    unsafe_allow_html=True,
)
with st.form("main_upload_document_form", clear_on_submit=True):
    uploaded = st.file_uploader(
        upload_note,
        type=["pdf", "txt"],
        help="Files are stored locally and indexed for document search.",
        max_upload_size=max_upload_mb,
    )
    upload_submitted = st.form_submit_button(
        "Upload and index document",
        type="primary",
        use_container_width=True,
    )

if upload_submitted and uploaded is not None:
    with st.spinner("Reading and indexing your document..."):
        try:
            response = requests.post(
                f"{API_URL}/documents/upload",
                files={
                    "file": (
                        uploaded.name,
                        uploaded.getvalue(),
                        uploaded.type,
                    )
                },
                headers=api_headers(token),
                timeout=120,
            )
            if response.ok:
                result = response.json()
                st.session_state["upload_flash"] = (
                    "success",
                    f"{result['filename']} is ready "
                    f"({result['chunks_created']} sections indexed).",
                )
                st.rerun()
            else:
                st.session_state["upload_flash"] = (
                    "error",
                    api_error(response),
                )
                st.rerun()
        except requests.RequestException as exc:
            st.session_state["upload_flash"] = (
                "error",
                f"Could not reach the backend: {exc}",
            )
            st.rerun()
elif upload_submitted:
    st.error("Choose a PDF or TXT file first.")

upload_flash = st.session_state.pop("upload_flash", None)
if upload_flash:
    level, message = upload_flash
    if level == "success":
        st.success(message)
    else:
        st.error(message)

if documents_error:
    st.warning(documents_error)
elif not searchable_documents:
    empty_message = (
        "Ask a question about the sample BrainBox documents."
        if is_demo
        else "Upload your first document above to start asking questions."
    )
    st.markdown(
        '<div class="bb-empty-docs"><strong>Your knowledge base is empty.</strong>'
        + empty_message
        + "</div>",
        unsafe_allow_html=True,
    )

if not st.session_state.messages:
    st.markdown(
        f'<div class="bb-welcome"><span class="bb-welcome-mark">{BRAND_ICON}'
        "</span><h1>Your Knowledge, One Question Away.</h1>"
        "<p>Ask about your uploaded documents. BrainBox searches for relevant "
        "information and returns answers with source references when available.</p></div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="bb-suggestions-label">Try asking</div>',
        unsafe_allow_html=True,
    )
    suggestions = (
        [
            "What is BrainBox AI and how does it work?",
            "Explain the RAG architecture used in this project.",
            "Which technologies are used in BrainBox?",
        ]
        if is_demo
        else [
            "Summarize my uploaded documents.",
            "What are the key concepts in my notes?",
            "Find important points for revision.",
        ]
    )
    suggestion_columns = st.columns(3)
    for index, (column, suggestion) in enumerate(zip(suggestion_columns, suggestions)):
        with column:
            st.button(
                suggestion,
                key=f"suggested_question_{index}",
                use_container_width=True,
                on_click=queue_question,
                args=(suggestion,),
            )
else:
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message["role"] == "assistant":
                render_sources(message.get("sources", []))

st.markdown(
    '<p class="bb-privacy-note">Relevant document excerpts are sent to Groq '
    "when BrainBox uses them to prepare an answer.</p>",
    unsafe_allow_html=True,
)

typed_question = st.chat_input("Ask anything about your documents...", key="chat_input")
suggested_question = st.session_state.pop("pending_question", None)
question = typed_question if typed_question is not None else suggested_question
if question:
    with st.spinner("Searching your knowledge and preparing an answer..."):
        send_question(question, selected_document_id, token)
    st.rerun()
