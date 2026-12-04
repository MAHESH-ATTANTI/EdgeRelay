import hmac
import os

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


bearer_scheme = HTTPBearer(auto_error=False)


def require_admin(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
):
    expected_token = os.getenv("EDGERELAY_ADMIN_TOKEN")

    if not expected_token or len(expected_token) < 32:
        raise HTTPException(
            status_code=503,
            detail="Admin authentication is not configured securely",
        )

    if credentials is None or not hmac.compare_digest(
        credentials.credentials,
        expected_token,
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing admin credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return "admin"
