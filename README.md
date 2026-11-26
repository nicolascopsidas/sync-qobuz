# Recommandations Last.fm → Qobuz, chaque jour

```
Last.fm (recos perso)  →  GitHub Actions (reco.py, chaque matin)  →  docs/reco.json sur GitHub Pages  →  Soundiiz (synchro quotidienne)  →  playlist Qobuz
```

Chaque matin, une tâche GitHub Actions :

1. récupère deux « stations » du lecteur web Last.fm : tes **recommandations** personnalisées et ce qu'écoutent tes **voisins**, des utilisateurs aux goûts proches des tiens ;
2. les mélange en alternant un titre de chaque, et écarte les doublons et les titres déjà proposés ces 30 derniers jours ;
3. écrit `docs/reco.json` au [format JSON de Soundiiz](https://support.soundiiz.com/hc/fr-fr/articles/360010906319-Synchroniser-une-playlist-depuis-un-lien-ou-un-fichier-JSON), que GitHub Pages publie à une adresse fixe.

Soundiiz relit cette adresse chaque jour et met à jour ta playlist Qobuz.

Pas de clé d'API Last.fm, pas de serveur, pas de mot de passe stocké. Tout est gratuit : l'offre Free de Soundiiz donne droit à une synchronisation, avec 200 titres maximum par playlist.

## Contenu du dépôt

| Fichier | Rôle |
|---|---|
| `reco.py` | Le script, bibliothèque standard de Python 3.9+ uniquement |
| `.github/workflows/lastfm-reco.yml` | La tâche quotidienne, qui renvoie ensuite les fichiers dans le dépôt |
| `docs/reco.json` | La playlist publiée, créée par la tâche |
| `state/history.json` | Les titres déjà proposés, pour la règle des 30 jours, créé par la tâche |

## Mise en place (environ 5 minutes)

### 1. Ton pseudo Last.fm

**Settings → Secrets and variables → Actions → onglet Variables → New repository variable** : `LASTFM_USER` = ton pseudo Last.fm.

### 2. Premier lancement

1. Onglet **Actions** → « Recommandations Last.fm pour Soundiiz » → **Run workflow**.
2. Quand c'est vert, `docs/reco.json` apparaît dans le dépôt. Ouvre-le pour vérifier les titres.

Si ça échoue, le journal de la tâche explique pourquoi. Si le message parle de « format inattendu », lance en local `python3 reco.py --user TON_PSEUDO --inspect`.

### 3. GitHub Pages

**Settings → Pages → Build and deployment** : Source = *Deploy from a branch*, branche `main`, dossier `/docs`.

Une minute plus tard, le fichier est en ligne ici :

```
https://nicolascopsidas.github.io/sync-qobuz/reco.json
```

Ouvre cette adresse dans ton navigateur pour vérifier qu'elle s'affiche.

### 4. Soundiiz

1. Connecte ton compte **Qobuz** à Soundiiz si ce n'est pas déjà fait.
2. **Outils → Synchroniser**.
3. Source : **URL de playlist** (la première de la liste), puis colle l'adresse ci-dessus.
4. Destination : une nouvelle playlist **Qobuz**.
5. Mode **remplacer les titres**, fréquence **quotidienne**.

## Réglages (facultatifs)

Ajoute-les comme variables du dépôt, au même endroit que `LASTFM_USER` :

| Variable | Défaut | Effet |
|---|---|---|
| `RECO_STATIONS` | recommended,neighbours | Stations à mélanger. Autres possibles : `mix` (recos + ta bibliothèque), `library` (titres déjà écoutés) |
| `RECO_FETCHES` | 1 | Appels par station, environ 26 titres chacun |
| `RECO_TRACKS` | 200 | Nombre maximum de titres (200 = limite de l'offre Free de Soundiiz) |
| `RECO_COOLDOWN_DAYS` | 30 | Jours avant qu'un titre déjà proposé puisse revenir |
| `RECO_MAX_PER_ARTIST` | 0 | Titres maximum par artiste (0 = pas de limite) |
| `RECO_PLAYLIST_TITLE` | Last.fm – Recommandations du jour | Nom de la playlist |
| `RECO_MIN_TRACKS` | 5 | En dessous, le fichier n'est pas modifié |

Avec les réglages par défaut, la playlist compte une cinquantaine de titres par jour, un peu moins une fois les doublons et les titres récents retirés.

## Bon à savoir

- **Garde-fou :** si une station ne répond pas, l'autre suffit. Si Last.fm renvoie moins de 5 titres en tout (panne, changement de format), le fichier n'est pas modifié. Soundiiz garde alors la playlist de la veille au lieu de la vider, et GitHub t'envoie un mail d'échec.
- **Titres introuvables :** Last.fm ne fournit ni album ni ISRC, seulement l'artiste et le titre. Certains titres, comme des freestyles publiés uniquement sur YouTube, n'existent pas sur Qobuz. Soundiiz les ignore, et la playlist peut donc compter un peu moins de titres que prévu.
- **Décalage d'un jour :** la tâche tourne vers 4 h UTC. Selon l'heure à laquelle Soundiiz se synchronise, la playlist Qobuz peut avoir les recos de la veille.
- **Fragilité :** l'adresse Last.fm utilisée n'est pas documentée et peut changer ou disparaître. Le mail d'échec te préviendra.
- **Tâche désactivée :** si GitHub désactive un jour la tâche planifiée, réactive-la dans l'onglet Actions.

## Tester en local

```bash
LASTFM_USER=ton_pseudo python3 reco.py --dry-run   # affiche la sélection sans rien écrire
python3 reco.py --user ton_pseudo --inspect        # montre la réponse brute de Last.fm
python3 reco.py --user ton_pseudo --inspect --station neighbours
```
