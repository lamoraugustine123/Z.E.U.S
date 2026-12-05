"""ZEUS headless CLI entry point."""

from __future__ import annotations

import argparse
import asyncio

from zeus.database import get_database
from zeus.llm.router import get_router


def main() -> None:
    parser = argparse.ArgumentParser(prog="zeus", description="ZEUS AI Assistant CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    chat = sub.add_parser("chat", help="Send a message")
    chat.add_argument("message", help="Message to send")

    args = parser.parse_args()

    if args.command == "chat":
        db = get_database()
        cid = db.create_conversation(title="CLI")
        db.add_message(cid, "user", args.message)
        router = get_router()
        reply = asyncio.run(router.chat([{"role": "user", "content": args.message}]))
        db.add_message(cid, "assistant", str(reply))
        print(reply)


if __name__ == "__main__":
    main()
