from datetime import date, datetime
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from .serializers import TimeSeriesSerializer, TasksAccomplishedSerializer
from .models import TimeSeries


# Create your views here.
class ClockInView(APIView):
    """
    View to handle clock-in functionality.
    Requires authentication.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    def post(self, request):
        today = date.today()
        current_time = timezone.now().time()
        
        # Check if user already clocked in today
        existing_record = TimeSeries.objects.filter(user=request.user, date=today).first()
        if existing_record:
            return Response({
                'error': 'You have already clocked in today.',
                'time_series': TimeSeriesSerializer(existing_record).data
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Create new time series record
        data = {
            'date': today,
            'start_time': current_time
        }
        
        serializer = TimeSeriesSerializer(data=data, context={'request': request})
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
        today = date.today()
        current_time = timezone.now().time()

        try:
            time_record = TimeSeries.objects.get(user=request.user, date=today)
        except TimeSeries.DoesNotExist:
            return Response(
                {'error': 'No active clock-in record found for today.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if time_record.end_time is not None:
            return Response(
                {'error': 'You have already clocked out today.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # --- Early clock-out guard ---
        if time_record.start_time:
            start_dt        = datetime.combine(today, time_record.start_time)
            provisional_end = datetime.combine(today, current_time)
            delta           = provisional_end - start_dt

            if time_record.break_start_time and time_record.break_end_time:
                break_start_dt = datetime.combine(today, time_record.break_start_time)
                break_end_dt   = datetime.combine(today, time_record.break_end_time)
                delta -= (break_end_dt - break_start_dt)

            hours_so_far = delta.total_seconds() / 3600

            if hours_so_far < 8 and not request.data.get('confirm'):
                return Response({
                    'requires_confirmation': True,
                    'hours_so_far': round(hours_so_far, 2),
                    'message': (
                        f"You have only worked {round(hours_so_far, 2)} hours. "
                        "Are you sure you want to clock out?"
                    ),
                }, status=status.HTTP_200_OK)

        # --- Proceed with clock-out ---
        time_record.end_time = current_time

        if time_record.start_time:
            start_dt = datetime.combine(today, time_record.start_time)
            end_dt   = datetime.combine(today, time_record.end_time)
            delta    = end_dt - start_dt

            if time_record.break_start_time and time_record.break_end_time:
                break_start_dt = datetime.combine(today, time_record.break_start_time)
                break_end_dt   = datetime.combine(today, time_record.break_end_time)
                delta -= (break_end_dt - break_start_dt)

            time_record.hours_worked = delta.total_seconds() / 3600

        time_record.save()

        return Response({
            'message': 'Clock-out successful',
            'time_series': TimeSeriesSerializer(time_record).data
        }, status=status.HTTP_200_OK)
class StartBreakView(APIView):
    """
    View to handle start break functionality.
    Requires authentication.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    
    def post(self, request):
        today = date.today()
        
        try:
            time_record = TimeSeries.objects.get(user=request.user, date=today)
        except TimeSeries.DoesNotExist:
            return Response(
                {'error': 'You must clock in before starting a break.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if time_record.break_start_time is not None:
            return Response(
                {'error': 'A break is already in progress.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        time_record.break_start_time = timezone.now().time()
        time_record.save()

        return Response({
            'message': 'Break started successfully',
            'time_series': TimeSeriesSerializer(time_record).data
        }, status=status.HTTP_200_OK)

class MyRecordsView(APIView):
    """
    View to get employee's own time records.
    Requires authentication.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    def get(self, request):
        user = request.user
        records = TimeSeries.objects.filter(user=user)
        
        # Order by date descending
        records = records.order_by('-date')
        
        # Date range filtering
        date_param = request.query_params.get('date')
        start_date = request.query_params.get('start_date')
        end_date = request.query_params.get('end_date')
        
        if date_param:
            # Exact date match
            records = records.filter(date=date_param)
        else:
            # Range filtering
            if start_date:
                records = records.filter(date__gte=start_date)
            if end_date:
                records = records.filter(date__lte=end_date)
            
        serializer = TimeSeriesSerializer(records, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)     

class EndBreakView(APIView):
    """
    View to handle end break functionality.
    Requires authentication.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    
    def post(self, request):
        today = date.today()
        
        try:
            time_record = TimeSeries.objects.get(user=request.user, date=today)
        except TimeSeries.DoesNotExist:
            return Response(
                {'error': 'No active time record found.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not time_record.break_start_time:
            return Response(
                {'error': 'No break has been started.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if time_record.break_end_time is not None:
            return Response(
                {'error': 'Break has already ended.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        time_record.break_end_time = timezone.now().time()
        time_record.save()

        return Response({
            'message': 'Break ended successfully',
            'time_series': TimeSeriesSerializer(time_record).data
        }, status=status.HTTP_200_OK)
        
    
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
        time_series = get_object_or_404(TimeSeries, id=time_series_id, user=request.user)
        serializer = TasksAccomplishedSerializer(data=request.data, context={'time_series': time_series})
        if serializer.is_valid():
            task = serializer.save()
            return Response({
                'message': 'Task accomplished successfully',
                'task': TasksAccomplishedSerializer(task).data
            }, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)