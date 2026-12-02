"""Apache Superset config for EAIP embedded dashboards (PRD baseline)."""

import os

# Compose supplies this; Superset reads config from this module, not directly
# from arbitrary environment variables.
SQLALCHEMY_DATABASE_URI = os.environ["SQLALCHEMY_DATABASE_URI"]

FEATURE_FLAGS = {
    "EMBEDDED_SUPERSET": True,
    "ALERT_REPORTS": True,
}

# Read-only embedded viewer role — must NOT grant SQL Lab access.
GUEST_ROLE_NAME = "Gamma"
GUEST_TOKEN_JWT_SECRET = os.environ["SUPERSET_GUEST_SECRET"]
GUEST_TOKEN_JWT_ALGO = "HS256"
GUEST_TOKEN_JWT_EXP_SECONDS = 300  # Short 5-minute TTL

ENABLE_CORS = True
CORS_OPTIONS = {"origins": ["http://localhost:3000"]}

# Restrict via CSP frame-ancestors in production.
HTTP_HEADERS = {"X-Frame-Options": "ALLOWALL"}

SECRET_KEY = os.environ.get("SUPERSET_SECRET_KEY", "change-me")
