"""`python -m brillq_flow` runs the same command line tool as `brillq-flow`."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
