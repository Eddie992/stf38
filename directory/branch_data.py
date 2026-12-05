"""Load the bundled NBM service centre list. Used by a data migration and
the `load_branches` command, so every environment gets the same branches."""
import json
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent / 'data' / 'nbm_service_centres.json'


def load_branch_list() -> list[dict]:
    return json.loads(DATA_FILE.read_text())['branches']


def sync_branches(branch_model) -> tuple[int, int]:
    """Create missing branches and refresh public details. Never deletes and
    never touches extensions or officers. Returns (created, updated)."""
    created = updated = 0
    for item in load_branch_list():
        defaults = {
            'kind': item.get('kind', 'service_centre'),
            'town': item.get('town', ''),
            'region': item.get('region', ''),
            'main_phone': item.get('main_phone', ''),
        }
        obj, was_created = branch_model.objects.get_or_create(name=item['name'], defaults=defaults)
        if was_created:
            created += 1
            continue
        changed = [k for k, v in defaults.items() if getattr(obj, k) != v]
        if changed:
            for k in changed:
                setattr(obj, k, defaults[k])
            obj.save(update_fields=changed)
            updated += 1
    return created, updated
