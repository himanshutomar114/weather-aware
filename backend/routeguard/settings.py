import os
from pathlib import Path

_env_path=Path(__file__).resolve().parent.parent.parent/".env"
if _env_path.is_file():
    for _line in _env_path.read_text(encoding="utf-8").splitlines():
        _line=_line.strip()
        if not _line or _line.startswith("#") or "=" not in _line:
            continue
        _k,_v=_line.split("=",1)
        _k=_k.strip()
        _v=_v.strip().strip('"').strip("'")
        if _k and not os.environ.get(_k):
            os.environ[_k]=_v

SECRET_KEY=os.environ.get("DJANGO_SECRET_KEY","dev-only-change-me")
DEBUG=os.environ.get("DJANGO_DEBUG","0")=="1"
ALLOWED_HOSTS=[s.strip() for s in os.environ.get("ALLOWED_HOSTS","localhost,127.0.0.1,[::1]").split(",") if s.strip()]
ROOT_URLCONF="routeguard.urls"
INSTALLED_APPS=[]
MIDDLEWARE=["django.middleware.security.SecurityMiddleware"]
CACHES={"default":{"BACKEND":"django.core.cache.backends.locmem.LocMemCache","LOCATION":"routeguard","OPTIONS":{"MAX_ENTRIES":3000}}}
DEFAULT_CHARSET="utf-8"
