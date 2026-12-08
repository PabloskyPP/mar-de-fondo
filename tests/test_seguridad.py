from __future__ import annotations

import pytest

from app.config import RAIZ, Ajustes
from app.jsonatomico import escribir_json, leer_json
from app.seguridad import cifrar, descifrar, hash_contrasena, mascara, verificar_contrasena


def test_contrasena_se_verifica_y_no_se_guarda_en_claro():
    h = hash_contrasena("palillo-2026")
    assert "palillo-2026" not in h
    assert verificar_contrasena("palillo-2026", h)
    assert not verificar_contrasena("otra", h)
    assert hash_contrasena("palillo-2026") != h  # sal distinta


def test_cifrado_ida_y_vuelta_y_secreto_equivocado():
    c = cifrar("sk_eleven_1234ABCD", "secreto-a")
    assert "1234ABCD" not in c
    assert descifrar(c, "secreto-a") == "sk_eleven_1234ABCD"
    with pytest.raises(ValueError):
        descifrar(c, "secreto-b")


def test_mascara():
    assert mascara("sk-or-v1-abcdWXYZ") == "…WXYZ"
    assert mascara("") == ""


def test_escribir_json_atomico_no_deja_temporales(tmp_path):
    ruta = tmp_path / "a" / "b.json"
    escribir_json(ruta, {"x": "ñ"})
    assert leer_json(ruta, None) == {"x": "ñ"}
    assert [p.name for p in ruta.parent.iterdir()] == ["b.json"]
    assert leer_json(tmp_path / "no.json", []) == []


def test_subidas_ruta_relativa_a_la_raiz():
    a = Ajustes(_env_file=None, subidas_dir="datos/x")
    assert a.subidas_ruta == RAIZ / "datos" / "x"
