from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db.models import Q

from .models import Task
from .serializers import TaskSerializer

SUPERVISOR_ROLES = ('supervisor', 'admin')


def is_supervisor(user):
    """Return True if the user has a supervisor or admin role."""
    try:
        return user.employee_profile.role in SUPERVISOR_ROLES
    except AttributeError:
        return False


class TaskViewSet(viewsets.ModelViewSet):
    """
    Full CRUD for tasks.

    Visibility rules:
      - Employees   : tasks they created OR tasks assigned to them.
      - Supervisors/Admins : all tasks.

    Extra actions:
      GET /api/tasks/my_tasks/       → personal tasks created by the logged-in user (no assignee)
      GET /api/tasks/assigned_to_me/ → tasks a supervisor assigned to the logged-in user
      GET /api/tasks/assigned_by_me/ → tasks the logged-in supervisor assigned to others
    """

    serializer_class = TaskSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if is_supervisor(user):
            return Task.objects.all()
        return Task.objects.filter(Q(created_by=user) | Q(assigned_to=user))

    def perform_create(self, serializer):
        """
        Enforce role-based rules on task creation:
          - Supervisors/admins may set assigned_to freely.
          - Everyone else always gets assigned_to=None (personal tasks only).
        """
        user = self.request.user
        if not is_supervisor(user):
            serializer.save(created_by=user, assigned_to=None)
        else:
            serializer.save(created_by=user)

    # ── Extra read-only endpoints ─────────────────────────────────────────────

    @action(detail=False, methods=['get'], url_path='my_tasks')
    def my_tasks(self, request):
        """Personal tasks created by the current user (no assignee)."""
        qs = Task.objects.filter(created_by=request.user, assigned_to__isnull=True)
        return Response(self.get_serializer(qs, many=True).data)

    @action(detail=False, methods=['get'], url_path='assigned_to_me')
    def assigned_to_me(self, request):
        """Tasks that a supervisor has assigned to the current user."""
        qs = Task.objects.filter(assigned_to=request.user)
        return Response(self.get_serializer(qs, many=True).data)

    @action(detail=False, methods=['get'], url_path='assigned_by_me')
    def assigned_by_me(self, request):
        """Tasks the current supervisor has assigned to others."""
        qs = Task.objects.filter(created_by=request.user, assigned_to__isnull=False)
        return Response(self.get_serializer(qs, many=True).data)

