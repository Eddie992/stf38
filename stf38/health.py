"""Liveness check for Docker / uptime monitors: GET /api/health/ -> 200 {"status": "ok"}."""
from django.db import connection
from django.http import JsonResponse


def health(request):
    try:
        connection.ensure_connection()
    except Exception:  # any DB failure means "not healthy"
        return JsonResponse({"status": "error", "database": "unreachable"}, status=503)
    return JsonResponse({"status": "ok"})
