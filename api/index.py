"""Vercel serverless entry point for the Django application."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'elsadeek.settings')

from django.core.wsgi import get_wsgi_application

app = get_wsgi_application()
