"""Декоративные иллюстрации звёздного неба для печатных отчётов и экранов."""

from __future__ import annotations

import hashlib
import math
import random

from markupsafe import Markup

from app.services.reports.themes import COVER_THEMES

THEME_KEYS = tuple(COVER_THEMES)


def _star(x: float, y: float, radius: float, color: str) -> str:
    """Рисует четырёхлучевую звезду с яркой серединой."""
    return (
        f'<g transform="translate({x:.1f} {y:.1f}) scale({radius:.2f})" fill="{color}">'
        '<path d="M0 -1 Q.08 -.12 .68 0 Q.08 .12 0 1 Q-.08 .12 -.68 0 Q-.08 -.12 0 -1Z"/>'
        '<circle r=".19" fill="#fff9e8"/></g>'
    )


def _stars(rng: random.Random, ink: str, accent: str) -> str:
    """Распределяет слабые и яркие звёзды по фону иллюстрации."""
    marks = []
    for _ in range(175):
        x, y = rng.uniform(0, 840), rng.uniform(0, 370)
        radius, opacity = rng.uniform(.38, 1.35), rng.uniform(.35, .92)
        marks.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.2f}" opacity="{opacity:.2f}"/>'
        )
    for _ in range(13):
        x, y = rng.uniform(12, 828), rng.uniform(12, 358)
        marks.append(_star(x, y, rng.uniform(2.6, 5.4), accent))
    return f'<g fill="{ink}">{"".join(marks)}</g>'


def _constellation(
    rng: random.Random, x: int, y: int, width: int, height: int, color: str,
) -> str:
    """Соединяет звёзды в ломаную линию с двумя боковыми ветвями."""
    spine = [(x + i * width / 4, y + height * rng.uniform(.20, .72)) for i in range(5)]
    arms = [(x + width * .36, y + height * .06), (x + width * .74, y + height * .96)]

    def points(coords: list[tuple[float, float]]) -> str:
        """Записывает вершины ломаной в координатах рисунка."""
        return " ".join(f"{px:.1f},{py:.1f}" for px, py in coords)

    paths = [
        f'<polyline points="{points(line)}" fill="none" stroke="{color}" '
        'stroke-opacity=".61" stroke-width=".95"/>'
        for line in (spine, [spine[1], arms[0], spine[2]], [spine[3], arms[1]])
    ]
    for i, (px, py) in enumerate(spine + arms):
        radius = rng.uniform(1.8, 2.8)
        paths.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{radius:.2f}" fill="{color}"/>')
        if i in (1, 4):
            paths.append(_star(px, py, rng.uniform(5, 8), color))
            paths.append(
                f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6.2" fill="none" '
                f'stroke="{color}" stroke-opacity=".30" stroke-width=".65"/>'
            )
    return "".join(paths)


def _orbit(rng: random.Random) -> str:
    """Рисует газовый гигант, разделяя кольца на ближнюю и дальнюю части."""
    ring_palette = ("#e4a2a4", "#fac7a1", "#f6d8b7", "#b480ab", "#ebaeac", "#754c89")
    back, front = [], []
    for index, radius in enumerate((145, 151, 154, 158, 162, 167, 172, 177, 184, 190, 197, 202)):
        minor = radius * .235
        pen = ring_palette[index % len(ring_palette)]
        stroke = (1.1, 2.9, .7, 4.7, 1.4, 2.2)[index % 6]
        appearance = f'fill="none" stroke="{pen}" stroke-width="{stroke}"'
        back.append(f'<ellipse rx="{radius}" ry="{minor:.2f}" {appearance}/>')
        arc = f"M{-radius} 0 A{radius} {minor:.2f} 0 0 0 {radius} 0"
        front.append(f'<path d="{arc}" {appearance}/>')
    bands = []
    for index in range(35):
        y = -116 + index * 6.7
        bend = 22 + 6 * math.sin(index * .4)
        color = ("#ffdcaf", "#b95d78", "#623964", "#f29d8b", "#f7b59d")[index % 5]
        bands.append(
            f'<path d="M-148 {y:.1f} Q-38 {y+bend:.1f} 22 {y+bend*.55:.1f} T148 {y-11:.1f}" '
            f'fill="none" stroke="{color}" stroke-width="{rng.uniform(.65,4.6):.2f}" '
            'opacity=".52"/>'
        )
    return f"""
    <defs>
      <linearGradient id="P-sky" x2="1" y2=".8" gradientUnits="objectBoundingBox">
        <stop stop-color="#0d1630"/>
        <stop offset=".42" stop-color="#30274b"/>
        <stop offset="1" stop-color="#0e1027"/>
      </linearGradient>
      <radialGradient id="P-neb">
      <stop stop-color="#a36b94" stop-opacity=".48"/>
      <stop offset="1" stop-color="#503367" stop-opacity="0"/>
      </radialGradient>
      <radialGradient id="P-body" cx=".32" cy=".22" r=".95">
      <stop stop-color="#ffe2aa"/>
      <stop offset=".35" stop-color="#f8b695"/>
      <stop offset=".70" stop-color="#ce778c"/>
      <stop offset="1" stop-color="#593a6a"/>
      </radialGradient>
      <linearGradient id="P-shade" x1="0" y1=".25" x2=".95" y2=".62">
      <stop offset=".13" stop-color="#edac95" stop-opacity="0"/>
      <stop offset=".49" stop-color="#442952" stop-opacity=".07"/>
      <stop offset=".79" stop-color="#33274d" stop-opacity=".72"/>
      <stop offset="1" stop-color="#222340" stop-opacity=".99"/>
      </linearGradient>
      <radialGradient id="P-moon" cx=".28" cy=".23" r=".82">
      <stop stop-color="#ffebc5"/>
      <stop offset=".40" stop-color="#de9c9d"/>
      <stop offset="1" stop-color="#50365a"/>
      </radialGradient>
      <clipPath id="P-disc"><circle r="100"/></clipPath>
    </defs>
    <rect width="840" height="370" fill="url(#P-sky)"/>
    <ellipse cx="336" cy="167" rx="350" ry="210" fill="url(#P-neb)"/>
    {_stars(rng, "#f4dfe5", "#fff2cf")}
    <g fill="none" stroke="#d5bbc4" opacity=".32">
      <path d="M-25 314 Q206 220 332 78 T600 -77" stroke-width=".68" stroke-dasharray="2 5"/>
      <path d="M39 382 C139 322 374 270 523 274 S765 297 876 198" stroke-width=".65"/>
    </g>
    {_constellation(rng, 596, 38, 182, 117, "#ffe0c0")}
    {_constellation(rng, 28, 51, 123, 79, "#e4c7dc")}
    <g transform="translate(367 181) rotate(-19)">
      {"".join(back)}
      <circle r="100" fill="url(#P-body)" stroke="#f6c79e" stroke-width="1.2"/>
      <g clip-path="url(#P-disc)">{"".join(bands)}
        <ellipse cx="-23" cy="31" rx="17" ry="4.6" fill="none" stroke="#944f68" stroke-width="2.2"
          opacity=".55"/>
        <circle r="101" fill="url(#P-shade)"/>
      </g>
      {"".join(front)}
    </g>
    <circle cx="638" cy="235" r="21" fill="url(#P-moon)"/>
    <circle cx="158" cy="282" r="6.5" fill="url(#P-moon)"/>
    {_star(540, 62, 8.3, "#ffe3ae")}
    """


def _eclipse(rng: random.Random) -> str:
    """Рисует затмение над горами с вытянутыми экваториальными лучами короны."""
    rays = []
    for i in range(360):
        angle = math.tau * i / 360
        equatorial = 33 * math.cos(angle - .25) ** 4
        length = 61 + equatorial + 9 * math.sin(angle * 11) + rng.uniform(-14, 23)
        radius = 51 + length
        end_angle = angle + .06 * math.sin(3 * angle)
        cx, cy = 98 * math.cos(angle + .03), 98 * math.sin(angle + .03)
        ex, ey = radius * math.cos(end_angle), radius * math.sin(end_angle)
        sx, sy = 48 * math.cos(angle), 48 * math.sin(angle)
        rays.append(
            f'<path d="M{sx:.1f} {sy:.1f} Q{cx:.1f} {cy:.1f} {ex:.1f} {ey:.1f}" '
            f'opacity="{rng.uniform(.05,.28):.2f}" stroke-width="{rng.uniform(.35,1.2):.2f}"/>'
        )
    return f"""
    <defs>
      <linearGradient id="P-sky" x1="0" y1="0" x2=".04" y2="1">
      <stop stop-color="#19162e"/>
      <stop offset=".40" stop-color="#492741"/>
      <stop offset=".72" stop-color="#a75553"/>
      <stop offset="1" stop-color="#f9af65"/>
      </linearGradient>
      <radialGradient id="P-glow">
      <stop offset=".13" stop-color="#ffdb91"/>
      <stop offset=".31" stop-color="#ffbc6b" stop-opacity=".92"/>
      <stop offset=".52" stop-color="#ff9a54" stop-opacity=".33"/>
      <stop offset="1" stop-color="#ff8d57" stop-opacity="0"/>
      </radialGradient>
      <radialGradient id="P-rim">
      <stop offset=".79" stop-color="#ffe3a7"/>
      <stop offset=".87" stop-color="#fffae3"/>
      <stop offset=".94" stop-color="#ffd189" stop-opacity=".57"/>
      <stop offset="1" stop-color="#ffcb80" stop-opacity="0"/>
      </radialGradient>
      <radialGradient id="P-shadow" cx=".32" cy=".23" r="1">
      <stop stop-color="#372441"/>
      <stop offset=".8" stop-color="#1d1930"/>
      <stop offset="1" stop-color="#3e283c"/>
      </radialGradient>
      <linearGradient id="P-foreground" x2="0" y2="1">
      <stop stop-color="#483043"/>
      <stop offset="1" stop-color="#252238"/>
      </linearGradient>
    </defs>
    <rect width="840" height="370" fill="url(#P-sky)"/>
    {_stars(rng, "#f5d7c3", "#fff0cc")}
    {_constellation(rng, 55, 34, 178, 86, "#f4d0b8")}
    {_constellation(rng, 645, 45, 138, 71, "#f1d4b9")}
    <ellipse cx="432" cy="147" rx="237" ry="176" fill="url(#P-glow)"/>
    <g transform="translate(432 143)">
      <g fill="none" stroke="#ffdc96">{"".join(rays)}</g>
      <circle r="67" fill="url(#P-rim)"/>
      <circle r="54" fill="url(#P-shadow)" stroke="#ffe5ad" stroke-width="1.5"/>
      {_star(42, -35, 15, "#fff4c8")}
    </g>
    <path d="M0 260 Q100 248 160 254 T310 245 T465 248 T655 244 T840 234 V370 H0Z" fill="#f5a66a"
      opacity=".75"/>
    <path d="M0 268 L68 253 106 258 145 246 199 259 241 250 284 259 337 249 375 254 422 247 488
      255 573 241 603 247 658 236 715 244 793 226 840 233 V370 H0Z" fill="#c97a66"/>
    <path d="M0 281 L76 266 115 272 165 259 213 275 275 266 339 283 408 269 444 274 506 262 563
      269 637 250 683 260 725 250 765 258 813 247 840 249 V370 H0Z" fill="#a15f60"/>
    <path d="M0 289 Q74 298 128 283 T248 287 T379 282 T511 290 T630 275 T729 279 T840 265 V370
      H0Z" fill="#80515c"/>
    <path d="M0 302 Q82 296 151 311 T276 308 T413 308 T536 295 T688 302 T840 283 V370 H0Z"
      fill="#624353"/>
    <path d="M0 319 C92 337 130 312 209 322 S347 347 424 325 S551 319 622 325 S759 307 840 319
      V370 H0Z" fill="url(#P-foreground)"/>
    <path d="M32 349 Q133 328 201 339 T341 348 M508 338 Q571 330 620 338 T742 329" fill="none"
      stroke="#c18778" stroke-width=".7" opacity=".45"/>
    """


def _atlas(rng: random.Random) -> str:
    """Рисует небесный глобус с меридианами, орбитой и двумя созвездиями."""
    ticks = []
    for i in range(120):
        length = 7 if i % 10 == 0 else 4 if i % 5 == 0 else 1.7
        ticks.append(f'<path transform="rotate({i*3})" d="M0 -149 v{length}"/>')
    mesh = "".join(f'<ellipse rx="{radius}" ry="127"/>' for radius in (31, 62, 91, 114))
    mesh += "".join(
        f'<ellipse cy="{offset}" rx="{math.sqrt(127**2-offset**2):.1f}" '
        f'ry="{11*(1-abs(offset)/180):.1f}"/>'
        for offset in (-96, -64, -32, 0, 32, 64, 96)
    )
    return f"""
    <defs>
      <linearGradient id="P-sky" x1="0" y1="0" x2="1" y2=".85">
      <stop stop-color="#091f30"/>
      <stop offset=".50" stop-color="#103b45"/>
      <stop offset="1" stop-color="#071d32"/>
      </linearGradient>
      <radialGradient id="P-halo">
      <stop stop-color="#53b9a7" stop-opacity=".54"/>
      <stop offset="1" stop-color="#26707b" stop-opacity="0"/>
      </radialGradient>
      <radialGradient id="P-globe" cx=".34" cy=".31" r=".82">
      <stop stop-color="#286568"/>
      <stop offset=".68" stop-color="#164551"/>
      <stop offset="1" stop-color="#0c2f40"/>
      </radialGradient>
      <radialGradient id="P-small" cx=".22" cy=".20" r=".91">
      <stop stop-color="#ffd3a0"/>
      <stop offset=".40" stop-color="#cf947e"/>
      <stop offset="1" stop-color="#514557"/>
      </radialGradient>
      <clipPath id="P-sphere"><circle r="127"/></clipPath>
    </defs>
    <rect width="840" height="370" fill="url(#P-sky)"/>
    <ellipse cx="408" cy="178" rx="278" ry="202" fill="url(#P-halo)"/>
    {_stars(rng, "#b8dfd5", "#fbdb9e")}
    <g fill="none" stroke="#8cbbad" opacity=".40" stroke-width=".7">
      <path d="M-12 97 Q210 149 373 99 T854 70" stroke-dasharray="2 6"/>
      <path d="M-32 312 C142 279 227 197 442 210 S691 239 872 126"/>
      <ellipse cx="421" cy="185" rx="233" ry="90" transform="rotate(-24 421 185)"/>
    </g>
    {_constellation(rng, 41, 73, 154, 96, "#9ee5d2")}
    {_constellation(rng, 654, 171, 132, 116, "#f5ce92")}
    <g transform="translate(417 183)">
      <g fill="none" stroke="#d8bd83">
      <circle r="149" stroke-width=".65"/>
      <circle r="139" stroke-width=".9" opacity=".71"/>
        <g stroke-width=".75">{"".join(ticks)}</g>
      </g>
      <circle r="128" fill="url(#P-globe)" stroke="#acd2bb" stroke-width="1.2"/>
      <g clip-path="url(#P-sphere)">
        <g transform="rotate(-22)" fill="none" stroke="#9addc6" opacity=".42"
          stroke-width=".7">{mesh}</g>
        {_constellation(rng, -94, -82, 110, 86, "#f6d59b")}
        {_constellation(rng, -43, -2, 145, 84, "#d8f8d9")}
        <path d="M-117 59 Q-7 32 105 -85" fill="none" stroke="#e7c181" stroke-width="1"
          stroke-dasharray="4 3"/>
      </g>
      <g fill="none" stroke="#f3d396">
      <path d="M-5 -154 L0 -162 5 -154 M-5 154 L0 162 5 154" stroke-width="1"/>
        <path d="M-162 0 h10 M152 0 h10" stroke-width=".85"/>
      </g>
    </g>
    <circle cx="619" cy="91" r="14" fill="url(#P-small)"/>
    <circle cx="194" cy="277" r="7" fill="#a3d5bb"/>
    <path d="M190 271 Q201 278 190 283 A7 7 0 0 0 190 271" fill="#456b6e"/>
    {_star(97, 241, 9, "#ffdb9c")}
    """


def celestial_art(theme: str, seed: str) -> Markup:
    """Генерирует иллюстрацию, используя в разметке только хеш входных данных."""
    painters = {"orbit": _orbit, "eclipse": _eclipse, "atlas": _atlas}
    selected = theme if theme in THEME_KEYS else "orbit"
    digest = hashlib.sha256(f"{selected}|{seed}".encode()).digest()
    rng = random.Random(int.from_bytes(digest, "big"))
    if selected in painters:
        art = painters[selected](rng)
    elif selected in {"nebula", "lunar", "comet"}:
        from app.services.reports.celestial_deep import art_for
        art = art_for(selected, rng)
    else:
        from app.services.reports.celestial_scenes import art_for
        art = art_for(selected, rng)
    art = art.replace("P-", f"c{digest[:6].hex()}-")
    return Markup(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 370" '
        'aria-hidden="true" focusable="false" style="width:100%;height:auto;display:block">'
        f"{art}</svg>"
    )


def closing_art(theme: str, seed: str) -> Markup:
    """Создаёт небольшую светлую виньетку для заключительной страницы отчёта."""
    palettes = {
        "orbit": ("#f4edf5", "#fff5ea", "#704268", "#cb8169"),
        "eclipse": ("#f9efe7", "#fff8df", "#92555a", "#c48b3d"),
        "atlas": ("#e7f2ef", "#f8f5e7", "#326c6e", "#ab8a46"),
        "nebula": ("#efe4fa", "#fff0f5", "#743d86", "#b1547f"),
        "lunar": ("#ececf4", "#fbfaf6", "#4c5269", "#877f94"),
        "comet": ("#e0effb", "#f6fcff", "#275684", "#3197a5"),
        "dawn": ("#e2f5ea", "#f6f4fc", "#306b68", "#7979ab"),
        "mars": ("#fae7d8", "#fff2e4", "#96452f", "#b97c47"),
        "binary": ("#f9e6e8", "#fff2d1", "#984363", "#bc8544"),
        "blueprint": ("#e5edf9", "#f3fcff", "#20487e", "#527a96"),
        "zodiac": ("#f3e4c4", "#fff4dc", "#795d34", "#986145"),
        "ocean": ("#deeff1", "#eff8f8", "#25616c", "#6d87a7"),
        "saturn": ("#ede4f2", "#fff4e5", "#674168", "#a46a4c"),
        "orion": ("#e0eff7", "#f2f9fd", "#225d80", "#3a8696"),
        "corona": ("#f7e3d7", "#fff5de", "#923c3b", "#a36d21"),
        "galaxy": ("#eee6f8", "#fff3f9", "#503687", "#9c5195"),
        "jupiter": ("#f3e2d5", "#fff3e0", "#7c4134", "#a56737"),
        "pleiades": ("#e4ecfa", "#f3f8ff", "#324780", "#586eaf"),
        "cassiopeia": ("#f2e4f0", "#fff4ee", "#74416a", "#ad6c75"),
        "neptune": ("#dcecf4", "#eff9f9", "#235170", "#428485"),
    }
    motifs = {
        "orbit": """
          <g transform="rotate(-20)" stroke="currentColor" fill="none">
            <ellipse rx="35" ry="10" stroke-width="1.8"/>
            <circle r="17" fill="url(#P-paper)" stroke-width="1.5"/>
            <path d="M-15 -7 Q0 -2 16 -4 M-16 2 Q0 7 15 6" stroke-width=".9"/>
            <path d="M-35 0 A35 10 0 0 0 35 0" stroke-width="2"/>
          </g>""",
        "eclipse": """
          <g fill="none" stroke="currentColor">
            <circle r="24" stroke-width=".8" stroke-dasharray="1.3 3.4"/>
            <circle r="18" stroke-width="1.5"/>
            <path d="M10 -15 A17.9 17.9 0 0 1 10 15 Q23 1 10 -15Z" fill="currentColor"/>
            <path d="M0 -31 v5 M0 31 v-5 M-31 0 h5 M31 0 h-5"/>
          </g>""",
        "atlas": """
          <g transform="rotate(-23)" fill="none" stroke="currentColor">
            <circle r="22" stroke-width="1.4"/>
            <circle r="26" stroke-width=".65" stroke-dasharray="2 2"/>
            <ellipse rx="10" ry="22"/><ellipse rx="22" ry="6"/>
            <path d="M-26 0 h-4 M26 0 h4 M0 -26 v-4 M0 26 v4"/>
          </g>""",
    }
    selected = theme if theme in THEME_KEYS else "orbit"
    digest = hashlib.sha256(f"closing|{selected}|{seed}".encode()).digest()
    rng = random.Random(int.from_bytes(digest, "big"))
    base, paper, ink, gold = palettes[selected]
    stars = []
    for _ in range(69):
        x, y, r = rng.uniform(5, 835), rng.uniform(5, 90), rng.uniform(.38, 1)
        stars.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.2f}"/>')
    motif_family = {
        "nebula": "atlas", "lunar": "eclipse", "comet": "orbit", "dawn": "atlas", "mars": "orbit",
        "binary": "eclipse", "blueprint": "atlas", "zodiac": "atlas", "ocean": "eclipse",
        "saturn": "orbit", "orion": "atlas", "corona": "eclipse", "galaxy": "atlas",
        "jupiter": "orbit", "pleiades": "atlas", "cassiopeia": "atlas", "neptune": "orbit",
    }.get(selected, selected)
    sky = f"""
      <defs><linearGradient id="P-paper">
        <stop stop-color="{base}"/><stop offset="1" stop-color="{paper}"/>
      </linearGradient></defs>
      <rect width="840" height="95" fill="url(#P-paper)"/>
      <g fill="{ink}" opacity=".55">{"".join(stars)}</g>
      <g fill="none" stroke="{gold}" stroke-width=".8">
        <path d="M-5 76 C117 66 215 12 356 28 S614 104 853 37" opacity=".63"/>
        <path d="M-5 83 C117 73 215 19 356 35 S614 111 853 44"
          stroke-dasharray="2 4" opacity=".52"/>
      </g>
      <g transform="translate(102 46)" color="{ink}">{motifs[motif_family]}</g>
      {_constellation(rng, 322, 14, 212, 64, ink)}
      {_constellation(rng, 638, 17, 122, 52, gold)}
      {_star(235, 44, 6.5, gold)}
    """
    sky = sky.replace("P-", f"v{digest[:6].hex()}-")
    return Markup(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 95" '
        'aria-hidden="true" focusable="false" style="width:100%;height:auto;display:block">'
        f"{sky}</svg>"
    )
