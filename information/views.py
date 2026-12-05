from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication

from .models import Communication, DepartmentExtension
from .serializers import (
    CommunicationSerializer,
    EmployeeDirectoryPublicSerializer,
    EmployeeDirectoryDetailSerializer,
    DepartmentExtensionSerializer,
)
from users.models import EmployeeProfile
from directory.models import Branch
from .audience import can_modify, can_post, can_post_company, postable_centres, visible_filter


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_role(user):
    """Return the user's role string, or None if no profile exists."""
    try:
        return user.employee_profile.role
    except Exception:
        return None


def _is_supervisor_or_admin(user):
    return _get_role(user) in ('supervisor', 'admin')


# ---------------------------------------------------------------------------
# Communications
# ---------------------------------------------------------------------------

def _resolve_audience(request, current=None):
    """Read scope + service_centre from the request. Returns (scope, centre, error_response)."""
    scope = request.data.get('scope', current.scope if current else Communication.SCOPE_SERVICE_CENTRE)
    if scope == Communication.SCOPE_DEPARTMENT and not (current and current.scope == scope):
        return None, None, Response(
            {'error': 'Department announcements have been replaced by service centre announcements.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if scope not in (Communication.SCOPE_COMPANY, Communication.SCOPE_SERVICE_CENTRE, Communication.SCOPE_DEPARTMENT):
        return None, None, Response({'error': 'Unknown audience.'}, status=status.HTTP_400_BAD_REQUEST)
    centre = None
    if scope == Communication.SCOPE_SERVICE_CENTRE:
        centre_id = request.data.get('service_centre', current.service_centre_id if current else None)
        if not centre_id:
            return None, None, Response({'error': 'Choose a service centre.'}, status=status.HTTP_400_BAD_REQUEST)
        centre = Branch.objects.filter(pk=centre_id, is_active=True).first()
        if centre is None:
            return None, None, Response({'error': 'Unknown service centre.'}, status=status.HTTP_400_BAD_REQUEST)
    return scope, centre, None


class CommunicationListCreateView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes     = [IsAuthenticated]

    def get(self, request):
        """Company-wide + my service centre (+ centres I'm an officer of; all for admins).

        Optional ?service_centre=<id> narrows to one centre (still only if visible).
        """
        qs = Communication.objects.filter(visible_filter(request.user))
        centre = request.query_params.get('service_centre')
        if centre:
            qs = qs.filter(scope=Communication.SCOPE_SERVICE_CENTRE, service_centre_id=centre)
        qs = qs.select_related('author', 'service_centre')
        serializer = CommunicationSerializer(qs, many=True, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        scope, centre, error = _resolve_audience(request)
        if error:
            return error
        if not can_post(request.user, scope, centre):
            msg = ('Only supervisors and admins can post company-wide announcements.'
                   if scope == Communication.SCOPE_COMPANY
                   else "Only this service centre's officers or a system admin can post here.")
            return Response({'error': msg}, status=status.HTTP_403_FORBIDDEN)

        serializer = CommunicationSerializer(data=request.data, context={'request': request})
        if serializer.is_valid():
            serializer.save(author=request.user, scope=scope, service_centre=centre, department=None)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class CommunicationAudiencesView(APIView):
    """Where the current user may post: drives the audience picker."""
    authentication_classes = [JWTAuthentication]
    permission_classes     = [IsAuthenticated]

    def get(self, request):
        profile = getattr(request.user, 'employee_profile', None)
        home = profile.service_centre if profile else None
        return Response({
            'company': can_post_company(request.user),
            'service_centres': [{'id': b.id, 'name': b.name} for b in postable_centres(request.user)],
            'home_service_centre': {'id': home.id, 'name': home.name} if home else None,
        })


class CommunicationDetailView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes     = [IsAuthenticated]

    def _get_object(self, request, pk):
        # Only announcements the user can see exist for them.
        return get_object_or_404(Communication.objects.filter(visible_filter(request.user)), pk=pk)

    def get(self, request, pk):
        comm = self._get_object(request, pk)
        return Response(CommunicationSerializer(comm, context={'request': request}).data, status=status.HTTP_200_OK)

    def put(self, request, pk):
        comm = self._get_object(request, pk)
        if not can_modify(request.user, comm):
            return Response({'error': 'Unauthorized.'}, status=status.HTTP_403_FORBIDDEN)
        scope, centre, error = _resolve_audience(request, current=comm)
        if error:
            return error
        moved = (scope, centre.id if centre else None) != (comm.scope, comm.service_centre_id)
        if moved and not can_post(request.user, scope, centre):
            return Response({'error': 'You cannot post to that audience.'}, status=status.HTTP_403_FORBIDDEN)

        serializer = CommunicationSerializer(comm, data=request.data, partial=True, context={'request': request})
        if serializer.is_valid():
            extra = {'scope': scope, 'service_centre': centre}
            if scope != Communication.SCOPE_DEPARTMENT:
                extra['department'] = None
            serializer.save(**extra)
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    patch = put

    def delete(self, request, pk):
        comm = self._get_object(request, pk)
        if not can_modify(request.user, comm):
            return Response({'error': 'Unauthorized.'}, status=status.HTTP_403_FORBIDDEN)
        comm.delete()
        return Response({'message': 'Communication deleted.'}, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Employee Directory
# ---------------------------------------------------------------------------

class EmployeeDirectoryView(APIView):
    """
    GET /directory/employees/          → public list (name + email)
    GET /directory/employees/<int:pk>/ → full detail if requester is the
                                          employee's supervisor or admin
    """
    authentication_classes = [JWTAuthentication]
    permission_classes     = [IsAuthenticated]

    def get(self, request, pk=None):
        if pk is not None:
            employee = get_object_or_404(EmployeeProfile, pk=pk, is_approved=True)

            # Check if requester is admin or the direct reporting supervisor
            requester_profile = getattr(request.user, 'employee_profile', None)
            is_admin = _get_role(request.user) == 'admin'
            is_reporting_supervisor = (
                requester_profile is not None
                and employee.reporting_to == requester_profile
            )

            if is_admin or is_reporting_supervisor:
                serializer = EmployeeDirectoryDetailSerializer(employee)
            else:
                serializer = EmployeeDirectoryPublicSerializer(employee)

            return Response(serializer.data, status=status.HTTP_200_OK)

        # List view — public info for all approved employees
        employees = EmployeeProfile.objects.filter(is_approved=True).select_related('user')
        serializer = EmployeeDirectoryPublicSerializer(employees, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Department Extensions
# ---------------------------------------------------------------------------

class DepartmentExtensionListCreateView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes     = [IsAuthenticated]

    def get(self, request):
        extensions = DepartmentExtension.objects.all()
        serializer = DepartmentExtensionSerializer(extensions, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        if not _is_supervisor_or_admin(request.user):
            return Response(
                {'error': 'Only supervisors and admins can add extension codes.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = DepartmentExtensionSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class DepartmentExtensionDetailView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes     = [IsAuthenticated]

    def _get_object(self, pk):
        return get_object_or_404(DepartmentExtension, pk=pk)

    def get(self, request, pk):
        ext = self._get_object(pk)
        serializer = DepartmentExtensionSerializer(ext)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, pk):
        if not _is_supervisor_or_admin(request.user):
            return Response({'error': 'Unauthorized.'}, status=status.HTTP_403_FORBIDDEN)
        ext = self._get_object(pk)
        serializer = DepartmentExtensionSerializer(ext, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        if not _is_supervisor_or_admin(request.user):
            return Response({'error': 'Unauthorized.'}, status=status.HTTP_403_FORBIDDEN)
        ext = self._get_object(pk)
        ext.delete()
        return Response({'message': 'Extension deleted.'}, status=status.HTTP_200_OK)
