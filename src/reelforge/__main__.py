"""`python3 -m auxio_social <comando>`, da social/: la riga di comando del motore (cli.py)."""

import sys

from .cli import main

main(sys.argv[1:])
