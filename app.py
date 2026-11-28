"""
TaxMate AI – Hugging Face Spaces Entrypoint
Serves the full 50-country Flask application on port 7860 (using Gunicorn on Linux
when available, falling back to threaded Flask WSGI server).
"""

import os
import shutil
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from flask_app import app

import utils.transport
import utils.session
if __name__ == '__main__':
    port = str(os.environ.get('PORT', os.environ.get('FLASK_PORT', '7860')))
    gunicorn_bin = shutil.which('gunicorn')
    if gunicorn_bin and os.name != 'nt':
        os.execvp(
            gunicorn_bin,
            [
                'gunicorn',
                '--workers', '2',
                '--threads', '4',
                '--timeout', '120',
                '--bind', f'0.0.0.0:{port}',
                'wsgi:app',
            ],
        )
    app.run(host='0.0.0.0', port=int(port), debug=False, threaded=True)
