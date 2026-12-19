# SPDX-License-Identifier: GPL-2.0-only
"""macOS entry point for the shared UltraWRT desktop application."""
from engine import *
from PySide6.QtWidgets import QApplication
from desktop.window import BaseWindow, Worker, logo, make_style, run_app

STYLE = make_style('Helvetica Neue', 'Menlo')


class Window(BaseWindow):
    PLATFORM = {
        'badge': 'macOS    ·    0.1  BETA 6 DEV',
        'window_size': (1020, 715),
        'min_size': (900, 620),
        'build_hint': (
            'Outils Apple, Docker (Docker Desktop, Lima, OrbStack ou Colima), Internet et clés SDK compatibles requis. '
            'Débranchez le modem pour cette étape. Les sources dpusta sont téléchargées puis exécutées localement.|'
            'Requires Apple Command Line Tools, Docker (Docker Desktop, Lima, OrbStack or Colima), Internet and matching SDK keys. '
            'Disconnect the modem for this step. Downloads and runs dpusta sources locally.'
        ),
        'build_check': 'Vérifier les outils|Check tools',
        'build_extra': ('Outils Apple|Apple tools', 'https://developer.apple.com/xcode/resources/'),
        'guide_url': 'https://github.com/Niceprono/UltraWRT/tree/main/macos',
        'help_title': 'macOS   •   Docker',
        'help_text': (
            'Les outils en ligne de commande Apple et un moteur Docker (Docker Desktop, Lima, OrbStack ou Colima) '
            'sont requis uniquement pour construire les images. Autorisez le réseau local pour la détection Ethernet.|'
            'Apple Command Line Tools and a Docker runtime (Docker Desktop, Lima, OrbStack or Colima) '
            'are required only to build images. Allow local network access for Ethernet detection.'
        ),
        'help_links': [
            ('Docker Desktop', 'https://www.docker.com/products/docker-desktop/'),
            ('Lima', 'https://lima-vm.io/'),
        ],
        'cloud_parts': ('Mobile Documents', 'CloudStorage'),
        'private_error': 'Dossier privé APFS requis|Private APFS folder required',
    }


if __name__ == '__main__':
    run_app(Window, STYLE, Path.home() / 'Library' / 'Caches' / 'UltraWRT.lock', set_app_name=True)
