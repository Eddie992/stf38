import csv
import io
import logging

from django.db.models import Count, Max, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from users.models import CustomUser

from .importer import SUPPORTED_EXTENSIONS, FileFormatError, parse_extensions
from .models import Branch, BranchExtension, ExtensionImport
from .serializers import (
    BranchExtensionSerializer,
    BranchListSerializer,
    ExtensionImportSerializer,
    OfficerSerializer,
)
from .ranking import LEVEL_LABELS, classify_level
from .services import (
    apply_import, can_edit_branch, editable_branch_ids, is_directory_admin, next_sort_order, plan_import, reorder,
)

log = logging.getLogger('directory')

FORBIDDEN = Response(
    {'error': 'Only this branch\'s officers or a system admin can change its extensions.'},
    status=status.HTTP_403_FORBIDDEN,
)


class AuthedView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]


def _branches_qs():
    return Branch.objects.filter(is_active=True).annotate(
        extension_count=Count('extensions'),
        last_updated=Max('extensions__updated_at'),
    )


def _branch_payload(branch, request):
    ids = editable_branch_ids(request.user)
    data = BranchListSerializer(branch, context={'editable_ids': ids}).data
    data['extensions'] = BranchExtensionSerializer(
        branch.extensions.select_related('updated_by'), many=True
    ).data
    data['officers'] = OfficerSerializer(
        branch.officers.select_related('employee_profile'), many=True
    ).data
    data['recent_imports'] = ExtensionImportSerializer(
        branch.imports.select_related('uploaded_by')[:5], many=True
    ).data
    data['is_directory_admin'] = is_directory_admin(request.user)
    return data


# ---------------------------------------------------------------------------
# Branches
# ---------------------------------------------------------------------------

class BranchListView(AuthedView):
    """GET /api/directory/branches/?q=&region=

    `q` matches branch name, town, or any position/extension at the branch,
    so typing "2101" or "teller" finds the right branch.
    """

    def get(self, request):
        qs = _branches_qs()
        q = request.query_params.get('q', '').strip()
        region = request.query_params.get('region', '').strip()
        if q:
            qs = qs.filter(
                Q(name__icontains=q) | Q(town__icontains=q)
                | Q(extensions__position__icontains=q) | Q(extensions__extension__icontains=q)
            ).distinct()
        if region:
            qs = qs.filter(region__iexact=region)
        ctx = {'editable_ids': editable_branch_ids(request.user)}
        return Response(BranchListSerializer(qs, many=True, context=ctx).data)


class BranchDetailView(AuthedView):
    def get(self, request, public_id):
        branch = get_object_or_404(_branches_qs(), public_id=public_id)
        return Response(_branch_payload(branch, request))


# ---------------------------------------------------------------------------
# Extensions (manual add / amend / delete)
# ---------------------------------------------------------------------------

class BranchExtensionListView(AuthedView):
    def post(self, request, public_id):
        branch = get_object_or_404(Branch, public_id=public_id)
        if not can_edit_branch(request.user, branch):
            return FORBIDDEN
        ser = BranchExtensionSerializer(data=request.data, context={'branch': branch})
        ser.is_valid(raise_exception=True)
        level = ser.validated_data.get('level') or classify_level(ser.validated_data['position'])
        ser.save(branch=branch, updated_by=request.user, level=level, sort_order=next_sort_order(branch))
        log.info('extension.create branch=%s user=%s position=%r', branch.id, request.user.id, ser.data['position'])
        return Response(ser.data, status=status.HTTP_201_CREATED)


class BranchExtensionOrderView(AuthedView):
    """PUT {"ids": [...]} with every extension id of the branch, in the new order."""

    def put(self, request, public_id):
        branch = get_object_or_404(Branch, public_id=public_id)
        if not can_edit_branch(request.user, branch):
            return FORBIDDEN
        ids = request.data.get('ids')
        current = set(branch.extensions.values_list('id', flat=True))
        if not isinstance(ids, list) or len(ids) != len(set(ids)) or set(ids) != current:
            return Response({'error': 'ids must list every extension of this branch exactly once.'},
                            status=status.HTTP_400_BAD_REQUEST)
        reorder(branch, ids)
        log.info('extension.reorder branch=%s user=%s', branch.id, request.user.id)
        return Response(BranchExtensionSerializer(branch.extensions.all(), many=True).data)


class BranchExtensionDetailView(AuthedView):
    def _get(self, request, public_id, ext_id):
        branch = get_object_or_404(Branch, public_id=public_id)
        ext = get_object_or_404(BranchExtension, pk=ext_id, branch=branch)
        return branch, ext

    def patch(self, request, public_id, ext_id):
        branch, ext = self._get(request, public_id, ext_id)
        if not can_edit_branch(request.user, branch):
            return FORBIDDEN
        ser = BranchExtensionSerializer(ext, data=request.data, partial=True, context={'branch': branch})
        ser.is_valid(raise_exception=True)
        ser.save(updated_by=request.user)
        log.info('extension.update branch=%s user=%s id=%s', branch.id, request.user.id, ext.id)
        return Response(ser.data)

    put = patch

    def delete(self, request, public_id, ext_id):
        branch, ext = self._get(request, public_id, ext_id)
        if not can_edit_branch(request.user, branch):
            return FORBIDDEN
        ext.delete()
        log.info('extension.delete branch=%s user=%s id=%s', branch.id, request.user.id, ext_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# File import
# ---------------------------------------------------------------------------

class BranchImportView(AuthedView):
    """POST multipart: file, mode=merge|replace, dry_run=true|false.

    dry_run=true returns a preview (what would be added/changed/removed)
    without writing anything. The UI shows it, then posts again to commit.
    """
    parser_classes = [MultiPartParser]

    def post(self, request, public_id):
        branch = get_object_or_404(Branch, public_id=public_id)
        if not can_edit_branch(request.user, branch):
            return FORBIDDEN
        upload = request.FILES.get('file')
        if upload is None:
            return Response({'error': 'Choose a file to upload.'}, status=status.HTTP_400_BAD_REQUEST)
        mode = request.data.get('mode', ExtensionImport.MODE_MERGE)
        if mode not in dict(ExtensionImport.MODE_CHOICES):
            return Response({'error': 'mode must be "merge" or "replace".'}, status=status.HTTP_400_BAD_REQUEST)
        dry_run = str(request.data.get('dry_run', 'false')).lower() in ('1', 'true', 'yes')

        try:
            parsed = parse_extensions(upload.read(), upload.name, branch_name=branch.name)
        except FileFormatError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        if dry_run:
            return Response({'dry_run': True, 'mode': mode, **plan_import(branch, parsed, mode)})
        if not parsed.rows:
            return Response({'error': 'No valid rows to import.', 'errors': parsed.errors},
                            status=status.HTTP_400_BAD_REQUEST)
        result = apply_import(branch, parsed, mode, request.user, upload.name)
        log.info('extension.import branch=%s user=%s file=%r summary=%s',
                 branch.id, request.user.id, upload.name, result['summary'])
        return Response({'dry_run': False, 'mode': mode, **result}, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# Template + export (download current list, edit, re-upload)
# ---------------------------------------------------------------------------

HEADERS = ['Position', 'Extension', 'Notes', 'Level']
TEMPLATE_ROWS = [
    ['Service Centre Manager', '2101', '', 'Service Centre Manager'],
    ['Operations Manager', '2102', '', 'Leadership'],
    ['Customer Service Desk', '2110', 'Front office', 'Staff'],
]


def _file_response(rows, filename_base, fmt):
    if fmt == 'csv':
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(HEADERS)
        writer.writerows(rows)
        resp = HttpResponse('﻿' + buf.getvalue(), content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = f'attachment; filename="{filename_base}.csv"'
        return resp

    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = 'Extensions'
    ws.append(HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append(row)
    for col, width in zip('ABCD', (40, 14, 30, 24)):
        ws.column_dimensions[col].width = width
    # Keep extensions as text so leading zeros survive.
    for cell in ws['B'][1:]:
        cell.number_format = '@'
    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(
        buf.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    resp['Content-Disposition'] = f'attachment; filename="{filename_base}.xlsx"'
    return resp


class TemplateView(AuthedView):
    def get(self, request):
        fmt = request.query_params.get('type', 'xlsx')
        return _file_response(TEMPLATE_ROWS, 'branch-extensions-template', fmt)


class BranchExportView(AuthedView):
    def get(self, request, public_id):
        branch = get_object_or_404(Branch, public_id=public_id)
        rows = [[e.position, e.extension, e.notes, LEVEL_LABELS[e.level]] for e in branch.extensions.all()]
        fmt = request.query_params.get('type', 'xlsx')
        return _file_response(rows, f'{slugify(branch.name)}-extensions', fmt)


class SupportedFormatsView(AuthedView):
    def get(self, request):
        return Response({'extensions': list(SUPPORTED_EXTENSIONS)})


# ---------------------------------------------------------------------------
# Officers (system admin assigns who can edit each branch)
# ---------------------------------------------------------------------------

class BranchOfficersView(AuthedView):
    def get(self, request, public_id):
        if not is_directory_admin(request.user):
            return Response({'error': 'Admins only.'}, status=status.HTTP_403_FORBIDDEN)
        branch = get_object_or_404(Branch, public_id=public_id)
        candidates = (CustomUser.objects.filter(is_active=True, employee_profile__is_approved=True)
                      .select_related('employee_profile').order_by('first_name', 'last_name'))
        return Response({
            'officers': OfficerSerializer(branch.officers.select_related('employee_profile'), many=True).data,
            'candidates': OfficerSerializer(candidates, many=True).data,
        })

    def put(self, request, public_id):
        if not is_directory_admin(request.user):
            return Response({'error': 'Admins only.'}, status=status.HTTP_403_FORBIDDEN)
        branch = get_object_or_404(Branch, public_id=public_id)
        ids = request.data.get('user_ids')
        if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
            return Response({'error': 'user_ids must be a list of user ids.'}, status=status.HTTP_400_BAD_REQUEST)
        users = list(CustomUser.objects.filter(id__in=ids, is_active=True))
        if len(users) != len(set(ids)):
            return Response({'error': 'Unknown or inactive user id.'}, status=status.HTTP_400_BAD_REQUEST)
        branch.officers.set(users)
        log.info('branch.officers branch=%s by=%s officers=%s', branch.id, request.user.id, sorted(ids))
        return Response({'officers': OfficerSerializer(branch.officers.all(), many=True).data})
