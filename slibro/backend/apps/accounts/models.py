from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone


class CustomUserManager(BaseUserManager):
    """Manager for CustomUser with email-based authentication."""

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('Email address is required.')
        email = self.normalize_email(email)
        extra_fields.setdefault('username', email.split('@')[0])
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        extra_fields.setdefault('is_email_verified', True)
        extra_fields.setdefault('role', CustomUser.Role.ADMIN)
        return self.create_user(email, password, **extra_fields)


class CustomUser(AbstractUser):
    """Custom user model supporting STUDENT, LIBRARIAN, and ADMIN roles."""

    class Role(models.TextChoices):
        STUDENT = 'STUDENT', 'Student'
        LIBRARIAN = 'LIBRARIAN', 'Librarian'
        ADMIN = 'ADMIN', 'Admin'

    email = models.EmailField(unique=True, db_index=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT, db_index=True)
    is_email_verified = models.BooleanField(default=False)
    profile_picture = models.ImageField(upload_to='profiles/', null=True, blank=True)
    phone = models.CharField(max_length=30, blank=True)

    # Security: login throttling & lockout
    failed_login_attempts = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name']

    objects = CustomUserManager()

    def is_locked(self):
        return bool(self.locked_until and self.locked_until > timezone.now())

    def record_failed_login(self, max_attempts=5, lockout_minutes=15):
        self.failed_login_attempts += 1
        if self.failed_login_attempts >= max_attempts:
            self.locked_until = timezone.now() + timezone.timedelta(minutes=lockout_minutes)
        self.save(update_fields=['failed_login_attempts', 'locked_until'])

    def reset_login_attempts(self):
        if self.failed_login_attempts or self.locked_until:
            self.failed_login_attempts = 0
            self.locked_until = None
            self.save(update_fields=['failed_login_attempts', 'locked_until'])

    def __str__(self):
        return f"{self.get_full_name() or self.email} ({self.role})"


class StudentProfile(models.Model):
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, related_name='student_profile')
    student_id = models.CharField(max_length=40, unique=True, db_index=True)
    department = models.CharField(max_length=100, default='CSE')
    program = models.CharField(max_length=100, blank=True, default='B.Sc. in CSE')
    batch = models.CharField(max_length=30, blank=True)
    semester = models.CharField(max_length=30, blank=True)
    interests = models.JSONField(default=list, blank=True)

    def __str__(self):
        return f"{self.student_id} - {self.user.get_full_name()}"


class LibrarianProfile(models.Model):
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, related_name='librarian_profile')
    employee_id = models.CharField(max_length=40, unique=True, db_index=True)
    desk_location = models.CharField(max_length=100, default='Main Circulation Desk')

    def __str__(self):
        return f"{self.employee_id} - {self.user.get_full_name()}"
