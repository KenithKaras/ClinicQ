from supabase import create_client, Client
from app.core.config import settings

# Service Role client: EXCLUSIVELY used on backend
supabase_admin: Client = create_client(
    supabase_url=settings.SUPABASE_URL,
    supabase_key=settings.SUPABASE_SERVICE_ROLE_KEY,
)

# Anon client: for testing or unprivileged queries
supabase_anon: Client = create_client(
    supabase_url=settings.SUPABASE_URL,
    supabase_key=settings.SUPABASE_ANON_KEY,
)
