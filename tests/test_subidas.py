import pytest

from app import usuarios
from app.subidas import Almacen, interview_id_de


def test_interview_id_de():
    assert interview_id_de("María José Liñares") == "Maria_Jose_Linares"
    assert interview_id_de("  O'Neill  ") == "O_Neill"
    assert interview_id_de("???") == ""


def test_usuario_y_claves_cifradas(tmp_path):
    al = Almacen(tmp_path / "s.db", "secreto")
    u = al.crear_usuario("agus@example.org", "contrasena-larga")
    assert al.autenticar("agus@example.org", "mala") is None
    assert al.autenticar("otro@example.org", "contrasena-larga") is None
    assert al.autenticar("agus@example.org", "contrasena-larga").id == u.id
    assert not al.usuario(u.id).tiene_claves
    al.guardar_claves(u.id, "sk_eleven_1234ABCD", "sk-or-v1-abcdWXYZ")
    assert al.claves(u.id) == ("sk_eleven_1234ABCD", "sk-or-v1-abcdWXYZ")
    assert al.mascaras(u.id) == ("…ABCD", "…WXYZ")
    assert al.usuario(u.id).tiene_claves
    crudo = (tmp_path / "s.db").read_bytes()
    assert b"1234ABCD" not in crudo and b"abcdWXYZ" not in crudo
    al.guardar_claves(u.id, "", None)  # vacío: no cambia
    assert al.claves(u.id)[0] == "sk_eleven_1234ABCD"
    assert al.claves(u.id)[1] == "sk-or-v1-abcdWXYZ"


def test_claves_sin_secreto(tmp_path):
    al = Almacen(tmp_path / "s.db", "")
    u = al.crear_usuario("a@example.org", "contrasena-larga")
    with pytest.raises(ValueError, match="MDF_SECRETO"):
        al.guardar_claves(u.id, "x", None)
    with pytest.raises(ValueError, match="MDF_SECRETO"):
        al.claves(u.id)


def test_email_repetido(tmp_path):
    al = Almacen(tmp_path / "s.db", "secreto")
    al.crear_usuario("a@example.org", "contrasena-larga")
    with pytest.raises(ValueError):
        al.crear_usuario("a@example.org", "otra-contrasena")


def test_subidas_estados_y_pendientes(tmp_path):
    al = Almacen(tmp_path / "s.db", "secreto")
    u = al.crear_usuario("a@example.org", "contrasena-larga")
    s1 = al.crear_subida(u.id, "Ana", "Ana", "gl", "Ana.mp4")
    s2 = al.crear_subida(u.id, "Luis", "Luis", "es", "Luis.mp4")
    assert s1.estado == "subido" and s1.error is None
    assert [s.id for s in al.subidas_de(u.id)] == [s2.id, s1.id]
    assert [s.id for s in al.pendientes()] == [s1.id, s2.id]
    al.cambiar_estado(s1.id, "categorizado")
    assert [s.id for s in al.pendientes()] == [s2.id]
    al.cambiar_estado(s2.id, "error", "sin audio")
    assert al.subida(s2.id).error == "sin audio"
    assert al.pendientes() == []
    with pytest.raises(ValueError):
        al.cambiar_estado(s2.id, "raro")
    assert al.existe_interview_id("Ana") and not al.existe_interview_id("Zoe")
    al.borrar_subida(s1.id)
    assert al.subida(s1.id) is None


def test_interview_id_repetido(tmp_path):
    al = Almacen(tmp_path / "s.db", "secreto")
    u = al.crear_usuario("a@example.org", "contrasena-larga")
    al.crear_subida(u.id, "Ana", "Ana", "gl", "Ana.mp4")
    with pytest.raises(ValueError):
        al.crear_subida(u.id, "Ana", "Ana", "gl", "Ana.mp4")


def _entorno(tmp_path, monkeypatch, secreto="x"):
    from app import config

    monkeypatch.setenv("MDF_SUBIDAS_DIR", str(tmp_path))
    monkeypatch.setenv("MDF_SECRETO", secreto)
    config.obtener_ajustes.cache_clear()


def test_comando_crear(tmp_path, monkeypatch, capsys):
    _entorno(tmp_path, monkeypatch)
    monkeypatch.setattr(usuarios.getpass, "getpass", lambda *a, **k: "contrasena-larga")
    assert usuarios.main(["crear", "chris@example.org"]) == 0
    assert Almacen(tmp_path / "subidas.db", "x").autenticar("chris@example.org", "contrasena-larga")
    assert usuarios.main(["crear", "chris@example.org"]) == 1  # repetido


def test_comando_crear_rechazos(tmp_path, monkeypatch, capsys):
    _entorno(tmp_path, monkeypatch)
    monkeypatch.setattr(usuarios.getpass, "getpass", lambda *a, **k: "corta")
    assert usuarios.main(["crear", "a@example.org"]) == 1
    respuestas = iter(["contrasena-larga", "otra-distinta-1"])
    monkeypatch.setattr(usuarios.getpass, "getpass", lambda *a, **k: next(respuestas))
    assert usuarios.main(["crear", "a@example.org"]) == 1
    _entorno(tmp_path, monkeypatch, secreto="")
    assert usuarios.main(["crear", "a@example.org"]) == 1
    assert "Falta MDF_SECRETO en .env" in capsys.readouterr().err


def test_secreto_cambiado_cuenta_como_sin_claves(tmp_path):
    al = Almacen(tmp_path / "s.db", "uno")
    u = al.crear_usuario("a@example.org", "contrasena-larga")
    al.guardar_claves(u.id, "sk_eleven_1234ABCD", "sk-or-v1-abcdWXYZ")
    otro = Almacen(tmp_path / "s.db", "dos")
    assert otro.claves(u.id) == (None, None)
    assert otro.mascaras(u.id) == ("", "")


def test_email_sin_distinguir_mayusculas(tmp_path):
    al = Almacen(tmp_path / "s.db", "secreto")
    u = al.crear_usuario(" Ana@X.org ", "contrasena-larga")
    assert u.email == "ana@x.org"
    assert al.autenticar("ANA@x.org", "contrasena-larga").id == u.id
    with pytest.raises(ValueError):
        al.crear_usuario("ana@x.ORG", "otra-contrasena")


def test_existe_interview_id_sin_distinguir_mayusculas(tmp_path):
    al = Almacen(tmp_path / "s.db", "secreto")
    u = al.crear_usuario("a@example.org", "contrasena-larga")
    al.crear_subida(u.id, "Ana_Perez", "Ana Pérez", "gl", "Ana_Perez.mp4")
    assert al.existe_interview_id("ana_perez")
