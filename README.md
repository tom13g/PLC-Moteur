# Simulation d'automate en Modbus TCP

Un automate simulé en Python pilote un moteur asynchrone. On le commande en **Modbus TCP**, soit au clavier avec un client Python, soit avec une IHM graphique dans Node-RED.

## Documentation

| Document | Contenu |
|----------|---------|
| [Rapport de projet](docs/rapport.md) | Rapport écrit complet : cahier des charges, code, tests, difficultés, conclusion |
| [Fiche oral](docs/fiche_oral.md) | Déroulé de la présentation et de la démonstration |
| [Table d'échange Modbus](TABLE_MODBUS.md) | Toutes les variables Modbus du projet dans un seul tableau |
| [Fiche technique automate](docs/fiche_technique_automate.md) | Étude d'un automate réel : Schneider Modicon M221 |
| [Fiche mémoire Modbus](docs/fiche_memoire_modbus.md) | Le protocole Modbus et la table d'échange de l'automate simulé |
| [Description prospective](docs/description_prospective.md) | Objectifs, architecture, étapes et évolutions du projet |
| [Environnement](docs/environnement.md) | Installation et utilisation de Python (uv), Node-RED et Git |

## Ce que fait l'automate

- **Marche / Arrêt** du moteur.
- **Mode automatique** : le moteur monte à 1500 tr/min.
- **Mode manuel** : le moteur va à la consigne choisie (0 à 1500 tr/min).
- **Rampes** d'accélération (300 par défaut) et de décélération (150 par défaut), réglables de 50 à 3000 tr/min/s.
- **Arrêt d'urgence** : freinage rapide, et la marche est refusée tant qu'on n'a pas réarmé. Après le réarmement, il faut redemander la marche.

Note : cet arrêt d'urgence est une simulation. Sur une vraie machine, il est câblé et ne passe pas par Modbus.

## Table Modbus (port 502, esclave 1)

| Type | Adresse | Rôle |
|------|---------|------|
| Coil | 0 | Marche / arrêt |
| Coil | 1 | Arrêt d'urgence (1 = enclenché) |
| Coil | 2 | Mode (0 = auto, 1 = manuel) |
| Holding Register | 0 | Consigne du mode manuel (tr/min) |
| Holding Register | 1 | Rampe d'accélération (tr/min/s) |
| Holding Register | 2 | Rampe de décélération (tr/min/s) |
| Input Register | 0 | Vitesse du moteur (tr/min) |
| Input Register | 1 | Consigne suivie (tr/min) |

Le détail (plages, valeurs par défaut, exemples de trames) est dans la [fiche mémoire Modbus](docs/fiche_memoire_modbus.md).

## Structure du projet

```
├── server.py                 -> l'automate simulé (tout le programme est ici)
├── client.py                 -> client en ligne de commande pour piloter l'automate
├── nodered/
│   ├── flows.json            -> flux Modbus (lecture / écriture) et IHM
│   ├── package.json          -> Node-RED et ses palettes, commande npm start
│   └── settings.js           -> réglages de Node-RED
├── docs/                     -> fiches et documentation
├── TABLE_MODBUS.md           -> table d'échange Modbus complète
├── pyproject.toml, uv.lock   -> dépendances Python (pymodbus)
└── LICENSE                   -> licence GPL v3
```

## Installation

Prérequis : [uv](https://github.com/astral-sh/uv) et [Node.js](https://nodejs.org/).

```bash
uv sync              # Python et pymodbus
cd nodered
npm install          # Node-RED et ses palettes
```

Détails dans [Environnement](docs/environnement.md).

## Utilisation

**1. Lancer l'automate** (terminal 1) :

```bash
uv run server.py
```

**2a. Le piloter au clavier** (terminal 2) :

```bash
uv run client.py
```

```
automate> marche
Ordre de marche envoye
automate> suivre 3
  300 tr/min |######
  450 tr/min |#########
...
automate> etat
automate> quitter
```

Commandes : `marche`, `arret`, `urgence`, `rearmer`, `auto`, `manuel`, `consigne <valeur>`, `accel <valeur>`, `decel <valeur>`, `etat`, `suivre <secondes>`, `aide`, `quitter`.

**2b. Ou utiliser l'IHM** (terminal 2) :

```bash
cd nodered
npm start
```

Puis ouvrir <http://127.0.0.1:1880/dashboard/moteur>. L'éditeur du flux est sur <http://127.0.0.1:1880/>.

Pour tout arrêter : Ctrl+C dans chaque terminal.

## Comment marche server.py

Toutes les 0,2 s, l'automate fait un cycle, comme un vrai automate :

1. **Lecture** : il lit les coils et les réglages.
2. **Calculs** : il choisit la vitesse à atteindre et fait monter ou descendre la vitesse selon la rampe.
3. **Écriture** : il écrit la vitesse et la consigne dans les registres.

### Cycle de l'automate

```mermaid
flowchart TD
    A["Attente de 0,2 s<br/>(CYCLE)"] --> B
    B["1. Lecture des entrées<br/>Coils 0-2 → marche, urgence, manuel<br/>HR 0-2 → consigne, accélération, décélération<br/>limiter() ramène les réglages dans leur plage"] --> C
    C["2. Calculs<br/>Urgence → marche = False<br/>Choix de la consigne : 0, 1500 ou consigne manuelle<br/>Vitesse rapprochée de la consigne selon la rampe"] --> D
    D["3. Écriture des sorties<br/>CO 0 ← marche<br/>HR 0-2 ← réglages bornés<br/>IR 0 ← vitesse · IR 1 ← consigne suivie"] --> E
    E["Affichage dans la console"] --> A
```

*Diagramme réalisé avec l'aide d'une IA (Claude).*

### États de l'automate

```mermaid
stateDiagram-v2
    [*] --> Arret
    Arret --> Marche : CO 0 ← True
    Marche --> Arret : CO 0 ← False (décélération HR 2)
    Arret --> Urgence : CO 1 ← True
    Marche --> Urgence : CO 1 ← True (freinage 1500 tr/min/s, CO 0 remis à False)
    Urgence --> Arret : CO 1 ← False (réarmement)
    note right of Urgence
        Une demande de marche (CO 0 ← True)
        est annulée par l'automate
    end note
    state Marche {
        [*] --> Auto
        Auto --> Manuel : CO 2 ← True
        Manuel --> Auto : CO 2 ← False
        Auto : vise 1500 tr/min
        Manuel : vise la consigne HR 0
    }
```

*Diagramme réalisé avec l'aide d'une IA (Claude).*

## Le flux Node-RED

```
Modbus Read (coils)       ─┐
Modbus Read (réglages)    ─┼─► Calculs ─► IHM complète ─► Table d'écriture ─► Modbus Flex Write
Modbus Read (vitesse)     ─┘
```

- Les trois nœuds **Modbus Read** lisent l'automate (toutes les 0,2 s ou 0,5 s).
- **Calculs** rassemble les valeurs et calcule la phase, l'accélération et les compteurs.
- **IHM complète** affiche l'écran et renvoie les ordres de l'opérateur.
- **Table d'écriture** traduit chaque ordre en adresse Modbus, puis **Modbus Flex Write** l'envoie.

## L'IHM

Un seul écran, style néon, avec :

- le moteur animé : le ventilateur et l'accouplement tournent, le courant circule dans le câble et les ailettes s'allument ;
- un grand compte-tours avec aiguille et repère de consigne ;
- les boutons Marche, Arrêt, Auto/Manuel et le coup de poing d'arrêt d'urgence ;
- les curseurs de réglage (consigne, accélération, décélération) ;
- la courbe de vitesse sur 60 secondes et des compteurs.

Effets : une onde verte au démarrage et, en arrêt d'urgence, un flash rouge, un écran qui tremble et un bandeau de danger.

## Licence

Projet distribué sous licence **GNU GPL v3** (voir [LICENSE](LICENSE)) : chacun peut utiliser, modifier et redistribuer le code, à condition de le partager sous la même licence.
