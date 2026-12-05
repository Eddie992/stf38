"""Business rules for branch extensions: who can edit, and applying imports."""
from django.db import transaction

from .importer import ParseResult
from .models import Branch, BranchExtension, ExtensionImport


def is_directory_admin(user) -> bool:
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    profile = getattr(user, 'employee_profile', None)
    return bool(profile and profile.role == 'admin')


def editable_branch_ids(user) -> set[int] | None:
    """None means every branch (directory admin)."""
    if is_directory_admin(user):
        return None
    return set(user.officer_branches.values_list('id', flat=True))


def can_edit_branch(user, branch: Branch) -> bool:
    ids = editable_branch_ids(user)
    return ids is None or branch.id in ids


def plan_import(branch: Branch, parsed: ParseResult, mode: str) -> dict:
    """Compare parsed rows to what is stored. Nothing is written."""
    existing = {e.position.lower(): e for e in branch.extensions.all()}
    rows, counts = [], {'create': 0, 'update': 0, 'unchanged': 0}
    for r in parsed.rows:
        current = existing.get(r.position.lower())
        if current is None:
            action = 'create'
        elif (current.extension, current.notes, current.position) != (r.extension, r.notes or current.notes, r.position):
            action = 'update'
        else:
            action = 'unchanged'
        counts[action] += 1
        rows.append({
            'line': r.line, 'position': r.position, 'extension': r.extension, 'notes': r.notes,
            'action': action, 'previous_extension': current.extension if current else None,
        })
    incoming = {r.position.lower() for r in parsed.rows}
    removed = []
    if mode == ExtensionImport.MODE_REPLACE:
        removed = [
            {'position': e.position, 'extension': e.extension}
            for key, e in sorted(existing.items()) if key not in incoming
        ]
    return {
        'rows': rows,
        'removed': removed,
        'errors': parsed.errors,
        'warnings': parsed.warnings,
        'columns': parsed.columns,
        'summary': {
            'created': counts['create'], 'updated': counts['update'], 'unchanged': counts['unchanged'],
            'removed': len(removed), 'skipped': parsed.skipped,
        },
    }


@transaction.atomic
def apply_import(branch: Branch, parsed: ParseResult, mode: str, user, filename: str) -> dict:
    plan = plan_import(branch, parsed, mode)
    existing = {e.position.lower(): e for e in branch.extensions.select_for_update()}
    for row in plan['rows']:
        if row['action'] == 'unchanged':
            continue
        current = existing.get(row['position'].lower())
        if current is None:
            BranchExtension.objects.create(
                branch=branch, position=row['position'], extension=row['extension'],
                notes=row['notes'], updated_by=user,
            )
        else:
            current.position = row['position']
            current.extension = row['extension']
            if row['notes']:
                current.notes = row['notes']
            current.updated_by = user
            current.save()
    if plan['removed']:
        gone = {r['position'].lower() for r in plan['removed']}
        branch.extensions.filter(pk__in=[e.pk for k, e in existing.items() if k in gone]).delete()

    s = plan['summary']
    log = ExtensionImport.objects.create(
        branch=branch, uploaded_by=user, filename=filename[:255], mode=mode,
        created=s['created'], updated=s['updated'], unchanged=s['unchanged'],
        removed=s['removed'], skipped=s['skipped'],
    )
    plan['import_id'] = log.id
    return plan
