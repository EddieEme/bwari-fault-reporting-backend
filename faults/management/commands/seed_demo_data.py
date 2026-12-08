"""
Populates the database with the same demo schools, users and tickets used by
the React frontend's mock data (src/api/mockData.js), so the two can be
demoed side by side or swapped without the story changing.

Usage: python manage.py seed_demo_data
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import School
from faults.models import FaultReport, MaintenanceLog

User = get_user_model()

def _generate_placeholder_png():
    """A plain 400x300 placeholder image, generated with Pillow so it's a
    genuinely valid PNG (matters for FileExtensionValidator/PIL checks and
    for actually previewing in a browser), used as photo evidence for the
    one seeded demo ticket."""
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (400, 300), color=(120, 70, 40)).save(buf, format="PNG")
    return buf.getvalue()


PLACEHOLDER_PNG = _generate_placeholder_png()

SCHOOLS = [
    dict(name="LEA Primary School, Kubwa Phase 4", school_code="BWR-SCH-014", district="Kubwa", school_type="Primary", enrollment=612, address="Kubwa Phase 4, Bwari Area Council", contact_phone="08030000001"),
    dict(name="Dutse Alhaji Junior Secondary School", school_code="BWR-SCH-027", district="Dutse Alhaji", school_type="Junior Secondary", enrollment=845, address="Dutse Alhaji, Bwari Area Council", contact_phone="08030000002"),
    dict(name="Ushafa Community Primary School", school_code="BWR-SCH-041", district="Ushafa", school_type="Primary", enrollment=388, address="Ushafa Village, Bwari Area Council", contact_phone="08030000003"),
    dict(name="Kawu Model Primary School", school_code="BWR-SCH-052", district="Kawu", school_type="Primary", enrollment=214, address="Kawu, Bwari Area Council", contact_phone="08030000004"),
    dict(name="Mpape Central Primary School", school_code="BWR-SCH-009", district="Mpape", school_type="Primary", enrollment=701, address="Mpape, Bwari Area Council", contact_phone="08030000005"),
    dict(name="Igu Community Junior Secondary School", school_code="BWR-SCH-063", district="Igu", school_type="Junior Secondary", enrollment=176, address="Igu, Bwari Area Council", contact_phone="08030000006"),
    dict(name="Bwari Central Primary School", school_code="BWR-SCH-001", district="Bwari Central", school_type="Primary", enrollment=933, address="Bwari Town, Bwari Area Council", contact_phone="08030000007"),
]

USERS = [
    dict(username="a.suleiman", email="a.suleiman@bwarilea.edu.ng", first_name="Amina", last_name="Suleiman", role="SCHOOL_ADMIN", title="Headteacher", school_code="BWR-SCH-014"),
    dict(username="p.onyema", email="p.onyema@bwarilea.edu.ng", first_name="Peter", last_name="Onyema", role="SCHOOL_ADMIN", title="Vice-Principal", school_code="BWR-SCH-027"),
    dict(username="g.adaji", email="g.adaji@bwarilea.edu.ng", first_name="Grace", last_name="Adaji", role="SCHOOL_ADMIN", title="Headteacher", school_code="BWR-SCH-041"),
    dict(username="m.danladi", email="m.danladi@bwarilea.gov.ng", first_name="Musa", last_name="Danladi", role="LEA_OFFICER", title="Works & Physical Planning Officer", school_code=None),
    dict(username="b.okafor", email="b.okafor@bwarilea.gov.ng", first_name="Blessing", last_name="Okafor", role="LEA_OFFICER", title="Maintenance Triage Officer", school_code=None),
    dict(username="i.yakubu", email="i.yakubu@bwarilea.gov.ng", first_name="Ibrahim", last_name="Yakubu", role="SYSTEM_ADMIN", title="ICT System Administrator", school_code=None),
]

DEMO_PASSWORD = "demo1234"


class Command(BaseCommand):
    help = "Seed demo schools, users and fault tickets matching the React frontend's mock data."

    def handle(self, *args, **options):
        school_map = {}
        for data in SCHOOLS:
            school, _ = School.objects.update_or_create(school_code=data["school_code"], defaults=data)
            school_map[data["school_code"]] = school
        self.stdout.write(self.style.SUCCESS(f"Seeded {len(SCHOOLS)} schools."))

        user_map = {}
        for data in USERS:
            school = school_map.get(data.pop("school_code")) if data.get("school_code") else None
            data.pop("school_code", None)
            email = data.pop("email")
            username = data.pop("username")
            user, created = User.objects.get_or_create(
                username=username, defaults={"email": email, "school": school, **data}
            )
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save()
            user_map[username] = user
        self.stdout.write(self.style.SUCCESS(f"Seeded {len(USERS)} users (password: {DEMO_PASSWORD})."))

        if not FaultReport.objects.exists():
            now = timezone.now()
            headteacher = user_map["a.suleiman"]
            officer = user_map["m.danladi"]
            fault = FaultReport.objects.create(
                school=school_map["BWR-SCH-014"],
                reported_by=headteacher,
                category=FaultReport.Category.ROOFING,
                urgency=FaultReport.Urgency.CRITICAL,
                status=FaultReport.Status.WORK_IN_PROGRESS,
                description=(
                    "Zinc roofing sheets peeled off the classroom block during last "
                    "night's windstorm, exposing pupils to direct rain."
                ),
                facility_location="Primary 3A, Block B",
                damage_photo=ContentFile(PLACEHOLDER_PNG, name="roof_damage.png"),
            )
            fault.created_at = now - timedelta(days=9)
            fault.save(update_fields=["created_at"])

            for offset, prev, new, note in [
                (8, "REPORTED", "UNDER_REVIEW", "Report acknowledged; scheduling site inspection."),
                (6, "UNDER_REVIEW", "INSPECTED", "Confirmed structural exposure. Escalated as Critical."),
                (1, "INSPECTED", "WORK_IN_PROGRESS", "Contractor mobilised; roofing materials delivered."),
            ]:
                MaintenanceLog.objects.create(
                    fault_report=fault,
                    updated_by=officer,
                    previous_status=prev,
                    new_status=new,
                    official_notes=note,
                    timestamp=now - timedelta(days=offset),
                )
            self.stdout.write(self.style.SUCCESS("Seeded 1 sample fault report with lifecycle history."))

        self.stdout.write(self.style.SUCCESS("Done. Log in with any seeded email and password 'demo1234'."))
