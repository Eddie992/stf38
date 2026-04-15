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

class CommunicationListCreateView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes     = [IsAuthenticated]

    def get(self, request):
        """
        Return all communications visible to the requesting user:
        - Company-wide communications (everyone sees these)
        - Department-scoped communications for the user's own department
        """
        user_dept = None
        try:
            user_dept = request.user.employee_profile.department
        except Exception:
            pass

        qs = Communication.objects.filter(
            Q(scope=Communication.SCOPE_COMPANY) |
            Q(scope=Communication.SCOPE_DEPARTMENT, department=user_dept)
        ).select_related('author')
        serializer = CommunicationSerializer(qs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        """
        Create a communication.
        - scope='company'    → supervisors/admins only
        - scope='department' → any authenticated user
        """
        scope = request.data.get('scope', Communication.SCOPE_DEPARTMENT)

        if scope == Communication.SCOPE_COMPANY and not _is_supervisor_or_admin(request.user):
            return Response(
                {'error': 'Only supervisors and admins can create company-wide communications.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = CommunicationSerializer(data=request.data)
        if serializer.is_valid():
            # Auto-fill department from the author's profile for dept-scoped comms
            dept = None
            if scope == Communication.SCOPE_DEPARTMENT:
                try:
                    dept = request.user.employee_profile.department
                except Exception:
                    pass

            serializer.save(author=request.user, department=dept)
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class CommunicationDetailView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes     = [IsAuthenticated]

    def _get_object(self, pk):
        return get_object_or_404(Communication, pk=pk)

    def _can_modify(self, request, comm):
        """Author or admin can edit/delete."""
        return comm.author == request.user or _get_role(request.user) == 'admin'

    def get(self, request, pk):
        comm = self._get_object(pk)
        serializer = CommunicationSerializer(comm)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, pk):
        comm = self._get_object(pk)
        if not self._can_modify(request, comm):
            return Response({'error': 'Unauthorized.'}, status=status.HTTP_403_FORBIDDEN)

        serializer = CommunicationSerializer(comm, data=request.data, partial=True)
        if serializer.is_valid():
            save_kwargs = {}
            new_scope = request.data.get('scope', comm.scope)
            if new_scope == Communication.SCOPE_DEPARTMENT:
                try:
                    save_kwargs['department'] = comm.author.employee_profile.department
                except Exception:
                    pass
            elif new_scope == Communication.SCOPE_COMPANY:
                save_kwargs['department'] = None
            serializer.save(**save_kwargs)
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        comm = self._get_object(pk)
        if not self._can_modify(request, comm):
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
