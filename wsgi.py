"""Entry point for gunicorn: gunicorn wsgi:app"""
from app.main import create_app

app = create_app()
