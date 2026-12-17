import os
SECRET_KEY=os.environ.get("DJANGO_SECRET_KEY","dev-only-change-me")
DEBUG=os.environ.get("DJANGO_DEBUG","0")=="1"
ALLOWED_HOSTS=[s.strip() for s in os.environ.get("ALLOWED_HOSTS","localhost,127.0.0.1,[::1]").split(",") if s.strip()]
ROOT_URLCONF="routeguard.urls"
INSTALLED_APPS=[]
MIDDLEWARE=["django.middleware.security.SecurityMiddleware"]
CACHES={"default":{"BACKEND":"django.core.cache.backends.locmem.LocMemCache","LOCATION":"routeguard","OPTIONS":{"MAX_ENTRIES":3000}}}
DEFAULT_CHARSET="utf-8"
