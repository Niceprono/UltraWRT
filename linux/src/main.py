# SPDX-License-Identifier: GPL-2.0-only
"""Linux entry point for the shared UltraWRT desktop application."""
from engine import *
from PySide6.QtWidgets import QApplication
from desktop.window import BaseWindow, Worker, logo, make_style, run_app

STYLE = make_style('DejaVu Sans', 'DejaVu Sans Mono')


class Window(BaseWindow):
    PLATFORM = {
        'badge': 'Linux    ·    0.1  BETA 6 DEV',
        'window_size': (1020, 715),
        'min_size': (900, 620),
        'build_hint': (
            'Git, Docker, Internet et clés SDK compatibles requis. Débranchez le modem pour cette étape. '
            'Les sources dpusta sont téléchargées puis exécutées localement.|'
            'Requires Git, Docker, Internet and matching SDK keys. Disconnect the modem for this step. '
            'Downloads and runs dpusta sources locally.'
        ),
        'build_check': 'Vérifier les outils|Check tools',
        'build_extra': ('Guide Linux|Linux guide', 'https://github.com/Niceprono/UltraWRT/tree/main/linux'),
        'guide_url': 'https://github.com/Niceprono/UltraWRT/tree/main/linux',
        'help_title': 'Linux   •   Docker',
        'help_text': (
            'La détection Ethernet utilise iproute2 et ping. La construction nécessite Docker avec émulation ARM64. '
            'Lancez UltraWRT sans sudo.|'
            'Ethernet discovery uses iproute2 and ping. Builds require Docker with ARM64 emulation. '
            'Run UltraWRT without sudo.'
        ),
        'help_links': [('Docker', 'https://docs.docker.com/engine/install/')],
        'cloud_parts': ('Nextcloud', 'CloudStorage'),
        'private_error': 'Dossier privé Linux requis|Private Linux folder required',
    }


if __name__ == '__main__':
    runtime = Path(os.environ.get('XDG_RUNTIME_DIR') or (Path.home() / '.cache' / 'ultrawrt'))
    runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
    run_app(Window, STYLE, runtime / 'UltraWRT.lock', set_app_name=True)
