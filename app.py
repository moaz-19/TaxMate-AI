"""
TaxMate AI – AI Tax Copilot for Pakistan
Hugging Face Spaces Entrypoint
"""

import warnings
import os
import sys

# Ensure the current directory is in the Python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

os.environ["GRADIO_THEME"] = "light"

from ui.layout import create_demo

warnings.filterwarnings('ignore')
demo = create_demo()

if __name__ == '__main__':
    demo.launch(
        server_name='0.0.0.0',
        server_port=7860,
        ssr_mode=False,
    )
