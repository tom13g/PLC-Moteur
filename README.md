# Simulation d'automate en Modbus TCP — moteur asynchrone

Un automate simulé en Python pilote un moteur asynchrone. On le commande en **Modbus TCP**, soit au clavier avec un client Python, soit avec une IHM graphique dans Node-RED. Un script d'audit montre les faiblesses de sécurité du protocole.

![IHM du moteur en régime établi à 1500 tr/min](docs/captures/ihm_regime.jpg)

- **Auteur** : GERBAUD Tom
- **Formation** : BUT GEII 3ᵉ année
- **Module** : Python et cybersécurité pour l'industrie
- **Année** : 2026

> **Usage de l'IA** : une intelligence artificielle a été utilisée comme assistant, pour m'aider à concevoir et à bien comprendre les programmes et pour ajouter des effets spéciaux à l'IHM. Ce projet m'a aussi permis de progresser dans l'utilisation de l'IA, un outil qui n'est pas toujours simple à bien employer.
>
> Pour **Node-RED**, je me suis aidé de l'IA car j'avais du mal à comprendre son fonctionnement (les nœuds, les flux, la lecture et l'écriture Modbus, le Dashboard). J'ai rencontré des difficultés, mais en avançant étape par étape j'ai fini par comprendre comment le flux et l'IHM fonctionnent.

> ⚠ **Avertissement** : ce projet sert à apprendre. Les outils (en particulier `cli/modbus_audit.py`) ne doivent être utilisés que sur l'automate simulé du projet ou sur un équipement pour lequel on a une **autorisation écrite**. Accéder à un système informatique ou industriel sans droit, ou en modifier les données, est puni par les **articles 323-1 à 323-3 du Code pénal**.

## Architecture

```mermaid
flowchart LR
    subgraph PC["PC (127.0.0.1)"]
        PLC["Automate simulé<br/>plc/server.py<br/>Modbus TCP :502"]
        NR["Node-RED<br/>flux + IHM<br/>:1880"]
        CLI["Client clavier<br/>cli/client.py"]
        AUD["Script d'audit<br/>cli/modbus_audit.py"]
    end
    OP(("Opérateur<br/>navigateur")) -->|"http://127.0.0.1:1880/dashboard/moteur"| NR
    NR <-->|"lecture FC01-04<br/>écriture FC05-06"| PLC
    CLI <-->|Modbus TCP| PLC
    AUD -->|"identify, read,<br/>write, report"| PLC
```

*Diagramme réalisé avec l'aide d'une IA (Claude).*

## Ce que fait l'automate

- **Marche / Arrêt** du moteur.
- **Mode automatique** : le moteur monte à 1500 tr/min.
- **Mode manuel** : le moteur va à la consigne choisie (0 à 1500 tr/min).
- **Rampes** d'accélération (300 par défaut) et de décélération (150 par défaut), réglables de 50 à 3000 tr/min/s : c'est l'**inertie** du moteur.
- **Température** du moteur : elle monte avec les pertes (proportionnelles à la vitesse au carré) jusqu'à 70 °C à 1500 tr/min, avec une constante de temps de 20 s, puis redescend à 20 °C à l'arrêt.
- **Alarme température** : si la température atteint le seuil (80 °C par défaut), l'automate **coupe la marche**. L'alarme retombe 5 °C sous le seuil (hystérésis).
- **Arrêt d'urgence** : freinage rapide, et la marche est refusée tant qu'on n'a pas réarmé. Après le réarmement, il faut redemander la marche.
- **Valeurs hors plage ignorées** : si un client écrit une valeur interdite (par exemple une rampe de 5000), l'automate garde l'ancienne valeur.

Note : cet arrêt d'urgence est une simulation. Sur une vraie machine, il est câblé et ne passe pas par Modbus.

## Table Modbus (127.0.0.1, port 502, esclave 1)

| Type | Adresse | Rôle | Échelle |
|------|---------|------|---------|
| Coil | 0 | Marche / arrêt | — |
| Coil | 1 | Arrêt d'urgence (1 = enclenché) | — |
| Coil | 2 | Mode (0 = auto, 1 = manuel) | — |
| Discrete Input | 0 | Moteur en rotation | — |
| Discrete Input | 1 | Vitesse de consigne atteinte | — |
| Discrete Input | 2 | Alarme température | — |
| Holding Register | 0 | Consigne du mode manuel (tr/min) | ×1 |
| Holding Register | 1 | Rampe d'accélération (tr/min/s) | ×1 |
| Holding Register | 2 | Rampe de décélération (tr/min/s) | ×1 |
| Holding Register | 3 | Seuil d'alarme température (°C) | ÷10 |
| Input Register | 0 | Vitesse du moteur (tr/min) | ×1 |
| Input Register | 1 | Consigne suivie (tr/min) | ×1 |
| Input Register | 2 | Température du moteur (°C) | ÷10 |

Le détail (symboles, plages, valeurs par défaut, accès, codes fonction) est dans la [cartographie mémoire](docs/cartographie-memoire.md).

## Structure du projet

```
├── plc/
│   └── server.py               -> l'automate simulé (tout le programme est ici)
├── cli/
│   ├── client.py               -> client clavier pour piloter l'automate
│   └── modbus_audit.py         -> script d'audit cybersécurité
├── nodered/
│   ├── flows.json              -> flux Modbus (lecture / écriture) et IHM
│   ├── package.json            -> Node-RED et ses palettes, commande npm start
│   └── settings.js             -> réglages de Node-RED
├── docs/
│   ├── cartographie-memoire.md -> table d'échange Modbus complète
│   ├── analyse-risques.md      -> scénarios, trame Wireshark, contre-mesures
│   └── captures/               -> captures d'écran
├── tests/
│   └── test_plc.py             -> tests pytest de l'automate
├── pyproject.toml, uv.lock     -> dépendances Python
└── LICENSE                     -> licence GPL v3
```

## Installation

Prérequis : [uv](https://github.com/astral-sh/uv), Python 3.13 (installé par uv) et [Node.js](https://nodejs.org/) 20 ou plus.

```bash
uv sync              # Python, pymodbus, ruff et pytest
cd nodered
npm install          # Node-RED et ses palettes
```

`npm install` installe Node-RED et les deux palettes utilisées par le flux :

- `node-red-contrib-modbus` (lecture et écriture Modbus) ;
- `@flowfuse/node-red-dashboard` (Dashboard 2, pour l'IHM).

Avec un Node-RED déjà installé ailleurs, on peut ajouter ces deux palettes par le menu **☰ → Gérer la palette → Installer**.

## Lancement

**1. Lancer l'automate** (terminal 1) :

```bash
uv run plc/server.py                          # écoute sur 127.0.0.1:502
uv run plc/server.py --host 0.0.0.0 --port 5020   # autre adresse ou autre port
```

**2. Lancer Node-RED** (terminal 2) :

```bash
cd nodered
npm start
```

Puis ouvrir l'IHM : <http://127.0.0.1:1880/dashboard/moteur>. L'éditeur du flux est sur <http://127.0.0.1:1880/>.

Pour tout arrêter : **Ctrl+C** dans chaque terminal (l'automate s'arrête proprement).

### Importer le flux dans un autre Node-RED

1. Ouvrir l'éditeur, menu **☰ → Importer**.
2. Choisir le fichier `nodered/flows.json`, puis **Importer**.
3. Cliquer sur **Déployer**.

Si l'automate n'est pas sur la même machine, changer l'adresse dans le nœud de configuration **Automate simulé** (127.0.0.1:502 par défaut).

## Le client clavier

```bash
uv run cli/client.py
```

```
automate> marche
Ordre de marche envoye
automate> suivre 3
  300 tr/min |######
  450 tr/min |#########
...
automate> seuil 50
seuil = 50 C envoye
automate> etat
automate> quitter
```

Commandes : `marche`, `arret`, `urgence`, `rearmer`, `auto`, `manuel`, `consigne <valeur>`, `accel <valeur>`, `decel <valeur>`, `seuil <degres>`, `etat`, `suivre <secondes>`, `aide`, `quitter`.

## Le script d'audit

```bash
uv run cli/modbus_audit.py identify                 # zones mémoire accessibles sans authentification
uv run cli/modbus_audit.py read                     # lit toute la mémoire
uv run cli/modbus_audit.py read --watch 1           # relit toutes les secondes (Ctrl+C pour arrêter)
uv run cli/modbus_audit.py write coil 0 1           # écrit un coil (demande une confirmation)
uv run cli/modbus_audit.py write register 0 900 --yes   # écrit un registre sans confirmation
uv run cli/modbus_audit.py report                   # crée un rapport Markdown
```

Garde-fous :

- la cible par défaut est **127.0.0.1** ; toute autre adresse est refusée sauf si on l'ajoute avec `--allow <ip>` (à faire seulement avec une autorisation) ;
- chaque écriture demande une **confirmation** (sauf avec `--yes`) ;
- chaque action est notée dans un **journal horodaté** `audit_AAAAMMJJ_HHMMSS.log`.

Les résultats et les contre-mesures sont dans l'[analyse de risques](docs/analyse-risques.md).

## Tests et qualité

```bash
uv run pytest          # 19 tests : rampes, consignes, valeurs hors plage, modèle thermique, alarme, scénario Modbus complet
uv run ruff check .    # vérification du code
uv run ruff format .   # mise en forme du code
```

## Comment marche plc/server.py

Toutes les 0,2 s, l'automate fait un cycle, comme un vrai automate :

1. **Lecture** : il lit les coils et les réglages, et ignore les réglages hors plage.
2. **Calculs** : il vérifie les sécurités, choisit la vitesse à atteindre, fait monter ou descendre la vitesse selon la rampe et calcule la température.
3. **Écriture** : il écrit la vitesse, la consigne, la température et les voyants.

### Cycle de l'automate

```mermaid
flowchart TD
    A["Attente de 0,2 s<br/>(CYCLE)"] --> B
    B["1. Lecture des entrées<br/>Coils 0-2 → marche, urgence, manuel<br/>HR 0-3 → consigne, accélération, décélération, seuil<br/>reglage_valide() ignore les valeurs hors plage"] --> C
    C["2. Calculs<br/>Urgence ou alarme température → marche = False<br/>choisir_consigne() : 0, 1500 ou consigne manuelle<br/>rampe() : vitesse rapprochée de la consigne<br/>temperature_suivante() : échauffement / refroidissement"] --> D
    D["3. Écriture des sorties<br/>CO 0 ← marche · HR 0-3 ← réglages valides<br/>DI 0-2 ← rotation, vitesse atteinte, alarme<br/>IR 0-2 ← vitesse, consigne suivie, température ×10"] --> E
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
    Marche --> Alarme : température ≥ seuil HR 3 (CO 0 remis à False)
    Alarme --> Arret : température < seuil − 5 °C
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

![Le flux dans l'éditeur Node-RED](docs/captures/nodered_flux.png)

```
Modbus Read (coils)          ─┐
Modbus Read (discrete inputs)─┤
Modbus Read (réglages)       ─┼─► Calculs ─► IHM complète ─► Table d'écriture ─► Modbus Flex Write
Modbus Read (mesures)        ─┘
```

- Les quatre nœuds **Modbus Read** lisent l'automate (toutes les 0,2 s ou 0,5 s).
- **Calculs** rassemble les valeurs, fait la **conversion brut → physique** (température ÷10), calcule la phase, l'accélération, les compteurs et tient le **journal**.
- **IHM complète** affiche l'écran et renvoie les ordres de l'opérateur.
- **Table d'écriture** fait la **conversion physique → brut** (seuil ×10), traduit chaque ordre en adresse Modbus et le note pour la détection des commandes externes. **Modbus Flex Write** l'envoie.

## L'IHM

Un seul écran, style néon, avec :

- le moteur animé : le ventilateur et l'accouplement tournent, le courant circule dans le câble, la carcasse rougit quand elle chauffe ;
- les **voyants** des entrées TOR : en rotation, vitesse atteinte, alarme température ;
- la **température** du moteur avec le repère du seuil d'alarme ;
- un grand compte-tours avec aiguille et repère de consigne ;
- les boutons Marche, Arrêt, Auto/Manuel et le coup de poing d'arrêt d'urgence ;
- les curseurs de réglage (consigne, accélération, décélération, seuil d'alarme) ;
- la courbe de vitesse sur 60 secondes et des compteurs ;
- le **journal** des changements d'état, où chaque commande qui ne vient pas de l'IHM est marquée **EXTERNE**.

Effets : une onde verte au démarrage et, en arrêt d'urgence, un flash rouge, un écran qui tremble et un bandeau de danger.

### Démarrage en mode automatique

La phase passe à **ACCÉLÉRATION** (orange) et la vitesse monte vers 1500 tr/min avec la rampe d'accélération.

![Démarrage en mode automatique, phase d'accélération](docs/captures/ihm_acceleration.jpg)

### Mode manuel

Le moteur suit la consigne réglée avec le curseur (ici 600 tr/min).

![Mode manuel, le moteur suit la consigne de 600 tr/min](docs/captures/ihm_manuel.jpg)

### Arrêt d'urgence

L'écran passe en rouge, un bandeau de danger clignote, le moteur freine en 1 seconde et le bouton MARCHE est grisé. Le coup de poing est remplacé par le bouton **RÉARMER**.

![Arrêt d'urgence enclenché](docs/captures/ihm_urgence.jpg)

### Commande externe détectée

Un autre client Modbus (ici le script d'audit) a changé le mode et la consigne. L'IHM affiche un bandeau violet et le journal marque ces lignes **EXTERNE**.

![Commande externe détectée par l'IHM](docs/captures/ihm_externe.jpg)

### Alarme température

Le seuil a été baissé à 40 °C : quand le moteur l'atteint, l'automate coupe la marche, le voyant d'alarme clignote et le bouton MARCHE est grisé jusqu'au refroidissement.

![Alarme température, moteur arrêté par l'automate](docs/captures/ihm_alarme.jpg)

### Perte de liaison

Si l'automate ne répond plus depuis 2 secondes, l'IHM affiche **HORS LIGNE** et grise toutes les commandes. Elle repasse **EN LIGNE** toute seule quand l'automate redémarre, et le journal note la durée de la coupure.

![Liaison avec l'automate perdue](docs/captures/ihm_hors_ligne.jpg)

## Licence

Projet distribué sous licence **GNU GPL v3** (voir [LICENSE](LICENSE)) : chacun peut utiliser, modifier et redistribuer le code, à condition de le partager sous la même licence.
