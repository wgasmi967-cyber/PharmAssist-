"""Request-local SQL totals without logging statements or parameters."""
import logging
from contextvars import ContextVar
from time import perf_counter
from sqlalchemy import event
from sqlalchemy.engine import Engine

logger = logging.getLogger("uvicorn.error.performance")
request_metrics = ContextVar("request_metrics", default=None)


@event.listens_for(Engine, "before_cursor_execute")
def before_sql(conn, cursor, statement, parameters, context, executemany):
    metrics = request_metrics.get()
    if metrics is not None:
        metrics["queries"] += 1
        context.request_sql_started = perf_counter()


@event.listens_for(Engine, "after_cursor_execute")
def after_sql(conn, cursor, statement, parameters, context, executemany):
    metrics = request_metrics.get()
    started = getattr(context, "request_sql_started", None)
    if metrics is not None and started is not None:
        metrics["sql_seconds"] += perf_counter() - started


@event.listens_for(Engine, "handle_error")
def failed_sql(exception_context):
    context = exception_context.execution_context
    metrics = request_metrics.get()
    started = getattr(context, "request_sql_started", None)
    if metrics is not None and started is not None:
        metrics["sql_seconds"] += perf_counter() - started
