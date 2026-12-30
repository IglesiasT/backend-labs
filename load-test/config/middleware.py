from time import perf_counter

from django.db import connection


class QueryStats:
    """Cuenta las queries y el tiempo que Python esperó por ellas."""

    def __init__(self):
        self.count = 0
        self.seconds = 0.0

    def __call__(self, execute, sql, params, many, context):
        start = perf_counter()
        try:
            return execute(sql, params, many, context)
        finally:
            self.count += 1
            self.seconds += perf_counter() - start


class QueryStatsMiddleware:
    """Agrega a cada respuesta cuántas queries hizo y cuánto tardaron."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        stats = QueryStats()
        start = perf_counter()
        with connection.execute_wrapper(stats):
            response = self.get_response(request)
        response["X-Query-Count"] = stats.count
        response["X-DB-Ms"] = f"{stats.seconds * 1000:.1f}"
        response["X-Total-Ms"] = f"{(perf_counter() - start) * 1000:.1f}"
        return response
