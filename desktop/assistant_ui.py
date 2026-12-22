# SPDX-License-Identifier: GPL-2.0-only
"""Qt bindings for explicit, single-use maintenance sessions."""
from pathlib import Path
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QComboBox, QFileDialog, QLineEdit
import engine
from desktop import alpha3 as flow
from desktop import github_update as github


class Assistant:
    def __init__(self, window):
        w = self.w = window
        self.request = None
        self.timer = QTimer(w.stack)
        self.timer.setInterval(5000)
        self.timer.timeout.connect(self.poll)
        self.watch = QTimer(w.stack)
        self.watch.setSingleShot(True)
        self.watch.setInterval(60000)
        self.watch.timeout.connect(self.fetch)
        self.pending = None
        self.mode = QComboBox()
        self.mode.addItems([w.tr2('Installation depuis B|Install from B'),
                            w.tr2('Mise à jour automatique depuis A|Automatic update from A'),
                            w.tr2('GitHub · Téléchargement automatique|GitHub · Automatic download')])
        self.desc = w.label('')
        self.inbox, self.trust, self.b_password_field, self.key_pass_field = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.inbox.setReadOnly(True)
        self.trust.setReadOnly(True)
        self.inbox.setPlaceholderText(w.tr2('Dossier local de réception|Local inbox'))
        self.trust.setPlaceholderText(w.tr2('Clé publique Ed25519 indépendante|Independent Ed25519 public key'))
        self.b_password_field.setEchoMode(QLineEdit.Password)
        self.b_password_field.setPlaceholderText(w.tr2('Mot de passe de B pour cette session|B password for this session'))
        self.key_pass_field.setEchoMode(QLineEdit.Password)
        self.key_pass_field.setPlaceholderText(w.tr2('Phrase secrète de la clé A (optionnelle si non chiffrée)|Slot A key passphrase (optional if unencrypted)'))
        self.options = w.box(False, 6)
        w.add(self.options,
              w.row(self.inbox, w.btn('Dossier|Folder', self.choose_folder)),
              w.row(self.trust, w.btn('Clé publique|Public key', self.choose_key)), self.b_password_field, self.key_pass_field)
        self.repo, self.access, self.aes = QLineEdit(), QLineEdit(), QLineEdit()
        self.repo.setPlaceholderText(w.tr2('Dépôt privé · compte/nom|Private repository · owner/name'))
        self.access.setEchoMode(QLineEdit.Password)
        self.access.setPlaceholderText(w.tr2('Jeton GitHub · lecture seule|GitHub access · read only'))
        self.aes.setReadOnly(True)
        self.aes.setPlaceholderText(w.tr2('Clé de déchiffrement externe|External decryption key'))
        self.remote = w.add(w.box(False, 6), w.row(self.repo, self.access),
                            w.row(self.aes, w.btn('Clé AES|AES key', self.choose_aes)))
        w.add(self.options, self.remote)
        self.fetch_btn = w.btn('Surveiller GitHub pendant 15 min|Watch GitHub for 15 min', self.fetch, 'primary')
        self.stop_watch = w.btn('Arrêter la surveillance|Stop watching', self.cancel)
        self.downloads = w.card(
            w.label('Téléchargement seul   ·   A et B inchangés|Download only   ·   A and B unchanged', 'lead'),
            w.label('Le jeton reste en mémoire pendant la session. Une fois le lot vérifié, vous pourrez autoriser son installation séparément.|Access is held in memory for this session. You can authorize installation separately after verification.'),
            w.row(self.fetch_btn, self.stop_watch))
        self.consent = QCheckBox(w.tr2('J’autorise ce cycle unique sur A et ses redémarrages.|Allow this single slot A cycle and its reboots.'))
        self.run = w.btn('', self.begin, 'danger')
        self.stop = w.btn('Désarmer|Disarm', self.cancel)
        self.check = w.btn('Vérifier hors ligne|Check offline', lambda: self.begin(True), 'primary')
        self.stages = w.label('', 'data')
        self.group = w.card(self.mode, self.stages, self.desc, self.options)
        self.actions = w.card(
            w.label('A   /   p26 + p28      •      B   /   Secours protégé|A   /   p26 + p28      •      B   /   Protected recovery', 'lead'),
            w.label('Le contenu de A sera remplacé. Le système vendeur reçoit les images privées en RAM. Isolez Ethernet et maintenez l’alimentation. Une panne peut rendre le modem inutilisable.|Slot A is replaced. Stock firmware sees the private images in RAM. Isolate Ethernet and keep power connected. A failure can brick the modem.'),
            self.consent, w.row(self.check, self.run, self.stop))
        w.add(w.pages[6], self.group, self.downloads, self.actions, None)
        self.mode.currentIndexChanged.connect(self.change)
        self.consent.toggled.connect(self.enabled)
        for field in (self.inbox, self.trust, self.b_password_field, self.key_pass_field, w.pw, self.repo, self.aes):
            field.textChanged.connect(self.invalidate)
        w.trust.toggled.connect(self.invalidate)
        self.change()

    def choose_folder(self):
        path = QFileDialog.getExistingDirectory(self.w, self.w.tr2('Réception locale|Local inbox'))
        if path:
            self.inbox.setText(path)

    def choose_key(self):
        path, _ = QFileDialog.getOpenFileName(self.w, self.w.tr2('Clé publique externe|External public key'))
        if path:
            self.trust.setText(path)

    def choose_aes(self):
        path, _ = QFileDialog.getOpenFileName(self.w, self.w.tr2('Clé AES externe|External AES key'))
        if path:
            self.aes.setText(path)

    def change(self, *_):
        update = self.mode.currentIndex() == 1
        remote = self.mode.currentIndex() == 2
        self.invalidate()
        self.b_password_field.clear()
        self.key_pass_field.clear()
        self.access.setText('')
        self.options.setVisible(True)
        self.inbox.parentWidget().setVisible(update or remote)
        self.trust.parentWidget().setVisible(update or remote)
        self.remote.setVisible(remote)
        self.actions.setVisible(not remote)
        self.downloads.setVisible(remote)
        self.b_password_field.setVisible(update)
        self.key_pass_field.setVisible(not remote)
        if remote:
            self.stages.setText(self.w.tr2('GitHub Releases   →   Ed25519   →   SHA-256   →   AES-256-GCM'))
            self.desc.setText(self.w.tr2(
                'Sélectionnez le dossier actif de A en haut, puis un dossier privé de réception. La prochaine version sera recherchée chaque minute.|Select the active A folder above and a private inbox below. The next release will be checked every minute.'))
            return
        self.stages.setText(self.w.tr2(
            'A actif   →   B   →   Sauvegarde   →   Essai de A   →   Validation|Active A   →   B   →   Backup   →   A trial   →   Verification'
            if update else 'B actif   →   Vérification   →   Essai de A   →   Validation|Active B   →   Preflight   →   A trial   →   Verification'))
        self.desc.setText(self.w.tr2(
            'Sélectionnez le dossier privé de A et la connexion UltraWRT. Pendant 15 minutes, le prochain paquet signé déclenchera le retour sur B, une sauvegarde complète et un essai de A.|Select the active A folder and UltraWRT connection. For 15 minutes, the next signed package triggers a switch to B, full backup and one trial of A.'
            if update else
            'Choisissez la connexion d’origine et le dossier contenant la sauvegarde et les images prêtes. Un clic lance les contrôles, la simulation RAM, l’installation et la validation du démarrage.|Choose the stock connection and the folder with a backup and prepared images. One click checks the files, tests RAM transfer, installs and verifies the boot.'))
        self.run.setText(self.w.tr2('Armer pour 15 min|Arm for 15 min' if update else 'Installer sur A|Install on A'))
        self.enabled()

    def enabled(self, *_):
        watching = self.pending is not None
        waiting = self.request is not None or watching
        self.fetch_btn.setEnabled(not waiting)
        self.stop_watch.setVisible(watching)
        self.group.setEnabled(not waiting)
        self.stop.setVisible(waiting)
        self.check.setEnabled(not waiting)
        self.run.setEnabled(self.mode.currentIndex()!=2 and self.consent.isChecked()
                            and not waiting and self.w.target.currentIndex()==0)

    def invalidate(self, *_):
        self.consent.setChecked(False)
        if self.request is not None or self.pending is not None:
            self.cancel()
        self.enabled()

    def cancel(self):
        self.timer.stop()
        self.watch.stop()
        self.pending = None
        self.access.setText('')
        self.request = None
        self.b_password_field.clear()
        self.key_pass_field.clear()
        self.consent.setChecked(False)
        self.enabled()
        self.w.msg('Session désarmée.|Session disarmed.')

    def fetch(self):
        w = self.w
        args = self.pending
        if w.busy or w.stack.currentIndex()!=6 or self.mode.currentIndex()!=2 or self.request is not None:
            self.cancel()
            return
        if args is None:
            try:
                if not all(x.text() for x in (w.path, self.inbox, self.trust, self.aes, self.access, self.repo)):
                    return w.msg('Complétez les dossiers, les clés et les accès GitHub.|Complete folders, keys and GitHub access.')
                current, folder = Path(w.path.text()), Path(self.inbox.text())
                args = dict(current=current, folder=folder, expected=flow.identity(current),
                            repo=github.repository(self.repo.text()), access=self.access.text(),
                            key=flow.trusted_key(Path(self.trust.text()), folder), keyfile=Path(self.aes.text()))
            except Exception:
                return w.msg('Vérifiez le dépôt, le dossier actif et la clé publique.|Check repository, active folder and public key.')
            self.access.setText('')
            self.watch_until = time.monotonic()+900
        self.pending = None
        self.watch.stop()
        self.enabled()
        if time.monotonic() >= self.watch_until:
            return w.msg('Surveillance terminée.|Watch expired.')

        def work(log):
            return github.download(**args, log=log, cancel=w.cancel)

        def done(folder):
            if w.cancel.is_set():
                return self.cancel()
            if folder is None:
                if time.monotonic()+60 >= self.watch_until:
                    return w.msg('Surveillance terminée. Aucune version trouvée.|Watch ended. No release found.')
                self.pending = args
                self.watch.start()
                self.enabled()
                return w.msg('Aucune version disponible. Prochain contrôle dans une minute.|No release available. Checking again in one minute.')
            self.mode.setCurrentIndex(1)
            self.inbox.setText(str(folder))
            w.msg('Lot signé vérifié. Installation désarmée.|Signed package verified. Installation disarmed.')

        w.start(work, done, 'verify')

    def begin(self, offline=False):
        w = self.w
        if w.busy or self.request is not None or self.mode.currentIndex()==2:
            return
        update = self.mode.currentIndex()==1
        current = Path(w.path.text())
        if not w.path.text() or not current.is_dir():
            return w.msg('Choisissez le dossier privé.|Select the private folder.')
        try:
            expected = flow.identity(current)
            pin = engine.meta(current/'backup.json')['pin']
            inbox = Path(self.inbox.text()) if update else None
            if update and (not self.inbox.text() or not inbox.is_dir() or inbox.is_symlink()
                           or inbox.resolve()==current.resolve()):
                return w.msg('Choisissez un dossier de réception distinct.|Choose a separate inbox.')
            key = flow.trusted_key(Path(self.trust.text()), inbox) if update else None
        except Exception:
            return w.msg('Vérifiez la sauvegarde, les images et la clé externe.|Check backup, images and external key.')
        key_pass = self.key_pass_field.text() or None
        if offline:
            self.invalidate()
            def inspect(log):
                if update:
                    flow.authenticate(current, inbox, key)
                m = engine.images(current, expected, installed=update)
                flow.prefix(current/flow.ROOT)
                flow.admin_check(current, key_pass)
                engine.verify(current, log, w.cancel, m['backup'])
            w.start(inspect, lambda _: w.msg('Fichiers vérifiés hors ligne. Aucun accès au modem.|Checked offline. No device access.'), 'verify')
            return
        idx, ip = w.nic.currentData(), w.host.currentText()
        if not self.run.isEnabled() or not self.consent.isChecked() or w.target.currentIndex()!=0:
            return
        if not idx or not ip or update != (w.mode.currentIndex()==1) or w.tunnel:
            return w.msg('Vérifiez le mode de connexion et fermez le tunnel LuCI.|Check the connection mode and close the LuCI tunnel.')
        pw = self.b_password_field.text() if update else w.pw.text()
        if not pw or (not update and (not w.trust.isChecked() or w.confirmed != pin)):
            return w.msg('Vérifiez la clé SSH de B et son mot de passe.|Check the B host key and password.')
        self.request = dict(current=current, ip=ip, idx=idx, pw=pw, pin=pin,
                            expected=expected, inbox=inbox, key=key, key_pass=key_pass)
        self.until = time.monotonic()+900
        self.enabled()
        if update:
            self.timer.start()
        self.poll()

    def poll(self):
        w = self.w
        args = self.request
        if not args:
            return
        if (w.busy or self.until <= time.monotonic() or w.stack.currentIndex()!=6
                or not self.consent.isChecked() or w.target.currentIndex()!=0):
            self.cancel()
            return
        inbox = args['inbox']
        if inbox and not (inbox/'update.sig').is_file():
            w.msg('En attente de la signature locale. Aucun accès réseau.|Waiting for a local signature. No network access.')
            return
        self.cancel()
        w.pw.clear()
        w.checked = w.healthy = None
        w.select_target()
        progress = {'changed': False}
        w.alpha3_progress = progress
        def work(log):
            def changing():
                progress['changed'] = True
            try:
                return flow.transaction(engine, log=log, cancel=w.cancel, on_change=changing, **args)
            finally:
                args.clear()
        def done(folder):
            w.path.setText(str(folder))
            w.mode.setCurrentIndex(1)
            w.reset_pin()
            w.go(4)
            w.msg('A validé. Nouveau dossier actif sélectionné.|A verified. Active folder selected.')
        w.start(work, done, 'alpha3')
