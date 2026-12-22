#!/usr/bin/env python3
"""validar.py: run it before committing a batch.

  python3 validar.py             every banked line: shape, blanks, language, veto list, no duplicates, and each channel's own
                                 output control on the line as it would go out. Exit 1 on any problem.
  python3 validar.py --faltan    the commentable posts of the next 10 days that still have no lines of their own, with captions.
                                 (--desde AAAA-MM-DD and --dias N change the window.)
No network, no secret. It reads the banks and cola/aprobar/*/pieza.json, never media.
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
MOTOR = os.path.normpath(os.path.join(AQUI, ".."))
COLA = os.path.normpath(os.path.join(MOTOR, "..", "cola", "aprobar"))
for carpeta in (AQUI, os.path.join(MOTOR, "responder_sara"), os.path.join(MOTOR, "comentarios")):
    sys.path.insert(0, carpeta)

import lotes as L  # noqa: E402
import veto as V  # noqa: E402
import banco_sara as BS  # noqa: E402
import cella as A  # noqa: E402
import comentarios as C  # noqa: E402
import responder_sara as S  # noqa: E402

R = S.R
IDIOMAS = {"sara": ("es", "en", "ar", "he", "ru", "ja"), "cella": ("es", "en")}
HUECOS = {"sara": {"nombre", "e", "donde", "plan"}, "cella": {"nombre"}}
CLAVES_POST = {"sara": set(BS.DEL_POST) | {"*"}, "cella": {"praise", "emoji", "greeting", "what", "who", "when", "where", "music", "open", "*"}}
MAX_PALABRAS = 10   # Sara's Spanish and English lines stay short
NOMBRE = "Maximiliano"
CORTA = {"es": "la silla aprueba.", "en": "the chair approves."}   # a one-sentence middle, to try openers and closers with


def textos(nodo, ruta):
    """(path, string) of every string under a node; anything that is not a dict, list or string is reported as a path with None."""
    if isinstance(nodo, str):
        yield ruta, nodo
    elif isinstance(nodo, list):
        for i, x in enumerate(nodo):
            yield (ruta + (i,), x) if isinstance(x, str) else (ruta + (i,), None)
    elif isinstance(nodo, dict):
        for k, v in nodo.items():
            yield from textos(v, ruta + (k,))
    else:
        yield ruta, None


def abrir_json(ruta, errores):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        errores.append(f"{os.path.relpath(ruta, AQUI)}: no se puede leer ({e})")
        return None


def llenos_sara(plantilla, lang):
    """The line with its blanks filled by every stretch of the calendar (only one when it names no place or plan)."""
    tramos = R.CAL["tramos"] + [R.CAL["por_defecto"]] if re.search(r"\{(donde|plan)\}", plantilla) else [R.CAL["por_defecto"]]
    for t in tramos:
        lugar = R.CAL["lugares"][t["lugar"]]
        yield (plantilla.replace("{nombre}", NOMBRE).replace("{e}", "corazón").replace("{donde}", lugar.get(lang, lugar["en"]))
               .replace("{plan}", t["plan"].get(lang, t["plan"]["en"])))


def control_sara(plantilla, lang, cat, tag):
    """[] or the reason this line could never go out."""
    con_tag = cat not in R.SIN_BIO and not re.search(R.MENCION_BIO, plantilla, re.I)
    entera = L.unir(plantilla, tag if con_tag else "")
    for linea in llenos_sara(entera, lang):
        if "{" in linea or not S.control(linea, cat):
            return [f"no pasa el control de salida como '{cat}' (bio, largo o enlace)"]
        motivo = V.vetado(linea, "sara", cat)
        if motivo:
            return [motivo]
    return []


def forma_sara(texto, grupo):
    """[] or why a Spanish or English line is not in her short, flirty shape (the code adds the wink; tags carry their own)."""
    mal = []
    if grupo in ("bio", "guino"):
        return [] if texto.endswith(BS.GUINO) else ["tiene que terminar en el guiño"]
    if BS.GUINO in texto:
        mal.append("el guiño lo pone el código, aquí no va")
    if grupo in ("medio", "tema", "franja", "post") and len(re.findall(r"[\w']+", re.sub(r"\{\w+\}", "x", texto))) > MAX_PALABRAS:
        mal.append(f"larga (más de {MAX_PALABRAS} palabras)")
    return mal


def control_cella(plantilla, categoria, reglas, ia=False):
    linea = plantilla.replace("{nombre}", NOMBRE)
    mal = A.fallas(A.firmar(linea, reglas["control_respuesta"]["firma"]), "", categoria, reglas, set(), ia)
    motivo = V.vetado(linea, "cella")
    if motivo:
        mal.append(motivo)
    if linea[:1].isupper() and not linea.startswith(NOMBRE):
        mal.append("Cella empieza en minúscula")
    return mal


def revisar_general(canal, general, errores):
    reglas = C.cargar_reglas()
    for lang in ("es", "en"):
        if not isinstance(general.get(lang), dict):
            errores.append(f"{canal}/general.json: falta el idioma {lang}")
    for lang, grupos in general.items():
        if not isinstance(grupos, dict):
            continue
        if lang not in IDIOMAS[canal]:
            errores.append(f"{canal}/general.json: idioma desconocido {lang}")
            continue
        medios = grupos.get("medio") or {}
        tag = ((grupos.get("bio") or {}).get("*") or [""])[0]
        primero = (medios.get("praise") or [""])[0]
        for ruta, texto in textos(grupos, (lang,)):
            donde = f"{canal}/general.json {'/'.join(map(str, ruta))}"
            if texto is None:
                errores.append(f"{donde}: tiene que ser texto")
                continue
            grupo, cat = ruta[1], ruta[2] if len(ruta) > 3 else ""
            if not texto:
                if grupo not in ("apertura", "pregunta"):
                    errores.append(f"{donde}: vacía")
                continue
            mal = [f"hueco desconocido {{{h}}}" for h in re.findall(r"\{(.*?)\}", texto) if h not in HUECOS[canal]]
            if V.idioma_mal(texto, lang) and not (grupo == "apertura" and not re.search(r"\w", re.sub(r"\{\w+\}", "", texto))):
                mal.append(V.idioma_mal(texto, lang))
            if canal == "sara":
                if grupo == "medio" and cat in R.BANK["categories"] and cat not in BS.FIJAS:
                    mal += control_sara(texto, lang, cat, tag)
                elif grupo == "tema":
                    mal += control_sara(texto, lang, "praise", tag)
                elif grupo == "bio":
                    mal += control_sara(L.unir(primero, texto), lang, "praise", "")
                elif grupo in ("apertura", "franja", "pregunta", "guino"):
                    junto = L.unir(texto, primero) if grupo == "apertura" else L.unir(primero, texto)
                    mal += control_sara(junto, lang, "praise", tag)
                else:
                    mal.append("grupo o categoría que nadie usa")
                if lang in ("es", "en"):
                    mal += forma_sara(texto, grupo)
            else:
                if grupo == "medio":
                    mal += control_cella(texto, "ia" if cat == "ia" else "general", reglas, cat == "ia")
                elif grupo == "tema":
                    mal += control_cella(texto, "general", reglas)
                elif grupo == "apertura":
                    mal += control_cella(L.unir(texto, CORTA[lang]), "general", reglas)
                elif grupo == "franja":
                    mal += control_cella(L.unir(CORTA[lang], texto), "general", reglas)
                elif grupo == "primera":
                    mal += control_cella(L.unir(CORTA[lang], texto), "general", reglas, True)
                else:
                    mal.append("grupo que nadie usa")
            errores.extend(f"{donde}: {m} :: {texto}" for m in mal)


def revisar_posts(canal, ruta, general, errores, vistas):
    reglas = C.cargar_reglas()
    d = abrir_json(ruta, errores)
    if d is None:
        return
    nombre = os.path.basename(ruta)
    claves = {}
    for p in d.get("posts", []):
        quien = f"{canal}/{nombre} {p.get('slug', '?')}"
        k = L.clave_caption(p.get("caption", ""))
        if not p.get("slug") or (len(k) < 12 and not p.get("media_id")):
            errores.append(f"{quien}: falta slug, o el caption es muy corto para encontrar la publicación")
        for otra, slug in claves.items():
            if k and (k.startswith(otra) or otra.startswith(k)) and min(len(k), len(otra)) >= 40 and slug != p.get("slug"):
                errores.append(f"{quien}: su caption empieza igual que el de {slug}")
        claves[k] = p.get("slug")
        for lang in ("es", "en"):
            lineas = p.get(lang)
            if not isinstance(lineas, dict) or not lineas:
                errores.append(f"{quien}: faltan las líneas en {lang}")
                continue
            tag = (((general.get(lang) or {}).get("bio") or {}).get("*") or [""])[0]
            for clave, lista in lineas.items():
                if clave not in CLAVES_POST[canal]:
                    errores.append(f"{quien} {lang}: la clave '{clave}' no la usa nadie (valen {', '.join(sorted(CLAVES_POST[canal]))})")
                    continue
                for texto in lista if isinstance(lista, list) else [None]:
                    if not isinstance(texto, str) or not texto:
                        errores.append(f"{quien} {lang}/{clave}: tiene que ser una lista de texto")
                        continue
                    mal = [f"hueco desconocido {{{h}}}" for h in re.findall(r"\{(.*?)\}", texto) if h not in HUECOS[canal]]
                    if V.idioma_mal(texto, lang):
                        mal.append(V.idioma_mal(texto, lang))
                    if canal == "sara":
                        mal += control_sara(texto, lang, "praise" if clave == "*" else clave, tag) + forma_sara(texto, "post")
                    else:
                        mal += control_cella(texto, "general", reglas)
                    errores.extend(f"{quien} {lang}/{clave}: {m} :: {texto}" for m in mal)
                    previa = vistas.setdefault(L.plano(texto), (p.get("slug"), clave))
                    if previa != (p.get("slug"), clave):
                        errores.append(f"{quien} {lang}/{clave}: línea repetida (ya está en {previa[0]} {previa[1]}) :: {texto}")


def problemas(base=AQUI):
    """(list of problems, {channel: number of lines})."""
    errores, cuenta = [], {}
    for canal in ("sara", "cella"):
        general = abrir_json(os.path.join(base, canal, "general.json"), errores)
        if general is None:
            continue
        revisar_general(canal, general, errores)
        vistas = {}   # middles and post lines: each one exists once
        for lang, grupos in general.items():
            if isinstance(grupos, dict):
                for grupo in ("medio", "tema"):
                    for ruta, texto in textos(grupos.get(grupo) or {}, (lang, grupo)):
                        if texto:
                            previa = vistas.setdefault(L.plano(texto), ("general.json", "/".join(map(str, ruta))))
                            if previa[1] != "/".join(map(str, ruta)):
                                errores.append(f"{canal}/general.json {'/'.join(map(str, ruta))}: línea repetida (ya está en {previa[1]}) :: {texto}")
        archivos = sorted(glob.glob(os.path.join(base, canal, "posts-*.json")), reverse=True)
        slugs_vistos = set()
        for ruta in archivos:   # a newer batch may repeat a post of an older one: the newest wins, so only new slugs share `vistas`
            d = abrir_json(ruta, [])
            slugs = {p.get("slug") for p in (d or {}).get("posts", [])}
            revisar_posts(canal, ruta, general, errores, vistas if not slugs & slugs_vistos else dict(vistas))
            slugs_vistos |= slugs
        entradas = [p for f in archivos for p in (abrir_json(f, []) or {}).get("posts", [])]
        cuenta[canal] = sum(1 for nodo in [general] + [{k: v for k, v in p.items() if k in ("es", "en")} for p in entradas]
                            for _, t in textos(nodo, ()) if t and len(t) > 3 and " " in t)
    return errores, cuenta


def piezas(desde, dias, cola=COLA):
    """The posts of NAOS and Sara that can be commented on and go out in the window: (channel, date, slug, channels, caption)."""
    hasta = (dt.date.fromisoformat(desde) + dt.timedelta(days=dias)).isoformat()
    filas = []
    for ruta in glob.glob(os.path.join(cola, "*", "pieza.json")):
        try:
            with open(ruta, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        fecha, canales = d.get("sale_utc") or "", d.get("canales") or []
        canales = canales if isinstance(canales, list) else [canales]
        if d.get("marca") == "mercury" or not desde <= fecha[:10] < hasta or not set(canales) & {"reel", "imagen", "carrusel"}:
            continue
        filas.append(("sara" if d.get("marca") == "sara" else "cella", fecha, d.get("slug") or os.path.basename(os.path.dirname(ruta)),
                      "/".join(canales), re.sub(r"\s+", " ", d.get("caption") or "").strip()))
    return sorted(filas, key=lambda x: (x[0], x[1]))


def faltantes(desde, dias, base=AQUI, cola=COLA):
    """The posts of the window with no lines of their own (or matched to another post's)."""
    bancos = {canal: L.cargar(canal, base) for canal in ("sara", "cella")}
    out = []
    for fila in piezas(desde, dias, cola):
        entrada = bancos[fila[0]].post(fila[4]) if bancos[fila[0]] else None
        if entrada is None or entrada.get("slug") != fila[2]:
            out.append(fila)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--faltan", action="store_true", help="publicaciones de la ventana sin líneas propias")
    ap.add_argument("--desde", default=dt.datetime.now(dt.timezone.utc).date().isoformat())
    ap.add_argument("--dias", type=int, default=10)
    a = ap.parse_args(argv)
    if a.faltan:
        todas, faltan = piezas(a.desde, a.dias), faltantes(a.desde, a.dias)
        print(f"{len(faltan)} de {len(todas)} publicaciones sin líneas propias desde {a.desde}, {a.dias} días")
        for canal, fecha, slug, canales, caption in faltan:
            print(f"- [{canal}] {slug} · {fecha} · {canales}\n  {caption[:400]}")
        return 0
    errores, cuenta = problemas()
    for e in errores:
        print(e)
    print(f"{len(errores)} problema(s); líneas: " + ", ".join(f"{k} {v}" for k, v in cuenta.items()))
    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
