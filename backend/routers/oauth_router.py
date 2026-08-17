"""
/oauth/login  — HTML login page shown to users during MCP OAuth flow.

The MCP SDK handles /.well-known/oauth-authorization-server, /oauth/authorize,
and /oauth/token automatically.  We only need to supply the human-facing login UI.
"""
from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

router = APIRouter(prefix="/oauth", tags=["oauth"])


@router.get("/login", response_class=HTMLResponse)
async def login_page(state: str = ""):
    """Login form shown during MCP OAuth authorization flow."""
    return HTMLResponse(content=_render_login_form(state, error=None))


@router.post("/login", response_class=HTMLResponse)
async def login_submit(
    request: Request,
    state: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
):
    from mcp_oauth_provider import authenticate_user, create_auth_code_for_user

    user = authenticate_user(email, password)
    if user is None:
        return HTMLResponse(content=_render_login_form(state, error="Email hoặc mật khẩu không đúng"))

    try:
        _code, redirect_url = create_auth_code_for_user(state, user.id)
    except ValueError:
        return HTMLResponse(
            content=_render_login_form(state, error="Phiên xác thực đã hết hạn. Vui lòng thử lại."),
            status_code=400,
        )

    if redirect_url:
        return RedirectResponse(url=redirect_url, status_code=302)

    # No redirect URI → show success page (unusual but handle gracefully)
    return HTMLResponse(content=_render_success())


def _render_login_form(state: str, error: str | None) -> str:
    error_html = (
        f'<div class="error">{error}</div>' if error else ""
    )
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Đặt Phòng Họp – Xác thực MCP</title>
  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
      background: linear-gradient(135deg, #1e3a5f 0%, #2563eb 100%);
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 1rem;
    }}
    .card {{
      background: white;
      border-radius: 16px;
      padding: 2.5rem 2rem;
      width: 100%;
      max-width: 400px;
      box-shadow: 0 20px 60px rgba(0,0,0,0.3);
    }}
    .logo {{
      text-align: center;
      margin-bottom: 1.5rem;
    }}
    .logo-icon {{
      width: 56px; height: 56px;
      background: #2563eb;
      border-radius: 14px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      margin-bottom: 0.75rem;
    }}
    .logo-icon svg {{ color: white; }}
    h1 {{ font-size: 1.25rem; font-weight: 700; color: #111827; text-align: center; }}
    .subtitle {{ font-size: 0.8rem; color: #6b7280; text-align: center; margin-top: 0.25rem; margin-bottom: 1.5rem; }}
    .oauth-badge {{
      background: #eff6ff;
      border: 1px solid #bfdbfe;
      border-radius: 8px;
      padding: 0.6rem 0.75rem;
      font-size: 0.78rem;
      color: #1d4ed8;
      margin-bottom: 1.5rem;
      display: flex;
      align-items: center;
      gap: 0.5rem;
    }}
    label {{ display: block; font-size: 0.875rem; font-weight: 500; color: #374151; margin-bottom: 0.35rem; }}
    input[type=email], input[type=password] {{
      width: 100%;
      padding: 0.6rem 0.75rem;
      border: 1px solid #d1d5db;
      border-radius: 8px;
      font-size: 0.9rem;
      outline: none;
      transition: border-color 0.15s, box-shadow 0.15s;
      margin-bottom: 1rem;
    }}
    input:focus {{ border-color: #2563eb; box-shadow: 0 0 0 3px rgba(37,99,235,0.15); }}
    button {{
      width: 100%;
      padding: 0.7rem;
      background: #2563eb;
      color: white;
      border: none;
      border-radius: 8px;
      font-size: 0.95rem;
      font-weight: 600;
      cursor: pointer;
      transition: background 0.15s;
    }}
    button:hover {{ background: #1d4ed8; }}
    .error {{
      background: #fef2f2;
      border: 1px solid #fecaca;
      border-radius: 8px;
      color: #dc2626;
      font-size: 0.85rem;
      padding: 0.6rem 0.75rem;
      margin-bottom: 1rem;
    }}
  </style>
</head>
<body>
  <div class="card">
    <div class="logo">
      <div class="logo-icon">
        <svg width="28" height="28" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>
          <polyline points="9 22 9 12 15 12 15 22"/>
        </svg>
      </div>
      <h1>Đặt Phòng Họp Nội Bộ</h1>
      <p class="subtitle">Đăng nhập để cấp quyền MCP</p>
    </div>
    <div class="oauth-badge">
      <svg width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
        <rect x="3" y="11" width="18" height="11" rx="2" ry="2"/>
        <path d="M7 11V7a5 5 0 0 1 10 0v4"/>
      </svg>
      Phiên OAuth 2.0 – thông tin chỉ dùng để xác thực MCP
    </div>
    {error_html}
    <form method="POST" action="/oauth/login">
      <input type="hidden" name="state" value="{state}">
      <label for="email">Email công ty</label>
      <input type="email" id="email" name="email" placeholder="ten@company.com" required autofocus>
      <label for="password">Mật khẩu</label>
      <input type="password" id="password" name="password" placeholder="Nhập mật khẩu" required>
      <button type="submit">Đăng nhập &amp; Cấp quyền</button>
    </form>
  </div>
</body>
</html>"""


def _render_success() -> str:
    return """<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8">
  <title>Xác thực thành công</title>
  <style>
    body { font-family: system-ui, sans-serif; display: flex; align-items: center;
           justify-content: center; height: 100vh; background: #f0fdf4; }
    .box { background: white; border-radius: 12px; padding: 2rem; text-align: center;
           box-shadow: 0 4px 20px rgba(0,0,0,0.1); }
    h2 { color: #16a34a; }
    p { color: #6b7280; margin-top: 0.5rem; font-size: 0.9rem; }
  </style>
</head>
<body>
  <div class="box">
    <h2>✓ Xác thực thành công</h2>
    <p>Bạn có thể đóng cửa sổ này và quay lại ứng dụng MCP.</p>
  </div>
</body>
</html>"""
