// SPDX-License-Identifier: GPL-2.0-only
// Contrôle hors ligne d'une copie à publier. Aucun contenu de fichier dans les alertes.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');

function signaux(texte) {
  const regles = [
    ['clé privée', /-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----/],
    ['clé SSH', /(?:ssh-(?:ed25519|rsa)|ecdsa-sha2-\S+)\s+AAAA[A-Za-z0-9+/]{15}/],
    ['jeton', /(?:github_pat_|gh[pousr]_|glpat-|tskey-|AKIA|AIza|xox[baprs]-|sk-)[\w-]{12,}/],
    ['courriel', /[\w.+-]+@[\w.-]+\.[a-z]{2,}/i],
    ['dossier personnel', /(?:\/(?:Users|home)\/|[a-z]:\\Users\\)[^/\\\s]+/i],
    ['adresse MAC', /\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b/i],
    ['identifiant mobile possible', /(?:^|\D)\d{15}(?!\d)|\b89\d{16,20}\b/],
    ['configuration sensible', /\b(?:password|passwd|api[_-]?key|token|secret|psk|ssid|imei|imsi|iccid|msisdn|serial_number)["']?\s*[:=]\s*["']?[\w+/.-]{4,}/i]
  ];
  return regles.filter(([,re]) => re.test(texte)).map(([nom]) => nom);
}

function verifier(dossier) {
  const noms = [];
  function visite(base) {
    for (const entree of fs.readdirSync(path.join(dossier,base), {withFileTypes:true})) {
      if (!base && entree.name === '.git') continue;
      const nom = base + entree.name;
      if (entree.isDirectory()) visite(nom + '/');
      else if (entree.isFile()) noms.push(nom);
      else throw Error('Lien symbolique ou fichier spécial détecté.');
    }
  }
  visite('');
  if (!noms.includes('SHA256SUMS')) throw Error('Manifeste absent.');
  const lire = nom => fs.readFileSync(path.join(dossier,nom));
  const lignes = lire('SHA256SUMS').toString('utf8').trimEnd().split('\n');
  const restants = new Set(noms);
  restants.delete('SHA256SUMS');
  for (const [i,ligne] of lignes.entries()) {
    const m = /^([a-f0-9]{64})  (.+)$/.exec(ligne);
    if (!m || !restants.delete(m[2])) throw Error('Manifeste incohérent, ligne ' + (i+1));
    const bloc = lire(m[2]);
    const texte = bloc.toString('utf8');
    if (texte.includes('\0') || texte.includes('\uFFFD')) throw Error('Fichier non textuel, ligne ' + (i+1));
    const alertes = signaux(m[2] + '\n' + texte);
    if (alertes.length) throw Error('À vérifier, ligne ' + (i+1) + ' du manifeste — ' + alertes.join(', '));
    if (createHash('sha256').update(bloc).digest('hex') !== m[1]) throw Error('Empreinte incorrecte, ligne ' + (i+1));
  }
  if (restants.size) throw Error(restants.size + ' fichier(s) hors manifeste. Examiner le dossier.');
  return lignes.length;
}

if (require.main === module) {
  try {
    const n = verifier(path.resolve(__dirname,'..'));
    console.log(n + ' fichiers vérifiés. Historique Git et métadonnées GitHub à vérifier séparément.');
  } catch (e) {
    console.error(e.code ? 'Lecture impossible. Vérifier les droits et le dossier.' : e.message);
    process.exitCode = 1;
  }
}
module.exports = {signaux, verifier};
