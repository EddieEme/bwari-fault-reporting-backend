import datetime
import uuid


def generate_ticket_id():
    """
    Produces a human-readable ticket ID in the format the study specifies,
    e.g. BWR-2026-A82F (Table 3.2, FR-04; Table 3.5 examples).
    """
    year = datetime.date.today().year
    suffix = uuid.uuid4().hex[:4].upper()
    return f"BWR-{year}-{suffix}"


# 4.0 Status State Machine (Figure 3.5 / Figure 3.7): the only lifecycle
# transitions a Bwari LEA Officer may apply to a ticket via UC-06.
ALLOWED_TRANSITIONS = {
    "REPORTED": {"UNDER_REVIEW", "REJECTED"},
    "UNDER_REVIEW": {"INSPECTED", "REJECTED"},
    "INSPECTED": {"WORK_IN_PROGRESS", "REJECTED"},
    "WORK_IN_PROGRESS": {"RESOLVED"},
    "RESOLVED": set(),
    "REJECTED": set(),
}
