# Tests de l'automate simule.  Lancement :  uv run pytest

import asyncio

from pymodbus.client import AsyncModbusTcpClient

from plc import server
from plc.server import (
    CYCLE,
    TEMP_AMBIANTE,
    VITESSE_MAX,
    alarme_temperature,
    choisir_consigne,
    rampe,
    reglage_valide,
    temperature_suivante,
)


# ---------------- Securite : valeurs hors plage ignorees ----------------
def test_reglage_dans_la_plage_accepte():
    assert reglage_valide(900, 750, 0) == 900


def test_reglage_hors_plage_ignore():
    assert reglage_valide(99999, 750, 0) == 750  # consigne > 1500
    assert reglage_valide(10, 300, 1) == 300  # rampe < 50
    assert reglage_valide(2000, 800, 3) == 800  # seuil > 120,0 degres


def test_reglage_aux_limites_accepte():
    assert reglage_valide(0, 750, 0) == 0
    assert reglage_valide(1500, 750, 0) == 1500


# ---------------- Choix de la consigne ----------------
def test_consigne_arret():
    assert choisir_consigne(False, False, 900) == 0


def test_consigne_auto():
    assert choisir_consigne(True, False, 900) == VITESSE_MAX


def test_consigne_manuel():
    assert choisir_consigne(True, True, 900) == 900


# ---------------- Rampe (inertie) ----------------
def test_rampe_acceleration_progressive():
    assert rampe(0, 1500, 300, 150, False) == 300 * CYCLE


def test_rampe_ne_depasse_pas_la_consigne():
    assert rampe(1490, 1500, 300, 150, False) == 1500


def test_rampe_deceleration():
    assert rampe(1000, 0, 300, 150, False) == 1000 - 150 * CYCLE


def test_rampe_urgence_freine_plus_fort():
    assert rampe(1000, 0, 300, 150, True) < rampe(1000, 0, 300, 150, False)


def test_demarrage_auto_en_5_secondes():
    vitesse = 0
    for _ in range(int(5 / CYCLE)):
        vitesse = rampe(vitesse, 1500, 300, 150, False)
    assert vitesse == 1500


# ---------------- Modele thermique ----------------
def test_moteur_arrete_reste_a_l_ambiante():
    assert temperature_suivante(TEMP_AMBIANTE, 0) == TEMP_AMBIANTE


def test_moteur_chauffe_en_marche():
    assert temperature_suivante(TEMP_AMBIANTE, 1500) > TEMP_AMBIANTE


def test_moteur_refroidit_a_l_arret():
    assert temperature_suivante(60, 0) < 60


def test_temperature_limitee_a_70_degres():
    temperature = TEMP_AMBIANTE
    for _ in range(5000):
        temperature = temperature_suivante(temperature, 1500)
    assert 69.9 < temperature <= 70.0


# ---------------- Alarme temperature avec hysteresis ----------------
def test_alarme_au_seuil():
    assert alarme_temperature(80, 80, False) is True


def test_alarme_reste_dans_l_hysteresis():
    assert alarme_temperature(77, 80, True) is True
    assert alarme_temperature(77, 80, False) is False


def test_alarme_retombe_sous_l_hysteresis():
    assert alarme_temperature(74.9, 80, True) is False


# ---------------- Test complet : vrai serveur Modbus ----------------
def test_cycle_complet_via_modbus():
    asyncio.run(_scenario())


async def _scenario():
    port = 15020
    serveur_task = asyncio.create_task(server.main("127.0.0.1", port))
    await asyncio.sleep(0.5)
    client = AsyncModbusTcpClient("127.0.0.1", port=port)
    await client.connect()
    try:
        # Valeur hors plage : ignoree, l'automate remet l'ancienne
        await client.write_register(0, 9999, device_id=1)
        await asyncio.sleep(0.5)
        hr = await client.read_holding_registers(0, count=4, device_id=1)
        assert hr.registers == [750, 300, 150, 800]

        # Marche en auto : le moteur accelere
        await client.write_coil(0, True, device_id=1)
        await asyncio.sleep(1.0)
        ir = await client.read_input_registers(0, count=3, device_id=1)
        assert ir.registers[0] > 0  # vitesse
        assert ir.registers[1] == VITESSE_MAX  # consigne suivie
        di = await client.read_discrete_inputs(0, count=3, device_id=1)
        assert di.bits[0] is True  # moteur en rotation

        # Arret d'urgence : la marche est coupee
        await client.write_coil(1, True, device_id=1)
        await asyncio.sleep(0.5)
        co = await client.read_coils(0, count=2, device_id=1)
        assert co.bits[0] is False and co.bits[1] is True
    finally:
        client.close()
        serveur_task.cancel()
