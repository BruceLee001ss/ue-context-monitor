"""Application entry point for the native UE 续航 desktop app."""
from __future__ import annotations

import argparse
import getpass
import hashlib
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from . import __version__, backend, theme
from .main_window import MainWindow
from .paths import APP_ID, APP_NAME, DATA_HOME, LOG_PATH, ORG_NAME


def _single_instance_name() -> str:
    try:
        user = getpass.getuser()
    except Exception:
        user = "user"
    digest = hashlib.sha1((APP_ID + ":" + user).encode("utf-8")).hexdigest()[:12]
    return f"ue-survival-native-{digest}"


def _log_exception(exc_type, exc, tb) -> None:
    try:
        DATA_HOME.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write("".join(traceback.format_exception(exc_type, exc, tb)) + "\n")
    except OSError:
        pass
    sys.__excepthook__(exc_type, exc, tb)


def _set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("UESurvival.Native")
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ue-survival", description="UE 续航 native desktop app")
    parser.add_argument("--minimized", action="store_true", help="start in the system tray")
    parser.add_argument("--version", action="store_true", help="print the version and exit")
    parser.add_argument("--screenshot", help=argparse.SUPPRESS)
    parser.add_argument("--smoke-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--start-page", type=int, default=0, help=argparse.SUPPRESS)
    opts = parser.parse_args(argv)
    if opts.version:
        print(__version__)
        return 0

    sys.excepthook = _log_exception
    _set_windows_app_id()
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(False)
    theme.apply_theme(app)

    # Single instance: forward "show" to the running window.
    socket_name = _single_instance_name()
    probe = QLocalSocket()
    probe.connectToServer(socket_name)
    if probe.waitForConnected(350):
        probe.write(b"show")
        probe.flush()
        probe.waitForBytesWritten(500)
        probe.disconnectFromServer()
        return 0

    QLocalServer.removeServer(socket_name)
    local_server = QLocalServer()
    if not local_server.listen(socket_name):
        backend._log(f"single-instance server failed: {local_server.errorString()}")

    window = MainWindow(start_minimized=bool(opts.minimized))
    if opts.start_page:
        window.show_page(opts.start_page)

    def _on_connection() -> None:
        while local_server.hasPendingConnections():
            conn = local_server.nextPendingConnection()
            if conn is None:
                continue
            conn.waitForReadyRead(200)
            try:
                conn.readAll()
            except Exception:
                pass
            conn.disconnectFromServer()
            window.show_main()

    local_server.newConnection.connect(_on_connection)

    if opts.smoke_test or opts.screenshot:
        def _finish() -> None:
            if opts.screenshot:
                try:
                    window.show_main()
                    app.processEvents()
                    pixmap = window.grab()
                    path = Path(opts.screenshot).expanduser().resolve()
                    path.parent.mkdir(parents=True, exist_ok=True)
                    pixmap.save(str(path), "PNG")
                    backend._log(f"smoke screenshot saved: {path}")
                except Exception:
                    _log_exception(*sys.exc_info())
            window.quit_app()
            app.quit()

        QTimer.singleShot(5200, _finish)

    code = app.exec()
    local_server.close()
    return int(code)


if __name__ == "__main__":
    raise SystemExit(main())
