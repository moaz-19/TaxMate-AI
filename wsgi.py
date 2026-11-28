"""
Production WSGI entrypoint for Gunicorn (Linux) or Waitress (Windows).

Examples:
  gunicorn --workers 4 --threads 4 --bind 0.0.0.0:8000 wsgi:app
  waitress-serve --threads=8 --listen=0.0.0.0:8000 wsgi:app
"""

from flask_app import app

__all__ = ['app']
