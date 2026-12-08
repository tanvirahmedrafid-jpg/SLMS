from django.conf import settings
from django.contrib.auth import authenticate, login, logout, password_validation, update_session_auth_hash
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from rest_framework import status
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.models import AuditLog
from .models import CustomUser
from .permissions import IsAdminRole
from .serializers import StudentRegistrationSerializer, UserSerializer


def _get_client_ip(request):
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = StudentRegistrationSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({'errors': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.save()
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        verify_url = f"{request.scheme}://{request.get_host()}/api/auth/verify-email/?uid={uid}&token={token}"

        send_mail(
            subject='Verify your S-liBro Student Account',
            message=f'Welcome to S-liBro!\n\nPlease verify your email by visiting:\n{verify_url}\n',
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=True,
        )

        AuditLog.objects.create(
            actor=user,
            action='STUDENT_REGISTERED',
            target_model='CustomUser',
            target_id=str(user.pk),
            ip_address=_get_client_ip(request),
        )
        return Response(
            {
                'message': 'Registration successful. Please check your email to verify your account.',
                'user': UserSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )


class VerifyEmailView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        uid = request.query_params.get('uid', '')
        token = request.query_params.get('token', '')
        return self._verify(uid, token)

    def post(self, request):
        uid = request.data.get('uid', '')
        token = request.data.get('token', '')
        return self._verify(uid, token)

    def _verify(self, uid, token):
        try:
            user_id = force_str(urlsafe_base64_decode(uid))
            user = CustomUser.objects.get(pk=user_id)
        except (TypeError, ValueError, OverflowError, CustomUser.DoesNotExist):
            return Response({'error': 'Invalid verification link.'}, status=status.HTTP_400_BAD_REQUEST)

        if default_token_generator.check_token(user, token):
            user.is_email_verified = True
            user.save(update_fields=['is_email_verified'])
            return Response({'message': 'Email verified successfully.'})
        return Response({'error': 'Verification token is invalid or expired.'}, status=status.HTTP_400_BAD_REQUEST)


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        identifier = (
            request.data.get('email')
            or request.data.get('identifier')
            or request.data.get('student_id')
            or ''
        ).strip()
        password = request.data.get('password') or ''
        expected_role = (request.data.get('role') or '').upper().strip()
        remember_me = bool(request.data.get('remember_me', False))

        if not identifier or not password:
            return Response({'error': 'Email / Student ID and password are required.'}, status=status.HTTP_400_BAD_REQUEST)

        user_obj = None
        if '@' in identifier:
            user_obj = CustomUser.objects.filter(email=identifier.lower()).first()
        else:
            from .models import StudentProfile
            profile = StudentProfile.objects.select_related('user').filter(student_id__iexact=identifier).first()
            if profile:
                user_obj = profile.user

        if user_obj is None:
            return Response({'error': 'Invalid email / Student ID or password.'}, status=status.HTTP_401_UNAUTHORIZED)

        if user_obj.is_locked():
            return Response(
                {'error': 'Account temporarily locked due to repeated failed login attempts. Try again later.'},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        if not user_obj.is_active:
            return Response({'error': 'This account has been deactivated.'}, status=status.HTTP_403_FORBIDDEN)

        user = authenticate(request, email=user_obj.email, password=password)
        if user is None:
            user_obj.record_failed_login()
            AuditLog.objects.create(
                actor=user_obj,
                action='LOGIN_FAILED',
                target_model='CustomUser',
                target_id=str(user_obj.pk),
                ip_address=_get_client_ip(request),
            )
            return Response({'error': 'Invalid email or password.'}, status=status.HTTP_401_UNAUTHORIZED)

        if expected_role and user.role != expected_role:
            return Response(
                {'error': f'This account does not have {expected_role} access.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        user.reset_login_attempts()
        login(request, user)
        if remember_me:
            request.session.set_expiry(1209600)  # 14 days
        else:
            request.session.set_expiry(0)  # Browser session

        AuditLog.objects.create(
            actor=user,
            action='LOGIN_SUCCESS',
            target_model='CustomUser',
            target_id=str(user.pk),
            ip_address=_get_client_ip(request),
        )
        return Response({'message': 'Login successful.', 'user': UserSerializer(user).data})


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        AuditLog.objects.create(
            actor=request.user,
            action='LOGOUT',
            target_model='CustomUser',
            target_id=str(request.user.pk),
            ip_address=_get_client_ip(request),
        )
        logout(request)
        return Response({'message': 'Logged out successfully.'})


class MeView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get(self, request):
        return Response({'user': UserSerializer(request.user).data})

    def patch(self, request):
        user = request.user
        for field in ('first_name', 'last_name', 'phone'):
            if field in request.data:
                setattr(user, field, str(request.data[field]).strip())

        if 'profile_picture' in request.FILES:
            pic = request.FILES['profile_picture']
            if pic.size > 2 * 1024 * 1024:
                return Response({'error': 'Profile picture must be under 2 MB.'}, status=status.HTTP_400_BAD_REQUEST)
            if not pic.content_type.startswith('image/'):
                return Response({'error': 'Invalid image file type.'}, status=status.HTTP_400_BAD_REQUEST)
            user.profile_picture = pic

        user.save()

        if hasattr(user, 'student_profile'):
            sp = user.student_profile
            if 'department' in request.data:
                sp.department = str(request.data['department']).strip()
            if 'batch' in request.data:
                sp.batch = str(request.data['batch']).strip()
            if 'semester' in request.data:
                sp.semester = str(request.data['semester']).strip()
            if 'interests' in request.data and isinstance(request.data['interests'], list):
                sp.interests = [str(x).strip() for x in request.data['interests'][:15]]
            sp.save()

        return Response({'message': 'Profile updated.', 'user': UserSerializer(user).data})


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        old_password = request.data.get('old_password', '')
        new_password = request.data.get('new_password', '')
        if not request.user.check_password(old_password):
            return Response({'error': 'Current password is incorrect.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            password_validation.validate_password(new_password, request.user)
        except Exception as exc:
            return Response({'error': list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

        request.user.set_password(new_password)
        request.user.save()
        update_session_auth_hash(request, request.user)
        return Response({'message': 'Password changed successfully.'})


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = (request.data.get('email') or '').lower().strip()
        user = CustomUser.objects.filter(email=email).first()
        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            reset_url = f"{request.scheme}://{request.get_host()}/?reset_uid={uid}&reset_token={token}"
            send_mail(
                subject='S-liBro Password Reset',
                message=f'Reset your password using this link:\n{reset_url}\n',
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=True,
            )
        # Always return 200 to prevent email enumeration
        return Response({'message': 'If that email exists, a password reset link has been sent.'})


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        uid = request.data.get('uid', '')
        token = request.data.get('token', '')
        new_password = request.data.get('new_password', '')
        try:
            user_id = force_str(urlsafe_base64_decode(uid))
            user = CustomUser.objects.get(pk=user_id)
        except (TypeError, ValueError, OverflowError, CustomUser.DoesNotExist):
            return Response({'error': 'Invalid reset link.'}, status=status.HTTP_400_BAD_REQUEST)

        if not default_token_generator.check_token(user, token):
            return Response({'error': 'Reset token is invalid or expired.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            password_validation.validate_password(new_password, user)
        except Exception as exc:
            return Response({'error': list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(new_password)
        user.reset_login_attempts()
        user.save()
        return Response({'message': 'Password has been reset successfully.'})


class AdminUserListView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        users = CustomUser.objects.all().order_by('-date_joined')
        return Response({'users': UserSerializer(users, many=True).data})


class AdminToggleUserActiveView(APIView):
    permission_classes = [IsAdminRole]

    def post(self, request, user_id):
        try:
            target = CustomUser.objects.get(pk=user_id)
        except CustomUser.DoesNotExist:
            return Response({'error': 'User not found.'}, status=status.HTTP_404_NOT_FOUND)

        if target.pk == request.user.pk:
            return Response({'error': 'You cannot deactivate your own account.'}, status=status.HTTP_400_BAD_REQUEST)

        target.is_active = not target.is_active
        target.save(update_fields=['is_active'])
        AuditLog.objects.create(
            actor=request.user,
            action='USER_STATUS_TOGGLED',
            target_model='CustomUser',
            target_id=str(target.pk),
            details={'is_active': target.is_active},
            ip_address=_get_client_ip(request),
        )
        return Response({'user': UserSerializer(target).data})
