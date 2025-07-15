from django.shortcuts import render
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework_simplejwt.authentication import JWTAuthentication
from .serializers import TimeSeriesSerializer, TasksAccomplishedSerializer
from .models import TimeSeries
from django.shortcuts import get_object_or_404

# Create your views here.
class ClockInView(APIView):
    """
    View to handle clock-in functionality.
    Requires authentication.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = TimeSeriesSerializer(data=request.data, context={'request': request})
        if serializer.is_valid():
            time_series = serializer.save()
            return Response({
                'message': 'Clock-in successful',
                'time_series': TimeSeriesSerializer(time_series).data
            }, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
class ClockOutView(APIView):
    """
    View to handle clock-out functionality.
    Requires authentication.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    
    def post(self, request):
        serializer = TimeSeriesSerializer(data=request.data, context={'request': request})
        if serializer.is_valid():
            time_record = get_object_or_404(TimeSeries, user=request.user, date=request.data.get('date'))
            serializer.update(time_record, serializer.validated_data)
            return Response({
                'message': 'Clock-out successful',
                'time_series': TimeSeriesSerializer(time_record).data
            }, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
class TaskAccomplishedView(APIView):
    """
    View to handle tasks accomplished.
    Requires authentication.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        time_series_id = request.data.get('time_series_id')
        if not time_series_id:
            return Response({'error': 'time_series_id is required.'}, status=status.HTTP_400_BAD_REQUEST)
        time_series = get_object_or_404(TimeSeries, id=time_series_id)
        serializer = TasksAccomplishedSerializer(data=request.data, context={'time_series': time_series})
        if serializer.is_valid():
            task = serializer.save()
            return Response({
                'message': 'Task accomplished successfully',
                'task': TasksAccomplishedSerializer(task).data
            }, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)