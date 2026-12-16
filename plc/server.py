# =====================================================================
#  Simulation d'un automate qui pilote un moteur asynchrone
#  Communication : Modbus TCP (port 502, esclave 1)
# =====================================================================
#
#  TABLE MODBUS
#  ------------
#  Coil 0             : marche / arret du moteur
#  Coil 1             : arret d'urgence (1 = enclenche, 0 = rearme)
#  Coil 2             : mode (0 = automatique, 1 = manuel)
#  Holding Register 0 : consigne de vitesse en mode manuel (tr/min)
#  Holding Register 1 : rampe d'acceleration (tr/min par seconde)
#  Holding Register 2 : rampe de deceleration (tr/min par seconde)
#  Input Register 0   : vitesse mesuree du moteur (tr/min)
#  Input Register 1   : consigne suivie par l'automate (tr/min)
# =====================================================================

import asyncio

from pymodbus.server import ModbusTcpServer
from pymodbus.simulator import DataType, SimData, SimDevice

# ---------------- Reglages generaux ----------------
PORT = 502
ESCLAVE = 1
CYCLE = 0.2  # temps entre deux calculs (secondes)

VITESSE_MAX = 1500  # vitesse nominale du moteur (tr/min)
FREINAGE_URGENCE = 1500  # freinage en arret d'urgence (tr/min par seconde)
RAMPE_MIN = 50
RAMPE_MAX = 3000

# Codes Modbus pour dire quelle zone memoire on lit / ecrit
COILS = 1
HOLDING_REGISTERS = 3
INPUT_REGISTERS = 4


# ---------------- Memoire de l'automate ----------------
# Valeurs de depart : consigne 750, acceleration 300, deceleration 150
memoire = SimDevice(
    id=ESCLAVE,
    simdata=(
        [SimData(0, count=16, values=False, datatype=DataType.BITS)],  # coils
        [SimData(0, count=16, values=False, datatype=DataType.BITS)],  # entrees (inutilisees)
        [SimData(0, values=[750, 300, 150], datatype=DataType.UINT16)],  # holding registers
        [SimData(0, count=2, values=0, datatype=DataType.UINT16)],  # input registers
    ),
)


def limiter(valeur, mini, maxi):
    """Garde une valeur entre mini et maxi."""
    if valeur < mini:
        return mini
    if valeur > maxi:
        return maxi
    return valeur


# ---------------- Programme de l'automate ----------------
async def automate(serveur):
    vitesse = 0.0  # vitesse actuelle du moteur

    while True:
        await asyncio.sleep(CYCLE)

        # ===== 1. LECTURE des entrees =====
        coils = await serveur.async_getValues(ESCLAVE, COILS, 0, 3)
        marche = coils[0]
        urgence = coils[1]
        manuel = coils[2]

        registres = await serveur.async_getValues(ESCLAVE, HOLDING_REGISTERS, 0, 3)
        consigne_manuelle = limiter(registres[0], 0, VITESSE_MAX)
        acceleration = limiter(registres[1], RAMPE_MIN, RAMPE_MAX)
        deceleration = limiter(registres[2], RAMPE_MIN, RAMPE_MAX)

        # ===== 2. CALCULS =====
        # L'arret d'urgence coupe la commande de marche
        if urgence:
            marche = False

        # Vitesse visee
        if not marche:
            consigne = 0
        elif manuel:
            consigne = consigne_manuelle
        else:
            consigne = VITESSE_MAX

        # Le moteur accelere ou ralentit doucement vers la consigne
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

        # ===== 3. ECRITURE des sorties =====
        await serveur.async_setValues(ESCLAVE, COILS, 0, [marche])
        await serveur.async_setValues(
            ESCLAVE, HOLDING_REGISTERS, 0, [consigne_manuelle, acceleration, deceleration]
        )
        await serveur.async_setValues(ESCLAVE, INPUT_REGISTERS, 0, [round(vitesse), consigne])

        # Affichage dans la console
        if urgence:
            etat = "URGENCE"
        elif marche:
            etat = "MARCHE"
        else:
            etat = "ARRET"
        mode = "MANUEL" if manuel else "AUTO"
        print(f"{etat:8} | {mode:6} | consigne {consigne:5} | vitesse {vitesse:7.1f} tr/min")


# ---------------- Demarrage ----------------
async def main():
    serveur = ModbusTcpServer(memoire, address=("0.0.0.0", PORT))
    print(f"Automate demarre sur le port {PORT} (Ctrl+C pour arreter)")
    asyncio.create_task(automate(serveur))
    await serveur.serve_forever()


try:
    asyncio.run(main())
except KeyboardInterrupt:
    print("Automate arrete.")
