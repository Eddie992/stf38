# directory

NBM branch directory: every service centre, the positions at each one, and
their ground (desk) phone extensions.

## Data

- **Branches** come from `data/nbm_service_centres.json` (32 entries from the
  public list at natbank.co.mw/contact-us, retrieved 2026-12-05). Migration
  `0002_load_nbm_branches` loads them on every `migrate`; re-sync after editing
  the JSON with `python manage.py load_branches`. Never deletes anything.
- **Extensions** are not public. Each branch uploads its own file or adds them
  by hand.

## Who can edit

| User | View all branches | Edit a branch's extensions | Assign officers |
|---|---|---|---|
| Any logged-in user | yes | no | no |
| Branch officer (Branch admin / Service Centre officer) | yes | only branches they are assigned to | no |
| System admin (role `admin` or superuser) | yes | all branches | yes |

Officers are assigned per branch from the branch card ("Manage") or Django admin.

## File upload

`POST /api/directory/branches/<id>/import/` (multipart `file`, `mode`, `dry_run`)

- Formats: `.xlsx` `.xlsm` `.xls` `.ods` `.csv` `.tsv` `.txt` (comma, semicolon,
  tab or pipe). Max 5 MB. Files with a missing or wrong extension are detected
  by content.
- Columns are found by name, anywhere in the first 15 rows (title rows above
  are fine): Position/Designation/Title/Role ... and Ext/Extension/Ext No./
  Ground Phone Extension ... ("Tel"/"Phone" is used only if there is no Ext
  column). Optional Branch column (rows for other branches are skipped) and
  Notes/Remarks/Officer column. A two-column file with no header also works.
- Excel number cells (`2101.0`) become `2101`. "Ext. 2101" becomes `2101`.
- `dry_run=true` returns a preview (new / changed / same / removed / skipped
  with line numbers). The UI always previews before saving.
- `mode=merge` adds and updates; `mode=replace` also removes positions that
  are not in the file.
- Every committed upload is logged in `ExtensionImport` (who, file, counts).

PDF and Word files are rejected: their tables can't be read reliably.

## Other endpoints

| Method | Path | Notes |
|---|---|---|
| GET | `branches/?q=&region=` | `q` matches name, town, position or extension |
| GET | `branches/<id>/` | positions, officers, last 5 uploads, `can_edit` |
| POST | `branches/<id>/extensions/` | manual add |
| PATCH/DELETE | `branches/<id>/extensions/<ext_id>/` | amend / remove |
| GET | `branches/<id>/export/?type=xlsx\|csv` | download current list (edit and re-upload) |
| GET | `template/?type=xlsx\|csv` | blank template |
| GET/PUT | `branches/<id>/officers/` | admin only; `{"user_ids": [..]}` |

Note: the query parameter is `type`, not `format`. DRF reserves `format`.

## Tests

`python manage.py test directory` (needs `pip install -r requirements-dev.txt`
for the legacy `.xls` fixtures). Covers every file format, header synonyms,
bad rows, permissions per role, preview vs commit, replace mode, and
export -> re-import round trips.
