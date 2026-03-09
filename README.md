# CS2 Glock-18 HS% Bot

Affiche en temps réel le pourcentage de headshots au Glock-18 de chaque adversaire, en utilisant le CS2 Game State Integration (GSI) et le scraping de csstats.gg.

## Fonctionnement

```
CS2 (GSI) ──► Flask listener ──► extrait les SteamID adversaires
                                        │
                                        ▼
                              csstats.gg scraper
                                        │
                                        ▼
                              Tableau Rich dans le terminal
```

1. CS2 envoie des payloads JSON à `http://127.0.0.1:3000` en cours de partie.
2. Le bot extrait les SteamID des adversaires.
3. Il scrape csstats.gg pour chaque joueur (en parallèle, en cache 5 min).
4. Un tableau se met à jour en temps réel dans le terminal.

## Installation

```bash
# Cloner le projet
git clone <repo>
cd cs-bot-hs

# Créer un environnement virtuel (recommandé)
python -m venv .venv
source .venv/bin/activate   # Linux/macOS
.venv\Scripts\activate      # Windows

# Installer les dépendances
pip install -r requirements.txt
```

## Configuration CS2 (obligatoire)

Copier le fichier de config GSI dans le dossier CS2 :

### Windows
```
C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\csgo\cfg\
```

### Linux
```
~/.steam/steam/steamapps/common/Counter-Strike Global Offensive/game/csgo/cfg/
```

```bash
cp gamestate_integration_cs2bot.cfg <chemin_cfg_ci-dessus>
```

Le fichier doit s'appeler `gamestate_integration_*.cfg` (le préfixe `gamestate_integration_` est obligatoire pour que CS2 le lise).

## Lancement

```bash
python main.py
```

Puis lancer CS2 et rejoindre une partie. Le tableau apparaît automatiquement dès que CS2 envoie les données GSI.

## Affichage

```
╭─────────────────────────────────────────────────────────────────╮
│   CS2 Glock-18 HS% Tracker  |  Phase: live                      │
├──────────────────────┬──────────────────┬──────┬──────┬─────────┤
│ Player               │ SteamID64        │ Kills│  HS  │  HS %   │
├──────────────────────┼──────────────────┼──────┼──────┼─────────┤
│ PlayerOne            │ 76561198xxxxxxxx │  243 │  157 │  64.6%  │  ← rouge  (dangereux)
│ PlayerTwo            │ 76561198yyyyyyyy │   89 │   31 │  34.8%  │  ← vert   (ok)
│ PlayerThree          │ 76561198zzzzzzzz │    -  │   - │    -    │  ← fetching...
╰──────────────────────┴──────────────────┴──────┴──────┴─────────╯
```

| Couleur HS% | Signification |
|-------------|---------------|
| 🟢 Vert (< 40%) | HS% normal |
| 🟡 Jaune (40–60%) | HS% élevé, attention |
| 🔴 Rouge (> 60%) | HS% très élevé, méfiance |

## Limites connues

- **Profil Steam privé** → stats inaccessibles (affiche une erreur)
- **`allplayers` GSI** → disponible uniquement si vous avez un `observer_slot` (mode spectateur ou serveur dédié). En matchmaking normal, vous ne voyez que votre propre joueur via GSI.
  → Solution : lancer CS2 avec `-netconport 2121` et parser le netcon, ou utiliser un plugin SMAC/Metamod côté serveur.
- **Rate-limiting csstats.gg** → le bot ajoute un délai de 0.5s entre les requêtes et met en cache 5 minutes.

## Structure du projet

```
cs-bot-hs/
├── main.py                              # Point d'entrée, boucle principale + affichage
├── gsi_listener.py                      # Serveur Flask qui reçoit les payloads CS2 GSI
├── stats_scraper.py                     # Scraper csstats.gg pour les stats Glock-18
├── gamestate_integration_cs2bot.cfg     # Config GSI à copier dans CS2
├── requirements.txt
└── README.md
```
