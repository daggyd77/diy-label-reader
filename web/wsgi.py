"""Production WSGI entrypoint for hosted deployments."""

from web.app import app, create_app


# Most WSGI servers can import `application` directly.
application = app


def get_application():
    return create_app()
