import multiprocessing
import sys

from tanko.app import main

if __name__ == "__main__":
    multiprocessing.freeze_support()   # text recognition runs in a process of its own
    sys.exit(main())
