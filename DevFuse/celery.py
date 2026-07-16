import os
from celery import Celery
from celery.signals import setup_logging

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'DevFuse.settings')

@setup_logging.connect
def config_logging(**kwargs):
    from logging.config import dictConfig
    from django.conf import settings
    dictConfig(settings.LOGGING)

app = Celery('DevFuse')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()