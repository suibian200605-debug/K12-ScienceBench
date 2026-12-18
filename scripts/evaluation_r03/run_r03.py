"""Reuse the r02 blind runner with a fresh experiment identity. No imports from grading."""
from pathlib import Path
import sys, argparse
RID="k12-r03"
def main():
    cli=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    cli.add_argument("--evaluation_r02",type=Path,default=Path(__file__).resolve().parents[1]/"evaluation_r02")
    args,rest=cli.parse_known_args()
    sys.argv[1:]=rest
    sys.path.insert(0,str(args.evaluation_r02.resolve()))
    import run_r02
    run_r02.RID=RID
    run_r02.main()
if __name__=="__main__":main()

