import asyncio
import sys
from .workflow import execute

if __name__=='__main__':asyncio.run(execute(sys.argv[1],resume='--resume' in sys.argv))
