from django.contrib.auth import password_validation
from rest_framework import serializers
from .models import CustomUser, StudentProfile, LibrarianProfile


class StudentRegistrationSerializer(serializers.Serializer):
    """Public registration is strictly restricted to STUDENT accounts."""
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    student_id = serializers.CharField(max_length=40)
    department = serializers.CharField(max_length=100, default='CSE')
    program = serializers.CharField(max_length=100, required=False, allow_blank=True, default='B.Sc. in CSE')
    batch = serializers.CharField(max_length=30, required=False, allow_blank=True)
    semester = serializers.CharField(max_length=30, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=30, required=False, allow_blank=True)

    def validate_email(self, value):
        email = value.lower().strip()
        if CustomUser.objects.filter(email=email).exists():
            raise serializers.ValidationError('An account with this email already exists.')
        return email

    def validate_student_id(self, value):
        sid = value.strip()
        if StudentProfile.objects.filter(student_id=sid).exists():
            raise serializers.ValidationError('This Student ID is already registered.')
        return sid

    def validate_password(self, value):
        password_validation.validate_password(value)
        return value

    def create(self, validated_data):
        student_id = validated_data.pop('student_id')
        department = validated_data.pop('department', 'CSE')
        program = validated_data.pop('program', 'B.Sc. in CSE')
        batch = validated_data.pop('batch', '')
        semester = validated_data.pop('semester', '')
        phone = validated_data.pop('phone', '')

        user = CustomUser.objects.create_user(
            email=validated_data['email'],
            password=validated_data['password'],
            first_name=validated_data['first_name'],
            last_name=validated_data['last_name'],
            phone=phone,
            role=CustomUser.Role.STUDENT,
            is_email_verified=False,
        )
        StudentProfile.objects.create(
            user=user,
            student_id=student_id,
            department=department,
            program=program,
            batch=batch,
            semester=semester,
        )
        return user


class UserSerializer(serializers.ModelSerializer):
    student_profile = serializers.SerializerMethodField()
    librarian_profile = serializers.SerializerMethodField()
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = CustomUser
        fields = [
            'id', 'email', 'first_name', 'last_name', 'full_name',
            'role', 'is_email_verified', 'is_active', 'phone',
            'profile_picture', 'student_profile', 'librarian_profile',
        ]
        read_only_fields = ['id', 'email', 'role', 'is_email_verified', 'is_active']

    def get_full_name(self, obj):
        return obj.get_full_name() or obj.email

    def get_student_profile(self, obj):
        if hasattr(obj, 'student_profile'):
            sp = obj.student_profile
            return {
                'student_id': sp.student_id,
                'department': sp.department,
                'batch': sp.batch,
                'semester': sp.semester,
                'interests': sp.interests,
            }
        return None

    def get_librarian_profile(self, obj):
        if hasattr(obj, 'librarian_profile'):
            lp = obj.librarian_profile
            return {
                'employee_id': lp.employee_id,
                'desk_location': lp.desk_location,
            }
        return None
