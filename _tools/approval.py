"""Open the local approval review, exercise disposable jobs or count current-chat requests."""

import argparse
import json
from pathlib import Path
import sys

from native import home

PAGE = Path(__file__).resolve().parent / "approval_review" / "index.html"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    review = sub.add_parser("review", help="Open the offline, advisory review in your browser")
    review.add_argument("--preview", action="store_true", help="Resolve the page without launching a browser")
    sub.add_parser("trial", help="Run a fixed batch of isolated Richy commands and negative controls")
    observe = sub.add_parser("observe", help="Count explicit escalation requests in this Codex chat")
    observe.add_argument("--watch", action="store_true", help="Follow up to 100 new requests for 30 minutes")
    args = parser.parse_args()
    if args.action == "review":
        from show_me import show

        print(json.dumps(show("file", str(PAGE), preview=args.preview)))
    elif args.action == "trial":
        from approval_review.trial import run

        print(json.dumps(run(home() / "approval"), indent=2))
    else:
        from approval_review.observe import observe

        observe(args.watch)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError) as exc:
        sys.exit(f"Approval review failed. {exc}")
    except KeyboardInterrupt:
        sys.exit(130)
