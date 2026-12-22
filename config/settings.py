import os
import sys
from pathlib import Path
import environ
import dj_database_url

# Initialize environ
env = environ.Env()

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Read .env file
environ.Env.read_env(os.path.join(BASE_DIR, '.env'))

# Add apps path to system paths to allow clean imports from e.g. "import users"
sys.path.insert(0, os.path.join(BASE_DIR, 'apps'))

DEBUG = env.bool('DEBUG', default=True)

SECRET_KEY = env('SECRET_KEY', default='')
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = 'django-insecure-flyora-go-super-secret-key-2026-production'
    else:
        raise ValueError("The SECRET_KEY environment variable must be set in production.")

ALLOWED_HOSTS = env.list('ALLOWED_HOSTS', default=['*'])
if 'testserver' not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append('testserver')
if '*' not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append('*')

# Custom User Model
AUTH_USER_MODEL = 'users.User'

# Application definition
INSTALLED_APPS = [
    'daphne',  # Daphne must be at the very top to run ASGI server
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    
    # Third Party Apps
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    'drf_spectacular',
    'channels',
    
    # Local Apps
    'users.apps.UsersConfig',
    'profiles',
    'trips',
    'bookings',
    'shipments',
    'wallet',
    'payments',
    'chat',
    'notifications',
    'reviews',
    'support',
    'flights',
    'trust_scores',
    'luggage_sharing',
    'ai_assistant',
    'buy_carry',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',  # WhiteNoise serving static files
    'django.middleware.gzip.GZipMiddleware',       # GZip Response Compression (80% size reduction)
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]


ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'

# Database
print("=" * 60)
print("DATABASE DIAGNOSTICS")
print("=" * 60)
import os
import dj_database_url
import urllib.parse
import psycopg2

raw_db_url = os.environ.get("DATABASE_URL")

if raw_db_url:
    print("DATABASE_URL found. Prioritizing DATABASE_URL for connection.")
    DATABASES = {
        "default": dj_database_url.parse(
            raw_db_url,
            conn_max_age=env.int('CONN_MAX_AGE', default=0),
            conn_health_checks=True,
            ssl_require=True,
        )
    }
else:
    print("DATABASE_URL not found. Falling back to individual DB_* environment variables.")
    DATABASES = {
        'default': {
            'ENGINE': env('DB_ENGINE', default='django.db.backends.postgresql'),
            'NAME': env('DB_NAME', default='flyorago'),
            'USER': env('DB_USER', default='postgres'),
            'PASSWORD': env('DB_PASSWORD', default=''),
            'HOST': env('DB_HOST', default='localhost'),
            'PORT': env('DB_PORT', default='5432'),
            'OPTIONS': {}
        }
    }
    if not DEBUG:
        DATABASES['default']['OPTIONS'] = {'sslmode': 'require'}

# Print resolved config (mask password)
db_conf = DATABASES['default'].copy()
if 'PASSWORD' in db_conf:
    db_conf['PASSWORD'] = '***'
print(f"Resolved DATABASES['default']: {db_conf}")

# Test database connection at startup
try:
    conn_params = {
        'dbname': DATABASES['default']['NAME'],
        'user': DATABASES['default']['USER'],
        'password': DATABASES['default'].get('PASSWORD', ''),
        'host': DATABASES['default'].get('HOST', ''),
        'port': DATABASES['default'].get('PORT', ''),
    }
    options = DATABASES['default'].get('OPTIONS', {})
    if 'sslmode' in options:
        conn_params['sslmode'] = options['sslmode']
    
    print(f"Testing connection to host '{conn_params['host']}' as user '{conn_params['user']}' on db '{conn_params['dbname']}'...")
    conn = psycopg2.connect(**conn_params)
    conn.close()
    print("Database connection test: SUCCESS")
except psycopg2.OperationalError as e:
    print("Database connection test: FAILED (OperationalError)")
    error_msg = str(e)
    if "password authentication failed" in error_msg.lower():
        print(f"CRITICAL ERROR: Password authentication failed for user '{DATABASES['default']['USER']}'.")
        print("Please verify that the password stored in the Render Environment exactly matches the PostgreSQL password.")
        print("Make sure there are no trailing spaces and special characters are properly URL-encoded in DATABASE_URL.")
    else:
        print(f"Reason: {error_msg}")
except Exception as e:
    print(f"Database connection test: FAILED ({type(e).__name__})")
    print(f"Reason: {str(e)}")

print("=" * 60)

# Password validation
# https://docs.djangoproject.com/en/5.0/ref/settings/#auth-password-validators
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Speed up password hashing in development for faster login/signup
if DEBUG:
    PASSWORD_HASHERS = [
        "users.hashers.FastPBKDF2PasswordHasher",
        "django.contrib.auth.hashers.PBKDF2PasswordHasher",
        "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
        "django.contrib.auth.hashers.Argon2PasswordHasher",
        "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
        "django.contrib.auth.hashers.BCryptPasswordHasher",
    ]

# Internationalization
# https://docs.djangoproject.com/en/5.0/topics/i18n/
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

# Razorpay Configuration
RAZORPAY_KEY_ID = env('RAZORPAY_KEY_ID', default='rzp_test_U3ahnywarJuu69')
RAZORPAY_KEY_SECRET = env('RAZORPAY_KEY_SECRET', default='e2AOEFbBB0tw3wspUe26PjRF')

# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.0/howto/static-files/
STATIC_URL = 'static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')
MEDIA_URL = 'media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

# WhiteNoise Static Files Storage configuration for Django 4.2+
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}
WHITENOISE_MANIFEST_STRICT = False

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# REST Framework Configuration
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 15,
    'DEFAULT_THROTTLE_CLASSES': (
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
        'rest_framework.throttling.ScopedRateThrottle',
    ),
    'DEFAULT_THROTTLE_RATES': {
        'anon': '60/minute',
        'user': '120/minute',
        'sensitive': '5/minute',
        'ai_chat': '20/minute',
    }
}

# Swagger Spectacular Settings
SPECTACULAR_SETTINGS = {
    'TITLE': 'FlyoraGo API Documentation',
    'DESCRIPTION': 'Production-ready REST API endpoints for global travel & luggage sharing marketplace.',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
}

# Simple JWT Configuration
from datetime import timedelta
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=env.int('JWT_ACCESS_TOKEN_LIFETIME_MINUTES', default=180)),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=env.int('JWT_REFRESH_TOKEN_LIFETIME_DAYS', default=7)),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'ALGORITHM': 'HS256',
    'SIGNING_KEY': SECRET_KEY,
    'AUTH_HEADER_TYPES': ('Bearer',),
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
}

# CORS Configuration
CORS_ALLOW_ALL_ORIGINS = env.bool('CORS_ALLOW_ALL_ORIGINS', default=False)
CORS_ALLOWED_ORIGINS = env.list('CORS_ALLOWED_ORIGINS', default=[
    'https://flyorago.me',
    'https://www.flyorago.me',
    'http://localhost:5173',
    'http://127.0.0.1:5173',
    'http://localhost:5174',
    'http://127.0.0.1:5174',
    'http://localhost:3000',
])
from corsheaders.defaults import default_headers

CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = [
    *default_headers,
    'idempotency-key',
    'Idempotency-Key',
]

# CSRF Configuration
CSRF_TRUSTED_ORIGINS = env.list('CSRF_TRUSTED_ORIGINS', default=[
    'https://flyorago.me',
    'https://www.flyorago.me',
    'https://*.onrender.com',
    'https://*.vercel.app',
    'http://localhost:5173',
    'http://127.0.0.1:5173',
    'http://localhost:5174',
    'http://127.0.0.1:5174',
])

# Security settings for production
if not DEBUG:
    SECURE_SSL_REDIRECT = env.bool('SECURE_SSL_REDIRECT', default=True)
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = env.bool('SESSION_COOKIE_SECURE', default=True)
    CSRF_COOKIE_SECURE = env.bool('CSRF_COOKIE_SECURE', default=True)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    CSRF_COOKIE_SAMESITE = 'Lax'
    SECURE_REFERRER_POLICY = 'same-origin'
    SECURE_HSTS_SECONDS = env.int('SECURE_HSTS_SECONDS', default=31536000)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool('SECURE_HSTS_INCLUDE_SUBDOMAINS', default=True)
    SECURE_HSTS_PRELOAD = env.bool('SECURE_HSTS_PRELOAD', default=True)
    SECURE_CONTENT_TYPE_NOSNIFF = env.bool('SECURE_CONTENT_TYPE_NOSNIFF', default=True)

# Channels Configuration (WebSockets)
REDIS_URL = env('REDIS_URL', default=env('CELERY_BROKER_URL', default=''))
if REDIS_URL:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {
                "hosts": [REDIS_URL],
            },
        },
    }
else:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        },
    }

# Celery Configuration
CELERY_BROKER_URL = env('CELERY_BROKER_URL', default='')
CELERY_RESULT_BACKEND = env('CELERY_RESULT_BACKEND', default='')

if not CELERY_BROKER_URL:
    CELERY_TASK_ALWAYS_EAGER = True
    CELERY_BROKER_URL = 'memory://'
    CELERY_RESULT_BACKEND = 'cache'
else:
    CELERY_TASK_ALWAYS_EAGER = env.bool('CELERY_TASK_ALWAYS_EAGER', default=False)

CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE

# Cache Configuration — High Performance In-Memory Caching (Google & Meta Grade)
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'flyorago-high-perf-cache',
        'TIMEOUT': 300,
        'OPTIONS': {
            'MAX_ENTRIES': 20000,
            'CULL_FREQUENCY': 3,
        }
    }
}


# Cloudinary Integration (Mocked if credentials are dummy)
import cloudinary
import cloudinary.uploader
import cloudinary.api

cloudinary.config(
    cloud_name=env('CLOUDINARY_CLOUD_NAME', default='dummy_cloud'),
    api_key=env('CLOUDINARY_API_KEY', default='dummy_api_key'),
    api_secret=env('CLOUDINARY_API_SECRET', default='dummy_api_secret'),
    secure=True
)

# Production logging configuration
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
        'simple': {
            'format': '{levelname} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': env('DJANGO_LOG_LEVEL', default='INFO'),
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': env('DJANGO_LOG_LEVEL', default='INFO'),
            'propagate': False,
        },
    },
}

# AI Assistant Settings
AI_PROVIDER = env('AI_PROVIDER', default='gemini')
GEMINI_API_KEY = env('GEMINI_API_KEY', default='')

# Email System Settings (Brevo HTTP API / Brevo SMTP / Resend HTTP API)
EMAIL_PROVIDER = env('EMAIL_PROVIDER', default='auto')
BREVO_API_KEY = env('BREVO_API_KEY', default='')
BREVO_SMTP_HOST = env('BREVO_SMTP_HOST', default='smtp-relay.brevo.com')
BREVO_SMTP_PORT = env.int('BREVO_SMTP_PORT', default=587)
BREVO_SMTP_USER = env('BREVO_SMTP_USER', default='')
BREVO_SMTP_PASSWORD = env('BREVO_SMTP_PASSWORD', default='')
RESEND_API_KEY = env('RESEND_API_KEY', default='')
EMAIL_FROM = env('EMAIL_FROM', default='FlyoraGo <no-reply@flyorago.tech>')
EMAIL_REPLY_TO = env('EMAIL_REPLY_TO', default='support@flyorago.tech')
EMAIL_ENV = env('EMAIL_ENV', default='development')
EMAIL_TEST_MODE = env.bool('EMAIL_TEST_MODE', default=False)
SITE_URL = env('SITE_URL', default='https://flyorago.me')

# Max payload size for Base64 image uploads (50MB)
DATA_UPLOAD_MAX_MEMORY_SIZE = 52428800
FILE_UPLOAD_MAX_MEMORY_SIZE = 52428800

# Google OAuth Client
GOOGLE_CLIENT_ID = env('GOOGLE_CLIENT_ID', default='1086456796372-b5dijct15asf51gsb9tf4rhdfnnnj58c.apps.googleusercontent.com')


