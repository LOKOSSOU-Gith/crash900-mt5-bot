# Crash 900 Bot - MT5 (Docker + Frontend)

Application en deux parties:

- **Frontend** (`frontend/`): interface web pour saisir les identifiants MT5,
  choisir le timeframe et la paire, puis lancer/arreter le robot (Play/Stop).
- **Backend** (`docker-compose.yml`): conteneur Docker qui fait tourner le
  terminal MT5 (projet `meta-docker`) + un service bot qui execute la strategie.

## Strategie

- Scalping **buy only** sur `Crash 900 Index` (broker Deriv).
- Indicateur **ADX** (+DI / -DI).
- Lot fixe **0.20**, take profit a **+0.50 USD** de gain.
- Entree si la ligne ADX croise la ligne +DI au niveau 75, ou le croisement
  se fait legerement au-dessus de 75, ou entre 75 et 60.
- Une seule position a la fois.

## Prerequis

- Docker + docker compose
- Clone de meta-docker:
  `git clone https://github.com/marketcalls/meta-docker.git backend/meta-docker`

## Demarrage

1. `cp .env.example .env` puis remplir MT5_LOGIN / MT5_PASSWORD / MT5_SERVER.
2. `docker compose up --build -d`
3. Recuperer la cle API: `docker compose logs mt5 | grep -A2 "X-API-Key"`
4. Ouvrir `frontend/index.html` dans un navigateur, saisir l'URL du bridge
   et la cle, puis Play.

## Notes

- Le login MT5 se fait via les variables d'environnement du conteneur
  (meta-docker). Les identifiants saisis dans le frontend sont conserves pour
  reference et envoyes au service bot; ils ne re-loguent pas le terminal a chaud.
- L'entrainement de l'IA mentionne par l'utilisateur correspond ici a la
  logique d'entree basee sur l'ADX implementee dans `backend/bot/adx.py`.
  Un entrainement ML reel necessiterait un historique de bougies et de
  resultats.
