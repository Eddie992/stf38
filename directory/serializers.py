from rest_framework import serializers

from .importer import EXTENSION_RE, MAX_EXTENSION_LEN, normalize_extension
from .models import Branch, BranchExtension, ExtensionImport
from .ranking import LEVEL_CHOICES, LEVEL_LABELS


def _full_name(user):
    if user is None:
        return None
    name = f'{user.first_name} {user.last_name}'.strip()
    return name or user.email


class BranchListSerializer(serializers.ModelSerializer):
    extension_count = serializers.IntegerField(read_only=True)
    last_updated = serializers.DateTimeField(read_only=True)
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = Branch
        fields = ('id', 'public_id', 'name', 'kind', 'town', 'region', 'main_phone',
                  'extension_count', 'last_updated', 'can_edit')

    def get_can_edit(self, obj):
        ids = self.context.get('editable_ids')
        return ids is None or obj.id in ids


class BranchExtensionSerializer(serializers.ModelSerializer):
    updated_by_name = serializers.SerializerMethodField()
    # Optional on create: worked out from the title when left out.
    level = serializers.ChoiceField(choices=LEVEL_CHOICES, required=False)
    level_label = serializers.SerializerMethodField()

    class Meta:
        model = BranchExtension
        fields = ('id', 'position', 'extension', 'notes', 'level', 'level_label', 'sort_order',
                  'updated_by_name', 'updated_at')
        read_only_fields = ('id', 'sort_order', 'updated_by_name', 'updated_at')

    def get_updated_by_name(self, obj):
        return _full_name(obj.updated_by)

    def get_level_label(self, obj):
        return LEVEL_LABELS.get(obj.level)

    def validate_position(self, value):
        value = ' '.join(value.split())
        if not value:
            raise serializers.ValidationError('Position is required.')
        branch = self.context['branch']
        clash = branch.extensions.filter(position__iexact=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError(f'"{value}" already exists at this branch.')
        return value

    def validate_extension(self, value):
        value = normalize_extension(value)
        if not EXTENSION_RE.match(value) or len(value) > MAX_EXTENSION_LEN:
            raise serializers.ValidationError('Use digits only, e.g. 2101 (separate several with /).')
        return value


class ExtensionImportSerializer(serializers.ModelSerializer):
    uploaded_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ExtensionImport
        fields = ('id', 'filename', 'mode', 'created', 'updated', 'unchanged', 'removed', 'skipped',
                  'uploaded_by_name', 'created_at')

    def get_uploaded_by_name(self, obj):
        return _full_name(obj.uploaded_by)


class OfficerSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(source='id')
    name = serializers.SerializerMethodField()
    email = serializers.EmailField()
    position = serializers.SerializerMethodField()

    def get_name(self, obj):
        return _full_name(obj)

    def get_position(self, obj):
        profile = getattr(obj, 'employee_profile', None)
        return profile.position if profile else None
