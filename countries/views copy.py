from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError, NotFound
from django.db.models import Q
from django.http import HttpResponse
import os

from .models import Country
from .serializers import CountrySerializer, RefreshResponseSerializer, StatusSerializer
from .utils import CountryDataFetcher, ExternalAPIError, SummaryImageGenerator
from django.conf import settings

class RefreshCountriesView(APIView):
    """
    POST /countries/refresh
    Refresh countries data from external APIs
    """
    def post(self, request):
        try:
            fetcher = CountryDataFetcher()
            result = fetcher.refresh_countries_data()
            
            # Generate summary image after refresh
            image_generator = SummaryImageGenerator()
            image_generator.generate_summary_image()
            
            response_data = {
                'message': 'Countries data refreshed successfully',
                'countries_processed': result['processed'],
                'countries_updated': result['updated'],
                'countries_created': result['created']
            }
            
            serializer = RefreshResponseSerializer(data=response_data)
            serializer.is_valid(raise_exception=True)
            
            return Response(serializer.data, status=status.HTTP_200_OK)
            
        except ExternalAPIError as e:
            return Response({
                'error': 'External data source unavailable',
                'details': str(e)
            }, status=status.HTTP_503_SERVICE_UNAVAILABLE)
            
        except Exception as e:
            return Response({
                'error': 'Internal server error'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class CountriesListView(APIView):
    """
    GET /countries
    Get all countries with filtering and sorting
    """
    def get(self, request):
        countries = Country.objects.all()
        
        # Apply filters
        region = request.query_params.get('region')
        if region:
            countries = countries.filter(region__iexact=region)
        
        currency = request.query_params.get('currency')
        if currency:
            countries = countries.filter(currency_code__iexact=currency)
        
        # Apply sorting
        sort_by = request.query_params.get('sort')
        sorting_map = {
            'gdp_desc': '-estimated_gdp',
            'gdp_asc': 'estimated_gdp',
            'population_desc': '-population',
            'population_asc': 'population',
            'name_asc': 'name',
            'name_desc': '-name',
        }
        
        if sort_by in sorting_map:
            if sort_by in ['gdp_desc', 'gdp_asc']:
                countries = countries.exclude(estimated_gdp__isnull=True)
            countries = countries.order_by(sorting_map[sort_by])
        else:
            countries = countries.order_by('name')
        
        serializer = CountrySerializer(countries, many=True)
        return Response(serializer.data)

class CountryDetailView(APIView):
    """
    GET /countries/:name
    GET and DELETE operations for specific country
    """
    def get_object(self, name):
        try:
            return Country.objects.get(name__iexact=name)
        except Country.DoesNotExist:
            raise NotFound('Country not found')
    
    def get(self, request, name):
        country = self.get_object(name)
        serializer = CountrySerializer(country)
        return Response(serializer.data)
    
    def delete(self, request, name):
        country = self.get_object(name)
        country.delete()
        return Response({
            'message': f'Country {name} deleted successfully'
        }, status=status.HTTP_200_OK)

class StatusView(APIView):
    """
    GET /status
    Get API status and statistics
    """
    def get(self, request):
        total_countries = Country.objects.count()
        
        last_refresh_country = Country.objects.order_by('-last_refreshed_at').first()
        last_refreshed_at = last_refresh_country.last_refreshed_at if last_refresh_country else None
        
        status_data = {
            'total_countries': total_countries,
            'last_refreshed_at': last_refreshed_at
        }
        
        serializer = StatusSerializer(status_data)
        return Response(serializer.data)

class CountriesImageView(APIView):
    """
    GET /countries/image
    Serve the generated summary image
    """
    def get(self, request):
        image_path = os.path.join(settings.CACHE_DIR, 'summary.png')
        
        if not os.path.exists(image_path):
            return Response({
                'error': 'Summary image not found'
            }, status=status.HTTP_404_NOT_FOUND)
        
        try:
            with open(image_path, 'rb') as f:
                return HttpResponse(f.read(), content_type='image/png')
        except Exception as e:
            return Response({
                'error': 'Internal server error'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)