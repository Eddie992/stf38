from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import Task

User = get_user_model()


class TaskUserSerializer(serializers.ModelSerializer):
    """Minimal user representation nested inside Task responses."""

    class Meta:
        model  = User
        fields = ['id', 'first_name', 'last_name', 'email']
        read_only_fields = fields


class TaskSerializer(serializers.ModelSerializer):
    created_by_detail  = TaskUserSerializer(source='created_by',  read_only=True)
    assigned_to_detail = TaskUserSerializer(source='assigned_to', read_only=True)

    class Meta:
        model  = Task
        fields = [
            'id',
            'title',
            'description',
            'status',
            'created_date',
            'due_date',
            'completed_date',
            'created_by',
            'created_by_detail',
            'assigned_to',
            'assigned_to_detail',
        ]
        read_only_fields = ['created_date', 'completed_date', 'created_by']

    def create(self, validated_data):
        # Automatically set created_by to the request user
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)
