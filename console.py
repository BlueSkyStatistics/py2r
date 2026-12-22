import sys
import os
from py2r.pylogger import logger
from trial import check_trial, TrialExpiredError
from startup import StartupError, startup_checks, report_startup_error, self_test

# Set encoding
sys.stdin.reconfigure(encoding='utf-8') if hasattr(sys.stdin, 'reconfigure') else None
sys.stdout.reconfigure(encoding='utf-8') if hasattr(sys.stdout, 'reconfigure') else None

if __name__ == '__main__':
    if '--self-test' in sys.argv[1:]:
        # Smoke test of this build: start R, load packages, run the app's init, then exit.
        self_test()

    try:
        check_trial()
    except TrialExpiredError:
        raise Exception("Trial period expired...")

    try:
        logger.info('checking R_HOME, starting R and checking R packages')
        startup_checks()
    except StartupError as e:
        report_startup_error(e)

    http_server_port = os.getenv('R_SHELL_HTTP_PORT')
    if http_server_port:
        # start http mode:
        logger.info('Starting in HTTP server mode on port %s', http_server_port)
        from console_http import start_server
        port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
        start_server(port)
    else:
        # start shell mode:
        logger.info('Starting in interactive shell mode')
        from console_shell import RShell
        RShell().cmdloop()
