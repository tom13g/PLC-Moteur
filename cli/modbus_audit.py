# =====================================================================
#  Script d'audit Modbus TCP (BUT GEII - Python et cybersecurite)
#
#  A utiliser UNIQUEMENT sur son propre automate simule ou sur un
#  equipement pour lequel on a une autorisation ecrite.
#  (Code penal, articles 323-1 a 323-3)
#
#  Exemples :
#    uv run cli/modbus_audit.py identify
#    uv run cli/modbus_audit.py read --watch 1
#    uv run cli/modbus_audit.py write coil 0 1
#    uv run cli/modbus_audit.py write register 0 900 --yes
#    uv run cli/modbus_audit.py report
#    uv run cli/modbus_audit.py --host 192.168.1.20 --allow 192.168.1.20 identify
# =====================================================================

import argparse
import sys
import time
from datetime import datetime

from pymodbus.client import ModbusTcpClient

# Adresses autorisees par defaut : seulement la machine locale
LISTE_BLANCHE = ["127.0.0.1", "localhost"]

# Noms des variables (voir docs/cartographie-memoire.md)
COILS = ["marche", "urgence", "manuel"]
ENTREES = ["moteur_tourne", "vitesse_atteinte", "alarme_temperature"]
HOLDING = [
    "consigne_manuelle (tr/min)",
    "acceleration (tr/min/s)",
    "deceleration (tr/min/s)",
    "seuil_alarme (x0,1 C)",
]
INPUTS = ["vitesse (tr/min)", "consigne_suivie (tr/min)", "temperature (x0,1 C)"]

# Fichier journal horodate (une ligne par action)
JOURNAL = "audit_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".log"


def journaliser(texte):
    """Ecrit une ligne horodatee dans le fichier journal et a l'ecran."""
    ligne = datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " | " + texte
    print(ligne)
    with open(JOURNAL, "a", encoding="utf-8") as f:
        f.write(ligne + "\n")


def lire_tout(client, esclave):
    """Lit les 4 zones memoire. Renvoie un dictionnaire, ou None si erreur."""
    co = client.read_coils(0, count=len(COILS), device_id=esclave)
    di = client.read_discrete_inputs(0, count=len(ENTREES), device_id=esclave)
    hr = client.read_holding_registers(0, count=len(HOLDING), device_id=esclave)
    ir = client.read_input_registers(0, count=len(INPUTS), device_id=esclave)
    if co.isError() or di.isError() or hr.isError() or ir.isError():
        return None
    return {
        "Coils": dict(zip(COILS, co.bits)),
        "Discrete inputs": dict(zip(ENTREES, di.bits)),
        "Holding registers": dict(zip(HOLDING, hr.registers)),
        "Input registers": dict(zip(INPUTS, ir.registers)),
    }


# ---------------- Les 4 commandes ----------------
def identify(client, args):
    """Verifie que l'equipement repond et quelles zones sont lisibles."""
    journaliser(f"IDENTIFY {args.host}:{args.port} esclave {args.unit}")
    essais = [
        ("Coils (FC01)", lambda: client.read_coils(0, count=1, device_id=args.unit)),
        (
            "Discrete inputs (FC02)",
            lambda: client.read_discrete_inputs(0, count=1, device_id=args.unit),
        ),
        (
            "Holding registers (FC03)",
            lambda: client.read_holding_registers(0, count=1, device_id=args.unit),
        ),
        (
            "Input registers (FC04)",
            lambda: client.read_input_registers(0, count=1, device_id=args.unit),
        ),
    ]
    for nom, lecture in essais:
        reponse = lecture()
        journaliser(f"  {nom:26} : {'accessible' if not reponse.isError() else 'refuse'}")
    journaliser("  Authentification demandee : AUCUNE (Modbus TCP n'en prevoit pas)")


def read(client, args):
    """Affiche toute la memoire, une fois ou en boucle (--watch)."""
    journaliser(f"READ {args.host}:{args.port}")
    while True:
        valeurs = lire_tout(client, args.unit)
        if valeurs is None:
            journaliser("  Erreur de lecture Modbus")
            return
        print("-" * 50)
        for zone, variables in valeurs.items():
            print(zone)
            for nom, valeur in variables.items():
                print(f"   {nom:30} = {valeur}")
        if not args.watch:
            return
        time.sleep(args.watch)


def write(client, args):
    """Ecrit un coil ou un holding register, apres confirmation."""
    cible = f"{args.zone} {args.adresse} = {args.valeur}"
    if not args.yes:
        reponse = input(f"Confirmer l'ecriture {cible} sur {args.host} ? (oui/non) ")
        if reponse.strip().lower() not in ("oui", "o", "yes", "y"):
            journaliser(f"WRITE annulee par l'utilisateur : {cible}")
            return
    if args.zone == "coil":
        resultat = client.write_coil(args.adresse, bool(args.valeur), device_id=args.unit)
    else:
        if not 0 <= args.valeur <= 65535:
            journaliser("WRITE refusee : un registre va de 0 a 65535")
            return
        resultat = client.write_register(args.adresse, args.valeur, device_id=args.unit)
    journaliser(f"WRITE {cible} : {'erreur' if resultat.isError() else 'OK'}")


def report(client, args):
    """Cree un rapport Markdown de l'audit."""
    valeurs = lire_tout(client, args.unit)
    if valeurs is None:
        journaliser("REPORT impossible : erreur de lecture")
        return
    nom = "rapport_audit_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".md"
    lignes = [
        "# Rapport d'audit Modbus TCP",
        "",
        f"- Cible : `{args.host}:{args.port}`, esclave {args.unit}",
        f"- Date : {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}",
        "",
        "## Memoire lue sans authentification",
        "",
        "| Zone | Variable | Valeur |",
        "|------|----------|--------|",
    ]
    for zone, variables in valeurs.items():
        for variable, valeur in variables.items():
            lignes.append(f"| {zone} | {variable} | {valeur} |")
    lignes += [
        "",
        "## Constats",
        "",
        "- Toute la memoire est lisible par n'importe quel client du reseau.",
        "- Les coils et holding registers sont modifiables sans authentification"
        " (marche du moteur, arret d'urgence, consignes, seuil d'alarme).",
        "- Les trames circulent en clair (visibles avec Wireshark, filtre `modbus`).",
        "",
        "## Recommandations",
        "",
        "Voir `docs/analyse-risques.md` (segmentation IEC 62443, filtrage des codes"
        " fonction, liste blanche, Modbus/TCP Security, IDS).",
    ]
    with open(nom, "w", encoding="utf-8") as f:
        f.write("\n".join(lignes) + "\n")
    journaliser(f"REPORT ecrit dans {nom}")


# ---------------- Programme principal ----------------
def main():
    parser = argparse.ArgumentParser(description="Audit Modbus TCP de l'automate simule")
    parser.add_argument("--host", default="127.0.0.1", help="adresse de l'automate (127.0.0.1)")
    parser.add_argument("--port", type=int, default=502, help="port Modbus TCP (502)")
    parser.add_argument("--unit", type=int, default=1, help="numero d'esclave (1)")
    parser.add_argument(
        "--allow",
        action="append",
        default=[],
        help="ajoute une adresse autorisee a la liste blanche",
    )
    sous = parser.add_subparsers(dest="commande", required=True)

    sous.add_parser("identify", help="tester les zones memoire accessibles")
    p_read = sous.add_parser("read", help="lire toute la memoire")
    p_read.add_argument("--watch", type=float, default=0, help="relire toutes les x secondes")
    p_write = sous.add_parser("write", help="ecrire un coil ou un registre")
    p_write.add_argument("zone", choices=["coil", "register"])
    p_write.add_argument("adresse", type=int)
    p_write.add_argument("valeur", type=int)
    p_write.add_argument("--yes", action="store_true", help="ne pas demander de confirmation")
    sous.add_parser("report", help="ecrire un rapport Markdown")
    args = parser.parse_args()

    # Garde-fou : on refuse toute cible hors de la liste blanche
    if args.host not in LISTE_BLANCHE + args.allow:
        print(f"Cible {args.host} refusee : hors liste blanche.")
        print("Ajouter --allow " + args.host + " UNIQUEMENT si vous avez l'autorisation.")
        sys.exit(1)

    client = ModbusTcpClient(args.host, port=args.port)
    if not client.connect():
        print(f"Connexion impossible a {args.host}:{args.port}")
        sys.exit(1)
    try:
        {"identify": identify, "read": read, "write": write, "report": report}[args.commande](
            client, args
        )
    except KeyboardInterrupt:
        print("\nArret demande.")
    finally:
        client.close()


if __name__ == "__main__":
    main()
