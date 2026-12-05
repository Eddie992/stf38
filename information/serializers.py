from rest_framework import serializers
from .models import Communication, DepartmentExtension
from users.models import EmployeeProfile


# ---------------------------------------------------------------------------
# Communications
# ---------------------------------------------------------------------------

class CommunicationSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField(read_only=True)
    service_centre_name = serializers.CharField(source='service_centre.name', read_only=True, default=None)
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model  = Communication
        fields = (
            'id', 'title', 'body', 'scope', 'service_centre', 'service_centre_name', 'department',
            'is_pinned', 'author', 'author_name', 'created_at', 'can_edit',
        )
        read_only_fields = ('id', 'author', 'author_name', 'created_at', 'department', 'service_centre_name', 'can_edit')
        # The form marks the title optional.
        extra_kwargs = {'title': {'required': False, 'allow_blank': True}}

    def get_author_name(self, obj):
        return f"{obj.author.first_name} {obj.author.last_name}"

    def get_can_edit(self, obj):
        from .audience import can_modify
        request = self.context.get('request')
        return bool(request and can_modify(request.user, obj))


# ---------------------------------------------------------------------------
# Employee Directory
# ---------------------------------------------------------------------------

class EmployeeDirectoryPublicSerializer(serializers.ModelSerializer):
    """
    Visible to all authenticated users.
    Exposes first name, last name, and email only.
    """
    first_name = serializers.CharField(source='user.first_name', read_only=True)
    last_name  = serializers.CharField(source='user.last_name',  read_only=True)
    email      = serializers.EmailField(source='user.email',     read_only=True)

    class Meta:
        model  = EmployeeProfile
        fields = ('id', 'first_name', 'last_name', 'email')


class EmployeeDirectoryDetailSerializer(serializers.ModelSerializer):
    """
    Full details — only returned to the employee's direct reporting supervisor or an admin.
    """
    first_name  = serializers.CharField(source='user.first_name', read_only=True)
    last_name   = serializers.CharField(source='user.last_name',  read_only=True)
    email       = serializers.EmailField(source='user.email',     read_only=True)
    phone       = serializers.CharField(source='user.phone',      read_only=True)

    class Meta:
        model  = EmployeeProfile
        fields = (
            'id', 'first_name', 'last_name', 'email',
            'phone', 'department', 'position', 'unit', 'employee_id',
        )


# ---------------------------------------------------------------------------
# Department Extensions
# ---------------------------------------------------------------------------

class DepartmentExtensionSerializer(serializers.ModelSerializer):
    class Meta:
        model  = DepartmentExtension
        fields = ('id', 'department', 'extension_code', 'notes')
