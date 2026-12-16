# Cartographie mémoire Modbus de l'automate

Table d'échange Modbus de l'automate simulé (moteur asynchrone), programme [plc/server.py](../plc/server.py). Le fonctionnement de l'automate est décrit dans le [README](../README.md).

Serveur : **127.0.0.1, port 502** (modifiables avec `--host` et `--port`), **esclave n°1**. Adresses à partir de 0. **Toutes les variables Modbus du projet sont dans ce tableau unique.**

| Zone | Adr. | Notation hist. | Symbole (`server.py`) | Description | Type | Unité | Échelle | Plage | Défaut | Accès | Codes fonction | Topic Node-RED |
|------|------|----------------|-----------------------|-------------|------|-------|---------|-------|--------|-------|----------------|----------------|
| Coil | 0 | 00001 | `marche` | Marche / arrêt du moteur (`1` = marche). **Remis à 0 par l'automate en arrêt d'urgence ou en alarme température** | BOOL | — | — | 0 / 1 | 0 | R/W | 01, 05, 15 | `marche` |
| Coil | 1 | 00002 | `urgence` | Arrêt d'urgence (`1` = enclenché, `0` = réarmé) | BOOL | — | — | 0 / 1 | 0 | R/W | 01, 05, 15 | `urgence` |
| Coil | 2 | 00003 | `manuel` | Mode (`0` = automatique, `1` = manuel) | BOOL | — | — | 0 / 1 | 0 | R/W | 01, 05, 15 | `manuel` |
| Coil | 3 à 15 | 00004 à 00016 | — | Réservés, non utilisés | BOOL | — | — | 0 / 1 | 0 | R/W | 01, 05, 15 | — |
| Discrete Input | 0 | 10001 | `moteur_tourne` | Moteur en rotation (vitesse > 0) | BOOL | — | — | 0 / 1 | 0 | R | 02 | — |
| Discrete Input | 1 | 10002 | `vitesse_atteinte` | Vitesse de consigne atteinte (consigne > 0 et vitesse = consigne) | BOOL | — | — | 0 / 1 | 0 | R | 02 | — |
| Discrete Input | 2 | 10003 | `alarme` | Alarme température moteur (seuil HR 3, hystérésis 5 °C) | BOOL | — | — | 0 / 1 | 0 | R | 02 | — |
| Discrete Input | 3 à 15 | 10004 à 10016 | — | Réservées, non utilisées | BOOL | — | — | 0 | 0 | R | 02 | — |
| Holding Register | 0 | 40001 | `consigne_manuelle` | Consigne de vitesse du mode manuel | UINT16 | tr/min | ×1 | 0 à 1500 | 750 | R/W | 03, 06, 16 | `consigne` |
| Holding Register | 1 | 40002 | `acceleration` | Rampe d'accélération | UINT16 | tr/min/s | ×1 | 50 à 3000 | 300 | R/W | 03, 06, 16 | `rampe_montee` |
| Holding Register | 2 | 40003 | `deceleration` | Rampe de décélération (arrêt normal) | UINT16 | tr/min/s | ×1 | 50 à 3000 | 150 | R/W | 03, 06, 16 | `rampe_descente` |
| Holding Register | 3 | 40004 | `seuil_dixiemes` | Seuil d'alarme température | UINT16 | °C | ÷10 (800 = 80,0 °C) | 400 à 1200 | 800 | R/W | 03, 06, 16 | `seuil_temp` |
| Input Register | 0 | 30001 | `vitesse` | Vitesse de rotation mesurée | UINT16 | tr/min | ×1 | 0 à 1500 | 0 | R | 04 | — |
| Input Register | 1 | 30002 | `consigne` | Consigne de vitesse réellement suivie par l'automate | UINT16 | tr/min | ×1 | 0 à 1500 | 0 | R | 04 | — |
| Input Register | 2 | 30003 | `temperature` | Température du moteur | UINT16 | °C | ÷10 (653 = 65,3 °C) | 200 à 700 | 200 | R | 04 | — |

R = lecture seule, R/W = lecture et écriture.

## Notes

- **Coil 0 (marche)** : l'automate peut l'écrire lui-même. Si l'arrêt d'urgence est enclenché ou si l'alarme température est active, il le remet à 0 au cycle suivant. Une demande de marche pendant un défaut est donc annulée.
- **Valeurs hors plage ignorées** : un client peut écrire n'importe quelle valeur de 0 à 65 535 dans un holding register. Si elle sort de sa plage, l'automate **l'ignore, garde l'ancienne valeur** et la réécrit au cycle suivant, puis affiche `! HR x = ... hors plage : valeur ignoree` dans sa console. Exemple : écrire 5000 dans HR 1 laisse la rampe à 300.
- **Échelle ÷10** : un registre Modbus ne contient que des entiers. Les températures sont donc stockées en dixièmes de degré. La conversion brut → physique est faite dans Node-RED (nœud « Calculs ») et dans les scripts Python.
- **Modèle thermique** : la température tend vers `20 + 50 × (vitesse / 1500)²` °C avec une constante de temps de 20 s (premier ordre). À 1500 tr/min elle se stabilise à 70 °C. Pour déclencher l'alarme en démonstration, il faut baisser le seuil sous 70 °C (par exemple 50 °C).
- **Consigne suivie (IR 1) ≠ consigne manuelle (HR 0)** : la consigne suivie est la vitesse que l'automate vise réellement. Elle dépend du mode, de la commande de marche et des défauts.
- **Topic Node-RED** : nom de l'ordre envoyé par un bouton ou un curseur de l'IHM. La fonction « Table d'écriture » le traduit en écriture Modbus (code 05 pour un coil, code 06 pour un holding register) à l'adresse indiquée.
