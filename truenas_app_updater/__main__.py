"""Entry point: python3 -m truenas_app_updater [--port 8927] [--data /data] [--demo]"""

import argparse
import sys
import threading
import time

from . import STAGE, __version__, demo, runner, store, truenas, web


def main() -> int:
    parser = argparse.ArgumentParser(prog="truenas-app-updater",
                                     description="Scheduled updates of TrueNAS apps")
    parser.add_argument("--host", default="0.0.0.0", help="address to listen on")
    parser.add_argument("--port", type=int, default=8927, help="port of the web UI")
    parser.add_argument("--data", default="/data",
                        help="directory holding config.json and history.json")
    parser.add_argument("--demo", action="store_true",
                        help="development only: serve the UI with a simulated NAS")
    parser.add_argument("--reset-all", action="store_true",
                        help="erase every setting, the API key and the history, and exit")
    args = parser.parse_args()

    config = store.Store(args.data)
    history = store.History(args.data)
    if args.reset_all:
        config.erase()
        history.erase()
        print("truenas-app-updater: every setting was erased. Open the web UI to start again.")
        return 0

    if args.demo:
        connect = demo.DemoNAS()
        if not config.get()["connection"]:
            config.update(lambda c: c.__setitem__("connection", dict(demo.CONNECTION)))
        # Twenty times faster, so that an app that never comes back is given up on soon.
        work = runner.Runner(config, history, connect, hostname="demo-truenas-app-updater",
                             sleep=lambda seconds: time.sleep(seconds / 20),
                             monotonic=lambda: time.monotonic() * 20)
    else:
        connect = truenas.TrueNAS
        work = runner.Runner(config, history, connect)

    stop = threading.Event()
    threading.Thread(target=runner.Scheduler(config, work).loop, args=(stop,),
                     daemon=True).start()
    app = web.App(store=config, history=history, runner=work, connect=connect, demo=args.demo)
    server = web.make_server(args.host, args.port, app)
    print("truenas-app-updater {}: listening on http://{}:{}{}".format(
        " ".join(filter(None, (__version__, STAGE))), args.host, args.port,
        " (demo mode)" if args.demo else ""), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
