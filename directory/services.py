"""Business rules for branch extensions: who can edit, ordering, imports."""
from django.db import transaction
from django.db.models import Max

from .importer import ParseResult
from .models import Branch, BranchExtension, ExtensionImport
from .ranking import LEVEL_LABELS, classify_level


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


def next_sort_order(branch: Branch) -> int:
    """New manual entries go to the end of their level."""
    top = branch.extensions.aggregate(m=Max('sort_order'))['m']
    return 0 if top is None else top + 1


def reorder(branch: Branch, ids: list[int]) -> None:
    """Store the officer's arrangement. Levels still group the display."""
    with transaction.atomic():
        for i, pk in enumerate(ids):
            BranchExtension.objects.filter(pk=pk, branch=branch).update(sort_order=i)


def plan_import(branch: Branch, parsed: ParseResult, mode: str) -> dict:
    """Compare parsed rows to what is stored. Nothing is written.

    Final order: rows in file order, then (merge mode) existing positions that
    are not in the file, in their current order. Displayed grouped by level.
    """
    existing_list = list(branch.extensions.all())          # current display order
    existing = {e.position.lower(): e for e in existing_list}
    counts = {'create': 0, 'update': 0, 'unchanged': 0}
    planned = []
    for r in parsed.rows:
        key = r.position.lower()
        current = existing.get(key)
        if r.level is not None:
            level = r.level
        elif current is not None:
            level = current.level            # keep an officer's correction
        else:
            level = classify_level(r.position)
        notes = r.notes or (current.notes if current else '')
        if current is None:
            action = 'create'
        elif (current.position, current.extension, current.notes, current.level) != (r.position, r.extension, notes, level):
            action = 'update'
        else:
            action = 'unchanged'
        counts[action] += 1
        planned.append({
            'key': key, 'line': r.line, 'position': r.position, 'extension': r.extension, 'notes': notes,
            'level': level, 'level_label': LEVEL_LABELS[level], 'action': action,
            'previous_extension': current.extension if current else None,
        })

    incoming = {p['key'] for p in planned}
    kept = [] if mode == ExtensionImport.MODE_REPLACE else [
        {'key': e.position.lower(), 'level': e.level} for e in existing_list if e.position.lower() not in incoming
    ]
    removed = [] if mode != ExtensionImport.MODE_REPLACE else [
        {'position': e.position, 'extension': e.extension} for e in existing_list if e.position.lower() not in incoming
    ]

    # Stable sort by level keeps file order (then kept rows) inside each level.
    sequence = planned + kept
    final = sorted(range(len(sequence)), key=lambda i: sequence[i]['level'])
    final_keys = [sequence[i]['key'] for i in final]
    survivors = {k for k in final_keys if k in existing}
    before = [e.position.lower() for e in existing_list if e.position.lower() in survivors]
    after = [k for k in final_keys if k in survivors]
    reordered = before != after

    by_key = {p['key']: p for p in planned}
    rows = [by_key[k] for k in final_keys if k in by_key]
    return {
        'rows': rows,
        'final_order': final_keys,
        'removed': removed,
        'errors': parsed.errors,
        'warnings': parsed.warnings,
        'columns': parsed.columns,
        'summary': {
            'created': counts['create'], 'updated': counts['update'], 'unchanged': counts['unchanged'],
            'removed': len(removed), 'skipped': parsed.skipped, 'reordered': reordered,
        },
    }


@transaction.atomic
def apply_import(branch: Branch, parsed: ParseResult, mode: str, user, filename: str) -> dict:
    plan = plan_import(branch, parsed, mode)
    existing = {e.position.lower(): e for e in branch.extensions.select_for_update()}
    if plan['removed']:
        gone = {r['position'].lower() for r in plan['removed']}
        branch.extensions.filter(pk__in=[e.pk for k, e in existing.items() if k in gone]).delete()

    by_key = {r['key']: r for r in plan['rows']}
    for i, key in enumerate(plan['final_order']):
        row = by_key.get(key)
        current = existing.get(key)
        if row is None:                       # kept existing row: only its position in the list
            if current.sort_order != i:
                current.sort_order = i
                current.save(update_fields=['sort_order'])
        elif current is None:
            BranchExtension.objects.create(
                branch=branch, position=row['position'], extension=row['extension'], notes=row['notes'],
                level=row['level'], sort_order=i, updated_by=user,
            )
        elif row['action'] == 'update':
            current.position, current.extension = row['position'], row['extension']
            current.notes, current.level, current.sort_order = row['notes'], row['level'], i
            current.updated_by = user
            current.save()
        elif current.sort_order != i:
            current.sort_order = i
            current.save(update_fields=['sort_order'])

    s = plan['summary']
    log = ExtensionImport.objects.create(
        branch=branch, uploaded_by=user, filename=filename[:255], mode=mode,
        created=s['created'], updated=s['updated'], unchanged=s['unchanged'],
        removed=s['removed'], skipped=s['skipped'],
    )
    plan['import_id'] = log.id
    return plan
