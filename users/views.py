from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import RefreshToken
from .serializers import UserSerializer, UserRegistrationSerializer, LoginSerializer, SupervisorSerializer, UserProfileUpdateSerializer, ServiceCentreSerializer
from .models import EmployeeProfile
from django.shortcuts import get_object_or_404
from django.contrib.auth import get_user_model, authenticate
# Create your views here.

class UserRegistrationView(APIView):
    permission_classes = [AllowAny] 
    
    def post(self, request):
        serializer = UserRegistrationSerializer(data=request.data)
        if serializer.is_valid():
            user = serializer.save()
            return Response({
                'user': UserSerializer(user).data,
                'message': 'User registered successfully'
            }, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
class UserDetailView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    
    def get_user_object(self, user_id):
        User = get_user_model()
        return get_object_or_404(User, id=user_id)
    def _check_permission(self, request, user_id):
        is_admin = getattr(getattr(request.user, 'employee_profile', None), 'role', None) == 'admin'
        if request.user.id != user_id and not is_admin:
            return Response({'error': 'Unauthorized.'}, status=status.HTTP_403_FORBIDDEN)
        return None

    def get(self, request, user_id):
        denied = self._check_permission(request, user_id)
        if denied:
            return denied
        user = self.get_user_object(user_id)
        serializer = UserSerializer(user)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, user_id):
        denied = self._check_permission(request, user_id)
        if denied:
            return denied
        user = self.get_user_object(user_id)
        serializer = UserSerializer(user, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, user_id):
        denied = self._check_permission(request, user_id)
        if denied:
            return denied
        user = self.get_user_object(user_id)
        user_data = UserSerializer(user).data
        user.delete()
        return Response({
            'message': 'User deleted successfully',
            'deleted_user': user_data
        }, status=status.HTTP_200_OK)
    
class LoginView(APIView):
    permission_classes = [AllowAny]
    
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        if serializer.is_valid():
            email = serializer.validated_data['email']
            password = serializer.validated_data['password']
            user = authenticate(request, username=email, password=password)
            
            if user:
                refresh = RefreshToken.for_user(user)
                return Response({
                    'refresh': str(refresh),
                    'access': str(refresh.access_token),
                    'user': UserSerializer(user).data
                }, status=status.HTTP_200_OK)
                
            return Response({
                'error': 'Invalid credentials'
            }, status=status.HTTP_401_UNAUTHORIZED)
            
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
class MeView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        serializer = UserSerializer(request.user)
        return Response(serializer.data, status=status.HTTP_200_OK)
class SupervisorListView(APIView):
    authentication_classes = [JWTAuthentication] # Or AllowAny if needed for signup
    permission_classes = [AllowAny] # AllowAny because new users need this during signup
    
    def get(self, request):
        supervisors = EmployeeProfile.objects.filter(role='supervisor')
        # Optionally filter by is_approved=True if you want to only show approved supervisors
        # supervisors = supervisors.filter(is_approved=True)
        serializer = SupervisorSerializer(supervisors, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
    
class UserProfileUpdateView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    def get(self, request):
        serializer = UserProfileUpdateSerializer(request.user.employee_profile)
        return Response(serializer.data)
    def put(self, request):
        profile = request.user.employee_profile
        serializer = UserProfileUpdateSerializer(profile, data=request.data, partial=True)
        
        if serializer.is_valid():
            role = serializer.validated_data.get('role', profile.role)

            if role == 'admin':
                return Response(
                    {'error': 'Admin role cannot be self-assigned.'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            if role == 'supervisor':
                serializer.save(is_approved=True, rejection_feedback=None)
            else:
                serializer.save(is_approved=False, rejection_feedback=None)
                
            # Return full user data to update frontend context
            return Response({
                'message': 'Profile updated successfully',
                'user': UserSerializer(request.user).data
            }, status=status.HTTP_200_OK)
            
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
class PendingSubordinatesView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    def get(self, request):
        # Only supervisors and admins can view pending subordinates
        if not hasattr(request.user, 'employee_profile') or request.user.employee_profile.role not in ['supervisor', 'admin']:
            return Response({'error': 'Unauthorized'}, status=status.HTTP_403_FORBIDDEN)
        
        pending_users = EmployeeProfile.objects.filter(
            reporting_to=request.user.employee_profile,
            is_approved=False
        ).select_related('user')
        queryset = [p.user for p in pending_users]
        serializer = UserSerializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
    
class ApproveUserView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    def post(self, request, user_id):
        if not hasattr(request.user, 'employee_profile') or request.user.employee_profile.role not in ['supervisor', 'admin']:
            return Response({'error': 'Unauthorized'}, status=status.HTTP_403_FORBIDDEN)
        
        employee_to_approve = get_object_or_404(EmployeeProfile, user_id=user_id)
        
        if employee_to_approve.reporting_to != request.user.employee_profile and request.user.employee_profile.role != 'admin':
            return Response({'error': 'Not your subordinate'}, status=status.HTTP_403_FORBIDDEN)
        
        employee_to_approve.is_approved = True
        employee_to_approve.rejection_feedback = None  # Clear any previous feedback on approval
        employee_to_approve.save()
        
        return Response({
            'message': f'User {employee_to_approve.user.email} approved successfully',
            'user': UserSerializer(employee_to_approve.user).data
        }, status=status.HTTP_200_OK)
    
class RejectUserView(APIView):
    """
    Allows a supervisor to reject (or request changes from) a pending employee.
    Sets is_approved=False and stores feedback for the employee to see.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    def post(self, request, user_id):
        if not hasattr(request.user, 'employee_profile') or request.user.employee_profile.role not in ['supervisor', 'admin']:
            return Response({'error': 'Unauthorized'}, status=status.HTTP_403_FORBIDDEN)
        employee = get_object_or_404(EmployeeProfile, user_id=user_id)
        if employee.reporting_to != request.user.employee_profile and request.user.employee_profile.role != 'admin':
            return Response({'error': 'Not your subordinate'}, status=status.HTTP_403_FORBIDDEN)
        feedback = request.data.get('feedback', '').strip()
        if not feedback:
            return Response({'error': 'Feedback is required when requesting changes.'}, status=status.HTTP_400_BAD_REQUEST)
        employee.is_approved = False
        employee.rejection_feedback = feedback
        employee.save()
        return Response({
            'message': f'Change request sent to {employee.user.email}',
            'user': UserSerializer(employee.user).data
        }, status=status.HTTP_200_OK)


class MyServiceCentreView(APIView):
    """PUT {"service_centre": <branch id>}: set where I work.

    Separate from the profile endpoint on purpose: that one resets employee
    approval on every save, which must not happen for this choice.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def put(self, request):
        profile = getattr(request.user, 'employee_profile', None)
        if profile is None:
            return Response({'error': 'Complete your profile first.'}, status=status.HTTP_400_BAD_REQUEST)
        serializer = ServiceCentreSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile.service_centre = serializer.validated_data['service_centre']
        profile.save(update_fields=['service_centre'])
        return Response({'user': UserSerializer(request.user).data}, status=status.HTTP_200_OK)
