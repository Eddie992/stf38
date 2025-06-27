from django.shortcuts import render
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework_simplejwt.authentication import JWTAuthentication
from .serializers import TimeSeriesSerializer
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
        serializer = TimeSeriesSerializer(data=request.data, context={'request': request})
        if serializer.is_valid():
            time_series = serializer.save()
            return Response({
                'message': 'Clock-in successful',
                'time_series': TimeSeriesSerializer(time_series).data
            }, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)