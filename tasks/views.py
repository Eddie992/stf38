from rest_framework import viewsets, permissions, status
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

    # ── Archive guard ─────────────────────────────────────────────────────────

    def _check_archive_permission(self, request, instance):
        """
        Returns a Response error if the archive transition is not allowed,
        or None if everything is fine.

        Rules:
          - Only the supervisor who created/assigned the task may archive it.
          - The task must already be in 'done' status.
        """
        new_status = request.data.get('status')
        if new_status != Task.STATUS_ARCHIVED:
            return None  # not an archive request, nothing to check

        if instance.created_by != request.user:
            return Response(
                {'detail': 'Only the supervisor who assigned this task can archive it.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        if instance.status != Task.STATUS_DONE:
            return Response(
                {'detail': 'Only completed tasks can be archived.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return None

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        error = self._check_archive_permission(request, instance)
        if error:
            return error
        return super().partial_update(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        error = self._check_archive_permission(request, instance)
        if error:
            return error
        return super().update(request, *args, **kwargs)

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

