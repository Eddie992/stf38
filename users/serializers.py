from rest_framework import serializers

from directory.models import Branch
from .models import CustomUser, EmployeeProfile

class UserRegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        required=True,
        style={'input_type': 'password'}
    )
    password2 = serializers.CharField(
        write_only=True,
        required=True,
        style={'input_type': 'password'}
    )
    
    class Meta:
        model = CustomUser
        fields = (
            'email', 'password', 'password2', 'first_name', 'last_name', 
        )
        extra_kwargs = {
            'first_name': {'required': True},
            'last_name': {'required': True}
        }
    def validate(self, attrs):
        if attrs['password'] != attrs['password2']:
            raise serializers.ValidationError({
                "password": "Password fields didn't match."
            })
        return attrs
    def create(self, validated_data):
        password = validated_data.pop('password')
        validated_data.pop('password2', None)
        
        # Create user
        user = CustomUser.objects.create_user(password=password, **validated_data)
        
        # Create empty profile
        EmployeeProfile.objects.create(user=user)
        
        return user
    
class UserProfileUpdateSerializer(serializers.ModelSerializer):
    role = serializers.ChoiceField(choices=EmployeeProfile.ROLES, required=True)
    reporting_to = serializers.PrimaryKeyRelatedField(
        queryset=EmployeeProfile.objects.none(),
        required=False,
        allow_null=True,
    )

    def get_fields(self):
        fields = super().get_fields()
        fields['reporting_to'].queryset = EmployeeProfile.objects.filter(role='supervisor')
        fields['service_centre'].queryset = Branch.objects.filter(is_active=True)
        return fields
    # User fields
    first_name = serializers.CharField(source='user.first_name', required=False)
    last_name = serializers.CharField(source='user.last_name', required=False)
    phone = serializers.CharField(source='user.phone', required=False)
    date_of_birth = serializers.DateField(source='user.date_of_birth', required=False)
    class Meta:
        model = EmployeeProfile
        fields = (
            'role', 'reporting_to', 'department', 'position', 'unit', 'grade', 'service_centre',
            'first_name', 'last_name', 'phone', 'date_of_birth'
        )
    def update(self, instance, validated_data):
        # Update User fields if present
        user_data = {}
        if 'user' in validated_data:
            user_data = validated_data.pop('user')
            user = instance.user
            for attr, value in user_data.items():
                setattr(user, attr, value)
            user.save()
        # Update Profile fields
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        
        instance.save()
        return instance
    
class UserSerializer(serializers.ModelSerializer):
    # Flatten profile fields
    employee_id = serializers.CharField(source='employee_profile.employee_id', read_only=True)
    unit = serializers.CharField(source='employee_profile.unit', read_only=True)
    department = serializers.CharField(source='employee_profile.department', read_only=True)
    grade = serializers.CharField(source='employee_profile.grade', read_only=True)
    position = serializers.CharField(source='employee_profile.position', read_only=True)
    role = serializers.CharField(source='employee_profile.role', read_only=True)
    is_approved = serializers.BooleanField(source='employee_profile.is_approved', read_only=True)
    rejection_feedback = serializers.CharField(source='employee_profile.rejection_feedback', read_only=True, allow_null=True)
    reporting_to_name = serializers.CharField(source='employee_profile.reporting_to.user.first_name', read_only=True)
    service_centre = serializers.IntegerField(source='employee_profile.service_centre_id', read_only=True, allow_null=True)
    service_centre_name = serializers.CharField(source='employee_profile.service_centre.name', read_only=True, allow_null=True, default=None)
    class Meta:
        model = CustomUser
        fields = (
            'id',
            'username',
            'email',
            'first_name',
            'last_name',
            'phone',
            'date_of_birth',
            'employee_id',
            'unit',
            'department',
            'grade',
            'position',
            'role',
            'is_approved',
            'rejection_feedback',
            'reporting_to_name',
            'service_centre',
            'service_centre_name',
            'is_active',
            'is_verified'
        )
        read_only_fields = ('id', 'is_active', 'is_verified')

class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(
        style={'input_type': 'password'},
        write_only=True
    )
    
class SupervisorSerializer(serializers.ModelSerializer):
    """Serializer for listing supervisors in dropdown"""
    name = serializers.SerializerMethodField()
    
    class Meta:
        model = EmployeeProfile
        fields = ('id', 'name')
        
    def get_name(self, obj):
        return f"{obj.user.first_name} {obj.user.last_name}"


class ServiceCentreSerializer(serializers.Serializer):
    service_centre = serializers.PrimaryKeyRelatedField(queryset=Branch.objects.filter(is_active=True))
