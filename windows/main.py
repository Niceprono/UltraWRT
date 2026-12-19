# SPDX-License-Identifier: GPL-2.0-only
"""Windows entry point for the shared UltraWRT desktop application."""
from engine import *
from PySide6.QtWidgets import QApplication, QMessageBox
from desktop.window import BaseWindow, Worker, logo, make_style, run_app

STYLE = make_style('Segoe UI', 'Consolas')


class Window(BaseWindow):
    PLATFORM = {
        'badge': 'WINDOWS    ·    0.1  BETA 6 DEV',
        'window_size': (1040, 760),
        'min_size': (910, 670),
        'build_hint': (
            'Ubuntu WSL 2, Docker Desktop, Internet et clés SDK compatibles requis. Débranchez le modem pour cette étape. '
            'Les sources dpusta sont téléchargées puis exécutées localement.|'
            'Requires Ubuntu WSL 2, Docker Desktop, Internet and matching SDK keys. Disconnect the modem for this step. '
            'Downloads and runs dpusta sources locally.'
        ),
        'build_check': 'Vérifier WSL et Docker|Check WSL and Docker',
        'build_extra': ('Installer les outils Ubuntu|Install Ubuntu tools', lambda w: w.tools()),
        'guide_url': 'https://github.com/Niceprono/UltraWRT/tree/main/windows',
        'help_title': 'Ubuntu  •  WSL 2  +  Docker Desktop',
        'help_text': (
            'Outils requis dans Ubuntu : git, python3, openssl, curl, shasum et Docker avec intégration WSL. '
            'Utilisez une distribution Ubuntu dédiée. Les opérations réseau du modem restent sous Windows.|'
            'Required in Ubuntu: git, python3, openssl, curl, shasum and Docker with WSL integration. '
            'Use a dedicated Ubuntu distribution. Modem networking stays on Windows.'
        ),
        'help_links': [
            ('Ubuntu', 'https://apps.microsoft.com/detail/9pdxgncfsczv'),
            ('Docker Desktop', 'https://www.docker.com/products/docker-desktop/'),
        ],
        'cloud_parts': (),
    }

    def tools(self):
        if QMessageBox.question(
            self, 'Ubuntu',
            self.tr2('Installer git, python3, openssl, curl, perl et xz-utils dans Ubuntu WSL avec apt en administrateur ?|Install git, python3, openssl, curl, perl and xz-utils in Ubuntu WSL via apt as root?'),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        ) != QMessageBox.Yes:
            return

        def run(log):
            rc, _ = local([
                str(SYS / 'wsl.exe'), '-d', 'Ubuntu', '-u', 'root', '--exec', 'bash', '-c',
                'export DEBIAN_FRONTEND=noninteractive; apt-get update && apt-get install -y git python3 openssl curl perl xz-utils ca-certificates file rsync unzip make',
            ], 1800)
            check(rc == 0, 'Vérifiez Ubuntu WSL et Internet.|Check Ubuntu WSL and Internet.')

        self.start(run, lambda r: None)

    def secure_backup_folder(self, folder):
        sid = ps('[System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value')
        check(
            re.fullmatch('S-[0-9-]+', sid)
            and local([str(SYS / 'icacls.exe'), str(folder), '/inheritance:r', '/grant:r', '*' + sid + ':(OI)(CI)F'])[0] == 0,
            'Dossier privé NTFS requis|A private NTFS folder is required',
        )


if __name__ == '__main__':
    run_app(Window, STYLE, Path(os.environ['LOCALAPPDATA']) / 'UltraWRT.lock', set_app_name=False)
