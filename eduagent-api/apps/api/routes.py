from apps.api.foundation import router as foundation

ROUTERS = (foundation.router,)


def register(app):
    for router in ROUTERS:
        app.include_router(router)
    if app.state.settings.demo:
        app.include_router(foundation.demo)
