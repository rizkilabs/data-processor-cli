"""Allow running the package with: python -m data_processor"""

import sys

from data_processor.cli import main

if __name__ == "__main__":
    sys.exit(main())