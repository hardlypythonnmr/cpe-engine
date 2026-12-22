#!/usr/bin/env python3
"""cella.py: la ronda de Cella, sola, en GitHub Actions (.github/workflows/cella.yml; latido.yml la despierta cada 30 min).

  escritora.py  ESCRIBE (Claude, sin herramientas; solo ve su token).
  cella.py      lee, clasifica, revisa y PUBLICA (Instagram; YouTube si están sus llaves), avisa a N y anota el libro.

Barandas: lo sensible (crisis, abuso, menores, soledad, legal, o lo que marque la escritora) va a una persona por un issue;
la crisis además recibe el texto fijo que N aprobó. Nunca dos respuestas al mismo turno; una por persona por día; topes por
ronda, hora, video y día; en el idioma del comentario; sin consejo y sin decirse humana (reglas.json → control_respuesta).
Interruptores: modo.txt y modo_dm.txt (apagado | simulacro | enviar). `enviar` pide además la variable PUBLICAR_NAOS=on; los
mensajes directos, además, CELLA_DM=on. Este repo es público: aquí nunca se imprime ni se guarda lo que escribió alguien,
ni su usuario.
"""
import argparse, collections, csv, datetime as dt, json, os, random, re, secrets, sys, time, traceback, unicodedata
import urllib.error, urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import comentarios as C  # noqa: E402  (deja en sys.path instagram/, investigacion/ y aprobar/)
import escritora as E  # noqa: E402

MODOS = ("apagado", "simulacro", "enviar")
MODO_ARCHIVO = os.path.join(AQUI, "modo.txt")
MODO_DM_ARCHIVO = os.path.join(AQUI, "modo_dm.txt")
LIBRO_DM = os.path.join(AQUI, "registro-dm.csv")  # solo fecha, hash del id del mensaje y qué se hizo
COLUMNAS_DM = ["fecha_utc", "mensaje_hash", "accion"]
APROBADOR = "hardlypythonnmr"
YT_LLAVES = ("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET", "GOOGLE_OAUTH_REFRESH_TOKEN")
APROBO = "cella-sola"
PAUSA = (20, 60)          # segundos entre dos respuestas publicadas
MAX_LARGO = 220           # caracteres (el tope de palabras no sirve para idiomas sin espacios)
MAX_AVISOS = 10           # issues nuevos por ronda
MAX_DM_RONDA = 10
DIA = dt.timedelta(hours=24)
FATALES = ("TOKEN", "VENCIDO", "INVALIDADO", "PERMISO", "CHECKPOINT", "APP_QUITADA", "LIMITE")
NOTA_IA = "They ask whether you are an AI, a bot or real: say yes plainly, with the word AI (IA in Spanish), in voice."


# ---------- piezas sueltas ----------

def leer_modo(arg, archivo):
    modo = (arg or "").strip().lower()
    if not modo:
        try:
            with open(archivo, encoding="utf-8") as f:
                modo = f.read().strip().lower()
        except OSError:
            modo = "apagado"
    if modo not in MODOS:
        sys.exit(f"modo '{modo}' no vale: {', '.join(MODOS)}. No salió nada.")
    return modo


def valvula(nombre):
    return os.environ.get(nombre, "").strip().lower() == "on"


def mostrar(texto):
    print(texto)
    ruta = os.environ.get("GITHUB_STEP_SUMMARY")
    if ruta:
        with open(ruta, "a", encoding="utf-8") as f:
            f.write("```\n" + texto + "\n```\n")


def linea_de_error(x):
    """La primera línea de un error de Meta o de la API (nunca lleva texto de nadie)."""
    s = str(getattr(x, "code", "") if isinstance(x, SystemExit) else getattr(x, "linea", lambda: type(x).__name__)())
    return (s.splitlines() or ["?"])[0][:200]


def es_fatal(linea):
    m = re.search(r"class (\w+)", linea)
    return bool(m) and m.group(1) in FATALES


def reciente(fecha, ahora, ventana=DIA):
    try:
        return ahora - C.a_fecha(fecha) <= ventana
    except SystemExit:
        return False


def persona(c):
    a = (c.get("autor_id") or c.get("autor") or "").strip().lower()
    return (c["plataforma"], a) if a else None


def escritura(t):
    """El alfabeto principal de un texto (LATIN, CYRILLIC, ARABIC, CJK...); '' si no hay letras."""
    n = collections.Counter(unicodedata.name(ch, "?").split()[0] for ch in t if ch.isalpha())
    p = n.most_common(1)[0][0] if n else ""
    return "CJK" if p in ("HIRAGANA", "KATAKANA", "IDEOGRAPHIC", "KATAKANA-HIRAGANA") else p


def otro_idioma(original, respuesta):
    a, b = escritura(original), escritura(respuesta)
    if a and b and a != b:
        return True
    return {C.detectar_idioma(original, "?"), C.detectar_idioma(respuesta, "?")} == {"es", "en"}


# ---------- lo que escribe la escritora, revisado ----------

def firmar(texto, firma):
    t = re.sub(r"\s*[·|—–~-]\s*Cella\s*$", "", texto.strip().strip('"“”').strip())
    return f"{t.strip()} {firma}"


def cuerpo_de(texto, firma):
    return texto[:-len(firma)].strip() if texto.endswith(firma) else texto.strip()


def fallas(texto, original, categoria, reglas, usadas, ia):
    """Todo lo que impide publicar `texto` como respuesta a `original` ([] = pasa)."""
    cuerpo = cuerpo_de(texto, reglas["control_respuesta"]["firma"])
    f = C.control_respuesta(texto, reglas=reglas, comentario=original, subtipo="ia" if ia else "", categoria=categoria)
    if not cuerpo:
        f.append("vacía")
    if len(cuerpo) > MAX_LARGO:
        f.append(f"más de {MAX_LARGO} caracteres")
    if otro_idioma(original, cuerpo):
        f.append("no está en el idioma del comentario")
    if C.normalizar(cuerpo) in usadas:
        f.append("esa línea ya se usó")
    return f


def lineas_dichas(reglas):
    firma = reglas["control_respuesta"]["firma"]
    return [cuerpo_de(f["texto_cella"], firma) for f in C.leer_registro() if f.get("aprobo") == APROBO and f.get("texto_cella")]


def redactar(pendientes, escribir, reglas, dm=False):
    """`pendientes`: {n: {"item": lo que ve la escritora, "original", "categoria", "ia"}}.
    Devuelve (listas {n: respuesta}, callar [n], a_persona {n: bandera}, temas {n: tema}, uso). Un solo reintento; lo que
    la escritora no devuelve queda sin anotar y vuelve en la próxima ronda."""
    ctl = reglas["control_respuesta"]
    previas = lineas_dichas(reglas)
    usadas = {C.normalizar(x) for x in previas}
    listas, callar, a_persona, temas, uso = {}, [], {}, {}, collections.Counter()
    tanda = list(pendientes)
    for intento in (1, 2):
        try:
            salida, u = escribir([pendientes[n]["item"] for n in tanda], previas[-30:], dm)
        except E.ErrorEscritora:
            if intento == 1:
                raise
            break
        uso.update(u)
        uso["llamadas"] += 1
        otra = []
        for n in tanda:
            r, p = salida.get(n), pendientes[n]
            if r is None:
                continue
            if r["flag"]:
                a_persona[n] = r["flag"]
            elif not r["reply"] or r["confidence"] < ctl.get("confianza_min", 0.8):
                callar.append(n)
            else:
                texto = firmar(r["reply"], ctl["firma"])
                mal = fallas(texto, p["original"], p["categoria"], reglas, usadas, p["ia"])
                if not mal:
                    listas[n], temas[n] = texto, r.get("topic")
                    usadas.add(C.normalizar(cuerpo_de(texto, ctl["firma"])))
                elif intento == 1:
                    p["item"] = dict(p["item"], fix=mal)
                    otra.append(n)
                else:
                    callar.append(n)
        tanda = otra
        if not tanda:
            break
    return listas, callar, a_persona, temas, uso


# ---------- avisar a N ----------

def avisar(gh, que, marca, urgente, fecha, enlace="", extra=""):
    """Un issue para N. El repo es público: solo el enlace de la publicación y la fecha; nunca texto, usuario ni categoría.
    True si quedó abierto."""
    etiquetas = C.ETIQUETAS_CRISIS if urgente else C.ETIQUETAS
    cuerpo = (f"@{APROBADOR} Cella did not answer this on her own. Find {que} from {fecha} (UTC) and answer it yourself, or leave it."
              + (f"\n\n{extra}" if extra else "") + (f"\n\nPost: {enlace}" if enlace else "") + f"\n\n{marca}")
    try:
        C.asegurar_etiquetas(gh, etiquetas)
        gh.pedir("POST", f"/repos/{gh.repo}/issues", {"title": ("URGENT · " if urgente else "") + f"Cella: {que} needs you ({fecha})",
                                                     "body": cuerpo, "labels": list(etiquetas), "assignees": [APROBADOR]})
        return True
    except (urllib.error.URLError, OSError, ValueError):
        return False


# ---------- comentarios ----------

def leer(api, plataformas):
    todos, errores = {}, []
    for p in plataformas:
        try:
            for c in (C.leer_youtube(api, 2) if p == "youtube" else C.leer_instagram(api, 25, 2)):
                todos[c["clave"]] = c
        except (SystemExit, OSError) as x:  # OSError: la red (URLError, tiempo agotado)
            errores.append(f"leer {p}: {linea_de_error(x)}")
    return todos, errores


def clasificar_uno(texto, reglas):
    """Las reglas de siempre, más una red que solo importa cuando Cella va sola: lo legal va a una persona."""
    r = C.clasificar_texto(texto, reglas)
    if r["tipo"] in ("simple", "modelo", "sospechoso") and C._coincide(reglas["cella"]["legal"], C.normalizar(texto)):
        r = dict(r, categoria="legal", tipo="escalar", urgente=False, no_responder_solo=True, accion="")
    return r


def clasificar(todos, reglas):
    for c in todos.values():
        if c["propio"]:
            continue
        r = clasificar_uno(c["texto"], reglas)
        c.update(categoria=r["categoria"], tipo=r["tipo"], urgente=r["urgente"], no_responder_solo=r["no_responder_solo"],
                 accion=r["accion"], regla=r["regla"], estado="ignorado" if r["accion"] == "ignorar" else "clasificado")


def ya_contestado(todos, c):
    """¿NAOS ya escribió en ese hilo después de este comentario? Lo dice la plataforma, aunque el libro se haya perdido."""
    for x in todos.values():
        if x["propio"] and x["es_respuesta"] and (x["plataforma"], x["hilo"]) == (c["plataforma"], c["hilo"]):
            if not c["es_respuesta"]:
                return True
            try:
                if C.a_fecha(x["publicado"]) >= C.a_fecha(c["publicado"]):
                    return True
            except SystemExit:
                return True
    return False


def hablados_hoy(todos, ahora):
    """(personas a quienes NAOS contestó en 24 h, cuántas respuestas suyas hubo), leído de los hilos: sirve sin sal y sin libro."""
    arriba = {(c["plataforma"], c["hilo"]): c for c in todos.values() if not c["es_respuesta"]}
    quienes, n = set(), 0
    for c in todos.values():
        if c["propio"] and c["es_respuesta"] and reciente(c["publicado"], ahora):
            n += 1
            top = arriba.get((c["plataforma"], c["hilo"]))
            if top and not top["propio"]:
                quienes.add(persona(top))
    return quienes - {None}, n


def pies_de_post(api):
    """{media_id: comienzo del caption}: el texto propio de la publicación, para que la respuesta hable de ella."""
    try:
        return {m["id"]: C.sanitizar_texto(m.get("caption") or "", 300)
                for m in api.ig_get("me/media", fields="id,caption", limit="25").get("data", [])}
    except (SystemExit, KeyError):
        return {}


def ronda_comentarios(api, gh, escribir, modo, reglas, plataformas=("instagram",), dormir=time.sleep, rnd=None):
    """Devuelve {"cuentas", "errores", "fatal", "borradores"}. Solo en `enviar` escribe algo (respuestas, issues, libro)."""
    rnd, ahora = rnd or random.Random(), C.ahora()
    ctl, cfg = reglas["control_respuesta"], reglas["cella"]
    n = collections.Counter()
    res = {"cuentas": n, "errores": [], "fatal": False, "borradores": []}
    enviar = modo == "enviar"
    todos, res["errores"] = leer(api, plataformas)
    res["fatal"] = any(es_fatal(x) for x in res["errores"])
    n["leidos"] = sum(not c["propio"] for c in todos.values())
    if not n["leidos"]:
        return res
    clasificar(todos, reglas)
    e = {"comentarios": todos}
    gh_sirve = gh is not None
    try:
        C.sincronizar(e, gh, exigir_issues=True)
    except SystemExit:
        C.sincronizar(e, None)
        gh_sirve = False
        res["errores"].append("issues: no se pudieron leer; en esta ronda no se abre ninguno")
    n["sospechosos"] = sum(c.get("categoria") == "sospechoso" for c in todos.values())

    def publicar(c, texto, aprobo):
        if not enviar or res["fatal"]:
            return False
        if n["publicadas"]:
            dormir(rnd.uniform(*PAUSA))
        try:
            C.publicar_respuesta(api, c, texto)
        except (SystemExit, RuntimeError, OSError) as x:
            linea = (str(x).splitlines() or [type(x).__name__])[0][:200]
            res["errores"].append(f"publicar: {linea}")
            res["fatal"] = es_fatal(linea)
            return False
        C.registrar(c["plataforma"], c["id"], c["categoria"], texto, aprobo, C.autor_de(c), c)
        c["contestado_ahora"] = True
        n["publicadas"] += 1
        return True

    def abrir(c, urgente, extra=""):
        if not (enviar and gh_sirve) or n["issues"] >= MAX_AVISOS:
            return False
        if not avisar(gh, "a comment", C.marca_hash(c), urgente, (c["publicado"] or "")[:10], c["objeto_url"], extra):
            res["errores"].append("issue: no se pudo abrir")
            return False
        n["issues"] += 1
        return True

    def callar(c):
        if enviar:
            C.registrar(c["plataforma"], c["id"], c["categoria"], "", C.SILENCIO, C.autor_de(c), c)

    # 1. crisis: el texto fijo que N aprobó (sin topes: es la línea de ayuda)
    textos, aprobo_fijo, defecto = C.respuesta_fija(reglas)
    texto_fijo_mal = C.revisar_texto_fijo(textos)
    if texto_fijo_mal:
        res["errores"].append("el texto fijo de crisis no pasa la revisión")
    for c in todos.values():
        if not c["propio"] and c.get("tipo") == "fijo" and c["estado"] == "clasificado" and not ya_contestado(todos, c):
            n["crisis"] += 1
            if not texto_fijo_mal:
                publicar(c, textos[C.detectar_idioma(c["texto"], defecto)], aprobo_fijo)

    # 2. a una persona: crisis y lo que escala. No se repite: la marca queda en el issue (abierto o cerrado)
    sensibles = [c for c in todos.values() if not c["propio"] and c.get("tipo") in ("fijo", "escalar") and not c.get("issue")
                 and not (c["tipo"] == "escalar" and ya_contestado(todos, c))]
    for c in sorted(sensibles, key=lambda c: not c.get("urgente")):
        n["a_persona"] += 1
        abrir(c, bool(c.get("urgente")), "Cella posted the approved help text under it." if c.get("contestado_ahora") else "")

    # 3. lo que se puede contestar
    quienes, en_hilos = hablados_hoy(todos, ahora)
    delicados = {persona(c) for c in todos.values() if (c.get("tipo") in ("fijo", "escalar") or c.get("issue"))
                 and reciente(c["publicado"], ahora, dt.timedelta(days=7))} - {None}  # con esa persona no se juega esta semana
    for c in todos.values():  # antes de los topes, para que lo que no se puede no ocupe cupo
        if c["propio"] or c["estado"] != "clasificado" or c.get("tipo") not in ("simple", "modelo"):
            continue
        if not reciente(c["publicado"], ahora, dt.timedelta(days=cfg["max_edad_dias"])):
            c["estado"] = "viejo"
        elif persona(c) in delicados or (persona(c) in quienes and not C.segunda_vuelta(c, e, reglas)):
            c["estado"] = "otro_dia"
    try:
        yt_escribe = "youtube" in plataformas and C.SCOPE_ESCRIBIR in api.yt_scopes()
    except (SystemExit, Exception):
        yt_escribe = False
    lista = C.candidatas_simples(e, ctl, yt_escribe)[0]
    hoy = sum(1 for f in C.leer_registro() if f.get("aprobo") == APROBO and reciente(f.get("fecha_utc"), ahora))
    libres = max(0, cfg["max_por_dia"] - max(hoy, en_hilos))
    elegidas, vistos = [], set()
    for c in lista:
        p = persona(c)
        if p in vistos and not c.get("segunda_vuelta"):
            continue
        if len(elegidas) < libres:
            elegidas.append(c)
            vistos.add(p)
        else:
            n["sobre_el_tope"] += 1
    n["por_contestar"] = len(elegidas)
    if not elegidas:
        return res
    if escribir is None:
        n["sin_escritora"] = len(elegidas)
        return res

    pies = pies_de_post(api)
    pendientes = {}
    for i, c in enumerate(elegidas, 1):
        cat = c["categoria"]
        ia = cat in ("ia", "ia_voz")
        guia = NOTA_IA if ia else reglas["categorias"].get(cat, {}).get("guia") or reglas["por_defecto"].get("guia", "")
        item = {"n": i, "comment": C.sanitizar_texto(c["texto"], 280), "post": pies.get(c["objeto"], ""), "note": guia}
        if cat == "pedido_tema":
            item["topic_wanted"] = True
        pendientes[i] = {"item": item, "original": c["texto"], "categoria": cat, "ia": ia}
    try:
        listas, silencios, a_persona, temas, uso = redactar(pendientes, escribir, reglas)
    except E.ErrorEscritora as x:
        res["errores"].append(f"escritora: {x.clase}")
        res["fatal"] = res["fatal"] or x.clase in ("sin-sesion", "sin-cli")
        return res
    n.update({"escritora_" + k: v for k, v in uso.items()})

    # 4. lo que la escritora pasa a una persona (lo que las reglas no vieron)
    marcados = set()
    for i, bandera in a_persona.items():
        c = elegidas[i - 1]
        marcados.add(persona(c))
        n["a_persona"] += 1
        if abrir(c, bandera == "crisis"):
            callar(c)
    for i in silencios:
        n["silencios"] += 1
        callar(elegidas[i - 1])
    for i, texto in listas.items():
        c = elegidas[i - 1]
        if persona(c) in marcados - {None}:
            continue
        res["borradores"].append((c["clave"], texto))
        if publicar(c, texto, APROBO) and c["categoria"] == "pedido_tema" and temas.get(i) and C.libro_activo(C.PEDIDOS):
            try:
                C.anotar_pedido(c, C.validar_resumen(temas[i], c["texto"]))
            except SystemExit:
                pass  # un tema que copia el comentario o parece una instrucción no se anota
    n["redactadas"] = len(res["borradores"])
    if enviar and (n["publicadas"] or n["silencios"]):
        C.anotar_ronda(secrets.token_hex(8), listadas=len(elegidas), respondidas=n["publicadas"], silenciadas=n["silencios"],
                       sospechosas=n["sospechosos"])
    return res


# ---------- mensajes directos (apagados hasta la segunda aprobación de Meta) ----------

class ApiDM:
    """Mensajes de Instagram con Instagram Login (permiso instagram_business_manage_messages).
    https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/messaging-api
    https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/conversations-api"""

    def __init__(self):
        import ig
        self.ig = ig

    def yo(self):
        return self.ig.llamar_crudo("GET", "me", {"fields": "id,user_id,username"})

    def conversaciones(self):
        return self.ig.llamar_crudo("GET", "me/conversations", {"platform": "instagram"}).get("data", [])

    def mensajes(self, conversacion):
        d = self.ig.llamar_crudo("GET", conversacion, {"fields": "messages"}, crudo=True)
        return (d.get("messages") or {}).get("data", [])

    def mensaje(self, mid):
        return self.ig.llamar_crudo("GET", mid, {"fields": "id,created_time,from,to,message"}, crudo=True)

    def enviar(self, destino, texto):
        tok = self.ig.token()
        req = urllib.request.Request(f"{self.ig.API}/me/messages", method="POST",
                                     data=json.dumps({"recipient": {"id": destino}, "message": {"text": texto}}).encode(),
                                     headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as x:
            raise self.ig.error_de_http(x.code, x.read().decode(errors="replace"), tok) from None


def leer_libro_dm():
    try:
        with open(LIBRO_DM, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def ronda_dm(api, gh, escribir, modo, reglas, dormir=time.sleep, rnd=None):
    """Contesta solo cuando la persona escribió de último, hace entre 5 minutos y 24 horas (la ventana de Meta), con texto, y
    nadie de la casa escribió en ese hilo en 24 h. La primera respuesta de un hilo dice que es una IA."""
    rnd, ahora = rnd or random.Random(), C.ahora()
    cfg = reglas["cella"]
    n = collections.Counter()
    res = {"cuentas": n, "errores": [], "fatal": False, "borradores": []}
    enviar = modo == "enviar"

    def fallo(donde, x):
        linea = linea_de_error(x)
        res["errores"].append(f"{donde}: {linea}")
        res["fatal"] = res["fatal"] or es_fatal(linea)

    try:
        yo = api.yo()
        convs = api.conversaciones()
    except Exception as x:  # noqa: BLE001
        fallo("leer mensajes", x)
        return res
    mios = {str(yo[k]) for k in ("id", "user_id") if yo.get(k)}
    usuario = yo.get("username", "")
    if not usuario:
        res["errores"].append("mensajes: no se supo cuál es la cuenta; no sale nada")
        return res

    def es_mio(m):
        de = m.get("from") or {}
        return de.get("id") in mios or de.get("username") == usuario

    libro = leer_libro_dm()
    hechos = {f["mensaje_hash"] for f in libro}
    hoy = sum(1 for f in libro if f["accion"] == "respondido" and reciente(f["fecha_utc"], ahora))

    def anotar(h, accion):
        if enviar:
            C._agregar(LIBRO_DM, COLUMNAS_DM, {"fecha_utc": C.iso(C.ahora()), "mensaje_hash": h, "accion": accion})

    def mandar(destino, texto, h):
        if not enviar or res["fatal"]:
            return
        if n["publicadas"]:
            dormir(rnd.uniform(*PAUSA))
        try:
            api.enviar(destino, texto)
        except Exception as x:  # noqa: BLE001
            fallo("enviar", x)
            return
        anotar(h, "respondido")
        n["publicadas"] += 1

    def abrir(h, urgente, fecha):
        if not (enviar and gh is not None):
            return False
        marca = f"<!-- naos:h={h} -->"
        try:
            if h in C.marcas_de_issues(gh):
                return True
        except Exception:  # noqa: BLE001  (sin leer los issues no se abre: mejor después que repetido)
            return False
        ok = avisar(gh, "an Instagram direct message", marca, urgente, fecha)
        n["issues"] += ok
        return ok

    elegidas = []
    for conv in [c for c in convs if reciente(c.get("updated_time"), ahora)][:20]:
        try:
            msgs = [api.mensaje(m["id"]) for m in api.mensajes(conv["id"])[:8]]
            msgs.sort(key=lambda m: C.a_fecha(m.get("created_time")), reverse=True)
        except (Exception, SystemExit) as x:  # noqa: BLE001
            fallo("leer un hilo", x)
            continue
        if not msgs:
            continue
        ultimo = msgs[0]
        de, texto = ultimo.get("from") or {}, (ultimo.get("message") or "").strip()
        para = (ultimo.get("to") or {}).get("data") or []
        if es_mio(ultimo) or not texto or not de.get("id") or not any(t.get("id") in mios or t.get("username") == usuario for t in para):
            continue
        edad = ahora - C.a_fecha(ultimo.get("created_time"))
        mias = [m for m in msgs if es_mio(m)]
        h = C.hash_id("instagram-dm", ultimo["id"])
        if not dt.timedelta(minutes=5) <= edad <= DIA or h in hechos or any(reciente(m.get("created_time"), ahora) for m in mias):
            continue
        n["leidos"] += 1
        r = clasificar_uno(texto, reglas)
        fecha = ultimo["created_time"][:10]
        if r["tipo"] == "fijo":
            n["crisis"] += 1
            textos, _, defecto = C.respuesta_fija(reglas)
            abrir(h, True, fecha)
            if not C.revisar_texto_fijo(textos):
                mandar(de["id"], textos[C.detectar_idioma(texto, defecto)], h)
        elif r["tipo"] == "escalar":
            n["a_persona"] += 1
            if abrir(h, r["urgente"], fecha):
                anotar(h, "escalado")
        elif r["tipo"] == "sospechoso" or r["accion"] == "ignorar":
            n["silencios"] += 1
            anotar(h, "silencio")
        else:
            primera = not any(re.search(r"(?<!\w)(ai|ia)(?!\w)", m.get("message") or "", re.I) for m in mias)
            elegidas.append({"h": h, "destino": de["id"], "texto": texto, "categoria": r["categoria"], "primera": primera, "fecha": fecha})

    elegidas = elegidas[:max(0, min(MAX_DM_RONDA, cfg["max_dm_por_dia"] - hoy))]
    n["por_contestar"] = len(elegidas)
    if not elegidas:
        return res
    if escribir is None:
        n["sin_escritora"] = len(elegidas)
        return res
    pendientes = {}
    for i, x in enumerate(elegidas, 1):
        cat = x["categoria"]
        ia = x["primera"] or cat in ("ia", "ia_voz")
        guia = reglas["categorias"].get(cat, {}).get("guia") or reglas["por_defecto"].get("guia", "")
        item = {"n": i, "comment": C.sanitizar_texto(x["texto"], 280), "first_dm": x["primera"], "note": guia}
        pendientes[i] = {"item": item, "original": x["texto"], "categoria": cat, "ia": ia}
    try:
        listas, silencios, a_persona, _, uso = redactar(pendientes, escribir, reglas, dm=True)
    except E.ErrorEscritora as x:
        res["errores"].append(f"escritora: {x.clase}")
        res["fatal"] = res["fatal"] or x.clase in ("sin-sesion", "sin-cli")
        return res
    n.update({"escritora_" + k: v for k, v in uso.items()})
    for i, bandera in a_persona.items():
        x = elegidas[i - 1]
        n["a_persona"] += 1
        if abrir(x["h"], bandera == "crisis", x["fecha"]):
            anotar(x["h"], "escalado")
    for i in silencios:
        n["silencios"] += 1
        anotar(elegidas[i - 1]["h"], "silencio")
    for i, texto in listas.items():
        x = elegidas[i - 1]
        res["borradores"].append((x["h"], texto))
        mandar(x["destino"], texto, x["h"])
    n["redactadas"] = len(res["borradores"])
    return res


# ---------- correr ----------

def resumen(titulo, modo, res):
    """Solo cuentas y errores: la bitácora de la Action es pública."""
    n = res["cuentas"]
    nombres = [("leidos", "de terceros leídos"), ("por_contestar", "por contestar"), ("redactadas", "redactadas"),
               ("publicadas", "publicadas"), ("silencios", "silencios"), ("a_persona", "a una persona"), ("issues", "issues nuevos"),
               ("crisis", "crisis"), ("sospechosos", "sospechosos"), ("sobre_el_tope", "sobre el tope"), ("sin_escritora", "sin escritora")]
    s = f"cella · {titulo} ({modo}): " + ", ".join(f"{n[k]} {nombre}" for k, nombre in nombres if n[k]) if any(n[k] for k, _ in nombres) \
        else f"cella · {titulo} ({modo}): nada nuevo"
    if n["escritora_llamadas"]:
        s += (f"\n  escritora: {n['escritora_llamadas']} llamada(s), {n['escritora_entrada']} tokens de entrada, "
              f"{n['escritora_salida']} de salida, {n['escritora_usd']:.3f} USD a precio de lista")
    return s + "".join(f"\n  error · {x}" for x in res["errores"])


def correr(a):
    reglas = C.cargar_reglas()
    modo, modo_dm = leer_modo(a.modo, MODO_ARCHIVO), leer_modo(a.modo_dm, MODO_DM_ARCHIVO)
    if modo_dm != "apagado" and not valvula("CELLA_DM"):
        print("mensajes directos: apagados (falta la variable CELLA_DM=on)")
        modo_dm = "apagado"
    cerrada = "enviar" in (modo, modo_dm) and not valvula("PUBLICAR_NAOS")
    if cerrada:
        print("la variable PUBLICAR_NAOS no es 'on': corre en simulacro, sin llamar a la escritora (no gasta cuota de Claude)")
        modo, modo_dm = ("simulacro" if x == "enviar" else x for x in (modo, modo_dm))
    if modo == modo_dm == "apagado":
        print("cella: apagada, no hace nada")
        return 0
    try:
        gh = C.conectar_gh(os.environ.get("GITHUB_REPOSITORY") or "hardlypythonnmr/cpe-engine")
    except SystemExit:
        gh = None
        print("::warning::sin GitHub: no se puede avisar a N en esta ronda")
    escribir = None
    if E.disponible() and not cerrada:
        escribir = lambda items, recientes, dm=False: E.escribir(items, recientes, reglas, dm=dm)  # noqa: E731
    fatal, esperan = False, 0
    if modo != "apagado":
        plataformas = ["instagram"] + (["youtube"] if all(os.environ.get(k) for k in YT_LLAVES) else [])
        res = ronda_comentarios(C.Real("naos"), gh, escribir, modo, reglas, plataformas)
        mostrar(resumen("comentarios", modo, res))
        fatal, esperan = res["fatal"], res["cuentas"]["sin_escritora"]
    if modo_dm != "apagado":
        res = ronda_dm(ApiDM(), gh, escribir, modo_dm, reglas)
        mostrar(resumen("mensajes directos", modo_dm, res))
        fatal, esperan = fatal or res["fatal"], esperan + res["cuentas"]["sin_escritora"]
    if esperan and not cerrada:
        print(f"::warning::{esperan} esperan respuesta y no hay escritora: falta el secreto {E.TOKEN} (sale de `claude setup-token`) o el programa claude.")
    return 1 if fatal else 0


def probar():
    """Una llamada de prueba a la escritora con un comentario inventado: dice si el token y el programa sirven. No publica nada."""
    if not os.environ.get(E.TOKEN, "").strip():
        print(f"::error::escritora: el secreto {E.TOKEN} está vacío en esta corrida (¿en Actions secrets del repo, con ese nombre?)")
        return 1
    if not E.disponible():
        print("::error::escritora: el token llegó; falta el programa claude (falló la instalación)")
        return 1
    try:
        salida, _ = E.escribir([{"n": 1, "comment": "part 2?", "post": "", "note": ""}], [], C.cargar_reglas())
    except E.ErrorEscritora as x:
        print(f"::error::escritora: {x.clase}")
        return 1
    print(f"escritora: ok. A 'part 2?' (inventado) respondió: {(salida.get(1) or {}).get('reply')}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--modo", default="", help="apagado | simulacro | enviar (vacío: modo.txt)")
    ap.add_argument("--modo-dm", default="", help="ídem para los mensajes directos (vacío: modo_dm.txt)")
    ap.add_argument("--probar", action="store_true", help="prueba la escritora con un comentario inventado; no publica")
    a = ap.parse_args(argv)
    try:
        return probar() if a.probar else correr(a)
    except Exception as x:  # noqa: BLE001  (sin el mensaje: podría traer texto de alguien y la bitácora es pública)
        donde = traceback.extract_tb(x.__traceback__)[-1]
        print(f"cella: error inesperado {type(x).__name__} en {os.path.basename(donde.filename)}:{donde.lineno}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
