"""Who sees an announcement, and who may post where.

- Company-wide: everyone sees; supervisors and admins post.
- Service centre: staff of that centre, its officers and system admins see;
  its officers (Branch admin / Service Centre officer) and admins post.
- Department (legacy, read-only): same department as before.
"""
from django.db.models import Q

from directory.models import Branch
from directory.services import can_edit_branch, editable_branch_ids, is_directory_admin

from .models import Communication


def _profile(user):
    return getattr(user, 'employee_profile', None)


def can_post_company(user) -> bool:
    profile = _profile(user)
    return is_directory_admin(user) or bool(profile and profile.role in ('supervisor', 'admin'))


def postable_centres(user):
    ids = editable_branch_ids(user)
    qs = Branch.objects.filter(is_active=True)
    return qs if ids is None else qs.filter(id__in=ids)


def can_post(user, scope, centre) -> bool:
    if scope == Communication.SCOPE_COMPANY:
        return can_post_company(user)
    if scope == Communication.SCOPE_SERVICE_CENTRE:
        return centre is not None and can_edit_branch(user, centre)
    return False


def visible_filter(user) -> Q:
    q = Q(scope=Communication.SCOPE_COMPANY)
    if is_directory_admin(user):
        return q | Q(scope=Communication.SCOPE_SERVICE_CENTRE) | Q(scope=Communication.SCOPE_DEPARTMENT)
    profile = _profile(user)
    centres = set(editable_branch_ids(user) or ())
    if profile and profile.service_centre_id:
        centres.add(profile.service_centre_id)
    if centres:
        q |= Q(scope=Communication.SCOPE_SERVICE_CENTRE, service_centre_id__in=centres)
    if profile and profile.department:
        q |= Q(scope=Communication.SCOPE_DEPARTMENT, department=profile.department)
    return q


def can_modify(user, comm) -> bool:
    """Author or system admin can edit/delete."""
    return comm.author_id == user.id or is_directory_admin(user)
