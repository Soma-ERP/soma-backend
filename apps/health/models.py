from django.db import models

from apps.core.models import TenantScopedModel


class MedicalStatus(models.TextChoices):
    APTE = "apte", "Apte"
    DISPENSE_EPS = "dispense_eps", "Dispensé EPS"
    SURVEILLANCE = "surveillance", "Sous surveillance"
    CHRONIQUE = "chronique", "Affection chronique"


class MedicalRecord(TenantScopedModel):
    """Dossier médical d'un élève — données sensibles, audit obligatoire."""

    student = models.OneToOneField(
        "students.Student", on_delete=models.CASCADE, related_name="medical_record"
    )
    blood_group = models.CharField(max_length=5, blank=True)
    condition = models.CharField(max_length=200, blank=True)
    allergies = models.CharField(max_length=300, blank=True)
    status = models.CharField(
        max_length=15, choices=MedicalStatus.choices, default=MedicalStatus.APTE
    )
    eps_status = models.CharField(
        max_length=30,
        choices=[
            ("Apte", "Apte"),
            ("Dispense Partielle", "Dispense Partielle"),
            ("Dispense Totale", "Dispense Totale"),
        ],
        default="Apte",
    )
    last_visit_date = models.DateField(null=True, blank=True)
    last_diagnosis = models.CharField(max_length=300, blank=True)
    nurse_action = models.CharField(max_length=300, blank=True)
    vaccines_updated = models.BooleanField(default=False)

    class Meta:
        ordering = ["student__name"]


class NurseDecision(models.TextChoices):
    RETOUR = "Retour en classe"
    REPOS = "Repos infirmerie"
    EVACUATION = "Évacuation hôpital"
    APPEL = "Appel parents"


class NurseConsultation(TenantScopedModel):
    """Journal de consultation de l'infirmerie."""

    student = models.ForeignKey(
        "students.Student", on_delete=models.CASCADE, related_name="consultations"
    )
    date = models.DateField()
    time = models.TimeField()
    motif = models.CharField(max_length=300)
    treatment = models.CharField(max_length=300, blank=True)
    decision = models.CharField(max_length=30, choices=NurseDecision.choices)
    nurse = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        limit_choices_to={"role": "INFIRMIERE"},
    )

    class Meta:
        ordering = ["-date", "-time"]
