"""Иллюстрации туманности, лунных фаз и кометы для персональных отчётов."""

from __future__ import annotations

import math
import random


def _nebula(rng: random.Random) -> str:
    """Рисует эмиссионную туманность из светящихся облаков, пылевых жил и звёзд."""
    from app.services.reports.celestial import _constellation, _star, _stars

    tones = ("#c65ba7", "#f48894", "#8285ed", "#4499a9", "#eda376")
    clouds, threads = [], []
    for i in range(57):
        t = i / 56
        x = 80 + t * 686 + rng.uniform(-35, 35)
        y = 235 - t * 106 + 43 * math.sin(t * 9) + rng.uniform(-32, 32)
        tone = i % len(tones)
        rx, ry = rng.uniform(45, 108), rng.uniform(20, 60)
        clouds.append(
            f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" '
            f'fill="url(#P-cloud{tone})" transform="rotate(-22 {x:.1f} {y:.1f})"/>'
        )
    for i in range(45):
        y = 220 + rng.uniform(-42, 55)
        off = rng.uniform(-30, 30)
        threads.append(
            f'<path d="M90 {y+51:.1f} C182 {y+17:.1f} 221 {y-76:.1f} 317 {y-60:.1f} '
            f'S450 {y-4+off:.1f} 521 {y-51:.1f} S624 {y-159+off:.1f} 753 {y-103:.1f}" '
            f'fill="none" stroke="url(#P-trace{i%5})" stroke-width="{rng.uniform(.48,2.2):.2f}" '
            f'opacity="{rng.uniform(.09,.26):.2f}"/>'
        )
    dust = []
    for _ in range(360):
        x = rng.gauss(446, 110)
        y = rng.gauss(190 - (x - 446) * .18, 30)
        dust.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rng.uniform(.28,1.12):.2f}" '
            f'opacity="{rng.uniform(.29,.95):.2f}"/>'
        )
    gradients = "".join(
        f'<radialGradient id="P-cloud{i}"><stop stop-color="{tone}" stop-opacity=".61"/>'
        f'<stop offset=".45" stop-color="{tone}" stop-opacity=".41"/>'
        f'<stop offset="1" stop-color="{tone}" stop-opacity="0"/></radialGradient>'
        f'<linearGradient id="P-trace{i}"><stop stop-color="{tone}" stop-opacity="0"/>'
        f'<stop offset=".25" stop-color="{tone}"/><stop offset=".72" stop-color="{tone}"/>'
        f'<stop offset="1" stop-color="{tone}" stop-opacity="0"/></linearGradient>'
        for i, tone in enumerate(tones)
    )
    return f"""
      <defs>{gradients}
        <linearGradient id="P-nebsky" x2="1" y2=".8">
          <stop stop-color="#15192f"/><stop offset=".47" stop-color="#30203c"/>
          <stop offset="1" stop-color="#0e2437"/>
        </linearGradient>
      </defs>
      <rect width="840" height="370" fill="url(#P-nebsky)"/>
      {_stars(rng, "#e5d2e1", "#ffe3c6")}
      {"".join(clouds)}{"".join(threads)}
      <g fill="#fff0db">{"".join(dust)}</g>
      {_constellation(rng, 47, 37, 122, 63, "#b9badb")}
      {_constellation(rng, 654, 248, 124, 66, "#e4c8c0")}
      {_star(469, 167, 12, "#ffebbf")}{_star(381, 202, 8, "#ffeecb")}
    """


def _lunar(rng: random.Random) -> str:
    """Рисует последовательность фаз с единым рисунком кратеров на всех дисках."""
    from app.services.reports.celestial import _constellation, _stars

    craters = []
    for _ in range(67):
        angle = rng.uniform(0, math.tau)
        distance = 61 * math.sqrt(rng.random())
        x, y = distance * math.cos(angle), distance * math.sin(angle)
        r = rng.uniform(1.1, 5.1)
        craters.append(
            f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{r:.1f}" ry="{r*.77:.1f}" '
            'fill="#708593" stroke="#f0eee0" stroke-width=".65" opacity=".72"/>'
        )
    hatching = "".join(
        f'<path d="M{rng.uniform(-57,38):.1f} {y} q6 -4 13 -4" fill="none" stroke="#637d91" '
        'stroke-width=".55" opacity=".39"/>'
        for y in range(-57, 58, 2)
    )
    # All discs show the same lunar surface. Two shadow masks produce crescent and gibbous phases.
    moons = []
    for x, scale, curve, flip in [(90, .50, -32, 1), (235, .71, 29, 1),
                                  (420, 1.20, None, 1), (605, .71, 29, -1),
                                  (750, .50, -32, -1)]:
        shadow = ""
        if curve is not None:
            shadow = (
                f'<path transform="scale({flip} 1)" d="M0 -62 A62 62 0 0 1 0 62 '
                f'C{curve*2} 41 {curve*2} -41 0 -62Z" fill="#20334a" opacity=".95"/>'
            )
        moons.append(
            f'<g transform="translate({x} 181) scale({scale})">'
            f'<use href="#P-moon"/>{shadow}</g>'
        )
    return f"""
      <defs>
        <linearGradient id="P-night" x2="1" y2="1"><stop stop-color="#15253b"/>
          <stop offset=".55" stop-color="#2d475a"/><stop offset="1" stop-color="#18283c"/>
        </linearGradient>
        <radialGradient id="P-pearl" cx=".34" cy=".23" r=".92">
          <stop stop-color="#fff1d0"/><stop offset=".45" stop-color="#d9dfd7"/>
          <stop offset=".8" stop-color="#a6bac0"/><stop offset="1" stop-color="#849eae"/>
        </radialGradient>
        <clipPath id="P-mclip"><circle r="62"/></clipPath>
        <g id="P-moon"><circle r="62" fill="url(#P-pearl)"/>
          <g clip-path="url(#P-mclip)">
            <g fill="#80959e" opacity=".34">
              <path d="M-45 -16 Q-49 -42 -32 -46 T-10 -33 Q-7 -22 -18 -18
                T-32 -8 Q-37 -6 -45 -16Z"/>
              <path d="M-11 -28 Q-4 -42 5 -37 T20 -28 Q29 -33 36 -21 T21 -9
                Q11 -14 7 -6 T-4 -7 Q-4 -20 -11 -28Z"/>
              <path d="M14 9 Q20 4 28 13 T27 30 Q15 29 17 23 T14 9Z"/>
            </g>{hatching}{"".join(craters)}
          </g>
          <circle r="62" fill="none" stroke="#dae0d5" stroke-width=".8"/>
        </g>
      </defs>
      <rect width="840" height="370" fill="url(#P-night)"/>
      {_stars(rng, "#c7d7d5", "#ffedc2")}
      <g fill="none" stroke="#c1cbbe" opacity=".48">
        <path d="M-30 203 Q420 64 870 203" stroke-width=".8"/>
        <path d="M-30 216 Q420 77 870 216" stroke-width=".7" stroke-dasharray="2 6"/>
        <ellipse cx="420" cy="181" rx="87" ry="87" stroke-width=".7"/>
        <ellipse cx="420" cy="181" rx="92" ry="92" stroke-width=".6" stroke-dasharray="1 5"/>
      </g>
      {"".join(moons)}
      {_constellation(rng, 88, 32, 132, 57, "#b0c5cb")}
      {_constellation(rng, 614, 250, 116, 66, "#decfae")}
    """


def _comet(rng: random.Random) -> str:
    """Рисует комету с двумя хвостами из ионизованного газа и тёплой пыли."""
    from app.services.reports.celestial import _constellation, _star, _stars

    tails, dust = [], []
    for i in range(137):
        offset = rng.gauss(0, 25)
        extent = rng.uniform(420, 695)
        x, y = 235 + extent, 254 - extent * .38 + offset
        mid = "32" if i % 3 else "60"
        tone = "P-frost" if i % 3 else "P-amber"
        tails.append(
            f'<path d="M235 254 Q410 {201+offset*.35:.1f} 547 {148+offset*.8:.1f} '
            f'T{x:.1f} {y:.1f}" fill="none" stroke="url(#{tone})" '
            f'stroke-width="{rng.uniform(.6,3.1):.2f}" opacity=".{mid}"/>'
        )
    for _ in range(480):
        t = rng.random() ** 1.45
        x = 235 + t * 540 + rng.gauss(0, 1 + t * 7)
        y = 254 - 210 * t + rng.gauss(0, 1.4 + t * 19)
        dust.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rng.uniform(.27,1.12):.2f}" '
            f'opacity="{rng.uniform(.29,.91):.2f}"/>'
        )
    return f"""
      <defs>
        <linearGradient id="P-sea" x2="1" y2="1"><stop stop-color="#121834"/>
          <stop offset=".55" stop-color="#123749"/><stop offset="1" stop-color="#091f30"/>
        </linearGradient>
        <linearGradient id="P-frost"><stop stop-color="#e6fff1"/>
          <stop offset=".38" stop-color="#67e1dc"/>
          <stop offset="1" stop-color="#41adc1" stop-opacity="0"/>
        </linearGradient>
        <linearGradient id="P-amber"><stop stop-color="#fff4b8"/>
          <stop offset=".45" stop-color="#e9b079"/>
          <stop offset="1" stop-color="#d68973" stop-opacity="0"/>
        </linearGradient>
        <radialGradient id="P-coma"><stop stop-color="#fffdee"/>
          <stop offset=".12" stop-color="#ffffc5" stop-opacity=".97"/>
          <stop offset=".28" stop-color="#bce9b7" stop-opacity=".68"/>
          <stop offset="1" stop-color="#5cd7d0" stop-opacity="0"/>
        </radialGradient>
      </defs>
      <rect width="840" height="370" fill="url(#P-sea)"/>
      {_stars(rng, "#cbddd7", "#ffdfae")}
      {_constellation(rng, 68, 45, 122, 71, "#a6d7db")}
      {_constellation(rng, 630, 236, 134, 69, "#ddceab")}
      <g stroke="#9cdcd7" fill="none">
        <path d="M127 202 l72 -31" stroke-width=".8"/><path d="M592 232 l63 -27" stroke-width=".7"/>
        <path d="M345 73 l39 -17" stroke-width=".6"/>
      </g>
      <path d="M233 258 Q440 217 876 -14 Q566 159 232 252Z" fill="url(#P-frost)" opacity=".42"/>
      <path d="M232 256 Q477 172 823 -22 Q496 193 232 253Z" fill="url(#P-amber)" opacity=".38"/>
      {"".join(tails)}<g fill="#e2f5d4">{"".join(dust)}</g>
      <ellipse cx="239" cy="252" rx="45" ry="31" fill="url(#P-coma)"
        transform="rotate(-23 239 252)"/>
      {_star(235, 254, 8, "#fffae3")}
    """


def art_for(theme: str, rng: random.Random) -> str:
    """Возвращает содержимое выбранной декоративной иллюстрации без внешнего SVG."""
    return {"nebula": _nebula, "lunar": _lunar, "comet": _comet}[theme](rng)
