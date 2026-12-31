"""
Supabase Auth client initialization and helpers (Week 2 / Assignment A4).
"""

import logging
import os
from typing import Optional

from dotenv import load_dotenv
from supabase import Client, ClientOptions, create_client

load_dotenv()

logger = logging.getLogger("todo_api.auth")

_supabase_client: Optional[Client] = None


def is_supabase_configured() -> bool:
    """Returns True when non-placeholder SUPABASE_URL and SUPABASE_KEY are set."""
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_KEY", "").strip()
    if not url or not key:
        return False
    if "your-project-ref" in url or "your-supabase-anon-key" in key:
        return False
    return True


def init_supabase() -> Optional[Client]:
    """Initializes the stateless Supabase client from environment variables."""
    global _supabase_client
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_KEY", "").strip()
    if not is_supabase_configured():
        _supabase_client = None
        logger.warning(
            "Supabase credentials not configured; set SUPABASE_URL and SUPABASE_KEY in .env to enable auth endpoints."
        )
        return None

    # Disable client-side session persistence so one backend instance never shares sessions across users.
    options = ClientOptions(auto_refresh_token=False, persist_session=False)
    _supabase_client = create_client(url, key, options=options)
    logger.info("Server running and connected to Supabase (%s)", url)
    return _supabase_client


def get_supabase_client() -> Client:
    """Returns the initialized Supabase client or raises RuntimeError if unconfigured."""
    if _supabase_client is None:
        client = init_supabase()
        if client is None:
            raise RuntimeError(
                "Supabase is not configured. Set SUPABASE_URL and SUPABASE_KEY in .env."
            )
    return _supabase_client
