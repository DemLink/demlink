"""The ``fake-donor`` command: use the bot from a terminal, without Telegram."""

import argparse

from app.adapters.local.fake_donor import FakeDonorDriver
from app.bot.router import handle_update
from app.commands.common import local_deps

_HELP = """Type one of:
  /start            start or continue the registration
  tap <data>        press a button, for example: tap reg:agree
  contact <phone>   share a phone number
  stop              opt out
  quit              leave
Anything else is sent as a normal text message."""


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser("fake-donor", help="Chat with the bot as a simulated donor.")
    parser.add_argument("--chat-id", type=int, required=True, help="Any number, one per donor.")
    parser.set_defaults(run=_fake_donor)


def _fake_donor(args: argparse.Namespace) -> int:
    deps = local_deps()
    driver = FakeDonorDriver(args.chat_id, lambda update: handle_update(update, deps))
    print(_HELP)
    while True:
        try:
            line = input("> ").strip()
        except EOFError:
            return 0
        if line.lower() in {"quit", "exit"}:
            return 0
        send_line(driver, line)


def send_line(driver: FakeDonorDriver, line: str) -> None:
    """Translate one typed line into an update."""
    word, _, rest = line.partition(" ")
    if word.lower() == "tap" and rest:
        driver.tap(rest.strip())
    elif word.lower() == "contact" and rest:
        driver.contact(rest.strip())
    elif word.lower() == "text" and rest:
        driver.text(rest)
    elif line:
        driver.text(line)
