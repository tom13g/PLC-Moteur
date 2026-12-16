# =====================================================================
#  Simulation d'un automate qui pilote un moteur asynchrone
#  Communication : Modbus TCP (port 502, esclave 1)
#
#  Lancement :  uv run plc/server.py
#               uv run plc/server.py --host 0.0.0.0 --port 5020
#
#  Usage de l'IA : une intelligence artificielle a ete utilisee comme
#  assistant, pour m'aider a concevoir et a bien comprendre ce programme
#  et pour ajouter des effets speciaux a l'IHM. Ce travail m'a aussi fait
#  progresser dans l'utilisation de l'IA, qui n'est pas toujours simple a
#  bien employer.
# =====================================================================
#
#  TABLE MODBUS (detail complet : docs/cartographie-memoire.md)
#  ------------
#  Coil 0              : marche / arret du moteur
#  Coil 1              : arret d'urgence (1 = enclenche, 0 = rearme)
#  Coil 2              : mode (0 = automatique, 1 = manuel)
#  Discrete Input 0    : moteur en rotation
#  Discrete Input 1    : vitesse de consigne atteinte
#  Discrete Input 2    : alarme temperature moteur
#  Holding Register 0  : consigne de vitesse en mode manuel (tr/min)
#  Holding Register 1  : rampe d'acceleration (tr/min par seconde)
#  Holding Register 2  : rampe de deceleration (tr/min par seconde)
#  Holding Register 3  : seuil d'alarme temperature (dixiemes de degre)
#  Input Register 0    : vitesse mesuree du moteur (tr/min)
#  Input Register 1    : consigne suivie par l'automate (tr/min)
#  Input Register 2    : temperature du moteur (dixiemes de degre)
# =====================================================================

import argparse
import asyncio

from pymodbus.server import ModbusTcpServer
from pymodbus.simulator import DataType, SimData, SimDevice

# ---------------- Reglages generaux ----------------
ESCLAVE = 1
CYCLE = 0.2  # temps entre deux calculs = temps de cycle (secondes)

VITESSE_MAX = 1500  # vitesse nominale du moteur (tr/min)
FREINAGE_URGENCE = 1500  # freinage en arret d'urgence (tr/min par seconde)

# Modele thermique du moteur
TEMP_AMBIANTE = 20.0  # temperature de la piece (degres C)
ECHAUFFEMENT_MAX = 50.0  # echauffement a 1500 tr/min (degres C)
CONSTANTE_THERMIQUE = 20.0  # le moteur met environ 20 s a chauffer (secondes)
HYSTERESIS = 5.0  # l'alarme retombe 5 degres sous le seuil

# Plages autorisees pour les holding registers : adresse -> (mini, maxi)
# Une valeur ecrite hors de sa plage est IGNOREE (on garde l'ancienne)
PLAGES = {
    0: (0, VITESSE_MAX),  # consigne manuelle (tr/min)
    1: (50, 3000),  # rampe d'acceleration (tr/min/s)
    2: (50, 3000),  # rampe de deceleration (tr/min/s)
    3: (400, 1200),  # seuil alarme temperature : 40,0 a 120,0 degres
}
REGLAGES_DEPART = [750, 300, 150, 800]  # seuil de depart : 80,0 degres

# Codes Modbus pour dire quelle zone memoire on lit / ecrit
COILS = 1
DISCRETE_INPUTS = 2
HOLDING_REGISTERS = 3
INPUT_REGISTERS = 4


# ---------------- Fonctions de calcul (testees dans tests/test_plc.py) ----------------
def reglage_valide(nouvelle, ancienne, adresse):
    """Renvoie la nouvelle valeur si elle est dans sa plage, sinon l'ancienne."""
    mini, maxi = PLAGES[adresse]
    if mini <= nouvelle <= maxi:
        return nouvelle
    return ancienne


def choisir_consigne(marche, manuel, consigne_manuelle):
    """Vitesse que le moteur doit atteindre."""
    if not marche:
        return 0
    if manuel:
        return consigne_manuelle
    return VITESSE_MAX


def rampe(vitesse, consigne, acceleration, deceleration, urgence):
    """Fait avancer la vitesse d'un cycle vers la consigne (inertie du moteur)."""
    if vitesse < consigne:
        vitesse = vitesse + acceleration * CYCLE
        if vitesse > consigne:
            vitesse = consigne
    elif vitesse > consigne:
        if urgence:
            vitesse = vitesse - FREINAGE_URGENCE * CYCLE
        else:
            vitesse = vitesse - deceleration * CYCLE
        if vitesse < consigne:
            vitesse = consigne
    return vitesse


def temperature_suivante(temperature, vitesse):
    """Le moteur chauffe avec ses pertes (proportionnelles a la vitesse au carre)
    et refroidit vers la temperature ambiante (modele du premier ordre)."""
    temp_finale = TEMP_AMBIANTE + ECHAUFFEMENT_MAX * (vitesse / VITESSE_MAX) ** 2
    return temperature + (temp_finale - temperature) * CYCLE / CONSTANTE_THERMIQUE


def alarme_temperature(temperature, seuil, alarme):
    """Alarme avec hysteresis : s'allume au seuil, s'eteint 5 degres en dessous."""
    if temperature >= seuil:
        return True
    if temperature < seuil - HYSTERESIS:
        return False
    return alarme  # entre les deux : on ne change rien


# ---------------- Memoire de l'automate ----------------
def creer_memoire():
    return SimDevice(
        id=ESCLAVE,
        simdata=(
            [SimData(0, count=16, values=False, datatype=DataType.BITS)],  # coils
            [SimData(0, count=16, values=False, datatype=DataType.BITS)],  # discrete inputs
            [SimData(0, values=REGLAGES_DEPART, datatype=DataType.UINT16)],  # holding registers
            [SimData(0, values=[0, 0, 200], datatype=DataType.UINT16)],  # input registers
        ),
    )


# ---------------- Programme de l'automate (cycle) ----------------
async def automate(serveur):
    vitesse = 0.0  # vitesse actuelle du moteur (tr/min)
    temperature = TEMP_AMBIANTE  # temperature actuelle du moteur (degres)
    alarme = False
    reglages = list(REGLAGES_DEPART)  # dernieres valeurs valides des holding registers

    while True:
        await asyncio.sleep(CYCLE)

        # ===== 1. LECTURE des entrees =====
        coils = await serveur.async_getValues(ESCLAVE, COILS, 0, 3)
        marche = coils[0]
        urgence = coils[1]
        manuel = coils[2]

        registres = await serveur.async_getValues(ESCLAVE, HOLDING_REGISTERS, 0, 4)
        for adresse in range(4):
            valeur = reglage_valide(registres[adresse], reglages[adresse], adresse)
            if valeur != registres[adresse]:
                print(f"  ! HR {adresse} = {registres[adresse]} hors plage : valeur ignoree")
            reglages[adresse] = valeur
        consigne_manuelle, acceleration, deceleration, seuil_dixiemes = reglages
        seuil = seuil_dixiemes / 10

        # ===== 2. CALCULS =====
        # Securites : l'arret d'urgence et l'alarme temperature coupent la marche
        alarme = alarme_temperature(temperature, seuil, alarme)
        if urgence or alarme:
            marche = False

        consigne = choisir_consigne(marche, manuel, consigne_manuelle)
        vitesse = rampe(vitesse, consigne, acceleration, deceleration, urgence)
        temperature = temperature_suivante(temperature, vitesse)

        moteur_tourne = vitesse > 0
        vitesse_atteinte = consigne > 0 and vitesse == consigne

        # ===== 3. ECRITURE des sorties =====
        await serveur.async_setValues(ESCLAVE, COILS, 0, [marche])
        await serveur.async_setValues(ESCLAVE, HOLDING_REGISTERS, 0, reglages)
        await serveur.async_setValues(
            ESCLAVE, DISCRETE_INPUTS, 0, [moteur_tourne, vitesse_atteinte, alarme]
        )
        await serveur.async_setValues(
            ESCLAVE, INPUT_REGISTERS, 0, [round(vitesse), consigne, round(temperature * 10)]
        )

        # Affichage dans la console
        if urgence:
            etat = "URGENCE"
        elif alarme:
            etat = "ALARME"
        elif marche:
            etat = "MARCHE"
        else:
            etat = "ARRET"
        mode = "MANUEL" if manuel else "AUTO"
        print(
            f"{etat:8} | {mode:6} | consigne {consigne:5} | vitesse {vitesse:7.1f} tr/min"
            f" | {temperature:5.1f} C"
        )


# ---------------- Demarrage ----------------
async def main(host, port):
    serveur = ModbusTcpServer(creer_memoire(), address=(host, port))
    print(f"Automate demarre sur {host}:{port} (Ctrl+C pour arreter)")
    tache = asyncio.create_task(automate(serveur))
    try:
        await serveur.serve_forever()
    finally:
        tache.cancel()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Automate simule (moteur asynchrone)")
    parser.add_argument("--host", default="127.0.0.1", help="adresse d'ecoute (127.0.0.1)")
    parser.add_argument("--port", type=int, default=502, help="port Modbus TCP (502)")
    args = parser.parse_args()
    try:
        asyncio.run(main(args.host, args.port))
    except KeyboardInterrupt:
        print("Automate arrete proprement.")
