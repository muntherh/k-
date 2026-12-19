import sys

from . import __version__
from .repl import repl, run_file


def main():
    args = sys.argv[1:]
    if not args:
        repl()
        return 0
    if args[0] in ("-v", "--version"):
        print(f"K$ {__version__}")
        return 0
    if args[0] in ("-h", "--help"):
        print("usage: kd              open the K$ terminal")
        print("       kd file.kd      run a K$ program")
        print("       kd -e 'say 1+1' run one line")
        return 0
    if args[0] == "-e":
        from .interp import Interpreter
        from .errors import KError
        from . import config
        config.load_dotenv()
        try:
            Interpreter().run_source(" ".join(args[1:]), echo=True)
        except KError as e:
            print(f"✘ {e}", file=sys.stderr)
            return 1
        return 0
    return run_file(args[0])


if __name__ == "__main__":
    sys.exit(main())
