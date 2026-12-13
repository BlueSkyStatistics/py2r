#!/usr/bin/env python3
"""
HTTP-based console for Docker deployment
Provides same functionality as console.py but via HTTP endpoints
"""

import sys
import json
from traceback import format_exc
import signal
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
from logging import getLogger, StreamHandler, Formatter
# Set up logging
logger = getLogger("RShellHTTP")
logger.setLevel("INFO")
handler = StreamHandler(sys.stdout)
handler.setFormatter(Formatter("%(asctime)s - %(levelname)s - %(message)s"))
logger.addHandler(handler)

from command_handlers import dispatch_command
from r_shell_base import RShellBase
from trial import check_trial, TrialExpiredError


class RShellHTTP(RShellBase):
    """HTTP-compatible version of RShell"""

    def __init__(self):
        logger.info("Initializing RShellHTTP...")
        super().__init__()

        # Collect init messages for replay via /init endpoint
        self.init_messages = list(self._init_libs())
        self.init_messages.append(self._get_r_version())

        logger.info("RShellHTTP initialized successfully")

    def process_command(self, command_type, args_json):
        """Process a command and return results by dispatching to a handler."""
        logger.info(f'Processing command: {command_type} with args: {args_json}')

        # check_trial() runs first thing inside dispatch_command, and
        # TrialExpiredError is deliberately NOT caught here -- it propagates
        # up to do_POST, which shuts the server down.
        try:
            args = json.loads(args_json) if args_json else {}
            return list(dispatch_command(self, command_type, args))
        except TrialExpiredError:
            raise
        except Exception as e:
            return [{
                "message": (
                    f"Command execution error: {str(e)}\n"
                    f"{command_type=}\n{args_json=}\n\n{format_exc()}"
                ),
                "format_exc": format_exc(),
                "command_type": command_type,
                "args_json": args_json,
                "type": "exception",
                "code": 500,
            }]


# Global RShell instance
r_shell = None


class RequestHandler(BaseHTTPRequestHandler):
    def _reject_browser_request(self):
        """Refuse requests that come from a web page.

        The only client is the BlueSky app, which calls this server from Node (http.request),
        and Node sends no Origin header. Browsers always send Origin on cross-origin POSTs, so
        rejecting it stops any web page the user opens from running R/Python commands here
        (including "simple" text/plain POSTs that skip CORS preflight). No CORS headers are
        sent, so a page can't read any response either.
        """
        if self.headers.get('Origin') is None:
            return False
        logger.warning(f"Rejected request with Origin {self.headers.get('Origin')!r} to {self.path}")
        self.send_error(403, "Browser requests are not allowed")
        return True

    def do_POST(self):
        """Handle POST requests for command execution"""
        if self._reject_browser_request():
            return
        try:
            # Parse URL
            parsed_path = urlparse(self.path)
            path = parsed_path.path

            # Read request body
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)

            if path.startswith('/cmd/'):
                # Extract command type from URL
                command_type = path[5:]  # Remove '/cmd/' prefix

                # Process command
                results = r_shell.process_command(command_type, post_data.decode('utf-8'))

                # Send response
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()

                # Send each result as a separate line (to match original console.py behavior)
                for result in results:
                    response_line = json.dumps(result) + '\n'
                    self.wfile.write(response_line.encode('utf-8'))

            else:
                self.send_error(404)

        except TrialExpiredError:
            logger.critical("Trial period expired -- shutting down server")
            try:
                self.send_response(403)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({
                    "message": "Trial period expired.",
                    "type": "exception",
                    "code": 403,
                }).encode('utf-8') + b'\n')
            finally:
                # Terminate the whole process so a left-running server
                # actually stops serving once the trial has expired,
                # rather than just erroring on every request forever.
                import os
                os._exit(1)

        except Exception as e:
            logger.error(f"Request handling error: {e}")
            self.send_error(500)

    def do_GET(self):
        """Handle GET requests"""
        if self._reject_browser_request():
            return
        if self.path == '/health':
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.end_headers()
            self.wfile.write(b'OK')
        elif self.path == '/init':
            # Return initialization data
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            for message in r_shell.init_messages:
                response_line = json.dumps(message) + '\n'
                self.wfile.write(response_line.encode('utf-8'))
        else:
            self.send_error(404)

    def do_OPTIONS(self):
        """CORS preflight: only browsers send it, and browsers are not allowed (see above)."""
        self.send_error(403, "Browser requests are not allowed")

    def log_message(self, format, *args):
        """Custom log message to use Python logging"""
        logger.info("%s - - [%s] %s\n" %
                    (self.address_string(),
                     self.log_date_time_string(),
                     format % args))


def start_server(port=8000):
    """Start the HTTP server"""
    global r_shell

    logger.info("Starting HTTP server...")
    r_shell = RShellHTTP()

    server = HTTPServer(('0.0.0.0', port), RequestHandler)
    logger.info(f"Server started on port {port}")

    def shutdown_handler(signum, frame):
        logger.info("Shutting down server...")
        server.shutdown()
        sys.exit(0)

    # Register signal handlers
    signal.signal(signal.SIGINT, shutdown_handler)
    signal.signal(signal.SIGTERM, shutdown_handler)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Server interrupted")
    finally:
        server.shutdown()


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    start_server(port)
