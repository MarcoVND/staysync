def public_link(public_app_url: str, path: str, raw_token: str) -> str:
    """Link of the web app that carries a single-use token, for the emails."""
    return f"{public_app_url.rstrip('/')}{path}?token={raw_token}"
