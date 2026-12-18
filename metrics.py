"""Prometheus metrics used by the IncidentIQ API and Grafana dashboard."""

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, make_asgi_app

from database import database_pool_status


REGISTRY = CollectorRegistry()

HTTP_REQUESTS = Counter(
    "incidentiq_http_requests_total",
    "HTTP requests handled by the IncidentIQ API.",
    ("method", "route", "status_code"),
    registry=REGISTRY,
)
HTTP_REQUEST_DURATION = Histogram(
    "incidentiq_http_request_duration_seconds",
    "Time spent handling an IncidentIQ API request.",
    ("method", "route"),
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
    registry=REGISTRY,
)
HTTP_REQUESTS_IN_PROGRESS = Gauge(
    "incidentiq_http_requests_in_progress",
    "Requests currently being handled by the IncidentIQ API.",
    ("method",),
    registry=REGISTRY,
)
INCIDENT_SIMULATIONS = Counter(
    "incidentiq_incident_simulations_total",
    "Incident simulation scenarios executed by outcome.",
    ("scenario", "outcome"),
    registry=REGISTRY,
)


def _pool_value(field):
    return float(database_pool_status()[field])


def _pool_capacity():
    status = database_pool_status()
    return float(status["pool_size"] + status["max_overflow"])


def _pool_utilization():
    status = database_pool_status()
    capacity = status["pool_size"] + status["max_overflow"]
    if capacity <= 0:
        return 0.0
    return status["checked_out"] / capacity


DATABASE_POOL_SIZE = Gauge(
    "incidentiq_database_pool_size",
    "Configured SQLAlchemy database pool size.",
    registry=REGISTRY,
)
DATABASE_POOL_MAX_OVERFLOW = Gauge(
    "incidentiq_database_pool_max_overflow",
    "Configured SQLAlchemy pool overflow capacity.",
    registry=REGISTRY,
)
DATABASE_POOL_CAPACITY = Gauge(
    "incidentiq_database_pool_capacity",
    "Maximum SQLAlchemy database connections available to this app process.",
    registry=REGISTRY,
)
DATABASE_POOL_CHECKED_OUT = Gauge(
    "incidentiq_database_pool_checked_out",
    "Database connections currently checked out from the SQLAlchemy pool.",
    registry=REGISTRY,
)
DATABASE_POOL_UTILIZATION = Gauge(
    "incidentiq_database_pool_utilization_ratio",
    "Fraction of the configured SQLAlchemy pool capacity currently checked out.",
    registry=REGISTRY,
)

DATABASE_POOL_SIZE.set_function(lambda: _pool_value("pool_size"))
DATABASE_POOL_MAX_OVERFLOW.set_function(lambda: _pool_value("max_overflow"))
DATABASE_POOL_CAPACITY.set_function(_pool_capacity)
DATABASE_POOL_CHECKED_OUT.set_function(lambda: _pool_value("checked_out"))
DATABASE_POOL_UTILIZATION.set_function(_pool_utilization)

metrics_app = make_asgi_app(registry=REGISTRY)


def record_simulation(scenario, outcome):
    INCIDENT_SIMULATIONS.labels(scenario=scenario, outcome=outcome).inc()
