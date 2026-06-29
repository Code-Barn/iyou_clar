from django.conf import settings


class EcosystemLocalityMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        host = request.META.get("HTTP_HOST", "")
        base_parts = settings.CLAR_BASE_DOMAIN.split(".")
        host_parts = host.split(".")

        locality = {"country": None, "state": None, "locality": None}

        if len(host_parts) > len(base_parts):
            extra_parts = host_parts[: -len(base_parts)]
            if len(extra_parts) >= 1:
                locality["country"] = extra_parts[-1]
            if len(extra_parts) >= 2:
                locality["state"] = extra_parts[-2]
            if len(extra_parts) >= 3:
                locality["locality"] = extra_parts[-3]

        request.locality = locality
        return self.get_response(request)
