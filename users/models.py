from django.contrib.auth.models import AbstractUser
from django.db import models
from django.contrib.auth.models import BaseUserManager
# Create your models here.

class CustomUserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('The Email field must be set')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user
    
    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')
        extra_fields.setdefault('is_verified', True)

        user = self.create_user(email, password, **extra_fields)
        # The app routes on employee_profile.role; without a profile a superuser
        # made with `manage.py createsuperuser` lands on onboarding, not the admin pages.
        EmployeeProfile.objects.get_or_create(
            user=user, defaults={'role': 'admin', 'is_approved': True},
        )
        return user
    
class CustomUser(AbstractUser):
    username = models.CharField(max_length=150, unique=True, null=True, blank=True)
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=255)
    last_name = models.CharField(max_length=255)
    phone = models.CharField(max_length=15, null=True, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_superuser = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)
    objects = CustomUserManager()
    
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name']
    def __str__(self):
        return f"{self.first_name} {self.last_name}"
    @property
    def role(self):
        if hasattr(self, 'employee_profile'):
            return self.employee_profile.role
        return None
    
class EmployeeProfile(models.Model):
    ROLES = (
        ('employee', 'Employee'),
        ('supervisor', 'Supervisor'),
        ('admin', 'Admin'),
    )
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, related_name='employee_profile')
    employee_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    unit = models.CharField(max_length=255, null=True, blank=True)
    department = models.CharField(max_length=255, null=True, blank=True)
    grade = models.CharField(max_length=5, null=True, blank=True)
    position = models.CharField(max_length=255, null=True, blank=True)
    
    role = models.CharField(max_length=20, choices=ROLES, null=True, blank=True)
    is_approved = models.BooleanField(default=False)
    rejection_feedback = models.TextField(null=True, blank=True)
    reporting_to = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, related_name='subordinates')
    # The NBM service centre this person works at. Drives which announcements they see.
    service_centre = models.ForeignKey(
        'directory.Branch', null=True, blank=True, on_delete=models.SET_NULL, related_name='staff',
    )
    def __str__(self):
        return f"{self.user.email} - {self.role}"
    