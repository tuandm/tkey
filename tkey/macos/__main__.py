import argparse
import sys

from . import menubar, prefs, selftest, tap
from .session import Session


def parse_args(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--method", choices=("vni", "telex"), default="vni")
    parser.add_argument("--new-style", action="store_true")
    parser.add_argument("--restore-english", action="store_true")
    parser.add_argument("--no-menubar", action="store_true")
    parser.add_argument("--check-permissions", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    return parser.parse_args(argv)


def check_permissions():
    import Quartz

    try:
        from ApplicationServices import AXIsProcessTrusted
    except ImportError:
        accessibility = False
    else:
        accessibility = bool(AXIsProcessTrusted())
    return accessibility, bool(Quartz.CGPreflightListenEventAccess())


def main(argv=None):
    args = parse_args(argv)
    if args.check_permissions and not args.selftest:
        accessibility, input_monitoring = check_permissions()
        if accessibility and input_monitoring:
            print("ok")
            raise SystemExit(0)
        if not accessibility:
            print("Missing Accessibility permission", file=sys.stderr)
        if not input_monitoring:
            print("Missing Input Monitoring permission", file=sys.stderr)
        raise SystemExit(1)
    try:
        if args.selftest:
            raise SystemExit(0 if selftest.run(method=args.method) else 1)
        values = prefs.load()
        method = values.get("method")
        if method not in ("vni", "telex"):
            method = args.method
        new_style = values.get("new_style")
        if not isinstance(new_style, bool):
            new_style = args.new_style
        session = Session(method=method, new_style=new_style,
                          restore=args.restore_english)
        if not args.no_menubar:
            try:
                return menubar.run(session)
            except ImportError as error:
                if error.name != "rumps":
                    raise
        tap.run(session)
    except RuntimeError as error:
        print(error, file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
