#!/usr/bin/env python3
"""Tests of armar_reels.py (the daily step that arms the one-off Instagram crons of N's mesa Reels) and of the token window
in republicar_dia.py. Pure parts only: no network, no git, no publicar.py run.

  python3 -m pytest -q earn/naos/motor/prueba_armar_reels.py
"""
import datetime as dt, json, os, sys, tempfile


AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import armar_reels as ar  # noqa: E402
import republicar_dia as rd  # noqa: E402

UTC = dt.timezone.utc
AHORA = dt.datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
HASTA = dt.datetime(2027, 2, 9, tzinfo=UTC)
SEP = dt.timedelta(minutes=30)


def u(s):
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%MZ").replace(tzinfo=UTC)


def z(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def reel(slug, sale, version="2", via="mesa", url_reel="", publicado="", vence=None):
    t = u(sale)
    return dict(slug=slug, canal="reel", issue="", version=version, aprobado_por=via, aprobado_utc="2026-12-14T12:00:00Z",
                via=via, cita="", hash="h" + slug, sale_utc=z(t), vence_utc=z(u(vence) if vence else t + dt.timedelta(hours=3)),
                url_short="", url_reel=url_reel, contenedor="", media_id="", publicado_utc=publicado)


def short(slug, version="2", url="https://www.youtube.com/shorts/abcdefghijk"):
    return dict(slug=slug, canal="short", issue="", version=version, aprobado_por="mesa", aprobado_utc="2026-12-14T12:00:00Z",
                via="mesa", cita="", hash="s" + slug, sale_utc="", vence_utc="", url_short=url, url_reel="", contenedor="",
                media_id="", publicado_utc="")


def pieza(canales=("short", "reel"), marca=None):
    p = {"canales": list(canales)}
    if marca:
        p["marca"] = marca
    return p


def cron(slug, hora, canal="naos", donde="instagram"):
    return dict(slug=slug, hora=u(hora), canal=canal, donde=donde, cuando=hora)


def plan(filas, piezas, crons=(), **k):
    k.setdefault("sep", SEP)
    return ar.planear(filas, piezas, list(crons), AHORA, HASTA, **k)


def armados(p):
    return {a["slug"]: a["cuando"] for a in p["armar"]}


def saltos(p):
    return dict(p["saltos"])


# ---------- the token window ----------

def escribir_token(d, tokens):
    ruta = os.path.join(d, "token_estado.json")
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump({"tokens": tokens}, f)
    return ruta


def test_token_hasta_lee_el_token_emitido_ultimo():
    with tempfile.TemporaryDirectory() as d:
        ruta = escribir_token(d, {
            "viejo": {"emitido_utc": "2026-10-16T00:00:00Z", "vence_utc": "2026-12-15T00:00:00Z"},
            "nuevo": {"emitido_utc": "2026-12-11T00:00:00Z", "vence_utc": "2027-02-09T00:00:00Z"}})
        assert ar.token_hasta(ruta) == "2027-02-09T00:00:00Z"


def test_token_hasta_ilegible_da_vacio():
    with tempfile.TemporaryDirectory() as d:
        assert ar.token_hasta(os.path.join(d, "no-existe.json")) == ""
        ruta = os.path.join(d, "roto.json")
        open(ruta, "w").write("{")
        assert ar.token_hasta(ruta) == ""
        assert ar.token_hasta(escribir_token(d, {"x": {"emitido_utc": "2026-12-11T00:00:00Z"}})) == ""


def test_republicar_dia_lee_el_token_y_la_cli_manda():
    assert rd.IG_HASTA == (ar.token_hasta() or rd.IG_HASTA_VIEJO)
    assert rd.IG_HASTA != "2026-12-15T00:00:00Z"  # the renewed token (a91f2622d2f9, to 2027-02-09) is the one in force
    assert rd.argumentos(["--csv", "x.csv", "--dia", "2026-12-16"]).ig_hasta == rd.IG_HASTA
    assert rd.argumentos(["--csv", "x.csv", "--dia", "2026-12-16", "--ig-hasta", "2026-12-20T00:00:00Z"]).ig_hasta == \
        "2026-12-20T00:00:00Z"


def test_reel_despues_del_token_no_se_arma():
    filas = [reel("a", "2026-12-16T14:00Z"), short("a")]
    p = ar.planear(filas, {"a": pieza()}, [], AHORA, u("2026-12-16T12:00Z"), sep=SEP)
    assert armados(p) == {}
    assert "token" in saltos(p)["a"]
    p = ar.planear(filas, {"a": pieza()}, [], AHORA, None, sep=SEP)
    assert armados(p) == {} and "token" in saltos(p)["a"]


# ---------- what gets armed ----------

def test_arma_un_reel_de_la_mesa_5_minutos_despues_de_su_short():
    p = plan([reel("a", "2026-12-15T14:00Z"), short("a")], {"a": pieza()})
    assert armados(p) == {"a": "2026-12-15T14:05:00Z"}
    assert p["alarmas"] == []


def test_reel_solo_sale_a_su_hora_sin_short():
    p = plan([reel("a", "2026-12-15T14:00Z")], {"a": pieza(canales=("reel",))})
    assert armados(p) == {"a": "2026-12-15T14:00:00Z"}


def test_fuera_de_las_48_horas_no_se_toca():
    p = plan([reel("a", "2026-12-17T10:00Z"), short("a")], {"a": pieza()})
    assert armados(p) == {} and "a" not in saltos(p)


def test_reaccion_no_se_arma_ni_alarma():
    p = plan([reel("a", "2026-12-15T14:00Z", via="reaccion"), short("a")], {"a": pieza()})
    assert armados(p) == {}
    assert "reaccion" in saltos(p)["a"]
    assert p["alarmas"] == []


def test_ya_armado_se_salta():
    p = plan([reel("a", "2026-12-15T14:00Z"), short("a")], {"a": pieza()}, [cron("a", "2026-12-15T14:05Z")])
    assert armados(p) == {}
    assert "armed" in saltos(p)["a"]
    assert p["alarmas"] == []


def test_ya_armado_con_otro_nombre_de_archivo_se_salta():
    c = cron("a", "2026-12-15T14:05Z")
    c["archivo"] = "publicar-una-vez-a-2026-12-15-ig.yml"
    p = plan([reel("a", "2026-12-15T14:00Z"), short("a")], {"a": pieza()}, [c])
    assert armados(p) == {}


def test_ya_publicado_se_salta():
    p = plan([reel("a", "2026-12-15T14:00Z", url_reel="https://www.instagram.com/reel/X/", publicado="2026-12-15T08:00:00Z"),
              short("a")], {"a": pieza()})
    assert armados(p) == {} and p["alarmas"] == []


def test_aprobacion_vencida_se_salta():
    # sale 2.5 h ago: the window closes in 30 min, inside the 60-minute margin
    p = plan([reel("a", "2026-12-15T06:30Z"), short("a")], {"a": pieza()})
    assert armados(p) == {}
    assert "vence" in saltos(p)["a"]
    # sale 4 h ago: the window already closed
    p = plan([reel("b", "2026-12-15T05:00Z"), short("b")], {"b": pieza()})
    assert armados(p) == {}
    assert "vence" in saltos(p)["b"]


def test_en_su_ventana_se_arma_desde_ahora():
    # sale 1 h ago, window to 11:00Z: armed a little after now, not in the past
    p = plan([reel("a", "2026-12-15T08:00Z"), short("a")], {"a": pieza()})
    t = u(armados(p)["a"][:16] + "Z")
    assert AHORA < t <= u("2026-12-15T10:00Z")


def test_sin_short_subido_no_se_arma():
    p = plan([reel("a", "2026-12-15T14:00Z")], {"a": pieza()})
    assert armados(p) == {}
    assert "Short" in saltos(p)["a"]


def test_otra_marca_no_se_arma():
    p = plan([reel("atc-x-ig", "2026-12-15T14:00Z")], {"atc-x-ig": pieza(canales=("reel",), marca="mercury")})
    assert armados(p) == {} and p["alarmas"] == []


def test_historia_no_es_reel():
    p = plan([dict(reel("h", "2026-12-15T14:00Z"), canal="historia")], {"h": pieza(canales=("historia",))})
    assert armados(p) == {}


def test_sin_pieza_se_salta():
    p = plan([reel("a", "2026-12-15T14:00Z"), short("a")], {})
    assert armados(p) == {} and "pieza.json" in saltos(p)["a"]


# ---------- spacing (D-513) and the 20 minutes around other dispatches ----------

def test_separacion_de_30_minutos_entre_reels():
    filas = [reel("a", "2026-12-15T14:00Z"), short("a"), reel("b", "2026-12-15T14:00Z"), short("b")]
    p = plan(filas, {"a": pieza(), "b": pieza()})
    t = sorted(u(v[:16] + "Z") for v in armados(p).values())
    assert len(t) == 2 and t[1] - t[0] >= SEP


def test_separacion_con_un_cron_de_instagram_ya_armado():
    filas = [reel("a", "2026-12-15T14:00Z"), short("a"), reel("o", "2026-12-15T13:50Z"), short("o")]
    p = plan(filas, {"a": pieza(), "o": pieza()}, [cron("o", "2026-12-15T13:55Z")])
    assert u(armados(p)["a"][:16] + "Z") - u("2026-12-15T13:55Z") >= SEP


def test_separacion_con_lo_ya_publicado():
    filas = [reel("a", "2026-12-15T14:00Z"), short("a"),
             reel("p", "2026-12-15T11:00Z", url_reel="https://www.instagram.com/reel/P/", publicado="2026-12-15T14:10:00Z")]
    p = plan(filas, {"a": pieza(), "p": pieza()})
    t = u(armados(p)["a"][:16] + "Z")
    assert abs(t - u("2026-12-15T14:10Z")) >= SEP


def test_20_minutos_libres_de_otro_despacho_de_publicar():
    # a Dee Dee one-off cron (another account) at 14:10Z: no 30-minute rule, but the NAOS dispatch stays 20 minutes clear
    filas = [reel("a", "2026-12-15T14:00Z"), short("a")]
    p = plan(filas, {"a": pieza()}, [cron("atc-x-ig", "2026-12-15T14:10Z", canal="deedee")])
    t = u(armados(p)["a"][:16] + "Z")
    assert abs(t - u("2026-12-15T14:10Z")) >= dt.timedelta(minutes=20)
    assert t - u("2026-12-15T14:10Z") < SEP  # the other account's piece does not push it a whole 30 minutes


def test_20_minutos_tambien_de_la_hora_que_pide_un_cron_temprano():
    # the ATC crons fire about 22 minutes before the time they pass (cron 13:38, cuando 14:00): both moments are taken
    c = cron("atc-x-ig", "2026-12-15T13:38Z", canal="deedee")
    c["cuando"] = "2026-12-15T14:00:00Z"
    p = plan([reel("a", "2026-12-15T14:00Z"), short("a")], {"a": pieza()}, [c])
    assert u(armados(p)["a"][:16] + "Z") >= u("2026-12-15T14:20Z")


def test_sin_hueco_antes_del_margen_no_se_arma():
    # crons every 20 minutes over the whole window: nowhere 30 minutes clear before vence minus 60 min
    crons = [cron(f"o{i}", z(u("2026-12-15T13:45Z") + dt.timedelta(minutes=20 * i))[:16] + "Z") for i in range(10)]
    p = plan([reel("a", "2026-12-15T14:00Z"), short("a")], {"a": pieza()}, crons)
    assert armados(p) == {}
    assert "a" in saltos(p)


# ---------- the cap: 11 Instagram pieces a day ----------

def test_tope_de_11_al_dia():
    posted = [reel(f"p{i}", "2026-12-15T01:00Z", url_reel=f"https://www.instagram.com/reel/P{i}/",
                   publicado=z(u("2026-12-15T00:00Z") + dt.timedelta(minutes=35 * i))) for i in range(10)]
    filas = posted + [reel("a", "2026-12-15T14:00Z"), short("a"), reel("b", "2026-12-15T16:00Z"), short("b")]
    piezas = {f"p{i}": pieza() for i in range(10)}
    piezas.update(a=pieza(), b=pieza())
    p = plan(filas, piezas)
    assert list(armados(p)) == ["a"]
    assert "cap" in saltos(p)["b"]


def test_el_tope_cuenta_los_crons_pendientes_y_no_otra_cuenta():
    crons = [cron(f"o{i}", z(u("2026-12-15T10:00Z") + dt.timedelta(minutes=35 * i))[:16] + "Z") for i in range(10)]
    crons += [cron("atc-x-ig", "2026-12-15T23:30Z", canal="deedee")]
    filas = [reel("a", "2026-12-15T17:00Z"), short("a"), reel("b", "2026-12-15T19:00Z"), short("b")]
    filas += [reel(f"o{i}", "2026-12-15T10:00Z") for i in range(10)]
    piezas = {f"o{i}": pieza(canales=("reel",)) for i in range(10)}
    piezas.update(a=pieza(), b=pieza())
    p = plan(filas, piezas, crons)
    assert len(p["armar"]) == 1
    assert "cap" in saltos(p)["b"] or "cap" in saltos(p)["a"]


def test_el_tope_es_por_dia():
    posted = [reel(f"p{i}", "2026-12-15T01:00Z", url_reel=f"https://www.instagram.com/reel/P{i}/",
                   publicado=z(u("2026-12-15T00:00Z") + dt.timedelta(minutes=35 * i))) for i in range(11)]
    filas = posted + [reel("a", "2026-12-16T14:00Z"), short("a")]
    piezas = {f"p{i}": pieza() for i in range(11)}
    piezas["a"] = pieza()
    assert list(armados(plan(filas, piezas))) == ["a"]


# ---------- the alarm ----------

def test_alarma_si_un_reel_de_la_mesa_en_24_horas_queda_sin_cron():
    filas = [reel("a", "2026-12-15T14:00Z"), reel("b", "2026-12-16T20:00Z")]  # neither Short uploaded
    p = plan(filas, {"a": pieza(), "b": pieza()})
    assert [s for s, _ in p["alarmas"]] == ["a"]  # b is due in 35 h: no alarm yet
    assert "Short" in dict(p["alarmas"])["a"]


def test_sin_alarma_si_se_arma():
    p = plan([reel("a", "2026-12-15T14:00Z"), short("a")], {"a": pieza()})
    assert p["alarmas"] == []


def test_alarmas_vivas_para_revisar_crons():
    libro = [
        dict(utc="2026-12-15T09:00:00Z", canal="naos", slug="a", plataforma="instagram", modo="armar",
             cuando="2026-12-15T14:00:00Z", resultado="alarma", detalle="Short not uploaded"),
        dict(utc="2026-12-15T09:00:00Z", canal="naos", slug="b", plataforma="instagram", modo="armar",
             cuando="2026-12-15T15:00:00Z", resultado="alarma", detalle="cap"),
        dict(utc="2026-12-13T09:00:00Z", canal="naos", slug="c", plataforma="instagram", modo="armar",
             cuando="2026-12-13T15:00:00Z", resultado="alarma", detalle="old"),
        dict(utc="2026-12-15T09:00:00Z", canal="naos", slug="d", plataforma="instagram", modo="publicar",
             cuando="now", resultado="ok", detalle=""),
    ]
    filas = [reel("a", "2026-12-15T14:00Z"), reel("b", "2026-12-15T15:00Z")]
    vivas = ar.alarmas_vivas(libro, [cron("b", "2026-12-15T15:05Z")], filas, u("2026-12-15T10:00Z"))
    assert [x["slug"] for x in vivas] == ["a"]  # b got its cron, c is over a day old, d is no alarm
    filas[0]["url_reel"] = "https://www.instagram.com/reel/A/"
    assert ar.alarmas_vivas(libro, [], filas, u("2026-12-15T10:00Z"))[0]["slug"] == "b"


def test_filas_de_alarma_para_el_libro():
    p = plan([reel("a", "2026-12-15T14:00Z")], {"a": pieza()})
    filas = ar.filas_alarma(p, AHORA)
    assert filas == [dict(utc="2026-12-15T09:00:00Z", canal="naos", slug="a", plataforma="instagram", modo="armar",
                          cuando="2026-12-15T14:00:00Z", resultado="alarma", detalle=filas[0]["detalle"])]
    assert "Short" in filas[0]["detalle"]


# ---------- the command it runs is the existing line ----------

def test_orden_es_publicar_programar_cron():
    argv = ar.orden_publicar("a", u("2026-12-15T14:05Z"), valvula_run="123")
    assert argv[1].endswith("publicar.py")
    assert argv[2:] == ["--slug", "a", "--canal", "naos", "--donde", "instagram", "--modo", "programar",
                        "--cuando", "2026-12-15T14:05:00Z", "--cron", "--valvula-run", "123"]
    assert "--de-verdad" not in argv


def test_el_cron_que_escribe_la_linea_se_lee_de_vuelta():
    import publicar
    import revisar_crons
    with tempfile.TemporaryDirectory() as d:
        ruta = os.path.join(d, "publicar-una-vez-a.yml")
        open(ruta, "w").write(publicar.yml_una_vez("a", "naos", ["instagram"], u("2026-12-15T14:05Z")))
        c = ar.leer_crons(d)
    assert [(x["slug"], x["hora"], x["canal"], x["donde"]) for x in c] == [("a", u("2026-12-15T14:05Z"), "naos", "instagram")]
    assert revisar_crons.leer_cron  # the same reader revisar_crons uses


ATC = """name: publicar una vez atc-x-ig
on:
  schedule:
    - cron: "38 16 16 12 *"
jobs:
  disparar:
    steps:
      - name: Wait for 2026-12-16T16:55:00Z, only until 2026-12-16T19:30:00Z
        run: |
          ahora=$(date -u +%s); desde=$(date -u -d 2026-12-16T16:55:00Z +%s); hasta=$(date -u -d 2026-12-16T19:30:00Z +%s)
      - name: Dispatch publicar.yml
        run: gh workflow run publicar.yml -R "$GITHUB_REPOSITORY" -f slug=atc-x-ig -f canal=deedee -f donde=instagram -f cuando=2026-12-16T17:00:00Z -f modo=publicar -f seco=false
"""


def test_lee_los_crons_que_esperan_y_luego_despachan():
    # the ATC one-off files start early, wait until a time, then dispatch: revisar_crons cannot read them, this step must
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, "publicar-una-vez-atc-x-ig-r2.yml"), "w").write(ATC)
        c = ar.leer_crons(d)
    assert [(x["slug"], x["hora"], x["canal"], x["cuando"]) for x in c] == \
        [("atc-x-ig", u("2026-12-16T16:55Z"), "deedee", "2026-12-16T17:00:00Z")]
    filas = [reel("a", "2026-12-16T17:00Z"), short("a")]
    p = ar.planear(filas, {"a": pieza()}, c, AHORA, HASTA, sep=SEP)
    assert u(armados(p)["a"][:16] + "Z") >= u("2026-12-16T17:20Z")
