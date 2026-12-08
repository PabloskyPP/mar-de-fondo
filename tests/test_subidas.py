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


# --- Transcripción y capítulos en la base de datos -----------------------------

def _almacen_con_subida(tmp_path):
    al = Almacen(tmp_path / "s.db", "secreto")
    u = al.crear_usuario("a@example.org", "contrasena-larga")
    return al, al.crear_subida(u.id, "Ana", "Ana", "gl", "Ana.mp4")


def _frase(n, texto):
    return {"id": n, "start": float(n), "end": n + 0.5, "text": texto}


def _tabla(al, nombre, subida_id):
    import sqlite3
    campo = "subida_id"
    with sqlite3.connect(al.ruta_db) as con:
        return con.execute(f"SELECT COUNT(*) FROM {nombre} WHERE {campo} = ?", (subida_id,)).fetchone()[0]


def test_guardar_y_leer_transcripcion(tmp_path):
    al, s = _almacen_con_subida(tmp_path)
    assert al.transcripcion(s.id) is None
    scribe = {"language_code": "glg", "audio_duration_secs": 12.5, "text": "Hola mundo.", "words": []}
    al.guardar_transcripcion(s.id, scribe, [_frase(2, "mundo."), _frase(1, "Hola")])
    t = al.transcripcion(s.id)
    assert t["idioma"] == "glg" and t["duracion"] == 12.5 and t["texto"] == "Hola mundo."
    assert t["frases"] == [{"n": 1, "inicio": 1.0, "fin": 1.5, "texto": "Hola"},
                           {"n": 2, "inicio": 2.0, "fin": 2.5, "texto": "mundo."}]


def test_guardar_transcripcion_dos_veces_deja_una(tmp_path):
    al, s = _almacen_con_subida(tmp_path)
    al.guardar_transcripcion(s.id, {"text": "a", "words": []}, [_frase(1, "a"), _frase(2, "b")])
    al.guardar_transcripcion(s.id, {"text": "c", "words": []}, [_frase(1, "c")])
    assert _tabla(al, "transcripciones", s.id) == 1
    t = al.transcripcion(s.id)
    assert t["texto"] == "c" and [f["texto"] for f in t["frases"]] == ["c"]


def test_transcripcion_sin_text_une_las_frases(tmp_path):
    al, s = _almacen_con_subida(tmp_path)
    al.guardar_transcripcion(s.id, {"words": []}, [_frase(1, "Hola."), _frase(2, "Adiós.")])
    t = al.transcripcion(s.id)
    assert t["texto"] == "Hola. Adiós." and t["idioma"] is None and t["duracion"] is None


def test_guardar_capitulos_ordenados_y_sustituidos(tmp_path):
    al, s = _almacen_con_subida(tmp_path)

    def tema(i, ini):
        return {"id": f"Ana_seg{i:02d}", "title": f"T{i}", "summary": f"R{i}", "start": ini,
                "end": ini + 1, "transcript_text": f"texto {i}"}

    historias = [{"id": "Ana_hist01", "title": "H", "summary": "S"}]
    al.guardar_capitulos(s.id, [tema(1, 50.0), tema(2, 10.0)], historias)
    assert al.capitulos(s.id) == [
        {"id": "Ana_seg02", "titulo": "T2", "resumen": "R2", "inicio": 10.0, "fin": 11.0, "texto": "texto 2"},
        {"id": "Ana_seg01", "titulo": "T1", "resumen": "R1", "inicio": 50.0, "fin": 51.0, "texto": "texto 1"},
    ]
    al.guardar_capitulos(s.id, [tema(1, 5.0)], historias)
    assert [c["id"] for c in al.capitulos(s.id)] == ["Ana_seg01"]
    assert _tabla(al, "historias", s.id) == 1


def test_borrar_subida_borra_sus_filas(tmp_path):
    al, s = _almacen_con_subida(tmp_path)
    al.guardar_transcripcion(s.id, {"text": "a", "words": []}, [_frase(1, "a")])
    al.guardar_capitulos(s.id, [{"id": "x", "title": "t", "summary": "r", "start": 0, "end": 1,
                                 "transcript_text": "a"}], [{"id": "h", "title": "t", "summary": "r"}])
    for tabla in ("transcripciones", "frases", "capitulos", "historias"):
        assert _tabla(al, tabla, s.id) >= 1
    al.borrar_subida(s.id)
    for tabla in ("transcripciones", "frases", "capitulos", "historias"):
        assert _tabla(al, tabla, s.id) == 0


def test_abrir_base_con_esquema_viejo_crea_tablas_nuevas(tmp_path):
    import sqlite3
    ruta = tmp_path / "vieja.db"
    with sqlite3.connect(ruta) as con:
        con.executescript("""
        CREATE TABLE usuarios (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL UNIQUE,
            contrasena TEXT NOT NULL, clave_elevenlabs TEXT, clave_openrouter TEXT, creado TEXT NOT NULL);
        CREATE TABLE subidas (id INTEGER PRIMARY KEY AUTOINCREMENT, usuario_id INTEGER NOT NULL,
            interview_id TEXT NOT NULL UNIQUE, persona TEXT NOT NULL, idioma TEXT NOT NULL,
            video TEXT NOT NULL, estado TEXT NOT NULL, error TEXT, creado TEXT NOT NULL,
            actualizado TEXT NOT NULL);
        INSERT INTO usuarios (email, contrasena, creado) VALUES ('a@example.org', 'x', 'ya');
        INSERT INTO subidas (usuario_id, interview_id, persona, idioma, video, estado, creado, actualizado)
            VALUES (1, 'Ana', 'Ana', 'gl', 'Ana.mp4', 'subido', 'ya', 'ya');
        """)
    al = Almacen(ruta, "secreto")
    assert al.subida(1).interview_id == "Ana"
    al.guardar_transcripcion(1, {"text": "a", "words": []}, [_frase(1, "a")])
    assert al.transcripcion(1)["texto"] == "a"
