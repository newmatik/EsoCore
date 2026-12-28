# EsoCore Server

Django REST Framework backend for the EsoCore IoT monitoring system.

**Status: In Development** -- Core REST API endpoints for device authentication, telemetry ingestion, and
configuration are implemented. MQTT real-time messaging and advanced analytics features are planned.

## Features

- **Device Management**: Register and manage IoT devices with API key authentication
- **Telemetry Ingestion**: High-performance time-series data collection
- **Asset Monitoring**: Track equipment cycles and maintenance schedules
- **Event Processing**: Real-time system events and alert management
- **User Management**: Role-based access control and customizable dashboards
- **RESTful API**: Complete REST API with OpenAPI/Swagger documentation

## Technology Stack

- **Framework**: Django 5.2 with Django REST Framework 3.16
- **Database**: SQLite (development) / PostgreSQL (production)
- **Authentication**: API Key authentication with session support
- **API Documentation**: DRF Spectacular (OpenAPI/Swagger)
- **Deployment**: Gunicorn / ASGI-compatible

## Quick Start

### Prerequisites

- Python 3.11+
- Poetry (recommended for Python dependencies)
- pnpm (for code quality scripts)

### Installation (Poetry)

1. **Navigate to server directory:**

   ```bash
   cd server
   ```

2. **Install dependencies with Poetry:**

   ```bash
   poetry install
   ```

3. **Activate the virtual environment (Poetry 2):**

   ```bash
   # Print the activation command, then evaluate it
   eval $(poetry env activate)
   # Or prefix all commands with: poetry run ...
   ```

4. **Run migrations:**

   ```bash
   poetry run python manage.py migrate
   ```

5. **Set up code quality tools (optional):**

   The project includes `package.json` with pnpm scripts for code quality tools. These are pre-configured and ready to use with the Poetry
   environment.

6. **Create superuser:**

   ```bash
   poetry run python manage.py createsuperuser
   ```

7. **Run development server:**

   ```bash
   poetry run python manage.py runserver
   ```

The API will be available at `http://localhost:8000/api/`

## API Endpoints

### Device-Facing Endpoints

- `POST /api/iot/v1/auth/handshake` - Authentication handshake
- `POST /api/iot/v1/telemetry/batch` - Telemetry data ingestion
- `GET /api/iot/v1/config` - Device configuration
- `GET /api/iot/v1/ota/check` - OTA update check
- `POST /api/iot/v1/ota/report` - OTA update status report

### Management Endpoints

- `/api/devices/devices/` - Device management
- `/api/devices/sites/` - Site management
- `/api/devices/firmware/` - Firmware bundle management (only staff users can write)
- `/api/assets/` - Asset management
- `/api/events/` - Event management
- `/api/telemetry/` - Telemetry data access
- `/api/users/` - User management
- `/api/auth/login/`, `/api/auth/logout/`, `/api/auth/me/` - User authentication
- `/api/dashboard/summary/` - Dashboard summary

## Authentication

### API Key Authentication (Devices)

Devices authenticate using API keys. Preferred header is `X-Auth-Key` (also accepts `X-API-Key` for compatibility):

```bash
curl -H "X-Device-Id: <uuid>" \
     -H "X-Auth-Key: <device-api-key>" \
     -H "Content-Type: application/json" \
     http://localhost:8000/api/iot/v1/telemetry/batch
```

### Telemetry upload integrity

`POST /api/iot/v1/telemetry/batch` requires a client-generated UUID in
`Idempotency-Key`. Retain the same UUID when retrying a failed upload. Successful
replays return the existing duplicate response (`409`), rather than inserting
more points.

Each reading requires an ISO-8601 timestamp, a nonempty metric (up to 255
characters), and a finite numeric value. Optional units are limited to 50
characters; metadata is an object. Invalid readings contribute to `rejected`
and are never assigned an invented server timestamp. Valid readings contribute
to `accepted`.

The packet receipt, valid readings and device last-seen update commit in one
transaction. A storage failure returns `500` and leaves the upload retryable
under its original key. A supplied `Content-SHA256` must match the raw request
bytes before JSON parsing; an unavailable checksum body is rejected explicitly.
Malformed JSON or upload IDs return `400`.

This controls new uploads. Historical incomplete receipts or partial data from
the older write path require a separate review; the API does not erase or
reconstruct them automatically.

### Session Authentication (Users)

Users authenticate via Django's session framework for web interface access.

## Configuration

### Environment Variables

The following environment variables can be set for production deployment. For local development the defaults
in `settings.py` are sufficient (SQLite, DEBUG=True).

> **Note:** The `.env` file is **not** auto-loaded by the Django settings. Set these as real environment
> variables, or add `python-dotenv` loading to `settings.py` if you prefer `.env` files.

```bash
DEBUG=True
SECRET_KEY=your-secret-key-here
ALLOWED_HOSTS=localhost,127.0.0.1
CORS_ALLOWED_ORIGINS=http://localhost:3080,http://127.0.0.1:3080
BRAND_NAME=Newmatik
PRODUCT_NAME=EsoCore
```

`ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS` are comma-separated lists; whitespace around entries and empty entries
are ignored. `CORS_ALLOWED_ORIGINS` takes full origins (scheme, host and optional port, no trailing slash). Setting
it replaces the defaults, which only cover local development (the portal on `:3080` plus `localhost`, `127.0.0.1`
and `0.0.0.0` on ports 3001, 3002 and 8000; see `DEFAULT_CORS_ALLOWED_ORIGINS` in `esocore_api/settings.py`). A
deployment that serves the portal from its own domain must set it, for example
`CORS_ALLOWED_ORIGINS=https://portal.example.com`.

### Branding (Admin Title)

Admin branding is configured in `esocore_api/branding.py`.

Defaults:

```python
BRAND_NAME = "Newmatik"
PRODUCT_NAME = "EsoCore"
# Admin title becomes: "EsoCore Server"
```

Override via environment variables (no code change needed):

```bash
export BRAND_NAME="Acme"
export PRODUCT_NAME="Edge"
# Optional: override final admin title directly
export ADMIN_TITLE="Acme Edge Server"

poetry run python manage.py runserver
```

The title is used in Unfold's `SITE_TITLE` and the Django admin header/title.

### Database Configuration

For production, use PostgreSQL:

```python
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': 'EsoCore',
        'USER': 'your_user',
        'PASSWORD': 'your_password',
        'HOST': 'localhost',
        'PORT': '5432',
    }
}
```

## Development

### Running Tests

```bash
poetry run python manage.py test
```

### PostgreSQL protocol tests

CI also runs the full server suite against a disposable PostgreSQL 17 service,
using `esocore_api.test_settings_postgres`. This executes concurrent upload and
row-lock tests that SQLite cannot establish. The default local backend remains
SQLite. For an isolated local PostgreSQL fixture, provide the `TEST_POSTGRES_*`
connection variables and run:

```bash
poetry run python manage.py test --settings=esocore_api.test_settings_postgres
```

Use a disposable test database and test credentials; this module is not a
production deployment configuration.

### Code Quality Tools

This project uses modern Python code quality tools:

- **Ruff**: Fast Python linter (replaces flake8)
- **Black**: Code formatter
- **isort**: Import organizer

#### Running Code Quality Checks

```bash
# Quick linting (recommended)
pnpm run lint

# Auto-format code
pnpm run format

# Individual tools
pnpm run ruff          # Lint with Ruff
pnpm run black         # Format with Black
pnpm run isort         # Organize imports
```

#### Check Only (No Auto-Fix)

```bash
# Check without fixing
pnpm run lint:check

# Individual checks
pnpm run ruff:check    # Check Ruff rules
pnpm run black:check   # Check Black formatting
pnpm run isort:check   # Check import organization
```

#### Auto-Fix Issues

```bash
# Fix all auto-fixable issues
pnpm run format:fix

# Individual fixes
pnpm run ruff:fix      # Fix Ruff issues
pnpm run black         # Format with Black
pnpm run isort         # Organize imports
```

### API Documentation

Access Swagger UI at: `http://localhost:8000/api/docs/`

## Deployment

### Production Settings

- Set `DEBUG=False`
- Use PostgreSQL database
- Configure proper CORS origins
- Set up proper logging
- Use environment variables for secrets

## Project Structure

```text
server/
├── esocore_api/          # Main Django project (active; used by manage.py, wsgi, asgi)
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── devices/                   # Device management app (devices, sites, firmware)
├── iot/                       # IoT device-facing endpoints (auth, telemetry, config, OTA)
├── assets/                    # Asset management app
├── telemetry/                 # Telemetry data app
├── events/                    # Event processing app
├── users/                     # User management app
├── manage.py
├── pyproject.toml
├── poetry.lock (generated)
└── README.md
```

## Contributing

1. Follow Django coding standards
2. Write tests for new features
3. Update API documentation
4. Use meaningful commit messages

## License

Copyright © 2026 Newmatik. All rights reserved. Licensed under the Apache License, Version 2.0. See `website/content/license.md` for details.
