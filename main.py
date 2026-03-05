import threading

from config import settings
from scheduler import start_scheduler_loop
from web_server import create_app


def main() -> None:
    scheduler_thread = threading.Thread(target=start_scheduler_loop, daemon=True)
    scheduler_thread.start()

    app = create_app()
    app.run(host=settings.host, port=settings.port, debug=settings.debug)


if __name__ == '__main__':
    main()
