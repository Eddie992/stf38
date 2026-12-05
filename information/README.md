# information

Announcements ("communications").

## Audiences

| Scope | Who sees it | Who can post |
|---|---|---|
| `company` | everyone | supervisors and system admins |
| `service_centre` | staff whose `EmployeeProfile.service_centre` is that centre, its officers, system admins | that centre's officers (Branch admin / Service Centre officer) and system admins |
| `department` (legacy) | same `department` as before | nobody (read-only; existing posts stay editable by author/admin) |

Rules live in `audience.py`. `GET communications/audiences/` tells the UI where
the current user may post. Staff set their centre at onboarding, in Settings,
or via `PUT /api/user/service-centre/` (separate from `/api/user/profile/`,
which resets employee approval on save).

Tests: `information/test_announcements.py`.
