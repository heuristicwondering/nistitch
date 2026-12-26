'''The nistitch command.

    nistitch [step] [flags]

step is run (the default: fetch, combine and normalize), fetch, combine or
normalize. If given, it must come first. Every step accepts every flag, but
a flag may not be relevant for that step. See --help for more information.

The settings come from the JSON file given with --config, or from the default
settings shipped in the package, with a warning that says so.

The log is written to <out-dir>/logs/nistitch.log and nistitch.err, replacing
any left by an earlier call, and the screen shows only warnings and errors.
With --no-logs, no files are written and the screen shows the whole log.

Prints the paths of the atlas image and label table. fetch prints one line per
atlas: name, image, label table, separated by tabs.
'''
import argparse
import sys
from pathlib import Path

from ._api import combine, fetch, normalize, run
from ._utils.packagelog import log, log_to_files, log_to_screen, stop_logging

STEPS = ['run', 'fetch', 'combine', 'normalize']

EXAMPLES = '''examples:
  nistitch
      all three steps with the default settings
  nistitch combine --config my_settings.json
      one step, with settings from your own file
  nistitch combine --no-logs
      no log files; the whole log is shown on screen
'''


parser = argparse.ArgumentParser(
    prog='nistitch',
    usage='%(prog)s [{run,fetch,combine,normalize}] [flags]',
    description='Combine TemplateFlow atlases into one whole-brain atlas and normalize it to another template.\n\n'
                'steps (the first argument; if none is given then assumes you meant run):\n'
                '  run        fetch, combine and normalize, in that order\n'
                '  fetch      download the atlases and template images, unless TemplateFlow already has them\n'
                '  combine    combine the atlases into one atlas in <out-dir>/combined_atlas\n'
                '  normalize  normalize the combined atlas to the target template, in <out-dir>/normalized_atlas',
    epilog=EXAMPLES,
    formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument('step', nargs='?', choices=STEPS, default='run',
                    help='the step to run; must come first (default: run)')
parser.add_argument('--config', metavar='FILE',
                    help='settings JSON file to start from (default: the default settings)')
parser.add_argument('--out-dir', metavar='FOLDER', default='nistitch_output',
                    help='output folder; holds combined_atlas/, normalized_atlas/ and logs/ (default: nistitch_output)')
parser.add_argument('--no-logs', action='store_true',
                    help='write no log files; show the whole log on screen')


def main():
    '''Run the nistitch command.'''
    args = parser.parse_args()
    step_given = args.step != 'run' or 'run' in sys.argv[1:]
    if step_given and sys.argv[1] != args.step:
        parser.error('the step (run, fetch, combine or normalize) must come first')

    print('★ READ THE LOG! ★', file=sys.stderr)
    log_to_screen(everything=args.no_logs)
    if not args.no_logs:
        log_to_files(Path(args.out_dir) / 'logs')
        out_dir = Path(args.out_dir).resolve()
        if args.step != 'fetch':
            print(f'Output folder: {out_dir}', file=sys.stderr)
        print(f'Log: {out_dir / "logs" / "nistitch.log"}', file=sys.stderr)
    try:
        if args.config:
            log.info(f'Settings file: {Path(args.config).resolve()}')
        if args.step == 'fetch':
            fetched = fetch(args.config)
            for name, files in fetched.items():
                print(name, files['image'], files['table'], sep='\t')
        elif args.step == 'combine':
            image, table = combine(args.config, args.out_dir)
            print(image, table, sep='\n')
        elif args.step == 'normalize':
            image, table = normalize(args.config, args.out_dir)
            print(image, table, sep='\n')
        else:
            image, table = run(args.config, args.out_dir, write_logs=not args.no_logs)
            print(image, table, sep='\n')
    finally:
        stop_logging()
