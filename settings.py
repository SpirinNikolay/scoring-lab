from pathlib import Path
import secrets
BASE_DIR=Path(__file__).resolve().parent
DATA=BASE_DIR/'data'
DATA.mkdir(exist_ok=True)
key=DATA/'secret'
if not key.exists():
    key.write_text(secrets.token_hex(40))
SECRET_KEY=key.read_text()
ALLOWED_HOSTS=['localhost','127.0.0.1']
ROOT_URLCONF='urls'
INSTALLED_APPS=['django.contrib.'+s for s in ('admin','auth','contenttypes','sessions','messages','staticfiles')]
MIDDLEWARE=['django.'+s for s in ('middleware.security.SecurityMiddleware','contrib.sessions.middleware.SessionMiddleware','middleware.common.CommonMiddleware','middleware.csrf.CsrfViewMiddleware','contrib.auth.middleware.AuthenticationMiddleware','contrib.messages.middleware.MessageMiddleware','middleware.clickjacking.XFrameOptionsMiddleware')]
DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':DATA/'app.sqlite3'}}
TEMPLATES=[{'BACKEND':'django.template.backends.django.DjangoTemplates','DIRS':[BASE_DIR],'APP_DIRS':True,'OPTIONS':{'context_processors':['django.template.context_processors.request','django.contrib.auth.context_processors.auth','django.contrib.messages.context_processors.messages']}}]
STATIC_URL='/static/'
LANGUAGE_CODE='ru'
TIME_ZONE='Europe/Moscow'
LOGIN_URL='/login/'
LOGIN_REDIRECT_URL='/'
LOGOUT_REDIRECT_URL='/login/'
AUTH_PASSWORD_VALIDATORS=[{'NAME':'django.contrib.auth.password_validation.'+s} for s in ('MinimumLengthValidator','CommonPasswordValidator','NumericPasswordValidator')]

INSTALLED_APPS.append('catalog')
import os
if os.getenv('LAB_RESTORE'):
    import re
    sub=os.environ['LAB_RESTORE']
    if not re.fullmatch('restore-[a-zA-Z0-9_-]+',sub) or not (DATA/sub/'app.sqlite3').exists():
        raise ValueError('Не найдена восстановленная копия')
    DATA=DATA/sub
    DATABASES['default']['NAME']=DATA/'app.sqlite3'
    SESSION_COOKIE_NAME='session_'+sub
    CSRF_COOKIE_NAME='csrf_'+sub
MIDDLEWARE.append('control.Control')
