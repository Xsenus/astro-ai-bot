"""Самостоятельные гравюры с небесными объектами и космическими пейзажами."""

from __future__ import annotations

import math
import random


def _background(top: str, bottom: str, rng: random.Random) -> str:
    """Закладывает тон неба и рассыпает звёзды в верхней полусфере."""
    from app.services.reports.celestial import _stars

    return f"""
      <defs><linearGradient id="P-bg" x2=".15" y2="1"><stop stop-color="{top}"/>
        <stop offset="1" stop-color="{bottom}"/></linearGradient></defs>
      <rect width="840" height="370" fill="url(#P-bg)"/>{_stars(rng,"#e1e8dc","#ffdfa0")}
    """


def _dawn(rng: random.Random) -> str:
    """Рисует переливающуюся завесу северного сияния над силуэтами елей."""
    sky = _background("#0b233f", "#276360", rng)
    curtains, trees = [], []
    for i in range(250):
        x = 45 + 3 * i
        y = 124 + 28 * math.sin(i * .032) + 26 * math.cos(i * .062)
        height = 31 + 33 * (1 + math.cos(i * .032)) + rng.uniform(0, 22)
        opacity = rng.uniform(.49, .88) * math.sin(i * math.pi / 249) ** .45
        curtains.append(
            f'<path d="M{x} {y:.1f} q-12 {-height*.32:.1f} -24 {-height:.1f}" fill="none" '
            f'stroke="url(#P-curtain)" stroke-width="4" opacity="{opacity:.2f}"/>'
        )
    for _ in range(89):
        x, h = rng.uniform(0, 840), rng.uniform(11, 58)
        y = 332 + 19 * math.sin(x * .012)
        trees.append(
            f'<path transform="translate({x:.1f} {y:.1f}) scale({h/48:.2f})" '
            'd="M0 -48 l-6 15 3 -1 -9 13 5 -1 -10 13 6 -2 -9 11 h40 '
            'l-9 -11 6 2 -10 -13 5 1 -9 -13 3 1Z"/>'
        )
    return sky + f"""
      <defs><linearGradient id="P-curtain" x1="0" y1="1" x2=".15" y2="0">
        <stop stop-color="#a7ffc8"/><stop offset=".20" stop-color="#4ef2bb" stop-opacity=".78"/>
        <stop offset=".64" stop-color="#62c5dc" stop-opacity=".42"/>
        <stop offset="1" stop-color="#9877dd" stop-opacity="0"/></linearGradient></defs>
      {"".join(curtains)}
      <path d="M0 276 L99 231 154 264 222 208 279 251 370 190 436 246 532 203
        588 244 680 212 739 244 840 206 V370 H0Z" fill="#59818a"/>
      <path d="M0 288 L91 266 126 275 214 242 285 274 364 228 427 263 506 248
        571 270 669 235 735 264 840 240 V370 H0Z" fill="#355a69"/>
      <path d="M0 304 Q120 277 214 299 T417 292 T608 299 T840 263 V370 H0Z" fill="#294654"/>
      <path d="M0 322 Q74 371 232 329 T468 333 T717 337 T840 323 V370 H0Z" fill="#122e3b"/>
      <g fill="#112e3a">{"".join(trees)}</g>
    """


def _mars(rng: random.Random) -> str:
    """Рисует терракотовые скалы, пылевое небо и спутник в долине Марса."""
    sky = _background("#6b3851", "#fcb378", rng)
    strata = []
    for _ in range(48):
        x, y = rng.uniform(0, 840), rng.uniform(239, 370)
        strata.append(f'<path d="M{x:.1f} {y:.1f} q14 -3 38 -1" opacity=".32"/>')
    return sky + f"""
      <defs><radialGradient id="P-phobos" cx=".28" cy=".20" r=".85">
        <stop stop-color="#ffe1a8"/><stop offset=".6" stop-color="#de9372"/>
        <stop offset="1" stop-color="#865267"/></radialGradient></defs>
      <circle cx="531" cy="91" r="51" fill="url(#P-phobos)"/>
      <g fill="#a26a61" opacity=".43"><ellipse cx="515" cy="71" rx="9" ry="5"/>
        <ellipse cx="541" cy="95" rx="13" ry="8"/><circle cx="518" cy="110" r="5"/></g>
      <circle cx="614" cy="81" r="8" fill="#eebd8e"/>
      <path d="M0 225 L57 199 98 203 155 183 188 204 276 176 347 202 425 167
        486 193 590 164 660 199 736 173 840 161 V370 H0Z" fill="#d98d73"/>
      <path d="M0 242 L58 232 83 190 144 187 158 219 222 245 299 233 340 204
        380 202 399 238 467 240 515 220 580 216 642 231 710 202 840 208 V370 H0Z" fill="#b26459"/>
      <path d="M0 253 L27 225 47 153 65 150 73 101 128 99 139 153 159 161 167 217
        196 237 252 257 356 261 461 246 555 249 639 234 726 245 840 225 V370 H0Z" fill="#a34e45"/>
      <path d="M79 102 L105 105 95 147 78 157 60 214 48 225 64 157 73 151Z" fill="#db8363"/>
      <path d="M128 101 L139 152 159 162 167 216 139 209 130 166 115 154Z" fill="#763e45"/>
      <path d="M0 289 Q167 245 336 273 T637 254 T840 261 V370 H0Z" fill="#d48058"/>
      <path d="M0 308 Q154 285 289 295 T500 300 T840 271 V370 H0Z" fill="#a85946"/>
      <path d="M0 345 Q224 284 399 327 T724 306 T840 313 V370 H0Z" fill="#723d3f"/>
      <g fill="none" stroke="#f7b780" stroke-width="1">{"".join(strata)}</g>
    """


def _binary(rng: random.Random) -> str:
    """Рисует двойную звезду с холодным и горячим дисками и мостом плазмы."""
    sky = _background("#161b38", "#38253d", rng)
    streams = []
    for _ in range(94):
        wobble = rng.uniform(-44, 44)
        streams.append(
            f'<path d="M278 {188+wobble:.1f} C389 {55+wobble:.1f} 438 {304+wobble:.1f} '
            f'559 {170+wobble*.6:.1f}" fill="none" stroke="url(#P-bridge)" '
            f'stroke-width="{rng.uniform(.4,2.3):.2f}" opacity="{rng.uniform(.18,.56):.2f}"/>'
        )
    spheres = []
    for x, y, r, core, rim in [(284, 190, 56, "#fff1b2", "#ec753a"),
                              (569, 165, 39, "#eaffff", "#42accb")]:
        spheres.append(
            f'<radialGradient id="P-cor{x}"><stop stop-color="{core}"/><stop offset=".40" '
            f'stop-color="{rim}"/><stop offset="1" stop-color="{rim}" stop-opacity="0"/>'
            f'</radialGradient><radialGradient id="P-star{x}" cx=".35" cy=".31" r=".86">'
            f'<stop stop-color="{core}"/><stop offset=".9" stop-color="{rim}"/></radialGradient>'
            f'<circle cx="{x}" cy="{y}" r="{2.1*r}" fill="url(#P-cor{x})"/>'
            f'<circle cx="{x}" cy="{y}" r="{r}" fill="url(#P-star{x})" '
            f'stroke="{core}" stroke-width="1.4"/>'
        )
    return sky + f"""
      <defs><linearGradient id="P-bridge"><stop stop-color="#f7a661"/>
        <stop offset=".5" stop-color="#eeaaba"/><stop offset="1" stop-color="#80dded"/>
      </linearGradient></defs>
      <g fill="none" stroke="#dbb2a5" opacity=".48">
        <ellipse cx="423" cy="181" rx="300" ry="102" transform="rotate(-10 423 181)"
          stroke-width=".8" stroke-dasharray="3 5"/>
        <ellipse cx="423" cy="181" rx="310" ry="107" transform="rotate(-10 423 181)"
          stroke-width=".55"/>
      </g>{"".join(streams)}{"".join(spheres)}
    """


def _blueprint(rng: random.Random) -> str:
    """Рисует механический телескоп с трубой, оптическими осями и градусной шкалой."""
    sky = _background("#122e52", "#234d6a", rng)
    return sky + """
      <defs><pattern id="P-grid" width="22" height="22" patternUnits="userSpaceOnUse">
        <path d="M22 0 H0 V22" fill="none" stroke="#9acac8" stroke-width=".55" opacity=".49"/>
      </pattern></defs><rect width="840" height="370" fill="url(#P-grid)"/>
      <g fill="none" stroke="#97cfd0" opacity=".66">
        <circle cx="414" cy="189" r="126" stroke-dasharray="3 6"/>
        <circle cx="414" cy="189" r="133"/>
        <path d="M85 189 H755 M414 29 V340" stroke-dasharray="6 4"/>
        <path d="M96 301 H742 M101 295 v12 M737 295 v12 M164 55 h35 m-17 -17 v35"/>
      </g>
      <g stroke="#e5e7c8" fill="#2a5166" stroke-width="2" stroke-linejoin="round">
        <path d="M403 229 h21 l51 89 -6 3 -56 -77 -55 77 -7 -3Z"/>
        <path d="M411 241 h5 l4 78 h-8Z"/><rect x="400" y="199" width="29" height="32" rx="5"/>
        <g transform="rotate(-27 415 175)">
          <rect x="296" y="154" width="221" height="39" rx="3"/>
          <path d="M296 157 h-26 v33 h26 M270 162 h-19 v22 h19"/>
          <path d="M504 143 h45 v60 h-45Z"/><ellipse cx="549" cy="173" rx="8" ry="30"/>
          <path d="M359 152 v-18 h83 v9 h-77 v9 M374 153 v-9"/>
          <path d="M343 154 v39 M351 154 v39 M461 154 v39 M468 154 v39"/>
        </g>
        <circle cx="414" cy="201" r="15"/><circle cx="414" cy="201" r="8"/>
      </g>
      <g fill="none" stroke="#e8be8f" stroke-width="1.1">
        <path d="M514 112 l69 -37 h109 M311 224 l-62 37 h-96"/>
        <circle cx="514" cy="112" r="4"/><circle cx="311" cy="224" r="4"/>
      </g>
    """


def _zodiac(rng: random.Random) -> str:
    """Рисует бумажную планисферу с двенадцатью секторами и звёздными фигурами."""
    from app.services.reports.celestial import _constellation, _star

    spokes, glyphs = [], []
    for i in range(12):
        angle = i * 30
        spokes.append(
            f'<path transform="rotate({angle})" d="M0 -111 v-38 M0 -151 v-6" '
            'stroke="#9e8157" stroke-width="1"/>'
        )
        pts = [(rng.uniform(-11, 11), rng.uniform(-8, 8)) for _ in range(5)]
        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        nodes = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="1.45"/>' for x, y in pts)
        glyphs.append(
            f'<g transform="rotate({angle+15}) translate(0 -131)" fill="#76573f">'
            f'<polyline points="{poly}" fill="none" stroke="#76573f" stroke-width=".8"/>{nodes}</g>'
        )
    return f"""
      <defs><radialGradient id="P-paper"><stop stop-color="#ffefcb"/>
        <stop offset="1" stop-color="#dcbf8c"/></radialGradient></defs>
      <rect width="840" height="370" fill="url(#P-paper)"/>
      <g fill="none" stroke="#8e7353" opacity=".55">
        <path d="M0 16 H840 M0 354 H840 M16 16 V354 M824 16 V354"/>
        <ellipse cx="420" cy="185" rx="308" ry="91" transform="rotate(-17 420 185)"/>
        <path d="M54 185 H786" stroke-dasharray="3 6"/>
      </g>
      {_constellation(rng, 51, 96, 144, 85, "#866945")}
      {_constellation(rng, 641, 178, 146, 83, "#866945")}
      <g transform="translate(420 185)" fill="none" stroke="#766348">
        <circle r="160"/><circle r="153"/><circle r="149"/><circle r="111"/><circle r="106"/>
        <circle r="101" fill="#536c70" stroke="#715f45"/>{"".join(spokes)}{"".join(glyphs)}
        <g fill="none" stroke="#c8c090" stroke-width=".8">
          <ellipse rx="96" ry="34" transform="rotate(-32)"/>
          <ellipse rx="78" ry="48" transform="rotate(58)"/><circle r="68" stroke-dasharray="2 4"/>
          <circle r="31"/><circle r="38" stroke-dasharray="2 4"/>
        </g>
        <circle r="14" fill="#e7bf76" stroke="#f7df9e"/>
        {_star(60,-34,6,"#f2d998")}{_star(-41,52,5,"#f2d998")}
      </g>
    """


def _ocean(rng: random.Random) -> str:
    """Рисует морской горизонт и мерцание лунной дорожки на тёмной воде."""
    sky = _background("#16223f", "#716785", rng)
    water = []
    for _ in range(280):
        y = rng.uniform(205, 370)
        reach = (y - 204) / 166
        x = rng.gauss(478, 10 + 56 * reach)
        width = rng.uniform(2, 10 + reach * 16)
        water.append(
            f'<path d="M{x:.1f} {y:.1f} q{width*.5:.1f} -1 {width:.1f} 0" '
            f'opacity="{rng.uniform(.20,.87):.2f}"/>'
        )
    return sky + f"""
      <defs><radialGradient id="P-lglow"><stop stop-color="#fff2c9"/>
        <stop offset=".45" stop-color="#f8d9aa" stop-opacity=".38"/>
        <stop offset="1" stop-color="#f4cbaa" stop-opacity="0"/></radialGradient>
        <linearGradient id="P-seawater" x2=".12" y2="1"><stop stop-color="#515f7a"/>
        <stop offset="1" stop-color="#182c46"/></linearGradient></defs>
      <circle cx="477" cy="116" r="74" fill="url(#P-lglow)"/>
      <circle cx="477" cy="116" r="29" fill="#fff0c7"/>
      <path d="M0 191 Q131 177 219 191 T419 189 T626 187 T840 181 V212 H0Z" fill="#686681"/>
      <rect y="201" width="840" height="169" fill="url(#P-seawater)"/>
      <g fill="none" stroke="#e7cbab" stroke-width="1.35">{"".join(water)}</g>
      <g fill="none" stroke="#a6b4bc" opacity=".45" stroke-width=".8">
        <path d="M0 230 q57 -5 109 0 t118 0 m442 -4 q63 -9 150 -4 M0 269 q77 -7 129 -2
          t126 1 m379 -13 q106 -8 190 -1 M37 329 q81 -9 141 -3 t130 1"/>
      </g>
      <path d="M0 207 l46 -14 21 -5 26 -21 28 5 41 20 77 11Z" fill="#35425c"/>
      <path d="M672 207 l51 -9 33 -14 38 -1 46 -21 v49Z" fill="#35425c"/>
    """


def _saturn(rng: random.Random) -> str:
    """Рисует слои колец, облачные пояса и тень на диске Сатурна."""
    sky = _background("#090e23", "#292043", rng)
    bands = []
    for index, y in enumerate(range(-104, 109, 7)):
        offset = rng.uniform(-9, 9)
        color = ("#fff1bd", "#a56161", "#f8d3a2")[index % 3]
        bands.append(
            f'<path d="M-110 {y} Q-20 {y + offset:.1f} 108 {y - 3}" '
            f'stroke="{color}" stroke-width="{rng.uniform(1.5, 6):.1f}" '
            f'opacity="{rng.uniform(.12, .52):.2f}" fill="none"/>'
        )
    rings = [(238, 42, 3, "#a278a2"), (231, 40, 8, "#c6a2a4"), (219, 37, 11, "#e1b19b"),
             (198, 33, 16, "#fde1aa"), (179, 29, 9, "#d39d89"), (165, 26, 4, "#b18097")]
    back = "".join(f'<ellipse rx="{x}" ry="{y}" stroke-width="{width}" stroke="{color}"/>'
                   for x, y, width, color in rings)
    front = "".join(f'<path d="M-{x} 0 A{x} {y} 0 0 0 {x} 0" stroke-width="{width}" stroke="{color}"/>'
                    for x, y, width, color in rings)
    return sky + f"""
      <defs>
        <radialGradient id="P-saturn" cx=".33" cy=".28" r=".78">
          <stop stop-color="#fff0bd"/><stop offset=".5" stop-color="#dfa578"/>
          <stop offset=".82" stop-color="#895268"/><stop offset="1" stop-color="#402e58"/>
        </radialGradient>
        <linearGradient id="P-shadow"><stop offset=".28" stop-color="#211832" stop-opacity="0"/>
          <stop offset="1" stop-color="#211832" stop-opacity=".86"/></linearGradient>
        <clipPath id="P-disc"><circle r="104"/></clipPath>
      </defs>
      <g transform="translate(430 185) rotate(-16)">
        <g fill="none" opacity=".82">{back}</g>
        <circle r="104" fill="url(#P-saturn)"/>
        <g clip-path="url(#P-disc)">{"".join(bands)}
          <rect x="-104" y="-104" width="208" height="208" fill="url(#P-shadow)"/>
          <path d="M-106 -7 Q1 26 106 -7 V8 Q1 40 -106 7Z" fill="#542d58" opacity=".68"/>
        </g>
        <path d="M-81 -66 A104 104 0 0 1 43 -95" stroke="#fff7d4" stroke-width="1.5" fill="none" opacity=".77"/>
        <g fill="none" opacity=".91">{front}</g>
        <path d="M-227 3 A229 40 0 0 0 229 0" fill="none" stroke="#fff0bc" stroke-width=".9" opacity=".72"/>
      </g>
    """


def _orion(rng: random.Random) -> str:
    """Выделяет три звезды пояса на схематичном рисунке Ориона."""
    sky = _background("#071729", "#103959", rng)
    stars = [(313, 94, 5, "#ffc69b"), (485, 83, 4, "#d9f7ff"), (373, 151, 4, "#c8e7ff"),
             (404, 162, 4, "#eaf8ff"), (436, 172, 4, "#bcf1ff"), (351, 234, 4, "#d7f9ff"),
             (520, 250, 5, "#b8efff")]
    points = "".join(
        f'<circle cx="{x}" cy="{y}" r="{radius * 5}" fill="url(#P-glint)"/>'
        f'<path d="M{x - radius * 2.8} {y} H{x + radius * 2.8} M{x} {y - radius * 2.8} V{y + radius * 2.8}" '
        f'stroke="{color}" stroke-opacity=".56"/>'
        f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{color}"/>'
        for x, y, radius, color in stars
    )
    return sky + f"""
      <defs>
        <radialGradient id="P-glint"><stop stop-color="#e2faff" stop-opacity=".64"/>
          <stop offset="1" stop-color="#87d7ff" stop-opacity="0"/></radialGradient>
        <radialGradient id="P-mist" gradientTransform="translate(0 .32) scale(1 .36)">
          <stop stop-color="#81aedf" stop-opacity=".50"/>
          <stop offset=".53" stop-color="#62a4d4" stop-opacity=".21"/>
          <stop offset="1" stop-color="#266b9c" stop-opacity="0"/>
        </radialGradient>
      </defs>
      <ellipse cx="408" cy="179" rx="347" ry="158" transform="rotate(-24 408 179)" fill="url(#P-mist)"/>
      <g fill="none" stroke="#81b3d0" stroke-width=".7" opacity=".34">
        <ellipse cx="415" cy="166" rx="246" ry="128" transform="rotate(-9 415 166)"/>
        <ellipse cx="415" cy="166" rx="261" ry="143" transform="rotate(-9 415 166)" stroke-dasharray="2 5"/>
        <path d="M104 166 H725 M415 17 V321"/>
      </g>
      <path d="M313 94 L373 151 351 234 520 250 436 172 485 83 313 94 M373 151 L404 162 436 172"
        fill="none" stroke="#a7d8f7" stroke-opacity=".71" stroke-width="1.3"/>
      <path d="M373 151 L404 162 436 172" fill="none" stroke="#d5fbff" stroke-width="2.6"/>
      {points}
      <path d="M0 327 L85 310 135 315 218 289 263 301 318 293 393 320 454 315
        525 328 601 301 687 291 724 305 840 273 V370 H0Z" fill="#081d32"/>
      <path d="M0 349 L84 336 151 345 212 323 266 341 400 331 479 345 566 334
        648 344 719 326 840 322 V370 H0Z" fill="#071422"/>
    """


def _corona(rng: random.Random) -> str:
    """Создаёт текстуру солнечного диска и дуги выступов над краем."""
    sky = _background("#1c101b", "#59202d", rng)
    flares, granules = [], []
    for _ in range(148):
        angle, radius = rng.uniform(0, 360), rng.uniform(127, 190)
        spread = rng.uniform(10, 39)
        flares.append(
            f'<path transform="rotate({angle:.1f})" d="M0 -110 Q{spread:.1f} -{radius:.1f} '
            f'{spread * 1.35:.1f} -106" stroke-width="{rng.uniform(.5, 2.7):.1f}" '
            f'opacity="{rng.uniform(.12, .57):.2f}"/>'
        )
    for _ in range(530):
        angle, radius = rng.uniform(0, math.tau), 112 * math.sqrt(rng.random())
        x, y = math.cos(angle) * radius, math.sin(angle) * radius
        granules.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rng.uniform(.3, 2.4):.1f}" '
                        f'opacity="{rng.uniform(.14, .66):.2f}"/>')
    return sky + f"""
      <defs>
        <radialGradient id="P-halo"><stop offset=".48" stop-color="#ffac4b" stop-opacity=".79"/>
          <stop offset=".64" stop-color="#ff7a55" stop-opacity=".44"/>
          <stop offset="1" stop-color="#f64e57" stop-opacity="0"/></radialGradient>
        <radialGradient id="P-sun" cx=".43" cy=".35" r=".62">
          <stop stop-color="#fff0ab"/><stop offset=".61" stop-color="#ffd06e"/>
          <stop offset=".83" stop-color="#f98b45"/><stop offset="1" stop-color="#d64e3b"/></radialGradient>
        <clipPath id="P-photosphere"><circle r="113"/></clipPath>
      </defs>
      <g transform="translate(411 184)">
        <circle r="204" fill="url(#P-halo)"/>
        <g fill="none" stroke="#ffb465">{"".join(flares)}</g>
        <circle r="113" fill="url(#P-sun)" stroke="#fff5b2" stroke-width="1.8"/>
        <g fill="#b7433a" clip-path="url(#P-photosphere)">{"".join(granules)}</g>
        <path d="M-103 -47 Q-155 -130 -67 -91 M85 75 Q161 93 110 24 M-4 113 Q-4 170 -55 99"
          fill="none" stroke="#ffdc8c" stroke-width="2.6" opacity=".82"/>
        <path d="M-103 -46 Q-143 -117 -68 -93 M85 77 Q149 87 110 26 M-3 112 Q-5 153 -55 100"
          fill="none" stroke="#fff0b5" stroke-width=".8"/>
      </g>
    """


def _galaxy(rng: random.Random) -> str:
    """Рассыпает звёзды по спиральным рукавам и уплотняет свет в центре."""
    sky = _background("#080d25", "#221b51", rng)
    dust = []
    for index in range(1350):
        radius = 15 + rng.random() ** .78 * 278
        angle = (index % 3) * math.tau / 3 + radius / 48 + rng.gauss(0, .24)
        x = math.cos(angle) * radius
        y = math.sin(angle) * radius * .47 + rng.gauss(0, 5)
        color = ("#f6bfea", "#b1baff", "#d7ecff", "#ffc29d")[index % 4]
        radius_dot = rng.uniform(.48, 2.1)
        dust.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius_dot:.1f}" '
                    f'fill="{color}" opacity="{rng.uniform(.27, .83):.2f}"/>')
    return sky + f"""
      <defs><radialGradient id="P-galaxy">
        <stop stop-color="#fff3cf"/><stop offset=".12" stop-color="#f9c3da" stop-opacity=".93"/>
        <stop offset=".38" stop-color="#b577df" stop-opacity=".47"/>
        <stop offset=".72" stop-color="#6846c0" stop-opacity=".26"/>
        <stop offset="1" stop-color="#292458" stop-opacity="0"/>
      </radialGradient></defs>
      <g transform="translate(425 184) rotate(-13)">
        <ellipse rx="306" ry="151" fill="url(#P-galaxy)"/>
        <g fill="none" stroke="#dba8ff" stroke-width="9" opacity=".17">
          <path d="M2 2 C-30-47 55-59 107-32 S168 79 80 113 -153 138-231 65"/>
          <path d="M1 4 C36-26 92 14 72 52 S-24 107-103 66 -117-88 6-117 251-89 290-6"/>
          <path d="M0 5 C-14 22-68 40-90 2 S-56-75 25-82 174-73 213-15"/>
        </g>
        {"".join(dust)}
        <ellipse rx="51" ry="28" fill="url(#P-galaxy)"/>
      </g>
    """


def _jupiter(rng: random.Random) -> str:
    """Рисует Большое красное пятно, облачные пояса и четыре галилеевых спутника."""
    sky = _background("#150f21", "#402339", rng)
    bands = []
    colors = ("#ffc488", "#fff1cf", "#af5d54", "#683854", "#dc9778")
    for index, y in enumerate(range(-132, 135, 7)):
        bend = rng.uniform(-19, 15)
        bands.append(
            f'<path d="M-140 {y} Q-28 {y + bend:.1f} 140 {y + 5}" '
            f'stroke="{colors[index % len(colors)]}" stroke-width="{rng.uniform(2, 10):.1f}" '
            f'opacity="{rng.uniform(.25, .74):.2f}"/>'
        )
    moons = "".join(
        f'<g transform="translate({x} {y})"><circle r="{radius}" fill="{color}"/>'
        f'<circle r="{radius}" fill="url(#P-light)"/>'
        f'<path d="M{-radius * .75} 0 Q{-radius * .4} {-radius * .85} {radius * .35} {-radius * .74}" '
        'fill="none" stroke="#fff2d4" opacity=".62" stroke-width=".8"/></g>'
        for x, y, radius, color in [
            (150, 244, 20, "#b86a65"), (252, 220, 13, "#dca267"),
            (595, 135, 10, "#e7ddc4"), (711, 104, 25, "#9a7788"),
        ]
    )
    return sky + f"""
      <defs>
        <linearGradient id="P-jupiter"><stop stop-color="#ffe7b3"/><stop offset=".53" stop-color="#d28962"/>
          <stop offset="1" stop-color="#7c405a"/></linearGradient>
        <radialGradient id="P-light" cx=".27" cy=".28" r=".83">
          <stop stop-color="#fff7d7" stop-opacity=".5"/><stop offset=".44" stop-color="#e5a88c" stop-opacity="0"/>
          <stop offset="1" stop-color="#170c27" stop-opacity=".95"/></radialGradient>
        <clipPath id="P-jupiter-disc"><circle r="128"/></clipPath>
      </defs>
      <g fill="none" stroke="#edb992" opacity=".42">
        <path d="M43 283 Q396 183 797 76" stroke-dasharray="2 6"/>
        <path d="M46 293 Q402 191 801 85" stroke-width=".5"/>
      </g>
      <g transform="translate(425 181) rotate(-14)">
        <circle r="128" fill="url(#P-jupiter)"/>
        <g clip-path="url(#P-jupiter-disc)" fill="none">{"".join(bands)}
          <path d="M-140 29 C-39 7 -54 65 30 52 S89 30 140 49" stroke="#ffcd9e" stroke-width="11" opacity=".68"/>
          <ellipse cx="48" cy="51" rx="47" ry="20" fill="#bd514e" stroke="#eaa270" stroke-width="3"/>
          <ellipse cx="48" cy="52" rx="35" ry="13" stroke="#ffd19d" stroke-width="2" opacity=".72"/>
          <ellipse cx="51" cy="53" rx="21" ry="7" stroke="#753841" stroke-width="1.6" opacity=".82"/>
          <circle r="128" fill="url(#P-light)"/>
        </g>
        <path d="M-119 -46 A128 128 0 0 1 57 -114" fill="none" stroke="#fff0bf" opacity=".85" stroke-width="1.5"/>
      </g>
      {moons}
    """


def _pleiades(rng: random.Random) -> str:
    """Рисует скопление ярких звёзд в облаке отражённого света."""
    sky = _background("#081730", "#1f2b60", rng)
    dust = []
    for _ in range(300):
        x = rng.uniform(95, 753)
        y = 326 - .37 * (x - 95) + rng.gauss(0, 34)
        size = rng.uniform(.4, 1.5)
        dust.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{size:.1f}" opacity="{rng.uniform(.12, .5):.2f}"/>')
    stars = "".join(
        f'<g transform="translate({x} {y})"><circle r="{size * 10}" fill="url(#P-blue-halo)"/>'
        f'<path d="M{-size * 4.5} 0 Q0 -1.5 0 {-size * 5.4} Q1.5 0 {size * 4.5} 0 '
        f'Q0 1.5 0 {size * 5.4} Q-1.5 0 {-size * 4.5} 0" fill="#b6ddff" opacity=".78"/>'
        f'<circle r="{size}" fill="#f4fcff"/></g>'
        for x, y, size in [(301, 188, 5), (370, 210, 6), (392, 157, 4), (436, 181, 7),
                           (447, 106, 4), (504, 135, 5), (546, 127, 4)]
    )
    return sky + f"""
      <defs>
        <radialGradient id="P-blue-halo">
          <stop stop-color="#ecf4ff" stop-opacity=".96"/><stop offset=".22" stop-color="#8cbeff" stop-opacity=".46"/>
          <stop offset="1" stop-color="#728ee8" stop-opacity="0"/></radialGradient>
        <radialGradient id="P-blue-cloud">
          <stop stop-color="#8dc4f3" stop-opacity=".56"/><stop offset=".51" stop-color="#749be3" stop-opacity=".36"/>
          <stop offset="1" stop-color="#526cba" stop-opacity="0"/></radialGradient>
      </defs>
      <ellipse cx="419" cy="178" rx="339" ry="122" transform="rotate(-18 419 178)" fill="url(#P-blue-cloud)"/>
      <ellipse cx="396" cy="202" rx="217" ry="72" transform="rotate(-29 396 202)" fill="url(#P-blue-cloud)"/>
      <g fill="none" stroke="#99ccfa" stroke-width="1" opacity=".43">
        <path d="M133 289 C276 218 327 257 473 151 S665 95 742 67"/>
        <path d="M143 305 C293 222 336 267 478 174 S660 111 739 84" stroke-dasharray="2 5"/>
        <path d="M192 305 C290 266 395 246 464 189 S592 136 651 133" opacity=".75"/>
      </g>
      <g fill="#bedbff">{"".join(dust)}</g>
      {stars}
    """


def _cassiopeia(rng: random.Random) -> str:
    """Выделяет пять звёзд в характерной W-образной схеме Кассиопеи."""
    sky = _background("#21132f", "#653851", rng)
    stars = "".join(
        f'<g transform="translate({x} {y})"><circle r="{size * 6}" fill="url(#P-rose-star)"/>'
        f'<path d="M{-size * 3} 0 H{size * 3} M0 {-size * 3} V{size * 3}" stroke="#ffe7cb" opacity=".72"/>'
        f'<circle r="{size}" fill="#fff1d6"/></g>'
        for x, y, size in [(216, 90, 5), (287, 195, 5), (402, 130, 8), (522, 183, 5), (611, 77, 5)]
    )
    return sky + f"""
      <defs>
        <radialGradient id="P-dusk"><stop stop-color="#e49480" stop-opacity=".77"/>
          <stop offset=".54" stop-color="#ba658a" stop-opacity=".37"/>
          <stop offset="1" stop-color="#7f4e9d" stop-opacity="0"/></radialGradient>
        <radialGradient id="P-rose-star"><stop stop-color="#ffe6c2" stop-opacity=".83"/>
          <stop offset="1" stop-color="#eeb6c7" stop-opacity="0"/></radialGradient>
      </defs>
      <ellipse cx="426" cy="259" rx="415" ry="172" fill="url(#P-dusk)"/>
      <g fill="none" stroke="#ffd5c7">
        <path d="M216 90 L287 195 402 130 522 183 611 77" stroke-width="1.65" opacity=".9"/>
        <path d="M175 85 C272 247 548 250 661 82 M180 59 C284 234 553 221 652 61" opacity=".3"
          stroke-dasharray="1 7"/>
      </g>
      {stars}
      <path d="M0 318 L48 291 88 302 158 266 225 307 295 289 356 320 420 281 469 298
        565 263 611 278 672 258 711 284 756 275 840 302 V370 H0Z" fill="#623951" stroke="#bc7888" stroke-width="1"/>
      <path d="M0 328 L62 310 141 332 218 315 290 343 361 325 448 341 532 321 583 335
        657 305 697 307 781 287 840 310 V370 H0Z" fill="#3b2944" stroke="#99627f" stroke-width="1.1"/>
      <path d="M0 348 L79 326 138 353 213 342 297 361 409 347 527 355 600 329 668 347
        742 322 840 334 V370 H0Z" fill="#241d34"/>
    """


def _neptune(rng: random.Random) -> str:
    """Рисует холодный диск Нептуна, светлые облака и Тритон."""
    sky = _background("#091634", "#173c59", rng)
    clouds = []
    for y in range(-139, 131, 7):
        bend = rng.uniform(-30, 23)
        clouds.append(
            f'<path d="M-160 {y} Q-20 {y + bend:.1f} 164 {y + 14}" '
            f'opacity="{rng.uniform(.12, .52):.2f}" stroke-width="{rng.uniform(1.6, 6.8):.1f}"/>'
        )
    return sky + f"""
      <defs>
        <radialGradient id="P-neptune-disc" cx=".28" cy=".22" r=".84">
          <stop stop-color="#b0eeef"/><stop offset=".26" stop-color="#6ac6de"/>
          <stop offset=".53" stop-color="#3581bc"/><stop offset=".79" stop-color="#31569e"/>
          <stop offset="1" stop-color="#19234e"/></radialGradient>
        <radialGradient id="P-neptune-shade" cx=".30" cy=".18" r=".87">
          <stop offset=".42" stop-color="#122951" stop-opacity="0"/>
          <stop offset="1" stop-color="#090e2e" stop-opacity=".85"/></radialGradient>
        <radialGradient id="P-neptune-haze"><stop stop-color="#86e3ed" stop-opacity=".52"/>
          <stop offset="1" stop-color="#59a5df" stop-opacity="0"/></radialGradient>
        <radialGradient id="P-triton" cx=".32" cy=".27" r=".81"><stop stop-color="#f8e7ca"/>
          <stop offset=".44" stop-color="#bbc2c8"/><stop offset="1" stop-color="#3c4a62"/></radialGradient>
        <clipPath id="P-neptune-clip"><circle r="139"/></clipPath>
      </defs>
      <ellipse cx="497" cy="174" rx="201" ry="172" fill="url(#P-neptune-haze)"/>
      <path d="M86 289 C309 392 678 292 780 128 M78 298 C300 406 683 307 790 135"
        fill="none" stroke="#8acce2" stroke-width=".8" stroke-opacity=".52" stroke-dasharray="3 5"/>
      <g transform="translate(491 169) rotate(-23)">
        <circle r="139" fill="url(#P-neptune-disc)"/>
        <g clip-path="url(#P-neptune-clip)" fill="none">
          <g stroke="#a6e9ed">{"".join(clouds)}</g>
          <path d="M-142 -33 C-66 -63 -27 -35 17 -43 S76 -48 133 -27" stroke="#c3f7f3" stroke-width="3.6" opacity=".74"/>
          <path d="M-118 39 Q-37 11 5 25 T126 40 M-104 63 Q-48 41 -3 42"
            stroke="#b5ecff" stroke-width="3" opacity=".62"/>
          <ellipse cx="43" cy="43" rx="34" ry="13" fill="#2f5093" opacity=".74"/>
          <circle r="139" fill="url(#P-neptune-shade)"/>
        </g>
        <path d="M-133 -43 A140 140 0 0 1 76 -116" fill="none" stroke="#a6f5fa" stroke-width="2" opacity=".86"/>
      </g>
      <circle cx="234" cy="294" r="24" fill="url(#P-triton)"/>
      <path d="M216 295 Q215 284 226 275" fill="none" stroke="#fff0cc" stroke-width="1" opacity=".78"/>
    """


def art_for(theme: str, rng: random.Random) -> str:
    """Выбирает космическую композицию для печатной страницы."""
    painters = {
        "dawn": _dawn, "mars": _mars, "binary": _binary, "blueprint": _blueprint,
        "zodiac": _zodiac, "ocean": _ocean,
        "saturn": _saturn, "orion": _orion, "corona": _corona, "galaxy": _galaxy,
        "jupiter": _jupiter, "pleiades": _pleiades, "cassiopeia": _cassiopeia, "neptune": _neptune,
    }
    return painters[theme](rng)
