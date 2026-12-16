# Analyse de risques — automate moteur en Modbus TCP

> ⚠ Les essais décrits ici ont été faits **uniquement sur l'automate simulé du projet**, sur la machine locale (127.0.0.1). Accéder à un système industriel ou le modifier sans autorisation est un délit (Code pénal, articles 323-1 à 323-3).

## 1. Ce qu'on protège

| Bien | Où | Pourquoi c'est important |
|------|-----|--------------------------|
| Commande du moteur (marche, mode) | Coils 0 et 2 | Un démarrage intempestif peut blesser un opérateur |
| Arrêt d'urgence | Coil 1 | Fonction de sécurité des personnes |
| Consignes et rampes | Holding registers 0 à 2 | Une rampe trop raide abîme la mécanique |
| Seuil d'alarme température | Holding register 3 | Un seuil trop haut laisse le moteur surchauffer |
| Mesures (vitesse, température) | Input registers, discrete inputs | L'opérateur prend ses décisions avec |

La cartographie complète est dans [cartographie-memoire.md](cartographie-memoire.md).

## 2. Faiblesses de Modbus TCP

- **Pas d'authentification** : n'importe quel client qui atteint le port 502 peut lire et écrire.
- **Pas de chiffrement** : les trames circulent en clair, on lit les valeurs dans Wireshark.
- **Pas d'intégrité** : rien n'empêche de modifier ou de rejouer une trame.
- **Pas de journal côté automate** : l'automate ne sait pas qui lui a écrit.

Démonstration avec le script d'audit du projet :

```bash
uv run cli/modbus_audit.py identify      # les 4 zones sont accessibles sans mot de passe
uv run cli/modbus_audit.py read          # toute la mémoire est lisible
uv run cli/modbus_audit.py write coil 0 1 --yes   # le moteur démarre depuis un autre poste
```

## 3. Scénarios de menace

Gravité et vraisemblance notées de 1 (faible) à 4 (très forte). Risque = gravité × vraisemblance.

| # | Scénario | Conséquence | Gravité | Vraisemblance | Risque |
|---|----------|-------------|---------|---------------|--------|
| S1 | Un poste du réseau écrit Coil 0 = 1 | Démarrage du moteur sans ordre de l'opérateur | 4 | 3 | **12** |
| S2 | Écriture Coil 1 = 0 pendant une intervention | L'arrêt d'urgence est réarmé à distance | 4 | 2 | **8** |
| S3 | Écriture HR 3 = 1200 (120 °C) | L'alarme température ne se déclenche plus | 3 | 3 | **9** |
| S4 | Écriture d'une valeur aberrante (HR 1 = 65 535) | Rampe impossible, casse mécanique | 3 | 3 | **9** |
| S5 | Écoute du réseau (Wireshark) | Fuite d'informations sur le procédé | 2 | 4 | **8** |
| S6 | Inondation de requêtes sur le port 502 | IHM « HORS LIGNE », perte de supervision | 3 | 2 | **6** |
| S7 | Rejeu d'une trame capturée | Même effet que S1 ou S3 | 4 | 2 | **8** |

## 4. Capture Wireshark d'une trame d'écriture

Procédure :

1. Installer Wireshark **avec Npcap** et cocher « Support loopback traffic » (pour voir 127.0.0.1).
2. Lancer la capture sur l'interface **Adapter for loopback traffic capture**.
3. Filtre d'affichage : `modbus` (ou `tcp.port == 502`).
4. Dans l'IHM, cliquer sur **MARCHE** (ou lancer `uv run cli/modbus_audit.py write coil 0 1 --yes`).
5. Repérer la trame *Write Single Coil* et déplier l'en-tête Modbus/TCP.

Exemple de trame **Write Single Coil** (code 05) : mise en marche du moteur.

```
00 01 | 00 00 | 00 06 | 01 | 05 | 00 00 | FF 00
  |       |       |     |    |     |       └─ valeur : FF00 = ON (0000 = OFF)
  |       |       |     |    |     └─ adresse du coil : 0 (marche)
  |       |       |     |    └─ code fonction 05 : écrire un coil
  |       |       |     └─ unit id : esclave 1
  |       |       └─ longueur : 6 octets après ce champ
  |       └─ identifiant de protocole : 0 = Modbus
  └─ identifiant de transaction
```

Exemple de trame **Write Single Register** (code 06) : consigne manuelle à 900 tr/min.

```
00 02 00 00 00 06 01 | 06 | 00 00 | 03 84      (0x0384 = 900)
```

On voit que **tout est lisible** : l'adresse, la valeur, et aucun champ ne prouve qui a envoyé la trame.

**À faire :** enregistrer la capture d'écran Wireshark sous `docs/captures/wireshark_ecriture.png`, puis ajouter ici la ligne :
`![Capture Wireshark d'une écriture Modbus](captures/wireshark_ecriture.png)`

## 5. Contre-mesures

| Contre-mesure | Contre | Détail |
|---------------|--------|--------|
| **Segmentation IEC 62443** (zones et conduits) | S1 à S7 | L'automate est placé dans une zone « contrôle » séparée du réseau bureautique. Un seul conduit, surveillé, va vers la supervision. |
| **Pare-feu industriel avec filtrage des codes fonction** | S1 à S4, S7 | Seul le poste IHM a le droit d'utiliser les codes 05, 06, 15 et 16. Les autres postes sont limités à la lecture (01 à 04). |
| **Liste blanche d'adresses IP** | S1 à S4, S6 | Seules les adresses connues peuvent ouvrir une connexion sur le port 502. |
| **Modbus/TCP Security** (TLS, port 802) | S5, S7 | Chiffrement et authentification par certificats X.509, avec des rôles (lecture seule, opérateur…). |
| **Sonde de détection (IDS)** | S1 à S7 | Suricata ou Snort avec des règles Modbus : alerte sur une écriture qui ne vient pas de l'IHM, ou sur un débit anormal. |
| **Bornage dans l'automate** | S3, S4 | Les valeurs hors plage sont refusées par le programme de l'automate lui-même. |
| **Sécurités câblées** | S1, S2 | L'arrêt d'urgence réel doit être câblé (catégorie de sécurité), jamais commandé seulement par le réseau. |

## 6. Ce qui est déjà fait dans le projet

| Mesure | Où | Effet |
|--------|-----|-------|
| Valeurs hors plage **ignorées** | `plc/server.py`, fonction `reglage_valide` | S4 et S3 limités : un seuil > 120 °C ou une rampe de 65 535 sont refusés, l'ancienne valeur est gardée. |
| Alarme température qui **coupe la marche** | `plc/server.py`, fonction `alarme_temperature` | Même avec une consigne forcée, le moteur s'arrête s'il chauffe trop. |
| Arrêt d'urgence prioritaire | `plc/server.py` | Une demande de marche pendant l'arrêt d'urgence est annulée au cycle suivant. |
| Écoute sur **127.0.0.1** par défaut | `plc/server.py --host` | L'automate n'est pas joignable depuis le réseau sans le demander exprès. |
| **Détection des commandes externes** | Node-RED, nœuds « Calculs » et « Table d'écriture » | L'IHM affiche un bandeau et marque « EXTERNE » dans le journal tout changement qu'elle n'a pas demandé (scénarios S1, S2, S3, S7). |
| Détection de **perte de liaison** | IHM (« HORS LIGNE »), journal « Liaison rétablie » | Scénario S6 visible par l'opérateur. |
| Garde-fous du script d'audit | `cli/modbus_audit.py` | Cible 127.0.0.1 par défaut, liste blanche `--allow`, confirmation avant écriture, journal horodaté. |

## 7. Risques qui restent

- La détection des commandes externes **prévient** l'opérateur mais **n'empêche pas** l'écriture : il faut un pare-feu ou Modbus/TCP Security pour bloquer.
- Une écriture dans la plage autorisée (par exemple seuil = 120 °C) reste acceptée par l'automate.
- Le flux entre Node-RED et l'automate reste en clair.
