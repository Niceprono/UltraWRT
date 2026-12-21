# SPDX-License-Identifier: GPL-2.0-only
"""Shared Qt desktop window for macOS, Linux and Windows."""
from pathlib import Path
import ipaddress
import sys
import threading
import time

import paramiko
from PySide6.QtCore import QLockFile, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar,
    QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

import engine
from desktop.alpha3 import Refused
from desktop.assistant_ui import Assistant


def logo():
    pm = QPixmap(128, 128)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#0b2831'))
    p.drawRoundedRect(0, 0, 128, 128, 30, 30)
    for i, h in enumerate([35, 55, 78]):
        p.setBrush(QColor(['#68ebc3', '#52d2bf', '#2eb4b1'][i]))
        p.drawRoundedRect(26 + 28 * i, 101 - h, 19, h, 9, 9)
    p.end()
    return pm


class Worker(QThread):
    report = Signal(str, int)
    result = Signal(object, str)

    def run(self):
        try:
            self.result.emit(self.fn(self.report.emit), '')
        except (engine.Stop, Refused) as e:
            self.result.emit(None, str(e))
        except paramiko.AuthenticationException:
            self.result.emit(None, 'Authentification refusée. Vérifiez la clé ou le mot de passe.|Authentication failed. Check the key or password.')
        except (FileNotFoundError, FileExistsError) as e:
            self.result.emit(None, ('Fichier absent ou déjà présent|Missing or existing file') + ' • ' + Path(e.filename or '').name)
        except Exception as e:
            self.result.emit(None, type(e).__name__ + ' • ' + ('Vérifiez le dossier, les droits et la connexion.|Check folder, permissions and connection.'))


def make_style(ui_font, mono_font):
    return f"""
QWidget {{font: 10.5pt "{ui_font}";color:#193841}}
QMainWindow,QScrollArea,QStackedWidget,QScrollArea>QWidget>QWidget {{background:#f2f6f6}}
#side{{background:#0e1c29}} #brand{{color:white;font-size:23px;font-weight:700}}
#model{{color:#9cbfc3;font-size:11px;font-weight:600;letter-spacing:1px}}
#title{{font-size:29px;font-weight:700;color:#0d303a}}
#lead{{font-size:17px;font-weight:600}}
#status{{color:#166358;font-weight:600}}
#data{{color:#245563;font-size:14px}}
#mono{{font:10pt {mono_font};color:#166358}}
#card{{background:white;border:1px solid #dbe6e6;border-radius:10px}}
QPushButton,QLineEdit,QComboBox{{border:1px solid #cbdcdc;border-radius:8px;background:white;padding:8px 11px;min-height:21px}}
QPushButton{{font-weight:600}} QPushButton:hover{{background:#e0f2ee}}
QPushButton#nav{{color:#cbe0e2;text-align:left;padding:12px;border:0;background:transparent}}
QPushButton#nav:hover,#lang{{background:#163c46;color:white;border:none}}
QPushButton#nav:checked{{background:#173d47;color:#5befd5}}
#primary{{background:#086c64;color:white;border:none;padding:10px}} #primary:hover{{background:#045a50}}
#danger{{background:#a23e27;color:white;border:none;padding:10px}}
QComboBox::drop-down{{border:none;width:22px}}
QPushButton:disabled,#danger:disabled,#primary:disabled{{background:#e3ebeb;color:#758f94}}
QProgressBar{{border:none;background:#dbe8e7;border-radius:2px}} QProgressBar::chunk{{background:#0b9f84}}
QCheckBox{{spacing:9px}} QScrollBar:vertical{{width:9px;background:#edf3f3}} QScrollBar::handle:vertical{{background:#afc9c9;border-radius:4px;min-height:36px}}
"""


class BaseWindow(QMainWindow):
    PLATFORM = {}

    def __init__(self):
        super().__init__()
        self.en = False
        self.busy = False
        self.tunnel = None
        self.job = None
        self.confirmed = None
        self.setWindowTitle('UltraWRT  •  AW1000 Ultra')
        self.setWindowIcon(QIcon(logo()))
        self.resize(*self.PLATFORM['window_size'])
        self.setMinimumSize(*self.PLATFORM['min_size'])
        self.init()

    def tr2(self, s):
        return s.split('|')[int(self.en) if '|' in s else 0]

    def box(self, row=False, gap=12):
        w = QWidget()
        l = (QHBoxLayout if row else QVBoxLayout)(w)
        l.setContentsMargins(0, 0, 0, 0)
        l.setSpacing(gap)
        return w

    def add(self, w, *items):
        for x in items:
            if x is None:
                w.layout().addStretch()
            else:
                w.layout().addWidget(x)
        return w

    def row(self, *items):
        return self.add(self.box(True), *items)

    def label(self, text, style=''):
        l = QLabel(self.tr2(text))
        l.setTextFormat(Qt.PlainText)
        l.setWordWrap(True)
        l.setObjectName(style)
        l.setTextInteractionFlags(Qt.TextSelectableByMouse)
        return l

    def btn(self, text, fn, style='normal'):
        b = QPushButton(self.tr2(text))
        b.setCursor(Qt.PointingHandCursor)
        b.setObjectName(style)
        b.clicked.connect(lambda: fn())
        return b

    def card(self, *items):
        w = self.add(self.box(), *items)
        w.setObjectName('card')
        w.setAttribute(Qt.WA_StyledBackground)
        w.layout().setContentsMargins(18, 16, 18, 16)
        return w

    def check_calibration(self):
        path = QFileDialog.getExistingDirectory(self, self.tr2('Dossier UltraWRT-WiFi|UltraWRT-WiFi folder'))
        if path:
            self.start(lambda log: engine.verify_calibration(Path(path)),
                       lambda _: self.msg('Deux fichiers conformes au manifeste local.|Both files match the local manifest.'))

    def secure_backup_folder(self, folder):
        folder.chmod(0o700)
        engine.check(folder.stat().st_mode & 0o077 == 0, self.PLATFORM['private_error'])

    def build_extra_action(self):
        label, target = self.PLATFORM['build_extra']
        if callable(target):
            return self.btn(label, lambda: target(self))
        return self.btn(label, lambda: self.link(target))

    def init(self):
        old = self.centralWidget()
        if old:
            self.takeCentralWidget().deleteLater()
        self.labels = [
            'Connexion|Connection', 'Sauvegarde|Backup', 'Images|Images',
            'Installation|Installation', 'Démarrage|Startup', 'Aide|Help',
            'Assistant A/B|A/B assistant',
        ]
        side = self.box(False, 6)
        side.setObjectName('side')
        side.setFixedWidth(222)
        side.setAttribute(Qt.WA_StyledBackground)
        side.layout().setContentsMargins(16, 25, 16, 22)
        icon = QLabel()
        icon.setPixmap(logo().scaled(42, 42, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.add(side, self.row(icon, self.label('UltraWRT', 'brand'), None),
                 self.label('AW1000 ULTRA     /     5G', 'model'))
        side.layout().addSpacing(30)
        self.nav = []
        for i, l in enumerate(self.labels):
            prefix = '0%d    ' % (i + 1) if i < 5 else ('?      ' if i == 5 else '06    ')
            b = self.btn(prefix + l.split('|')[self.en], lambda i=i: self.go(i), 'nav')
            b.setCheckable(True)
            self.nav.append(b)
        for index in (0, 1, 2, 3, 4, 6, 5):
            self.add(side, self.nav[index])
        self.lang = self.btn('English' if not self.en else 'Français', self.language, 'lang')
        self.add(side, None, self.label(self.PLATFORM['badge'], 'model'), self.lang)

        main = self.box(False, 14)
        main.layout().setContentsMargins(26, 22, 26, 20)
        self.path = QLineEdit()
        self.path.setReadOnly(True)
        self.path.setPlaceholderText(self.tr2('Dossier privé de l’appareil|Private device folder'))
        self.stack = QStackedWidget()
        self.title = self.label('', 'title')
        self.pages = []
        for _ in range(len(self.labels)):
            s = QScrollArea()
            s.setWidgetResizable(True)
            s.setFrameShape(QFrame.NoFrame)
            page = self.box()
            self.pages.append(page)
            s.setWidget(page)
            self.stack.addWidget(s)
        self.status = self.label('En attente  •  Aucune écriture automatique|Idle  •  No automatic writes', 'status')
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(5)
        self.bar.setValue(0)
        self.abort = self.btn('Arrêter|Stop', lambda: self.cancel.set())
        self.abort.hide()
        self.pick = self.btn('Dossier privé|Private folder', self.browse)
        self.add(main, self.row(self.path, self.pick), self.title, self.stack, self.bar, self.row(self.status, self.abort))
        main.layout().setStretch(2, 1)
        root = self.box(True, 0)
        self.add(root, side, main)
        self.setCentralWidget(root)

        self.nic = QComboBox()
        self.nic.setPlaceholderText('Ethernet')
        self.nic.setMinimumWidth(170)
        self.host = QComboBox()
        self.host.setEditable(True)
        self.host.setInsertPolicy(QComboBox.NoInsert)
        self.host.setMinimumWidth(235)
        self.host.lineEdit().setPlaceholderText('fe80::…')
        self.mode = QComboBox()
        self.mode.addItems([self.tr2('Origine • mot de passe|Stock • password'),
                            self.tr2('UltraWRT • clé A|UltraWRT • key A')])
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.setPlaceholderText(self.tr2('Mot de passe root de votre appareil|Your device’s root password'))
        self.key_pass = QLineEdit()
        self.key_pass.setEchoMode(QLineEdit.Password)
        self.key_pass.setPlaceholderText(self.tr2('Phrase secrète de la clé A (optionnelle si non chiffrée)|Slot A key passphrase (optional if unencrypted)'))
        self.pin = self.label('SHA256   —', 'mono')
        self.trust = QCheckBox(self.tr2('Empreinte comparée à une source fiable|Fingerprint checked against a trusted source'))
        self.add(
            self.pages[0],
            self.label('Branchez uniquement le modem au port Ethernet. Sélectionnez son adresse IPv6 locale.|Connect only the modem to Ethernet. Select its link-local IPv6 address.'),
            self.card(
                self.row(self.nic, self.host, self.btn('Détecter|Detect', self.detect, 'primary')),
                self.row(self.mode, self.btn('Lire la clé SSH|Read SSH key', self.key)),
                self.pin, self.trust, self.pw, self.key_pass,
                self.btn('Diagnostic en lecture seule|Read-only diagnostics', lambda: self.act('info'), 'primary'),
            ),
        )
        self.info = self.label('Versions disponibles après connexion SSH.|Versions available after SSH login.', 'data')
        self.add(
            self.pages[0], self.card(self.info),
            self.row(
                self.card(self.label('A    /    UltraWRT', 'lead'), self.label('boot_a    p26       rootfs_a    p28')),
                self.card(self.label('B    /    ' + self.tr2('Secours|Recovery'), 'lead'), self.label('boot_b    p39       rootfs_b    p41')),
            ),
            None,
        )
        self.nic.currentIndexChanged.connect(self.reset_pin)
        self.host.currentTextChanged.connect(self.reset_pin)
        self.mode.currentIndexChanged.connect(self.reset_pin)
        self.path.textChanged.connect(self.reset_pin)

        self.add(
            self.pages[1],
            self.label('Utilisez un disque privé chiffré, hors synchronisation cloud.|Use an encrypted private drive outside cloud sync.'),
            self.card(
                self.label('Calibration Wi-Fi · système A|Wi-Fi calibration · slot A', 'lead'),
                self.label('Deux fichiers MT7915 et leurs empreintes dans le dossier privé sélectionné. Aucune restauration. Ne partagez pas ces fichiers.|Two MT7915 files and their checksums in your selected private folder. No restore. Never share these files.'),
                self.btn('Sauvegarder le Wi-Fi de A|Back up Wi-Fi from A', lambda: self.act('calibration')),
                self.btn('Vérifier la calibration hors ligne|Verify calibration offline', self.check_calibration),
            ),
            self.label('Sauvegarde complète depuis B · 18 Gio libres requis|Full backup from B · 18 GiB free required'),
            self.card(
                self.label('51 partitions    +    boot0 / boot1    +    GPT', 'lead'),
                self.label('Comparaison SHA-256 après chaque lecture. Une différence arrête la copie. Les données et les clés restent sensibles.|SHA-256 comparison after each read. A mismatch stops the backup. Data and keys are sensitive.'),
                self.btn('Créer une sauvegarde dans un dossier neuf|Back up to a new folder', lambda: self.act('backup'), 'primary'),
            ),
            self.card(
                self.label('Contrôle hors ligne|Offline check', 'lead'),
                self.btn('Vérifier les 55 fichiers|Verify all 55 files', lambda: self.act('verify')),
            ),
            None,
        )

        self.kernel = QComboBox()
        self.kernel.addItems([
            self.tr2('Linux 6.12.122 · compilation locale|Linux 6.12.122 · local build'),
            self.tr2('Linux 6.12.122 · kit local signé|Linux 6.12.122 · signed local kit'),
        ])
        self.sdk = QLineEdit()
        self.sdk.setReadOnly(True)
        self.sdk.setPlaceholderText('hsm_test_keys')
        self.build_key_pass = QLineEdit()
        self.build_key_pass.setEchoMode(QLineEdit.Password)
        self.build_key_pass.setPlaceholderText(self.tr2('Phrase secrète pour chiffrer admin_ed25519 (recommandée, optionnelle)|Passphrase to encrypt admin_ed25519 (recommended, optional)'))
        self.add(
            self.pages[2],
            self.label('Construction depuis votre sauvegarde. La première compilation peut prendre plusieurs heures.|Build from your backup. The first build may take several hours.'),
            self.card(
                self.label('OpenWrt 25.12.7', 'lead'),
                self.kernel,
                self.label(self.PLATFORM['build_hint']),
                self.row(self.btn(self.PLATFORM['build_check'], lambda: self.act('pre')), self.build_extra_action()),
                self.row(self.sdk, self.btn('Clés SDK|SDK keys', self.choose_sdk)),
                self.build_key_pass,
                self.btn('Construire et signer|Build and sign', lambda: self.act('build'), 'primary'),
            ),
            self.card(
                self.label('boot-A.img    +    racine-A.img', 'lead'),
                self.btn('Contrôler les images locales|Check local images', lambda: self.act('images')),
            ),
            None,
        )

        self.target = QComboBox()
        self.target.addItems([
            self.tr2('A    •    Installation UltraWRT|A    •    Install UltraWRT'),
            self.tr2('B    •    Système d’origine|B    •    Stock system'),
        ])
        self.explain = self.label('')
        self.test = self.btn('Simuler le transfert en RAM|Test transfer in RAM', lambda: self.act('dry'))
        self.write = self.btn('Installer sur A et démarrer une fois|Install on A and boot once', lambda: self.act('install'), 'danger')
        self.add(
            self.pages[3],
            self.label('Une interruption pendant l’écriture peut rendre le modem inutilisable. Utilisez une alimentation stable.|A power interruption during writing can brick the modem. Use stable power.'),
            self.card(self.label('Emplacement de destination|Destination slot', 'lead'), self.target, self.explain, self.test, self.write),
            self.card(
                self.label('B    /    Retour au système d’origine|B    /    Return to stock', 'lead'),
                self.label('Depuis A, choisissez Démarrage pour réactiver B. Cela ne restaure pas les anciens fichiers de A.|From A, select Startup to reactivate B. This does not restore the former contents of A.'),
            ),
            None,
        )
        self.target.currentIndexChanged.connect(self.select_target)

        self.add(
            self.pages[4],
            self.label('Attendez environ deux minutes après le redémarrage. Dans Connexion, choisissez UltraWRT et retrouvez l’adresse IPv6 de A.|Wait about two minutes after reboot. In Connection, select UltraWRT and find slot A’s IPv6 address.'),
            self.card(
                self.label('A    /    UltraWRT', 'lead'),
                self.label('Premier accès LuCI sur A · définissez un mot de passe unique avec passwd via SSH. SSH reste limité aux clés.|First LuCI login on A · set a unique password using passwd over SSH. SSH remains key-only.'),
                self.btn('Vérifier le noyau, les radios et le secours|Check kernel, radios and recovery', lambda: self.act('health')),
                self.btn('Tableau de bord par SSH|Dashboard over SSH', lambda: self.act('luci')),
                self.btn('Armer la console Radio & Perf (120 s)|Arm Radio & Perf console (120 s)', lambda: self.act('arm_radio')),
                self.btn('Conserver A au démarrage|Keep A as the default', lambda: self.act('commit'), 'primary'),
            ),
            self.card(
                self.label('B    /    Système d’origine|B    /    Original system', 'lead'),
                self.btn('Réactiver B et redémarrer|Reactivate B and restart', lambda: self.act('back'), 'danger'),
            ),
            None,
        )

        help_buttons = [self.btn(lbl, lambda u=url: self.link(u)) for lbl, url in self.PLATFORM['help_links']]
        self.add(
            self.pages[5],
            self.card(
                self.label('Arcadyan AW1000 Ultra   /   MT6890', 'lead'),
                self.label('Bêta 6 en développement pour AW1000 Ultra uniquement. Installation expérimentale (Linux 6.12.122). Utilisez une liaison Ethernet directe et isolée. Comparez la clé SSH avant de saisir le mot de passe. Le dossier privé contient des secrets. Conservez-le sur un disque chiffré. Ne le partagez jamais.|Beta 6 development build for AW1000 Ultra only. Experimental installation (Linux 6.12.122). Use an isolated direct Ethernet link. Check the SSH key before entering a password. The private folder contains secrets. Keep it on an encrypted drive and never share it.'),
                self.btn('Guide du projet|Project guide', lambda: self.link(self.PLATFORM['guide_url'])),
                self.btn('Atelier hors ligne|Offline workshop', lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(engine.RES / 'Atelier.html')))),
            ),
            self.card(
                self.label(self.PLATFORM['help_title'], 'lead'),
                self.label(self.PLATFORM['help_text']),
                self.row(*help_buttons),
            ),
            None,
        )
        self.assistant = Assistant(self)
        self.go(0)
        self.reset_pin()

    def link(self, u):
        QDesktopServices.openUrl(QUrl(u))

    def go(self, i):
        if i != 6:
            self.assistant.invalidate()
            self.assistant.access.setText('')
        self.stack.setCurrentIndex(i)
        self.title.setText(self.tr2(self.labels[i]))
        for j, b in enumerate(self.nav):
            b.setChecked(i == j)

    def reset_pin(self, *args):
        self.assistant.invalidate()
        self.assistant.b_password_field.clear()
        self.assistant.key_pass_field.clear()
        self.confirmed = None
        self.checked = None
        self.healthy = None
        self.pin.setText('SHA256   —')
        self.trust.setChecked(False)
        self.pw.clear()
        self.key_pass.clear()
        a = self.mode.currentIndex() == 1
        self.trust.setVisible(not a)
        self.pw.setVisible(not a)
        self.key_pass.setVisible(a)
        self.info.setText(self.tr2('Versions disponibles après connexion SSH.|Versions available after SSH login.'))
        self.select_target()

    def select_target(self, *args):
        if hasattr(self, 'assistant'):
            self.assistant.invalidate()
        a = self.target.currentIndex() == 0
        self.explain.setText(self.tr2(
            'p26 + p28   •   32 + 256 Mio. Effectuez la simulation avant l’écriture. B reste intact, récupération incertaine.|p26 + p28   •   32 + 256 MiB. Run the simulation before writing. B is preserved. Recovery is not guaranteed.'
            if a else
            'p39 + p41   •   B est protégé. L’image actuelle requiert p28. Utilisez Démarrage pour revenir sur B.|p39 + p41   •   B is protected. This image requires p28. Use Startup to return to B.'
        ))
        self.test.setEnabled(a)
        self.write.setEnabled(a and bool(self.checked))

    def language(self):
        self.assistant.cancel()
        i = self.stack.currentIndex()
        folder = self.path.text()
        sdk = self.sdk.text()
        kernel = self.kernel.currentIndex()
        self.en = not self.en
        self.init()
        self.path.setText(folder)
        self.sdk.setText(sdk)
        self.kernel.setCurrentIndex(kernel)
        self.go(i)

    def browse(self):
        p = QFileDialog.getExistingDirectory(self, self.tr2('Dossier privé|Private folder'))
        if p:
            self.path.setText(p)

    def choose_sdk(self):
        p = QFileDialog.getExistingDirectory(self, 'hsm_test_keys')
        if p:
            self.sdk.setText(p)

    def detect(self):
        preferred = self.nic.currentData()

        def work(log):
            items = engine.adapters()
            engine.check(items, 'Branchez un câble Ethernet.|Connect an Ethernet cable.')
            idx = next((i['id'] for i in items if i['id'] == preferred), items[0]['id'])
            return items, idx, engine.discover(idx)

        def show(r):
            items, idx, ips = r
            self.nic.clear()
            for v in items:
                self.nic.addItem(v['name'], v['id'])
            self.nic.setCurrentIndex(self.nic.findData(idx))
            self.host.clear()
            self.host.addItems(ips)
            if not ips:
                self.msg('Aucun voisin détecté. Entrez une adresse fe80:: manuellement.|No neighbor detected. Enter a fe80:: address manually.')

        self.start(work, show)

    def key(self):
        ip = self.host.currentText()
        idx = self.nic.currentData()
        a = self.mode.currentIndex() == 1
        if not idx:
            return self.msg('Utilisez Détecter.|Select Detect first.')

        def work(log):
            with engine.ssh(ip, idx, a) as t:
                return engine.fingerprint(t.get_remote_server_key())

        def show(pin):
            self.reset_pin()
            self.confirmed = pin
            self.pin.setText(pin)

        self.start(work, show)

    def act(self, op):
        folder = Path(self.path.text())
        idx = self.nic.currentData()
        ip = self.host.currentText()
        a = self.mode.currentIndex() == 1
        pw = self.pw.text()
        key_pass = (self.key_pass.text() or None) if a else None
        build_pass = (self.build_key_pass.text() or None) if op == 'build' else None
        pin = self.confirmed
        sdk = Path(self.sdk.text())
        network = op not in ('verify', 'images', 'build', 'pre')
        if op not in ('pre', 'info') or a:
            if not self.path.text() or not folder.is_dir():
                return self.msg('Choisissez un dossier privé.|Choose a private folder.')
        if op == 'build' and not self.sdk.text():
            return self.msg('Sélectionnez les clés SDK.|Select SDK keys.')
        kit = None
        if op == 'build' and self.kernel.currentIndex() == 1:
            directory = QFileDialog.getExistingDirectory(self, self.tr2('Kit 6.12.122 signé|Signed 6.12.122 kit'))
            if not directory:
                return
            trusted, _ = QFileDialog.getOpenFileName(
                self, self.tr2('allowed_signers vérifié séparément, hors du kit|Independently trusted allowed_signers, outside the kit'))
            if not trusted:
                return
            revision, ok = QInputDialog.getText(
                self, 'UltraWRT',
                self.tr2('Commit attendu, 40 caractères, obtenu par un canal fiable|Expected 40-character commit from a trusted channel'))
            if not ok:
                return
            try:
                kit = engine.kit_inputs(Path(directory), Path(trusted), revision.strip())
            except (engine.Stop, OSError, RuntimeError):
                return self.msg('Vérifiez le dossier, la source de confiance et le commit.|Check the folder, trust file and commit.')
        if network:
            if not idx or not ip:
                return self.msg('Ouvrez Connexion et détectez le modem.|Open Connection and detect your device.')
            if op != 'info' and a != (op in ('health', 'luci', 'arm_radio', 'commit', 'back', 'calibration')):
                return self.msg('Vérifiez le mode SSH dans Connexion.|Check SSH mode in Connection.')
            if not a and (not pin or not pw or not self.trust.isChecked()):
                return self.msg('Dans Connexion, vérifiez la clé et indiquez le mot de passe.|In Connection verify the key and enter the password.')
        if op in ('backup', 'calibration'):
            cloud_parts = self.PLATFORM.get('cloud_parts', ())
            if (cloud_parts and any(x in folder.resolve().parts for x in cloud_parts)) or str(folder).startswith('\\\\') or any(z.lower() in ('onedrive', 'dropbox', 'google drive') for z in folder.resolve().parts):
                return self.msg('Utilisez un disque privé local.|Use a private local drive.')
        if op == 'calibration':
            destination = folder / ('UltraWRT-WiFi-' + time.strftime('%Y%m%d-%H%M%S') + '.nosync')
        if op == 'backup':
            folder = folder / ('UltraWRT-' + time.strftime('%Y%m%d-%H%M%S'))
            try:
                folder.mkdir()
            except OSError:
                return self.msg('Création du dossier impossible.|Could not create folder.')
            self.path.blockSignals(True)
            self.path.setText(str(folder))
            self.path.blockSignals(False)
            self.checked = None
            self.select_target()
        if op in ('dry', 'build', 'images', 'info', 'verify'):
            self.checked = None
            self.select_target()
        if op in ('health', 'info'):
            self.healthy = False
        if op == 'commit' and not self.healthy:
            return self.msg('Vérifiez d’abord le système A.|Check system A first.')
        if op in ('install', 'commit', 'back'):
            code = {'install': 'INSTALL A', 'commit': 'KEEP A', 'back': 'RETURN B'}[op]
            warning = {
                'install': 'A uniquement · p26 (32 Mio) et p28 (256 Mio) seront remplacées. Puis modification de misc (p1) pour un essai et redémarrage. Risque de panne irréversible. Ne pas débrancher.|Slot A only · replaces p26 (32 MiB) and p28 (256 MiB), updates misc (p1) for one trial and reboots. Risk of permanent damage. Do not disconnect.',
                'commit': 'A deviendra permanent. Confirmez après vérification de LuCI et des services.|A will become permanent. Confirm after checking LuCI and services.',
                'back': 'Redémarrage sur B. Isolez le modem, les services vendeur dont Telnet peuvent revenir.|Reboot to B. Isolate the modem first. Vendor services including Telnet may return.',
            }[op]
            val, ok = QInputDialog.getText(self, 'UltraWRT', self.tr2(warning) + '\n\n' + self.tr2('Tapez |Type ') + code)
            if not ok or val != code:
                return
        if op in ('dry', 'install') and self.target.currentIndex() != 0:
            return
        if op == 'install' and not self.checked:
            return
        arm_probe = None
        if op == 'arm_radio':
            probe_txt, ok = QInputDialog.getText(
                self, 'UltraWRT',
                self.tr2('Adresse IPv4 de sonde pour autoriser 1 réglage Radio/Perf depuis LuCI (120 s) :|IPv4 probe address to authorize 1 Radio/Perf action from LuCI (120 s):'),
                text='1.1.1.1',
            )
            if not ok:
                return
            try:
                ip4 = ipaddress.IPv4Address(probe_txt.strip())
                if ip4.is_loopback or ip4.is_multicast or ip4.is_unspecified or ip4.is_reserved:
                    raise ValueError()
                arm_probe = str(ip4)
            except ValueError:
                return self.msg('Adresse IPv4 de sonde invalide.|Invalid probe IPv4 address.')
        if op == 'dry':
            message = self.tr2('La simulation transfère les images de A, clé hôte incluse, dans la RAM du système vendeur. Continuer uniquement si vous acceptez ce risque.|Simulation sends the slot A images, including the host key, to vendor system RAM. Continue only if you accept that risk.')
            if QMessageBox.question(self, 'UltraWRT', message, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
        approved = self.checked
        if op == 'install':
            self.checked = None
            self.select_target()
        if op == 'build':
            self.build_key_pass.clear()

        def work(log):
            if op == 'pre':
                return engine.prerequisites()
            if op == 'verify':
                return engine.verify(folder, log, self.cancel)
            if op == 'build':
                return engine.build(folder, sdk, log, self.cancel, kit, key_pass=build_pass)
            if op == 'images':
                return engine.images(folder)
            t = engine.auth(folder, ip, idx, a, pw, pin, key_pass=key_pass) if (a and key_pass) else engine.auth(folder, ip, idx, a, pw, pin)
            d = engine.Device(t)
            try:
                if op == 'info':
                    # Reject incompatible devices before calling any modem tool.
                    d.guard(a)
                    return engine.details(d)
                if op == 'calibration':
                    return engine.backup_calibration(d, destination, self.secure_backup_folder)
                if op == 'backup':
                    self.secure_backup_folder(folder)
                    return engine.backup(d, folder, pin, log, self.cancel)
                if op in ('install', 'dry'):
                    manifest = engine.digest(folder / 'images.json')
                    if op == 'install':
                        engine.check(manifest == approved, 'Relancer la simulation|Repeat simulation')
                    engine.deploy(d, folder, op == 'install', log, self.cancel, manifest)
                    if op == 'dry':
                        engine.check(not self.cancel.is_set() and engine.digest(folder / 'images.json') == manifest,
                                     'Relancer la simulation|Repeat simulation')
                    return manifest
                if op == 'health':
                    return d.health()
                if op == 'luci':
                    d.guard(True)
                    tunnel = engine.Tunnel(t)
                    t = None
                    return tunnel
                if op == 'arm_radio':
                    d.guard(True)
                    log('Console Radio & Perf prête dans LuCI (120 s)…|Radio & Perf console ready in LuCI (120 s)…', 50)
                    return d.run(f'ultra-mobile arm radio {arm_probe} --confirm')
                if op in ('commit', 'back'):
                    return engine.finish(d, folder, op == 'back')
            finally:
                if t:
                    t.close()

        def done(r):
            if op == 'calibration':
                self.msg('Calibration vérifiée · ' + destination.name + '|Calibration verified · ' + destination.name)
            if op == 'info':
                states = {engine.ORIG: 'B', engine.TRIAL: 'A • trial', engine.USED: 'A • trial',
                          engine.FALL: 'B • fallback', engine.ACTIVE: 'A'}
                self.info.setText('\n'.join([
                    self.tr2('Emplacement actif  |Active slot  ') + r[0] + '    •    ' + 'AW1000 Ultra',
                    r[1] + '    ' + r[2],
                    'Linux   ' + r[3],
                    'Radio   ' + r[4],
                    self.tr2('Démarrage   |Boot state   ') + states.get(r[5], '—'),
                ]))
            if op == 'dry':
                self.checked = r
                self.select_target()
                self.msg('Simulation RAM validée. Aucune écriture eMMC.|RAM test passed. No eMMC writes.')
            if op == 'health':
                self.healthy = True
                self.msg('Contrôles de A réussis.|Slot A checks passed.')
            if op == 'luci':
                if self.tunnel:
                    self.tunnel.close()
                self.tunnel = r
                self.link('http://127.0.0.1:%d/cgi-bin/luci/admin/network/telstra-cellular' % r.server_address[1])
            if op in ('install', 'back'):
                self.mode.setCurrentIndex(1 if op == 'install' else 0)
                self.reset_pin()
                self.go(0)
                self.msg('Redémarrage demandé. Attendez deux minutes puis détectez le modem.|Reboot requested. Wait two minutes then detect the modem.')
            if op == 'commit':
                self.msg('A est l’emplacement par défaut.|A is now the default slot.')
            if op == 'arm_radio':
                self.msg('Fenêtre Radio & Perf terminée.|Radio & Perf window finished.')

        self.start(work, done, op)

    def msg(self, s):
        self.status.setText(self.tr2(s))

    def start(self, fn, done, op=''):
        if self.busy:
            return
        self.busy = True
        self.cancel = threading.Event()
        self.abort.setVisible(op in ('backup', 'verify', 'dry'))
        for w in [self.stack, self.pick, self.lang, *self.nav]:
            w.setEnabled(False)
        self.bar.setRange(0, 0)
        self.msg('En cours…|Working…')
        self.job = Worker(self)
        self.job.fn = fn

        def update(s, n):
            if n < 0:
                self.bar.setRange(0, 0)
            else:
                self.bar.setRange(0, 100)
                self.bar.setValue(n)
            self.status.setText(s)

        def end(obj, error):
            self.job.wait()
            self.busy = False
            self.abort.hide()
            for w in [self.stack, self.pick, self.lang, *self.nav]:
                w.setEnabled(True)
            self.bar.setRange(0, 100)
            self.bar.setValue(0 if error else 100)
            if error:
                self.msg(error)
                if op in ('install', 'commit', 'back') or (op == 'alpha3' and self.alpha3_progress['changed']):
                    self.checked = None
                    self.select_target()
                    QMessageBox.critical(self, 'UltraWRT', self.tr2('État incertain. Ne pas redémarrer ni débrancher. Vérifiez le modem avant toute autre action.|State unknown. Do not reboot or unplug. Check the modem before proceeding.'))
            else:
                self.msg('Terminé|Done')
                done(obj)
            self.job.fn = None
            self.job.deleteLater()

        self.job.report.connect(update, Qt.QueuedConnection)
        self.job.result.connect(end, Qt.QueuedConnection)
        self.job.start()

    def closeEvent(self, e):
        if self.busy:
            e.ignore()
            return
        self.assistant.cancel()
        if self.tunnel:
            self.tunnel.close()
        e.accept()


REQUIRED_RESOURCES = (
    'build.sh', 'tools/release/bundle.py', 'Atelier.html', 'Profil-initial.json',
    'integration/preparer.py', 'integration/mobile/passive-monitor.patch',
    'integration/mobile/wan.sh', 'integration/mobile/ultra-mobile',
    'integration/mobile/ultra-tune',
    'integration/mobile/ultra-radio', 'integration/mobile/ultra-radio.json',
    'integration/mobile/ultra-cell.c', 'integration/mobile/plmn.tsv',
    'integration/extensions/ultra-extensions',
    'integration/racine/usr/libexec/rpcd/telstra-cell',
    'integration/racine/www/luci-static/resources/view/telstra/cellular.js',
)


def run_app(window_cls, style, lock_path, set_app_name=True):
    if set_app_name:
        QApplication.setApplicationName('UltraWRT')
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setStyleSheet(style)
    lock = QLockFile(str(lock_path))
    if not lock.tryLock(0):
        sys.exit(1)
    w = window_cls()
    if '--self-test' in sys.argv:
        if w.assistant.run.isEnabled() or w.assistant.timer.isActive():
            sys.exit(5)
        for _ in range(2):
            for i in range(len(w.labels)):
                w.go(i)
                if w.grab().isNull():
                    sys.exit(2)
            w.language()
        w.go(3)
        w.target.setCurrentIndex(1)
        if w.write.isEnabled() or w.test.isEnabled() or not all((engine.RES / f).is_file() for f in REQUIRED_RESOURCES):
            sys.exit(3)
        w.start(lambda log: 'ok', lambda r: QTimer.singleShot(10, app.quit))
        QTimer.singleShot(8000, lambda: app.exit(4))
    else:
        w.show()
    sys.exit(app.exec())
