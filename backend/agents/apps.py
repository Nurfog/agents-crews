from django.apps import AppConfig

class AgentsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'agents'
    verbose_name = 'Agentes IA'

    def ready(self):
        from .queue import start_worker
        start_worker()
