"""Where a position sits in a branch's list.

Display order is: Service Centre Manager, then Leadership, then Staff.
Within a level, positions keep the order they were uploaded or arranged in.

The level is suggested from the title when a position is first created and
then stored, so an officer can correct a wrong guess and it sticks.
"""
import re

LEVEL_MANAGER = 1
LEVEL_LEADERSHIP = 2
LEVEL_STAFF = 3

LEVEL_CHOICES = [
    (LEVEL_MANAGER, 'Service Centre Manager'),
    (LEVEL_LEADERSHIP, 'Leadership'),
    (LEVEL_STAFF, 'Staff'),
]
LEVEL_LABELS = dict(LEVEL_CHOICES)

# Head of the branch. "Deputy"/"Assistant" versions are Leadership.
_MANAGER_RE = re.compile(
    r'^(acting\s+)?((nbm\s+)?(service\s+cent(re|er)|sc|branch|centre|center)\s+manager|manager|branch\s+head|head\s+of\s+branch)$'
)
_SECOND_IN_LINE = ('deputy', 'assistant', 'asst', 'associate', 'vice')
_LEADER_WORDS = (
    'manager', 'head', 'supervisor', 'chief', 'lead', 'leader', 'controller',
    'coordinator', 'director', 'incharge',
)


def _norm(title: str) -> str:
    t = title.lower().replace('in-charge', 'incharge').replace('in charge', 'incharge')
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', t).split())


def classify_level(position: str) -> int:
    t = _norm(position)
    words = t.split()
    if _MANAGER_RE.match(t) and not any(w in _SECOND_IN_LINE for w in words):
        return LEVEL_MANAGER
    if any(w in _LEADER_WORDS for w in words):
        return LEVEL_LEADERSHIP
    return LEVEL_STAFF


def parse_level(text: str):
    """Read a Level cell from a file: '1'/'2'/'3', or words. None if unknown."""
    t = _norm(text)
    if not t:
        return None
    if t in ('1', '2', '3'):
        return int(t)
    if t in ('staff', 'other', 'others', 'general', 'rest'):
        return LEVEL_STAFF
    if t.startswith('lead') or t in ('leaders', 'management team', 'supervisory', 'supervisor', 'senior'):
        return LEVEL_LEADERSHIP
    if 'manager' in t or t in ('head', 'top', 'branch head'):
        return LEVEL_MANAGER
    return None
