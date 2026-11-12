import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone

from apps.core.models import TimeStampedModel


class UserRole(models.TextChoices):
    SUPER_ADMIN_SOMA = "SUPER_ADMIN_SOMA"
    ADMIN_ETABLISSEMENT = "ADMIN_ETABLISSEMENT"
    PROVISEUR = "PROVISEUR"
    PRINCIPAL = "PRINCIPAL"  # chef d'établissement — collège
    DIRECTEUR_PRIMAIRE = "DIRECTEUR_PRIMAIRE"
    DIRECTEUR_ETUDES = "DIRECTEUR_ETUDES"  # chef d'établissement — supérieur
    CENSEUR = "CENSEUR"
    PREFET = "PREFET"
    SURVEILLANT = "SURVEILLANT"
    INTERNAT = "INTERNAT"
    SECRETAIRE = "SECRETAIRE"
    BIBLIOTHECAIRE = "BIBLIOTHECAIRE"
    INTENDANT = "INTENDANT"
    CAISSIER = "CAISSIER"
    INFIRMIERE = "INFIRMIERE"
    ENSEIGNANT = "ENSEIGNANT"
    INSTITUTEUR = "INSTITUTEUR"
    CONSEILLER_ORIENTATION = "CONSEILLER_ORIENTATION"
    PARENT = "PARENT"


class UserStatus(models.TextChoices):
    INVITED = "invited", "Invité"
    ACTIVE = "active", "Actif"
    SUSPENDED = "suspended", "Suspendu"
    REVOKED = "revoked", "Révoqué"


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("L'email est obligatoire.")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", UserRole.SUPER_ADMIN_SOMA)
        extra_fields.setdefault("status", UserStatus.ACTIVE)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Utilisateur SOMA — un compte appartient à un tenant, sauf SUPER_ADMIN_SOMA."""

    username = None
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, blank=True)
    role = models.CharField(max_length=30, choices=UserRole.choices)
    status = models.CharField(max_length=15, choices=UserStatus.choices, default=UserStatus.ACTIVE)
    tenant = models.ForeignKey(
        "tenants.Tenant",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="users",
    )
    must_change_password = models.BooleanField(default=False)
    failed_login_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)

    # PIN de déverrouillage rapide (poste partagé, verrouillage idle).
    # Jamais stocké en clair ; hashé comme le mot de passe.
    pin_hash = models.CharField(max_length=128, blank=True)
    pin_set_at = models.DateTimeField(null=True, blank=True)
    failed_pin_attempts = models.PositiveSmallIntegerField(default=0)
    pin_locked_until = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        ordering = ["first_name", "last_name"]

    def __str__(self):
        return f"{self.get_full_name() or self.email} ({self.role})"

    @property
    def is_locked(self):
        return self.locked_until is not None and self.locked_until > timezone.now()

    def register_login_failure(self):
        max_failures = settings.SOMA["LOGIN_MAX_FAILURES"]
        self.failed_login_attempts += 1
        update = ["failed_login_attempts"]
        if self.failed_login_attempts >= max_failures:
            self.locked_until = timezone.now() + timedelta(
                minutes=settings.SOMA["LOGIN_LOCKOUT_MINUTES"]
            )
            self.failed_login_attempts = 0
            update.append("locked_until")
        self.save(update_fields=update)

    def register_login_success(self):
        self.failed_login_attempts = 0
        self.locked_until = None
        self.save(update_fields=["failed_login_attempts", "locked_until"])

    # --- PIN de déverrouillage ---
    @property
    def has_pin(self):
        return bool(self.pin_hash)

    @property
    def pin_is_locked(self):
        return self.pin_locked_until is not None and self.pin_locked_until > timezone.now()

    def set_pin(self, pin):
        from django.contrib.auth.hashers import make_password

        self.pin_hash = make_password(pin)
        self.pin_set_at = timezone.now()
        self.failed_pin_attempts = 0
        self.pin_locked_until = None
        self.save(
            update_fields=["pin_hash", "pin_set_at", "failed_pin_attempts", "pin_locked_until"]
        )

    def check_pin(self, pin):
        from django.contrib.auth.hashers import check_password

        return bool(self.pin_hash) and check_password(pin, self.pin_hash)

    def register_pin_failure(self):
        self.failed_pin_attempts += 1
        update = ["failed_pin_attempts"]
        if self.failed_pin_attempts >= settings.SOMA["PIN_MAX_FAILURES"]:
            self.pin_locked_until = timezone.now() + timedelta(
                minutes=settings.SOMA["PIN_LOCKOUT_MINUTES"]
            )
            self.failed_pin_attempts = 0
            update.append("pin_locked_until")
        self.save(update_fields=update)

    def register_pin_success(self):
        self.failed_pin_attempts = 0
        self.pin_locked_until = None
        self.save(update_fields=["failed_pin_attempts", "pin_locked_until"])


class InviteStatus(models.TextChoices):
    PENDING = "pending", "En attente"
    ACCEPTED = "accepted", "Acceptée"
    EXPIRED = "expired", "Expirée"
    REVOKED = "revoked", "Révoquée"


class Invite(TimeStampedModel):
    """Invitation d'accès — liens 72 h (email + SMS en parallèle)."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="invites")
    token = models.CharField(max_length=64, unique=True, db_index=True)
    channel = models.CharField(
        max_length=10,
        choices=[("email", "Email"), ("sms", "SMS"), ("both", "Email + SMS")],
        default="both",
    )
    status = models.CharField(
        max_length=10, choices=InviteStatus.choices, default=InviteStatus.PENDING
    )
    expires_at = models.DateTimeField()
    invited_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="sent_invites"
    )

    def save(self, *args, **kwargs):
        if not self.token:
            self.token = secrets.token_urlsafe(32)
        if not self.expires_at:
            self.expires_at = timezone.now() + timedelta(hours=settings.SOMA["INVITE_TTL_HOURS"])
        super().save(*args, **kwargs)

    @property
    def is_valid(self):
        return self.status == InviteStatus.PENDING and self.expires_at > timezone.now()


class Device(TimeStampedModel):
    """Poste desktop enregistré — max 3 par utilisateur, révocable."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="devices")
    device_id = models.CharField(max_length=64, unique=True, db_index=True)
    device_name = models.CharField(max_length=120)
    platform = models.CharField(max_length=30)
    revoked_at = models.DateTimeField(null=True, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)

    @property
    def is_revoked(self):
        return self.revoked_at is not None

    def revoke(self):
        self.revoked_at = timezone.now()
        self.save(update_fields=["revoked_at"])


class PasswordResetToken(TimeStampedModel):
    """Reset par lien (15 min) ou OTP SMS 6 chiffres (10 min)."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="reset_tokens")
    token = models.CharField(max_length=64, unique=True, db_index=True)
    otp = models.CharField(max_length=6, blank=True)
    channel = models.CharField(max_length=10, choices=[("email", "Email"), ("sms", "SMS")])
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    @property
    def is_valid(self):
        return self.used_at is None and self.expires_at > timezone.now()


class OtpPurpose(models.TextChoices):
    LOGIN = "login", "Connexion"
    LINK = "link", "Liaison enfant"


class OtpCode(TimeStampedModel):
    """OTP SMS 6 chiffres — login passwordless parent & liaison d'enfant.

    Non scopé à un tenant : un parent peut ne pas encore avoir de compte
    ou être rattaché à un établissement différent de celui de l'enfant.
    Le code est stocké haché (jamais en clair en base).
    """

    OTP_TTL_MINUTES = 5
    MAX_ATTEMPTS = 3
    RESEND_COOLDOWN_SECONDS = 30

    phone = models.CharField(max_length=20, db_index=True)
    code_hash = models.CharField(max_length=64)
    purpose = models.CharField(
        max_length=10, choices=OtpPurpose.choices, default=OtpPurpose.LOGIN
    )
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @staticmethod
    def _hash(code):
        import hashlib

        return hashlib.sha256(code.encode()).hexdigest()

    @classmethod
    def issue(cls, phone, purpose=OtpPurpose.LOGIN):
        """Invalide les anciens codes et émet un nouveau code en clair."""
        import secrets

        cls.objects.filter(phone=phone, purpose=purpose, consumed_at__isnull=True).update(
            consumed_at=timezone.now()
        )
        code = f"{secrets.randbelow(1000000):06d}"
        cls.objects.create(
            phone=phone,
            code_hash=cls._hash(code),
            purpose=purpose,
            expires_at=timezone.now() + timedelta(minutes=cls.OTP_TTL_MINUTES),
        )
        return code

    @classmethod
    def resend_allowed(cls, phone, purpose=OtpPurpose.LOGIN):
        last = cls.objects.filter(phone=phone, purpose=purpose).first()
        if last is None:
            return True
        elapsed = (timezone.now() - last.created_at).total_seconds()
        return elapsed >= cls.RESEND_COOLDOWN_SECONDS

    def verify(self, code):
        """True si le code correspond et est encore valide (sinon incrémente attempts)."""
        if self.consumed_at or self.expires_at <= timezone.now():
            return False
        if self.attempts >= self.MAX_ATTEMPTS:
            return False
        if self.code_hash != self._hash(code):
            self.attempts += 1
            self.save(update_fields=["attempts"])
            return False
        self.consumed_at = timezone.now()
        self.save(update_fields=["consumed_at"])
        return True
