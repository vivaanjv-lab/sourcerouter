#!/usr/bin/env python3
"""Render entitymap.html from entitymap.json.

EntityMap v1.0 says the HTML companion is generated from the JSON and must not be
maintained independently. This is that generator: edit entitymap.json, then run

    python3 site/build_entitymap.py

No dependencies, no network.
"""
import html
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
JSON_PATH = HERE / "entitymap.json"
OUT_PATH = HERE / "entitymap.html"

SCHEMA_TYPE = {
    "Person": "Person",
    "Organization": "Organization",
    "SoftwareProduct": "SoftwareApplication",
    "ProprietaryTerm": "DefinedTerm",
    "Concept": "DefinedTerm",
    "Methodology": "DefinedTerm",
}

STYLE = """
  :root{
    --bg:#0c0c11; --panel:#13131b;
    --line:rgba(255,255,255,.10);
    --fg:#ececf3; --dim:#9a9aad; --dim-2:#66667a;
    --accent:#8fd6b4; --accent-line:rgba(143,214,180,.34);
    --mono:ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace;
    --sans:-apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,Helvetica,Arial,sans-serif;
  }
  *{box-sizing:border-box;margin:0;padding:0}
  html{-webkit-text-size-adjust:100%}
  body{background:var(--bg);color:var(--fg);font-family:var(--sans);line-height:1.65;overflow-x:hidden;
    -webkit-font-smoothing:antialiased}
  a{color:var(--accent);text-decoration:none;border-bottom:1px solid var(--accent-line)}
  :focus-visible{outline:2px solid var(--accent);outline-offset:3px}
  .wrap{max-width:760px;margin:0 auto;padding:0 20px 72px}
  .top{display:flex;align-items:center;gap:12px;padding:18px 0;border-bottom:1px solid var(--line)}
  .top a{display:inline-flex;align-items:center;min-height:44px;font-size:14px;color:var(--dim);border:0}
  .top a:hover{color:var(--fg)}
  .top .who{margin-left:auto;font-family:var(--mono);font-size:11px;letter-spacing:.16em;
    text-transform:uppercase;color:var(--dim-2)}
  .lab{font-family:var(--mono);font-size:11px;letter-spacing:.18em;text-transform:uppercase;color:var(--accent);padding-top:40px}
  h1{font-size:clamp(28px,7.4vw,40px);line-height:1.1;letter-spacing:-.03em;font-weight:600;margin-top:10px}
  .sub{margin-top:14px;color:var(--dim);font-size:16px;max-width:62ch}
  .meta{margin-top:18px;font-family:var(--mono);font-size:11.5px;letter-spacing:.08em;color:var(--dim-2);
    display:flex;flex-wrap:wrap;gap:4px 18px}
  .meta a{border:0;display:inline-flex;align-items:center;min-height:44px}
  nav.toc{margin-top:26px;padding:14px 0;border-top:1px solid var(--line);border-bottom:1px solid var(--line);
    display:flex;flex-wrap:wrap;gap:2px 16px}
  nav.toc a{font-family:var(--mono);font-size:12px;letter-spacing:.04em;display:inline-flex;align-items:center;
    min-height:44px;min-width:44px;padding:0 6px;border:0;color:var(--dim)}
  nav.toc a:hover{color:var(--fg)}
  section.ent{margin-top:44px;scroll-margin-top:20px}
  .type{font-family:var(--mono);font-size:10.5px;letter-spacing:.16em;text-transform:uppercase;color:var(--dim-2)}
  h2{font-size:clamp(22px,5.6vw,30px);letter-spacing:-.02em;font-weight:600;margin-top:6px}
  .id{font-family:var(--mono);font-size:11px;color:var(--dim-2);margin-left:8px;letter-spacing:.06em}
  .desc{margin-top:10px;font-size:15.5px;color:var(--fg);max-width:64ch}
  .rels{margin-top:12px;display:flex;flex-wrap:wrap;gap:6px 10px;font-family:var(--mono);font-size:11.5px;color:var(--dim-2)}
  .rels .r{display:inline-flex;align-items:center;gap:8px;min-height:44px}
  .rels .r a{display:inline-flex;align-items:center;min-height:44px}
  .rels .p{color:var(--accent);letter-spacing:.1em}
  blockquote{margin-top:16px;padding:14px 16px;background:var(--panel);border:1px solid var(--line);
    border-radius:12px;font-size:15px;color:var(--fg)}
  blockquote p{overflow-wrap:break-word}
  cite{display:block;margin-top:10px;font-style:normal;font-size:12.5px;color:var(--dim-2);line-height:1.5}
  cite a{display:inline-flex;align-items:center;min-height:44px;border-bottom-color:transparent}
  cite a:hover{border-bottom-color:var(--accent-line)}
  footer{margin-top:56px;padding-top:18px;border-top:1px solid var(--line);display:flex;flex-wrap:wrap;gap:6px 18px;
    font-family:var(--mono);font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--dim-2)}
  footer a{display:inline-flex;align-items:center;min-height:44px;min-width:44px;padding:0 4px;border:0}
  footer a:hover{color:var(--accent)}
"""


def esc(value):
    return html.escape(str(value), quote=True)


def jsonld(entity, publisher):
    node = {
        "@context": "https://schema.org",
        "@type": SCHEMA_TYPE.get(entity["@type"], "Thing"),
        "@id": f"https://vivaanvora.tech/entitymap.json#{entity['entityId']}",
        "name": entity["name"],
        "description": entity["description"],
    }
    if entity["@type"] in ("SoftwareProduct", "Person"):
        node["author"] = {"@type": "Person", "name": publisher["name"], "url": publisher["url"]}
    if entity.get("alternateName"):
        node["alternateName"] = entity["alternateName"]
    if entity["@type"] == "SoftwareProduct":
        node["applicationCategory"] = "DeveloperApplication"
        node["isAccessibleForFree"] = True
    return json.dumps(node, indent=2, ensure_ascii=False)


def render(data):
    pub = data["publisher"]
    ids = {e["entityId"] for e in data["entities"]}
    by_id = {e["entityId"]: e for e in data["entities"]}

    toc = "\n".join(
        f'      <a href="#{esc(e["entityId"])}">{esc(e["name"])}</a>' for e in data["entities"]
    )

    parts = []
    for e in data["entities"]:
        rels = ""
        if e.get("relations"):
            rows = []
            for r in e["relations"]:
                target = r["targetName"]
                if r.get("targetId") in ids:
                    target = f'<a href="#{esc(r["targetId"])}">{esc(r["targetName"])}</a>'
                conf = f' <span class="p">{esc(r["confidence"])}</span>' if r.get("confidence") else ""
                rows.append(
                    f'<span class="r"><span class="p">{esc(r["predicate"])}</span> {target}{conf}</span>'
                )
            rels = f'\n      <div class="rels">{"".join(rows)}</div>'

        chunks = []
        for c in e["hasChunks"]:
            chunks.append(
                f'''      <blockquote data-publisher="{esc(c["publisher"])}">
        <p>{esc(c["text"])}</p>
        <cite><a href="{esc(c["sourceUrl"])}">{esc(c["pageTitle"])}</a> — published by {esc(c["publisher"])}</cite>
      </blockquote>'''
            )

        parts.append(
            f'''    <section class="ent" id="{esc(e["entityId"])}">
      <div class="type">{esc(e["@type"])}<span class="id">{esc(e["entityId"])}</span></div>
      <h2>{esc(e["name"])}</h2>
      <p class="desc">{esc(e["description"])}</p>{rels}
{chr(10).join(chunks)}
      <script type="application/ld+json">
{jsonld(e, pub)}
      </script>
    </section>'''
        )

    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EntityMap — Vivaan Vora</title>
<meta name="description" content="The entities this site covers, each with quoted evidence and typed relations, published as entitymap.json against the EntityMap v1.0 specification.">
<link rel="canonical" href="https://vivaanvora.tech/entitymap.html">
<link rel="alternate" type="application/json" href="https://vivaanvora.tech/entitymap.json">
<link rel="entitymap" type="application/json" href="https://vivaanvora.tech/entitymap.json">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<style>{STYLE}</style>
</head>
<body>
<div class="wrap">
  <div class="top">
    <a href="/">← Vivaan Vora</a>
    <span class="who">entitymap</span>
  </div>

  <div class="lab">generated from entitymap.json</div>
  <h1>EntityMap</h1>
  <p class="sub">The things this site covers, what each one is, and the passages on the site that support the
    description, quoted word for word. This page is generated from the JSON file next to it and never edited by hand.</p>
  <div class="meta">
    <span>publisher {esc(pub["name"])}</span>
    <span>version {esc(data["version"])}</span>
    <span>generated {esc(data["generated"])}</span>
    <a href="/entitymap.json">entitymap.json</a>
  </div>

  <nav class="toc">
{toc}
  </nav>

{chr(10).join(parts)}

  <footer>
    <a href="/">Home</a>
    <a href="/sourcerouter">sourcerouter</a>
    <a href="/ai-info">AI info</a>
    <a href="/sitemap">Sitemap</a>
    <a href="/entitymap.json">entitymap.json</a>
  </footer>
</div>
</body>
</html>
'''


def main():
    data = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    OUT_PATH.write_text(render(data), encoding="utf-8")
    print(f"wrote {OUT_PATH.name} from {JSON_PATH.name}: {len(data['entities'])} entities")


if __name__ == "__main__":
    main()
