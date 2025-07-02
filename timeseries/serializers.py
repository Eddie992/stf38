from rest_framework import serializers
from .models import TimeSeries
from datetime import datetime, date

class TimeSeriesSerializer(serializers.ModelSerializer):
    class Meta:
        model = TimeSeries
        fields = ('__all__')
        read_only_fields = ('id', 'user')

    def create(self, validated_data):
        """
        Create a new TimeSeries instance with the validated data.
        The user field is set to the current user from the context.
        """
        user = self.context['request'].user
        validated_data['user'] = user
        return super().create(validated_data)
    
    def update(self, instance, validated_data):
        """
        Update an existing TimeSeries instance with the validated data.
        The user field is not updated to maintain the original user.
        """
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance
    
    def calculate_hours_worked(self, start_time, end_time):
        """
        Calculate the hours worked based on start and end times.
        """
        if start_time and end_time:
            delta = datetime.combine(date.min, end_time) - datetime.combine(date.min, start_time)
            return delta.total_seconds() / 3600