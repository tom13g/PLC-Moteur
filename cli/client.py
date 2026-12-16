# =====================================================================
#  Client en ligne de commande pour piloter l'automate simule
#  (lancer plc/server.py avant, dans un autre terminal)
#
#  On tape une commande au clavier, par exemple :
#      marche            -> demarre le moteur
#      consigne 900      -> regle la consigne du mode manuel a 900 tr/min
#      etat              -> affiche l'etat de l'automate
#      aide              -> liste toutes les commandes
#
#  Usage de l'IA : une intelligence artificielle a ete utilisee comme
#  assistant, pour m'aider a concevoir et a bien comprendre ce programme
#  et pour ajouter des effets speciaux a l'IHM. Ce travail m'a aussi fait
#  progresser dans l'utilisation de l'IA, qui n'est pas toujours simple a
#  bien employer.
# =====================================================================

import time

from pymodbus.client import ModbusTcpClient

# ---------------- Connexion ----------------
ADRESSE_IP = "127.0.0.1"
PORT = 502
ESCLAVE = 1

# ---------------- Table Modbus (voir docs/cartographie-memoire.md) ----------------
# Coils (lecture / ecriture)
COIL_MARCHE = 0
COIL_URGENCE = 1
COIL_MANUEL = 2
# Holding registers (lecture / ecriture) : nom de la commande -> adresse
REGLAGES = {
    "consigne": 0,  # consigne du mode manuel (tr/min)
    "accel": 1,  # rampe d'acceleration (tr/min/s)
    "decel": 2,  # rampe de deceleration (tr/min/s)
}
HR_SEUIL = 3  # seuil d'alarme temperature, en dixiemes de degre
# Discrete inputs (lecture seule)
DI_TOURNE = 0
DI_ATTEINTE = 1
DI_ALARME = 2
# Input registers (lecture seule)
IR_VITESSE = 0
IR_CONSIGNE = 1
IR_TEMPERATURE = 2  # dixiemes de degre

AIDE = """
Commandes disponibles :
  marche              demarrer le moteur
  arret               arreter le moteur
  urgence             enclencher l'arret d'urgence
  rearmer             rearmer l'arret d'urgence
  auto                passer en mode automatique (1500 tr/min)
  manuel              passer en mode manuel (consigne reglable)
  consigne <valeur>   consigne du mode manuel, 0 a 1500 tr/min
  accel <valeur>      rampe d'acceleration, 50 a 3000 tr/min/s
  decel <valeur>      rampe de deceleration, 50 a 3000 tr/min/s
  seuil <degres>      seuil d'alarme temperature, 40 a 120 degres
  etat                afficher l'etat de l'automate
  suivre <secondes>   afficher la vitesse en direct pendant x secondes
  aide                afficher cette aide
  quitter             fermer le programme
"""


def afficher_etat(client):
    """Lit toute la memoire de l'automate et l'affiche."""
    coils = client.read_coils(0, count=3, device_id=ESCLAVE)
    entrees = client.read_discrete_inputs(0, count=3, device_id=ESCLAVE)
    reglages = client.read_holding_registers(0, count=4, device_id=ESCLAVE)
    mesures = client.read_input_registers(0, count=3, device_id=ESCLAVE)
    if coils.isError() or entrees.isError() or reglages.isError() or mesures.isError():
        print("Erreur de lecture Modbus")
        return

    marche = coils.bits[COIL_MARCHE]
    urgence = coils.bits[COIL_URGENCE]
    manuel = coils.bits[COIL_MANUEL]

    print("------------------------------------------")
    print(f" Moteur          : {'EN MARCHE' if marche else 'ARRETE'}")
    print(f" Arret d'urgence : {'ENCLENCHE' if urgence else 'rearme'}")
    print(f" Mode            : {'MANUEL' if manuel else 'AUTOMATIQUE'}")
    print(f" Vitesse         : {mesures.registers[IR_VITESSE]} tr/min")
    print(f" Consigne suivie : {mesures.registers[IR_CONSIGNE]} tr/min")
    # conversion brut -> physique : dixiemes de degre -> degres
    print(f" Temperature     : {mesures.registers[IR_TEMPERATURE] / 10} C")
    print(f" Seuil d'alarme  : {reglages.registers[HR_SEUIL] / 10} C")
    print(f" Voyant rotation : {'ALLUME' if entrees.bits[DI_TOURNE] else 'eteint'}")
    print(f" Vitesse atteinte: {'ALLUME' if entrees.bits[DI_ATTEINTE] else 'eteint'}")
    print(f" Alarme temp.    : {'ALARME' if entrees.bits[DI_ALARME] else 'normale'}")
    print(f" Consigne manu.  : {reglages.registers[REGLAGES['consigne']]} tr/min")
    print(f" Acceleration    : {reglages.registers[REGLAGES['accel']]} tr/min/s")
    print(f" Deceleration    : {reglages.registers[REGLAGES['decel']]} tr/min/s")
    print("------------------------------------------")


def suivre_vitesse(client, duree):
    """Affiche la vitesse toutes les 0,5 s pendant 'duree' secondes."""
    for _ in range(int(duree * 2)):
        mesures = client.read_input_registers(0, count=2, device_id=ESCLAVE)
        if mesures.isError():
            print("Erreur de lecture Modbus")
            return
        vitesse = mesures.registers[IR_VITESSE]
        barre = "#" * (vitesse // 50)  # petite barre : 1 # = 50 tr/min
        print(f"{vitesse:5} tr/min |{barre}")
        time.sleep(0.5)


def main():
    client = ModbusTcpClient(ADRESSE_IP, port=PORT)
    if not client.connect():
        print(f"Connexion impossible a {ADRESSE_IP}:{PORT} : plc/server.py est-il lance ?")
        return

    print(f"Connecte a l'automate {ADRESSE_IP}:{PORT}")
    print(AIDE)

    while True:
        mots = input("automate> ").strip().lower().split()
        if not mots:
            continue
        commande = mots[0]

        if commande == "quitter":
            break
        elif commande == "aide":
            print(AIDE)
        elif commande == "etat":
            afficher_etat(client)
        elif commande == "marche":
            urgence = client.read_coils(COIL_URGENCE, count=1, device_id=ESCLAVE)
            if not urgence.isError() and urgence.bits[0]:
                print("Refuse : arret d'urgence enclenche, tape 'rearmer' d'abord")
                continue
            client.write_coil(COIL_MARCHE, True, device_id=ESCLAVE)
            print("Ordre de marche envoye")
        elif commande == "arret":
            client.write_coil(COIL_MARCHE, False, device_id=ESCLAVE)
            print("Ordre d'arret envoye")
        elif commande == "urgence":
            client.write_coil(COIL_URGENCE, True, device_id=ESCLAVE)
            print("ARRET D'URGENCE enclenche")
        elif commande == "rearmer":
            client.write_coil(COIL_URGENCE, False, device_id=ESCLAVE)
            print("Arret d'urgence rearme (redemander la marche pour repartir)")
        elif commande == "auto":
            client.write_coil(COIL_MANUEL, False, device_id=ESCLAVE)
            print("Mode automatique")
        elif commande == "manuel":
            client.write_coil(COIL_MANUEL, True, device_id=ESCLAVE)
            print("Mode manuel")
        elif commande in REGLAGES or commande in ("suivre", "seuil"):
            # Ces commandes ont besoin d'un nombre apres le mot
            if len(mots) != 2 or not mots[1].isdigit():
                print(f"Il faut un nombre entier, exemple : {commande} 500")
                continue
            valeur = int(mots[1])
            if valeur > 65535:  # un registre Modbus tient sur 16 bits
                print("Valeur trop grande (maximum 65535)")
                continue
            if commande == "suivre":
                suivre_vitesse(client, valeur)
            elif commande == "seuil":
                if not 40 <= valeur <= 120:
                    print("Seuil refuse : il doit etre entre 40 et 120 degres")
                    continue
                # conversion physique -> brut : degres -> dixiemes de degre
                client.write_register(HR_SEUIL, valeur * 10, device_id=ESCLAVE)
                print(f"seuil = {valeur} C envoye")
            else:
                client.write_register(REGLAGES[commande], valeur, device_id=ESCLAVE)
                print(f"{commande} = {valeur} envoye (ignore par l'automate si hors plage)")
        else:
            print("Commande inconnue, tape 'aide'")

    client.close()
    print("Au revoir")


if __name__ == "__main__":
    main()
