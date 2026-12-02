# DistroHub

DistroHub is a backend for provisioning and managing isolated Linux
environments as Docker containers. The current implementation provides a
FastAPI foundation, a curated distribution catalog, Docker-based provisioning
and lifecycle services, PostgreSQL-backed environment metadata, and Alembic
migrations.

DistroHub is currently backend-only. It does not yet provide a web frontend or
a browser-based terminal.

## Implemented Capabilities

- FastAPI backend foundation with a health endpoint (`GET /health`).
- Approved Linux distributions:
  - Ubuntu 24.04 (`ubuntu:24.04`)
  - Debian Bookworm Slim (`debian:bookworm-slim`)
  - Alpine 3.21 (`alpine:3.21`)
- Docker container provisioning:
  - Pulls approved distribution images.
  - Creates isolated internal bridge networks.
  - Creates and starts containers.
  - Persists environment metadata.
- Container lifecycle management:
  - Start, stop, restart, and inspect status.
  - Persists Docker's reported status after successful lifecycle operations.
- Container security restrictions:
  - Runs as the non-root user `1000:1000`.
  - Runs without privileged mode.
  - Drops all Linux capabilities.
  - Enables `no-new-privileges:true`.
  - Limits CPU to 0.5 cores, memory to 512 MiB, and processes to 128.
  - Configures no host bind mounts or devices.
- PostgreSQL metadata persistence using SQLAlchemy repositories and a unit of
  work.
- Alembic migrations for the environment schema.

Provisioning and lifecycle operations are currently available as backend
services; public HTTP endpoints for managing environments are not implemented
yet.

## Planned / Not Yet Implemented

The following features are not implemented:

- Browser-based terminal
- React frontend
- Authentication
- Persistent workspaces
- Resource monitoring

## Technology Stack

- Python 3.12+
- FastAPI
- Docker Engine
- PostgreSQL 16
- SQLAlchemy
- Alembic
- pytest

## Project Status

The B6 backend foundation is implemented. Frontend and browser terminal
functionality are not implemented.

## Architecture

See [System Architecture](docs/architecture.md).

## Backend Development Setup

Requirements: Python 3.12+, Docker Engine, and Docker Compose.

From the repository root, start PostgreSQL:

```bash
docker compose --env-file .env.example up -d postgres
```

Then create the backend virtual environment and install dependencies:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

The root `.env.example` contains PostgreSQL configuration used by Docker
Compose. Backend settings are configured separately through `DISTROHUB_*`
environment variables.

```bash
export DISTROHUB_DOCKER_HOST=unix:///var/run/docker.sock
export DISTROHUB_DATABASE_URL=postgresql+psycopg://distrohub:change-me@127.0.0.1:5432/distrohub
```

The Docker socket path depends on your Docker installation.
The example above is for a standard Linux Docker Engine.
Docker Desktop users should configure `DISTROHUB_DOCKER_HOST`
with their Docker Desktop socket path.

Adjust `DISTROHUB_DATABASE_URL` if your PostgreSQL credentials or port differ.
If `DISTROHUB_DOCKER_HOST` is unset, the Docker SDK uses its default
configuration.

## Database Migrations

Run Alembic commands from the backend directory with
`DISTROHUB_DATABASE_URL` configured:

```bash
cd backend
export DISTROHUB_DATABASE_URL=postgresql+psycopg://distrohub:change-me@127.0.0.1:5432/distrohub

.venv/bin/alembic upgrade head
.venv/bin/alembic current
.venv/bin/alembic history
```

Create a new migration after changing the SQLAlchemy models:

```bash
.venv/bin/alembic revision --autogenerate -m "describe the change"
```

## Testing

Run the fast unit suite from the backend directory:

```bash
cd backend
.venv/bin/python -m pytest
```

PostgreSQL integration tests live in `backend/integration_tests/` and are not
collected by the unit suite.

> **Warning:** Integration and E2E tests must use the `distrohub_test`
> database. Never point `DISTROHUB_TEST_DATABASE_URL` at the development
> database. These tests write and delete records.

Create the test database once. This does not delete or recreate the existing
PostgreSQL volume:

```bash
docker compose --env-file .env.example exec postgres \
  psql -U distrohub -d postgres -c "CREATE DATABASE distrohub_test;"
```

Apply the existing migrations to the test database and run the integration
suite:

```bash
cd backend
export DISTROHUB_TEST_DATABASE_URL=postgresql+psycopg://distrohub:change-me@127.0.0.1:5432/distrohub_test
DISTROHUB_DATABASE_URL="$DISTROHUB_TEST_DATABASE_URL" \
  .venv/bin/alembic upgrade head
.venv/bin/python -m pytest integration_tests
```

The integration fixtures only create missing tables and remove records created
by the tests. They do not drop tables, delete databases, or touch Docker volumes.

End-to-end Docker + PostgreSQL tests live in `backend/e2e_tests/`. They create
a real approved Alpine container, exercise provisioning and lifecycle
operations, and remove only the container, network, and database record created
by the test:

```bash
cd backend
DISTROHUB_TEST_DATABASE_URL=postgresql+psycopg://distrohub:change-me@127.0.0.1:5432/distrohub_test \
  .venv/bin/python -m pytest e2e_tests
```

These tests are skipped when Docker is unavailable.
