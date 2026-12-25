import datetime, html, json, os, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

API = "https://api.github.com"
TOKEN = os.environ["STATS_TOKEN"]
ORGS = os.environ.get("STATS_ORGS", "").split()
COLORS = {"Lua": "#5b6cff", "Vue": "#41b883", "HTML": "#e34c26", "JavaScript": "#f1e05a",
          "TypeScript": "#3178c6", "Python": "#3572a5", "CSS": "#663399", "SCSS": "#c6538c",
          "Shell": "#89e051", "PowerShell": "#4f8fd6", "C": "#a8b9cc", "Go": "#00add8", "Rust": "#dea584",
          "Java": "#b07219", "PHP": "#4f5d95"}


def get(url):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {TOKEN}", "User-Agent": "stats-card",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req) as r:
        body = r.read()
        return r.status, (json.loads(body) if body else None)


def list_repos(path):
    repos, page = [], 1
    while True:
        _, batch = get(f"{API}/{path}&per_page=100&page={page}")
        repos += batch
        if len(batch) < 100:
            return repos
        page += 1


def code_lines(repo):
    try:
        status, weeks = get(f"{API}/repos/{repo['full_name']}/stats/code_frequency")
    except urllib.error.HTTPError as e:
        return "error", []
    if status == 202:
        return "pending", []
    return "ok", weeks or []


def collect():
    repos = list_repos("user/repos?affiliation=owner")
    for org in ORGS:
        repos += list_repos(f"orgs/{org}/repos?type=all")
    repos = [r for r in repos if not r["fork"] and not r["name"].startswith("MitsukiL2")]
    langs, months, lines, errors, todo = {}, {}, 0, 0, repos
    with ThreadPoolExecutor(6) as pool:
        for _, found in pool.map(lambda r: get(r["languages_url"]), repos):
            for k, v in found.items():
                langs[k] = langs.get(k, 0) + v
        for _ in range(8):
            retry = []
            for r, (state, weeks) in zip(todo, pool.map(code_lines, todo)):
                if state == "ok":
                    for ts, add, rem in weeks:
                        lines += add + rem
                        m = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m")
                        months[m] = months.get(m, 0) + add - rem
                elif state == "pending":
                    retry.append(r)
                else:
                    errors += 1
            todo = retry
            if not todo:
                break
            time.sleep(5)
    print(f"repos={len(repos)} pending={len(todo)} errors={errors}", file=sys.stderr)
    if todo:
        sys.exit("stats GitHub incomplètes, relancer")
    return lines, langs, months


def last_12(months, today):
    y, m, out = today.year, today.month, []
    for _ in range(12):
        out.append((f"{y}-{m:02d}", months.get(f"{y}-{m:02d}", 0)))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return out[::-1]


def calendar(months, today, W, y0):
    MONTHS = "Janv Févr Mars Avr Mai Juin Juil Août Sept Oct Nov Déc".split()
    cells = last_12(months, today)
    peak = max(v for _, v in cells) or 1
    gap, x0 = 8, 36
    cw = (W - 2 * x0 - gap * 11) / 12
    out = [f'<line x1="{x0}" y1="{y0}" x2="{W - x0}" y2="{y0}" stroke="#ffffff" stroke-opacity=".1"/>',
           f'<text x="{x0}" y="{y0 + 32}" class="lbl">ACTIVITÉ · 12 DERNIERS MOIS</text>',
           f'<text x="{W - x0}" y="{y0 + 32}" class="muted" font-size="11" text-anchor="end">lignes modifiées par mois</text>']
    for i, (key, v) in enumerate(cells):
        x, r, y, h = x0 + i * (cw + gap), v / peak, y0 + 46, 44
        top = v == peak and v > 0
        lvl = max(4, h * r) if v else 0
        out.append(f'<g class="pop" style="animation-delay:{.3 + i * .05:.2f}s">'
                   f'<clipPath id="c{i}"><rect x="{x:.1f}" y="{y}" width="{cw:.1f}" height="{h}" rx="12"/></clipPath>'
                   + (f'<rect x="{x - 3:.1f}" y="{y - 3}" width="{cw + 6:.1f}" height="{h + 6}" rx="15" fill="#fff" fill-opacity=".18" filter="url(#glow)"/>' if top else "")
                   + f'<rect x="{x:.1f}" y="{y}" width="{cw:.1f}" height="{h}" rx="12" fill="#0a0a0a" fill-opacity=".75"/>'
                   f'<g clip-path="url(#c{i})">'
                   f'<rect class="lvl" style="animation-delay:{.4 + i * .05:.2f}s" x="{x:.1f}" y="{y + h - lvl:.1f}" width="{cw:.1f}" height="{lvl:.1f}" fill="url(#silver)" fill-opacity="{.25 + .55 * r:.2f}"/>'
                   f'<rect x="{x:.1f}" y="{y}" width="{cw:.1f}" height="{h / 2}" fill="url(#gloss)"/></g>'
                   f'<rect x="{x + .5:.1f}" y="{y + .5}" width="{cw - 1:.1f}" height="{h - 1}" rx="11.5" fill="none" stroke="url(#rim)" stroke-opacity="{.9 if top else .45}"/>'
                   + (f'<text x="{x + cw / 2:.1f}" y="{y + 27}" class="cell">{human(v)}</text>' if v else f'<text x="{x + cw / 2:.1f}" y="{y + 27}" class="cell" fill-opacity=".3">–</text>')
                   + f'<text x="{x + cw / 2:.1f}" y="{y + h + 20}" class="mon"{" style=\"fill:#fff;font-weight:600\"" if top else ""}>{MONTHS[int(key[5:]) - 1]}</text></g>')
    return "".join(out)


def human(n):
    return f"{n / 1e6:.2f}M".replace(".", ",") if n >= 1e6 else f"{n / 1e3:.0f}K" if n >= 1e3 else str(n)


def background(W, H):
    import math
    layers = [(140, 16, 2, 20, .10, 7), (205, 22, 3, 28, .08, 9), (270, 18, 2, 16, .09, 6), (330, 26, 1, 34, .07, 11), (385, 14, 3, 22, .08, 8)]
    out = []
    for n, (base, amp, k, dur, op, bob) in enumerate(layers):
        pts = [(x, base * H / 432 + amp * math.sin(2 * math.pi * k * x / W + n)) for x in range(0, 2 * W + 1, 15)]
        line = "M" + " L".join(f"{x} {y:.1f}" for x, y in pts)
        rev = "reverse" if n % 2 else "normal"
        out.append(f'<g class="bob" style="animation-duration:{bob}s"><g class="wave" style="animation-duration:{dur}s;animation-direction:{rev}">'
                   f'<path d="{line} L{2 * W} {H} L0 {H} Z" fill="url(#wavefill)" fill-opacity="{op * 4:.2f}"/>'
                   f'<path d="{line}" fill="none" stroke="#e5e7eb" stroke-opacity="{op * 2.5:.2f}" stroke-width="1.2"/></g></g>')
    return "".join(out)


def render(lines, langs, months, today):
    W, H = 900, 432
    total = sum(langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: -kv[1])[:6]
    rows = [(k, v / total * 100, COLORS.get(k, "#8b949e")) for k, v in top]
    other = 100 - sum(p for _, p, _ in rows)
    if other >= 0.05:
        rows.append(("Autres", other, "#8b949e"))
    track_x, track_w, maxp = 520, 270, rows[0][1] if rows else 1
    ICONS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons.json"))) if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons.json")) else {}
    bars = []
    for i, (name, pct, col) in enumerate(rows):
        y = 80 + i * 30
        w = max(8, track_w * pct / maxp)
        pct_fr = f"{pct:.1f}".replace(".", ",")
        bars.append(
            (f'<svg x="386" y="{y - 9}" width="18" height="18" viewBox="0 0 24 24"><path fill="{col}" d="{ICONS[name]}"/></svg>' if name in ICONS else f'<circle cx="395" cy="{y}" r="5" fill="{col}"/>') + f'<text x="414" y="{y + 5}" class="name">{html.escape(name)}</text>'
            f'<rect x="{track_x}" y="{y - 4}" width="{track_w}" height="8" rx="4" fill="#000" fill-opacity=".45" stroke="#fff" stroke-opacity=".1"/>'
            f'<rect class="bar" style="animation-delay:{i * .08:.2f}s" x="{track_x}" y="{y - 4}" width="{w:.1f}" height="8" rx="4" fill="url(#accent)"/>'
            f'<text x="{W - 36}" y="{y + 5}" class="pct">{pct_fr} %</text>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif">
<defs>
  <clipPath id="card"><rect width="{W}" height="{H}" rx="16"/></clipPath>
  <filter id="blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="50"/></filter>
  <linearGradient id="accent" x1="0" x2="1"><stop offset="0" stop-color="#ffffff"/><stop offset=".55" stop-color="#a1a1aa"/><stop offset="1" stop-color="#e4e4e7"/></linearGradient>
  <linearGradient id="sweep" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".07"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
  <linearGradient id="base" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#050505"/><stop offset=".6" stop-color="#141414"/><stop offset="1" stop-color="#0b0b0b"/></linearGradient>
  <linearGradient id="wavefill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d4d4d8" stop-opacity=".5"/><stop offset=".35" stop-color="#71717a" stop-opacity=".15"/><stop offset="1" stop-color="#000" stop-opacity="0"/></linearGradient>
  <linearGradient id="silver" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fafafa"/><stop offset=".5" stop-color="#a1a1aa"/><stop offset="1" stop-color="#52525b"/></linearGradient>
  <linearGradient id="rim" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff"/><stop offset=".5" stop-color="#52525b"/><stop offset="1" stop-color="#d4d4d8"/></linearGradient>
  <linearGradient id="gloss" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".12"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
  <filter id="glow" x="-30%" y="-60%" width="160%" height="220%"><feGaussianBlur stdDeviation="6"/></filter>
  <pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="#fff" fill-opacity=".05"/></pattern>
  <style>
    .orb {{ animation: drift 14s ease-in-out infinite alternate; }}
    .o2 {{ animation-duration: 18s; animation-direction: alternate-reverse; }}
    .o3 {{ animation-duration: 22s; }}
    @keyframes drift {{ 0% {{ transform: translate(0,0); }} 50% {{ transform: translate(160px,40px); }} 100% {{ transform: translate(-60px,-30px); }} }}
    .sweep {{ animation: sweep 7s ease-in-out infinite; }}
    @keyframes sweep {{ 0% {{ transform: translateX(-400px); }} 60%,100% {{ transform: translateX({W + 100}px); }} }}
    .wave {{ animation: flow 20s linear infinite; }}
    @keyframes flow {{ from {{ transform: translateX(0); }} to {{ transform: translateX(-{W}px); }} }}
    .bob {{ animation: bob 8s ease-in-out infinite alternate; }}
    @keyframes bob {{ from {{ transform: translateY(-8px); }} to {{ transform: translateY(8px); }} }}
    .lvl {{ transform-box: fill-box; transform-origin: bottom; animation: rise 1.2s cubic-bezier(.2,.8,.2,1) both; }}
    @keyframes rise {{ from {{ transform: scaleY(0); }} }}
    .bar {{ transform-box: fill-box; transform-origin: left; animation: grow 1.2s cubic-bezier(.2,.8,.2,1) both; }}
    @keyframes grow {{ from {{ transform: scaleX(0); }} }}
    .fade {{ animation: fade .8s ease-out both; }}
    @keyframes fade {{ from {{ opacity: 0; transform: translateY(6px); }} }}
    .pop {{ animation: fade .6s ease-out both; }}
    .cell {{ fill: #fff; font-size: 12px; font-weight: 700; text-anchor: middle; paint-order: stroke; stroke: #000; stroke-width: 3px; stroke-opacity: .55; }}
    .mon {{ fill: #8b949e; font-size: 11px; text-anchor: middle; }}
    .lbl {{ fill: #8b949e; font-size: 11px; letter-spacing: 2px; font-weight: 600; }}
    .muted {{ fill: #8b949e; font-size: 13px; }}
    .name {{ fill: #e6edf3; font-size: 13px; }}
    .pct {{ fill: #e6edf3; font-size: 13px; font-weight: 600; text-anchor: end; }}
  </style>
</defs>
<g clip-path="url(#card)">
  <rect width="{W}" height="{H}" fill="url(#base)"/>
  <g filter="url(#blur)" opacity=".55">
    <circle class="orb" cx="140" cy="80" r="110" fill="#a1a1aa" fill-opacity=".35"/>
    <circle class="orb o2" cx="620" cy="250" r="120" fill="#71717a" fill-opacity=".35"/>
    <circle class="orb o3" cx="800" cy="40" r="90" fill="#e4e4e7" fill-opacity=".2"/>
  </g>
  <rect width="{W}" height="{H}" fill="url(#dots)"/>
  {background(W, H)}
  <rect class="sweep" width="300" height="{H}" fill="url(#sweep)"/>
</g>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="16" fill="none" stroke="#ffffff" stroke-opacity=".1"/>

<g class="fade">
  <text x="36" y="52" class="lbl">STATS DE CODE</text>
  <text x="33" y="122" font-size="60" font-weight="800" fill="url(#accent)">{human(lines)}</text>
  <text x="36" y="146" class="muted">lignes de code</text>
  <rect x="36" y="168" width="110" height="78" rx="12" fill="#0b0f17" fill-opacity=".55" stroke="#ffffff" stroke-opacity=".12"/>
  <text x="50" y="205" fill="#e6edf3" font-size="24" font-weight="700">{len(langs)}</text>
  <text x="50" y="228" class="muted" font-size="12">langages</text>
  <text x="36" y="276" class="muted" font-size="11">mis à jour le {today.strftime('%d/%m/%Y')}</text>
</g>
<line x1="360" y1="36" x2="360" y2="264" stroke="#ffffff" stroke-opacity=".1"/>
<text x="390" y="52" class="lbl">LANGAGES</text>
{"".join(bars)}
{calendar(months, today, W, 300)}
</svg>
'''


def self_check():
    svg = render(1172954, {"Lua": 55, "Vue": 17, "A&B": 1}, {"2026-01": 5000, "2025-03": 99}, datetime.date(2026, 1, 15))
    assert "1,17M" in svg and "A&amp;B" in svg and "Autres" not in svg
    cells = last_12({"2026-01": 1}, datetime.date(2026, 1, 15))
    assert len(cells) == 12 and cells[0][0] == "2025-02" and cells[-1] == ("2026-01", 1)
    import xml.dom.minidom
    xml.dom.minidom.parseString(svg)


if __name__ == "__main__":
    self_check()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stats.svg")
    with open(out, "w", encoding="utf-8") as f:
        f.write(render(*collect(), datetime.date.today()))
    print("wrote", out)
