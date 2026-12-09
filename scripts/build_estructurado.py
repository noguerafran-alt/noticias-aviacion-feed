#!/usr/bin/env python3
"""Genera el cuerpo en texto plano con etiquetas del briefing diario
(para el Power Automate de franciscoluis.noguera@ypf.com).

Uso:
  python3 scripts/build_estructurado.py --fecha 2026-12-09 \
      --email-html /workspace/feed/2026-12-09/email.html \
      --out /workspace/feed/2026-12-09/estructurado.txt

Notas del día: se toman de noticias-feed.json las notas cuyo sourceUrl aparece
en el email.html del día (en ese orden). Alternativa: --notas N (las primeras N
notas del feed, que son las nuevas) o --urls archivo.txt (un URL por línea).
channel "web" -> NOTICIAS_PORTALES ; channel "x" -> NOTICIAS_X.

RESUMEN: briefing.summary del feed (o --resumen texto / --resumen-file).
ANÁLISIS: se extrae del email.html (sección "ANÁLISIS DEL DÍA") o se pasa con
--analisis-file.
Jet 54: indicadores.jet54. Estado: "Cierre nuevo" si jet54.updatedAt == fecha
del briefing, si no "Sin cierre nuevo" (forzable con --estado).

Cada campo sale en una sola línea, sin markdown, UTF-8.
"""
import argparse, html, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)


def one_line(s):
    s = html.unescape(str(s or ""))
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    return re.sub(r"\s+", " ", s).strip()


def html_to_lines(path):
    s = open(path, encoding="utf-8").read()
    s = re.sub(r"<(style|script).*?</\1>", "", s, flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</(p|div|tr|td|h\d|li)>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    return [l.strip() for l in s.split("\n") if l.strip()]


def analysis_from_html(path):
    lines = html_to_lines(path)
    for i, l in enumerate(lines):
        if l.upper().startswith("ANÁLISIS DEL DÍA") or l.upper().startswith("ANALISIS DEL DIA"):
            out = []
            for l2 in lines[i + 1:]:
                if l2.lower().startswith("ver todas las noticias"):
                    break
                out.append(l2)
            return one_line(" ".join(out))
    return ""


def urls_from_html(path):
    s = open(path, encoding="utf-8").read()
    urls = []
    for u in re.findall(r'href="([^"]+)"', s):
        u = html.unescape(u)
        if "mapa-negocio" in u:
            continue
        if u not in urls:
            urls.append(u)
    return urls


def fmt_num(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return ("%.1f" % v) if abs(v * 10 - round(v * 10)) < 1e-9 else str(v)
    return str(v)


def noticia_block(x):
    return [
        "[NOTICIA]",
        "Título: " + one_line(x.get("title")),
        "Fuente: " + one_line(x.get("source")),
        "Fecha: " + one_line(x.get("publishedAt"))[:10],
        "Resumen: " + one_line(x.get("summary")),
        "URL: " + one_line(x.get("sourceUrl")),
        "[/NOTICIA]",
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fecha", required=True, help="Fecha del briefing YYYY-MM-DD")
    ap.add_argument("--feed", default=os.path.join(REPO, "noticias-feed.json"))
    ap.add_argument("--email-html", help="email.html del día (para elegir notas y sacar el análisis)")
    ap.add_argument("--notas", type=int, help="Tomar las primeras N notas del feed")
    ap.add_argument("--urls", help="Archivo con un sourceUrl por línea")
    ap.add_argument("--resumen", help="Texto del resumen (default: briefing.summary)")
    ap.add_argument("--resumen-file")
    ap.add_argument("--analisis-file", help="Archivo con el texto del ANÁLISIS DEL DÍA")
    ap.add_argument("--estado", choices=["Cierre nuevo", "Sin cierre nuevo"])
    ap.add_argument("--audio", help="Nombre del MP3 (default resumen-<fecha>.mp3)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    feed = json.load(open(a.feed, encoding="utf-8"))
    notas = feed.get("noticias", [])
    by_url = {}
    for x in notas:
        by_url.setdefault(x.get("sourceUrl"), x)

    if a.urls:
        wanted = [l.strip() for l in open(a.urls, encoding="utf-8") if l.strip()]
    elif a.email_html:
        wanted = urls_from_html(a.email_html)
    elif a.notas:
        wanted = [x.get("sourceUrl") for x in notas[: a.notas]]
    else:
        sys.exit("Indicá --email-html, --urls o --notas para elegir las notas del día")

    sel, missing = [], []
    for u in wanted:
        if u in by_url:
            if by_url[u] not in sel:
                sel.append(by_url[u])
        else:
            missing.append(u)
    if missing:
        print("AVISO: URLs del día que no están en el feed:", *missing, sep="\n  ", file=sys.stderr)
    if not sel:
        sys.exit("No se encontró ninguna nota del día en el feed")

    web = [x for x in sel if x.get("channel") != "x"]
    xs = [x for x in sel if x.get("channel") == "x"]

    if a.resumen:
        resumen = a.resumen
    elif a.resumen_file:
        resumen = open(a.resumen_file, encoding="utf-8").read()
    else:
        resumen = feed.get("briefing", {}).get("summary", "")

    if a.analisis_file:
        analisis = open(a.analisis_file, encoding="utf-8").read()
    elif a.email_html:
        analisis = analysis_from_html(a.email_html)
    else:
        analisis = ""
    if not one_line(analisis):
        print("AVISO: análisis vacío; pasalo con --analisis-file", file=sys.stderr)

    j = feed.get("indicadores", {}).get("jet54", {})
    estado = a.estado or ("Cierre nuevo" if str(j.get("updatedAt", ""))[:10] == a.fecha else "Sin cierre nuevo")
    audio = a.audio or ("resumen-%s.mp3" % a.fecha)

    out = ["[BRIEFING_INICIO]", "[FECHA]", a.fecha, "[/FECHA]", "[JET54]",
           "Producto: Jet 54 USGC",
           "Precio: " + fmt_num(j.get("cpg")),
           "Unidad: cpg",
           "Fecha cotización: " + str(j.get("fecha", "")),
           "Variación: " + fmt_num(j.get("change_from_prev")),
           "Estado: " + estado,
           "[/JET54]", "[RESUMEN]", one_line(resumen), "[/RESUMEN]", "[NOTICIAS_PORTALES]"]
    for x in web:
        out += noticia_block(x)
    out += ["[/NOTICIAS_PORTALES]", "[NOTICIAS_X]"]
    for x in xs:
        out += noticia_block(x)
    out += ["[/NOTICIAS_X]", "[ANALISIS]", one_line(analisis), "[/ANALISIS]",
            "[AUDIO]", "Archivo: " + audio, "[/AUDIO]", "[BRIEFING_FIN]"]

    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(out) + "\n")
    print("OK %s | portales=%d x=%d total=%d | jet54 %s cpg %s (%s)" % (
        a.out, len(web), len(xs), len(sel), fmt_num(j.get("cpg")), j.get("fecha"), estado))


if __name__ == "__main__":
    main()
