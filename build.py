"""Build the profile SVGs in assets/. Run by the workflow (live numbers from the GitHub and Hugging Face APIs).
Look: every image is a screen on an old colour CRT monitor: glow, colour fringing, scanlines, colour static,
a slow rolling refresh bar and rounded tube glass. The top image powers on and boots into the profile in about a second.
Further down, a plain panel shows how Von works with AI coding agents and the real usage numbers.
Fonts are embedded per image (subset to the letters it uses). Logos come from icons.json (Simple Icons, CC0).
Set PROFILE_CACHE=<file> to reuse fetched data between local runs."""
import base64
import html
import io
import json
import os
import random
import re
import struct
import urllib.request
import zlib
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from fontTools import subset
from fontTools.pens.boundsPen import BoundsPen
from fontTools.svgLib.path import parse_path
from fontTools.ttLib import TTFont

GH_USER = "HarshaVardhan3002"
HF_USER = "Harsha001"
W = 1280

# Colour CRT: white and soft grey text on blue-black glass, with bright colours for accents, like a colour terminal.
TUBE = "#05070C"
HOT, P, MID, LOW, FAINT = "#FFFFFF", "#D3DCEE", "#93A9CF", "#52648A", "#172031"
CY, GRN, YEL, MAG, ORG, BLU = "#3FD7FF", "#45F08A", "#FFD23F", "#FF5FCB", "#FF9940", "#5B8CFF"
ACCENTS = [CY, GRN, YEL, MAG, ORG, BLU]
PLASTIC = ("#3A3B3F", "#232428", "#111215")  # monitor case: highlight, body, shadow
# logo colours (brand colours, brightened a little so they read on the dark glass)
BRAND = {"rust": "#FF8A4C", "c": "#8FB4FF", "cplusplus": "#FF5F95", "python": "#FFD43B", "typescript": "#3D9BFF",
         "javascript": "#F7DF1E", "dart": "#2BD8C6", "kotlin": "#B48CFF", "nvidia": "#8EE000", "amd": "#FF5A5F",
         "vulkan": "#FF5A5F", "onnx": "#C9D3E6", "pytorch": "#FF6A3D", "tauri": "#FFC131", "svelte": "#FF5E2B",
         "react": "#61DAFB", "flutter": "#47C5FB", "nodedotjs": "#5FCB4A", "linux": "#FCC624", "docker": "#3FA9FF",
         "git": "#F05033", "githubactions": "#3F8CFF", "huggingface": "#FFD21E"}


def brand(name):
    return BRAND.get(name, CY)

# family name used in the SVG -> font file (OFL fonts, see fonts/)
FONTS = {"VT": "fonts/VT323-Regular.ttf", "Mono": "fonts/JetBrainsMono-Regular.ttf"}
VT = "font-family=\"VT,'VT323',monospace\""  # the terminal face, for everything 20 px and up
MONO = "font-family=\"Mono,'JetBrains Mono',Consolas,monospace\""  # small labels stay crisp
FAMILY = {VT: "VT", MONO: "Mono"}

ICONS = json.load(open("icons.json", encoding="utf-8"))

# repos that are mostly upstream or vendored code, left out of the language stats
VENDORED = {"ROCmFPX", "Intrinsic_Model_harness"}
SKIP_LANGS = {"HTML", "CSS", "SCSS", "Jupyter Notebook", "Shell", "PowerShell", "Batchfile", "Makefile", "CMake",
              "Dockerfile", "TeX", "NSIS", "Nix"}
LANG_ICON = {"Rust": "rust", "C": "c", "C++": "cplusplus", "Python": "python", "TypeScript": "typescript",
             "JavaScript": "javascript", "Dart": "dart", "Kotlin": "kotlin", "Svelte": "svelte", "Cuda": "nvidia"}

# name shown, repo (or url), tag, description lines, language
PROJECTS = [
    ("NIMBUS", "Nimbus_revanced", "DESKTOP AI ASSISTANT",
     ["Always-on assistant pill that lives on your", "desktop and automates the small stuff."], "Rust"),
    ("ZUNZUN", "zunzun", "INFERENCE ENGINE",
     ["Runs huge open-weight MoE models on", "everyday machines with limited RAM."], "C"),
    ("NIMBUS HUD", "nimbus", "SCREEN AGENT",
     ["Agent overlay for Windows and Mac that", "answers questions about anything on screen."], "JavaScript"),
    ("DAIMON", "Daimon", "MOBILE AI CHAT",
     ["A chat app for language models,", "built for your phone."], "TypeScript"),
    ("SCIONFIT", "SCIONfit", "MODEL TESTBED",
     ["Puts AI models through agentic workflows", "in a near-deployment environment."], "Python"),
    ("HCR-EV", "HCR-EV", "EDGE AI",
     ["Real-time EV powertrain optimization with", "sensor fusion and causal reasoning."], "Python"),
    ("NAMMA OFFICE", "https://harshavardhan3002.github.io/namma-office-downloads/", "PRODUCTIVITY SUITE",
     ["Spreadsheet, writer and PDF apps", "with Kannada typing."], "Rust"),
    ("ROCMFPX", "ROCmFPX", "GPU KERNELS",
     ["llama.cpp fork with low-bit weight types", "for AMD GPUs (Vulkan and HIP)."], "C++"),
]

CARD_ALT = {"Nimbus_revanced": "Nimbus: desktop AI assistant, written in Rust",
            "zunzun": "zunzun: inference engine for huge models on everyday machines, written in C",
            "nimbus": "Nimbus HUD: screen agent for Windows and Mac", "Daimon": "Daimon: AI chat app for your phone",
            "SCIONfit": "SCIONfit: testbed for AI models in agentic workflows", "HCR-EV": "HCR-EV: edge AI for EV powertrains",
            "https://harshavardhan3002.github.io/namma-office-downloads/": "Namma Office: office suite for desktop",
            "ROCmFPX": "ROCmFPX: GPU kernels for AMD"}

# language, logo, where it shows up
LANGUAGES = [("Rust", "rust", "Nimbus, Namma Office"), ("C", "c", "zunzun engine"),
             ("C++", "cplusplus", "ROCmFPX kernels"), ("Python", "python", "ML, SCIONfit, HCR-EV"),
             ("TypeScript", "typescript", "Daimon, circuit editor"), ("JavaScript", "javascript", "Nimbus HUD"),
             ("Dart", "dart", "Flutter apps"), ("Kotlin", "kotlin", "Android, Daimon")]
STACK = [("AI / GPU", [("PyTorch", "pytorch"), ("llama.cpp / GGML", None), ("CUDA", "nvidia"), ("ROCm / HIP", "amd"),
                       ("", "vulkan"), ("ONNX", "onnx"), ("XDNA2 NPU", "amd")]),
         ("APPS", [("Tauri", "tauri"), ("Svelte", "svelte"), ("React", "react"), ("Flutter", "flutter"),
                   ("Node.js", "nodedotjs")]),
         ("INFRA", [("Linux", "linux"), ("Docker", "docker"), ("Git", "git"), ("GitHub Actions", "githubactions"),
                    ("Hugging Face Hub", "huggingface")])]

SECTIONS = [("01", "PROJECTS", "THINGS VON HAS BUILT"), ("02", "SKILLS", "LANGUAGES AND TOOLS"),
            ("03", "HUGGING FACE", "SECOND PORTFOLIO: OPEN MODELS"), ("04", "GITHUB", "LIVE ACTIVITY"),
            ("05", "AUTOMATION HUB", "WHAT I BUILD AND WHY")]

_fonts = {}


def font(fam):
    if fam not in _fonts:
        _fonts[fam] = TTFont(FONTS[fam])
    return _fonts[fam]


def width(text, style, size, ls=0):
    f = font(FAMILY[style])
    cmap, hmtx, upm = f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm
    adv = sum(hmtx[cmap.get(ord(ch), ".notdef")][0] for ch in text)
    return adv * size / upm + ls * len(text)


def cap(style, size):
    """Height of a capital letter at this size, for placing text by its top edge."""
    f = font(FAMILY[style])
    return f["OS/2"].sCapHeight / f["head"].unitsPerEm * size


def clip(text, style, maxw, size, ls=0):
    """Cut text that will not fit at this size, ending it with two dots."""
    if width(text, style, size, ls) <= maxw:
        return text
    while text and width(text + "..", style, size, ls) > maxw:
        text = text[:-1]
    return text.rstrip("-_ ") + ".."


def fit(text, style, maxw, size, ls=0):
    while size > 10 and width(text, style, size, ls) > maxw:
        size -= 1
    return size


def wrap(text, style, size, maxw, ls=0):
    lines, cur = [], ""
    for word in text.split():
        nxt = f"{cur} {word}".strip()
        if cur and width(nxt, style, size, ls) > maxw:
            lines.append(cur)
            cur = word
        else:
            cur = nxt
    return lines + [cur]


def t(x, y, s, style, size, fill, ls=0, anchor=None, extra=""):
    a = f' text-anchor="{anchor}"' if anchor else ""
    sp = f' letter-spacing="{ls}"' if ls else ""
    return f'<text x="{x:.1f}" y="{y:.1f}" {style} font-size="{size}" fill="{fill}"{sp}{a}{extra}>{escape(s)}</text>'


def icon(name, x, y, size, fill, extra=""):
    if not name:  # generic chip glyph for tools without a logo
        k = size / 24
        pins = "".join(f"M{x + p * k:.1f} {y + 1 * k:.1f}V{y + 4 * k:.1f}M{x + p * k:.1f} {y + 20 * k:.1f}V{y + 23 * k:.1f}"
                       f"M{x + 1 * k:.1f} {y + p * k:.1f}H{x + 4 * k:.1f}M{x + 20 * k:.1f} {y + p * k:.1f}H{x + 23 * k:.1f}"
                       for p in (8, 12, 16))
        return (f'<g{extra}><rect x="{x + 4.5 * k:.1f}" y="{y + 4.5 * k:.1f}" width="{15 * k:.1f}" height="{15 * k:.1f}" fill="none" '
                f'stroke="{fill}" stroke-width="{2 * k:.1f}"/><path d="{pins}" stroke="{fill}" stroke-width="{1.6 * k:.1f}"/>'
                f'<rect x="{x + 9 * k:.1f}" y="{y + 9 * k:.1f}" width="{6 * k:.1f}" height="{6 * k:.1f}" fill="{fill}"/></g>')
    return f'<path transform="translate({x:.1f} {y:.1f}) scale({size / 24:.4f})" d="{ICONS[name]}" fill="{fill}"{extra}/>'


def logo(name, x, cy, h, maxw, fill):
    """Icon scaled by its real outline: at most h tall and maxw wide, centred on cy. Returns (svg, width)."""
    if not name:
        return icon(None, x, cy - h / 2, h, fill), h
    pen = BoundsPen(None)
    parse_path(ICONS[name], pen)
    x0, y0, x1, y1 = pen.bounds
    k = min(h / (y1 - y0), maxw / (x1 - x0))
    return (f'<path transform="translate({x - x0 * k:.1f} {cy - (y0 + y1) / 2 * k:.1f}) scale({k:.4f})" '
            f'd="{ICONS[name]}" fill="{fill}"/>', (x1 - x0) * k)


def get(url, token=None):
    req = urllib.request.Request(url, headers={"User-Agent": "profile-build"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def embed_fonts(svg):
    # Subset each used font to the characters in this image and inline it, so it renders the same everywhere
    chars = "".join(html.unescape(m) for m in re.findall(r">([^<>]+)<", svg))
    faces = []
    for fam, path in FONTS.items():
        if f'"{fam},' not in svg:
            continue
        f = TTFont(path)
        o = subset.Options()
        o.flavor, o.layout_features, o.hinting = "woff", ["kern"], False
        s = subset.Subsetter(o)
        s.populate(text=chars + " ")
        s.subset(f)
        buf = io.BytesIO()
        f.flavor = "woff"
        f.save(buf)
        faces.append(f"@font-face{{font-family:{fam};src:url(data:font/woff;base64,{base64.b64encode(buf.getvalue()).decode()}) format('woff')}}")
    return svg.replace("<defs>", f"<defs><style>{''.join(faces)}</style>", 1)


def save(path, svg):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(embed_fonts(svg))


def doc(w, h, body, css="", defs=""):
    # resting state = the look without animation, so reduced-motion viewers get the finished screen
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<defs>
{defs}
<style>
@keyframes blink{{50%{{opacity:0}}}} @keyframes on{{from{{opacity:0}}to{{opacity:1}}}} @keyframes off{{from{{opacity:1}}to{{opacity:0}}}}
@keyframes pulse{{0%,100%{{opacity:.35}}50%{{opacity:1}}}}
.blink{{animation:blink 1.1s infinite steps(1)}} .pulse{{animation:pulse 1.8s infinite ease-in-out}}
{css}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>
</defs>
{body}
</svg>"""


# ---------------------------------------------------------------- the CRT


def noise_png(n=96, seed=1983):
    """A tile of sparse colour static (specks on transparent), written by hand so the build needs no image library."""
    rnd, raw = random.Random(seed), bytearray()
    for _ in range(n):
        raw.append(0)
        for _ in range(n):
            if rnd.random() < .3:
                v = rnd.randint(120, 255)
                raw += bytes([max(0, min(255, v + rnd.randint(-90, 60))) for _ in range(3)] + [rnd.randint(40, 140)])
            else:
                raw += b"\0\0\0\0"

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))
    return base64.b64encode(png).decode()


NOISE = noise_png()

# colour tube: the red, green and blue guns land a hair apart (colour fringing), then a tight blur for the core,
# a wide faint one for the bloom, and the split picture on top
GLOW = ('<filter id="glow" x="-3%" y="-6%" width="106%" height="112%" color-interpolation-filters="sRGB">'
        '<feColorMatrix in="SourceGraphic" values="1 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 1 0" result="r0"/>'
        '<feOffset in="r0" dx="-1.1" result="r"/>'
        '<feColorMatrix in="SourceGraphic" values="0 0 0 0 0 0 1 0 0 0 0 0 0 0 0 0 0 0 1 0" result="g"/>'
        '<feColorMatrix in="SourceGraphic" values="0 0 0 0 0 0 0 0 0 0 0 0 1 0 0 0 0 0 1 0" result="b0"/>'
        '<feOffset in="b0" dx="1.1" result="b"/>'
        '<feBlend in="r" in2="g" mode="screen" result="rg"/><feBlend in="rg" in2="b" mode="screen" result="rgb"/>'
        '<feGaussianBlur in="rgb" stdDeviation="1.2" result="core"/>'
        '<feGaussianBlur in="SourceGraphic" stdDeviation="7" result="wide"/>'
        '<feComponentTransfer in="wide" result="bloom"><feFuncA type="linear" slope=".55"/></feComponentTransfer>'
        '<feMerge><feMergeNode in="bloom"/><feMergeNode in="core"/><feMergeNode in="rgb"/></feMerge></filter>')
SOFT_GLOW = ('<filter id="glow" x="-3%" y="-6%" width="106%" height="112%" color-interpolation-filters="sRGB">'
             '<feGaussianBlur in="SourceGraphic" stdDeviation="6" result="wide"/>'
             '<feComponentTransfer in="wide" result="bloom"><feFuncA type="linear" slope=".45"/></feComponentTransfer>'
             '<feMerge><feMergeNode in="bloom"/><feMergeNode in="SourceGraphic"/></feMerge></filter>')


def crt(w, h, content, css="", defs="", inset=10, r=22, roll=9.0, frame=None, box=None, extra_over="", pon="", calm=False):
    """One monitor screen. `content` is drawn in screen coordinates (0, 0 at the top-left of the glass).
    Layers, back to front: case, tube black, glowing content, scanlines, static, rolling bar, flicker, vignette, glare.
    calm=True keeps the glass, glow and scanlines but uses light static and no flicker (for panels meant to be read)."""
    sx, sy, sw, sh = box or (inset, inset, w - 2 * inset, h - 2 * inset)
    d = [SOFT_GLOW if calm else GLOW,
         f'<pattern id="noise" width="96" height="96" patternUnits="userSpaceOnUse"><image width="96" height="96" href="data:image/png;base64,{NOISE}"/></pattern>',
         '<pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse"><rect y="2" width="4" height="2" fill="#000" opacity=".3"/>'
         '<rect y="1.5" width="4" height=".5" fill="#000" opacity=".15"/></pattern>',
         f'<radialGradient id="base" cx=".5" cy=".46" r=".7"><stop offset="0" stop-color="#0F1626"/><stop offset="1" stop-color="{TUBE}"/></radialGradient>',
         '<radialGradient id="vig" cx=".5" cy=".5" r=".72"><stop offset=".6" stop-color="#000" stop-opacity="0"/>'
         '<stop offset=".88" stop-color="#000" stop-opacity=".32"/><stop offset="1" stop-color="#000" stop-opacity=".7"/></radialGradient>',
         '<linearGradient id="glare" x1="0" y1="0" x2=".55" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".07"/>'
         '<stop offset=".3" stop-color="#fff" stop-opacity=".015"/><stop offset=".31" stop-color="#fff" stop-opacity="0"/></linearGradient>',
         '<linearGradient id="rollg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#BFD8FF" stop-opacity="0"/>'
         '<stop offset=".7" stop-color="#BFD8FF" stop-opacity=".05"/><stop offset="1" stop-color="#BFD8FF" stop-opacity="0"/></linearGradient>',
         f'<linearGradient id="case" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{PLASTIC[0]}"/>'
         f'<stop offset=".08" stop-color="{PLASTIC[1]}"/><stop offset="1" stop-color="{PLASTIC[2]}"/></linearGradient>',
         f'<clipPath id="tube"><rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="{r}"/></clipPath>',
         defs]
    if frame is None:  # a slim monitor rim
        frame = (f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="{r + inset * .7:.0f}" fill="url(#case)" stroke="#000" stroke-opacity=".6"/>'
                 f'<rect x="{sx - 2}" y="{sy - 2}" width="{sw + 4}" height="{sh + 4}" rx="{r + 2}" fill="#030406"/>')
    css = [css,
           ".nz{animation:nz .48s steps(1) infinite}"
           "@keyframes nz{0%{transform:translate(0,0)}17%{transform:translate(-41px,-67px)}33%{transform:translate(-83px,-19px)}"
           "50%{transform:translate(-13px,-88px)}67%{transform:translate(-60px,-45px)}83%{transform:translate(-29px,-6px)}}"
           ".flk{animation:flk 7s infinite steps(1)}"
           "@keyframes flk{0%{opacity:0}36%{opacity:.06}36.7%{opacity:0}71%{opacity:.04}71.4%{opacity:0}88%{opacity:.03}88.3%{opacity:0}}"]
    over = (f'<rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="url(#scan)"/>'
            f'<g class="nz"><rect x="{sx}" y="{sy}" width="{sw + 96}" height="{sh + 96}" fill="url(#noise)" opacity="{.16 if calm else .42}"/></g>')
    if roll:
        over += f'<rect class="roll" x="{sx}" y="{sy - 150}" width="{sw}" height="150" fill="url(#rollg)"/>'
        css.append(f".roll{{animation:roll {roll}s linear infinite}} @keyframes roll{{from{{transform:translateY(0)}}to{{transform:translateY({sh + 150}px)}}}}")
    over += (extra_over
             + ("" if calm else f'<rect class="flk" x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="#000" opacity="0"/>')
             + f'<rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="url(#vig)"/>'
             + f'<rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="url(#glare)"/>')
    pic = (f'<g transform="translate({sx} {sy})"><g class="pic{pon}"><rect width="{sw}" height="{sh}" fill="none"/>'
           f'<g filter="url(#glow)">{content}</g></g></g>')
    body = (frame + f'<g clip-path="url(#tube)"><rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="url(#base)"/>'
            + pic + over + "</g>")
    return doc(w, h, body, "\n".join(css), "\n".join(d))


def inv(x, y, text, style, size, ls=2, pad=10, h=None, bg=CY):
    """Inverse video: dark text on a coloured block. Returns (svg, right edge)."""
    h = h or round(size * 1.9)
    tw = width(text, style, size, ls)
    return (f'<rect x="{x}" y="{y}" width="{tw + 2 * pad:.0f}" height="{h}" fill="{bg}"/>'
            + t(x + pad, y + h / 2 + cap(style, size) / 2, text, style, size, TUBE, ls)), x + tw + 2 * pad


def cursor(x, y_base, size, extra="", fill=GRN):
    """Blinking block cursor sitting on the baseline."""
    ch = cap(VT, size)
    return f'<rect class="blink" x="{x:.1f}" y="{y_base - ch:.1f}" width="{size * .42:.1f}" height="{ch:.1f}" fill="{fill}"{extra}/>'


def segbar(x, y, w, frac, cls, h=10, fill=CY):
    """A bar made of character-cell blocks, as an old terminal would draw it. The lit part grows in."""
    cells = max(1, int(w // 9))
    lit = round(cells * frac)
    o = "".join(f'<rect x="{x + i * 9}" y="{y}" width="7" height="{h}" fill="{FAINT}"/>' for i in range(cells))
    if lit:
        o += (f'<g class="bar {cls}">' + "".join(f'<rect x="{x + i * 9}" y="{y}" width="7" height="{h}" fill="{fill}"/>'
                                                for i in range(lit)) + "</g>")
    return o


BAR_CSS = (".bar{transform-box:fill-box;transform-origin:left;animation:grow 1.2s steps(14) both}"
           ".b1{animation-delay:.15s}.b2{animation-delay:.3s}.b3{animation-delay:.45s}.b4{animation-delay:.6s}"
           "@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}")


def header(sw, left, right, dot="blink"):
    """Top line of a panel: a lit square and title on the left, a status on the right, a dotted rule under both."""
    rw = width(right, MONO, 14, 2)
    return (f'<rect x="30" y="27" width="9" height="9" fill="{CY}"/>' + t(50, 37, left, MONO, 15, P, 3)
            + f'<rect class="{dot}" x="{sw - 44 - rw:.0f}" y="28" width="7" height="7" fill="{GRN}"/>'
            + t(sw - 30, 37, right, MONO, 14, MID, 2, "end")
            + f'<line x1="30" y1="54.5" x2="{sw - 30}" y2="54.5" stroke="{LOW}" stroke-dasharray="2 5"/>')


# ---------------------------------------------------------------- hero: the monitor powers on and boots


def hero(d):
    w, h = W, 884
    sx, sy, sw, sh = 58, 54, 1164, 712
    # monitor case: body, screen recess, label, speaker slots, knobs and the power light
    case = (f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="46" fill="url(#case)" stroke="#000" stroke-opacity=".7"/>'
            f'<rect x="10.5" y="10.5" width="{w - 21}" height="{h - 21}" rx="38" fill="none" stroke="#fff" stroke-opacity=".05"/>'
            f'<rect x="{sx - 16}" y="{sy - 16}" width="{sw + 32}" height="{sh + 32}" rx="50" fill="#0A0908" stroke="#000"/>'
            f'<rect x="{sx - 15.5}" y="{sy - 15.5}" width="{sw + 31}" height="{sh + 31}" rx="49.5" fill="none" stroke="#fff" stroke-opacity=".06"/>'
            f'<rect x="{sx - 3}" y="{sy - 3}" width="{sw + 6}" height="{sh + 6}" rx="39" fill="#040302"/>'
            + t(96, 836, "VON  ·  MODEL 3002", MONO, 13, "#8A8478", 5)
            + t(96, 856, "COLOUR MONITOR  ·  1280 × 884", MONO, 11, "#5C5850", 3)
            + "".join(f'<rect x="{560 + i * 12}" y="818" width="5" height="34" rx="2.5" fill="#0C0B0A" stroke="#fff" stroke-opacity=".05"/>'
                      for i in range(14))
            + "".join(f'<circle cx="{cx}" cy="833" r="15" fill="url(#knob)" stroke="#000"/><rect x="{cx - 1.5}" y="820" width="3" height="9" rx="1.5" fill="#8A8478"/>'
                      for cx in (1004, 1050))
            + t(1112, 838, "POWER", MONO, 11, "#8A8478", 3, "end")
            + f'<circle cx="1140" cy="833" r="14" fill="url(#ledhalo)"/><circle cx="1140" cy="833" r="5.5" fill="{GRN}"/>'
            + f'<circle cx="1138.5" cy="831.5" r="1.8" fill="#E9FFF0"/>')
    defs = ('<radialGradient id="knob" cx=".35" cy=".3" r=".8"><stop offset="0" stop-color="#4A4842"/><stop offset="1" stop-color="#151412"/></radialGradient>'
            f'<radialGradient id="ledhalo"><stop offset="0" stop-color="{GRN}" stop-opacity=".55"/><stop offset="1" stop-color="{GRN}" stop-opacity="0"/></radialGradient>')

    # ---- the profile, as it rests
    o = [t(36, 42, "VON-OS 3.0  ·  TTY1  ·  USER PROFILE", MONO, 14, MID, 3),
         t(sw - 36, 42, f"LAST PUSH {d['last_date'].upper()}", MONO, 14, MID, 3, "end"),
         f'<line x1="36" y1="60.5" x2="{sw - 36}" y2="60.5" stroke="{LOW}" stroke-dasharray="2 5"/>']
    size = 268
    base = 92 + cap(VT, size)
    o.append(t(28, base, "VON", VT, size, HOT, 8))
    o.append(cursor(28 + width("VON", VT, size, 8) + 12, base, size))
    o.append(t(36, base + 62, "AI ENGINEER  ·  SYSTEMS DEVELOPER  ·  APP BUILDER", VT, 36, CY, 1))
    y = base + 106
    for line in wrap("I build AI apps for desktop and phone, an engine that runs huge models on everyday "
                     "machines, and GPU kernels for AMD.", VT, 30, 640):
        o.append(t(36, y, line, VT, 30, P))
        y += 32
    tab, r = inv(36, y + 6, "WHAT I DO", MONO, 14, 3, bg=YEL)
    o.append(tab + f'<line x1="{r + 12}" y1="{y + 19.5}" x2="680" y2="{y + 19.5}" stroke="{LOW}" stroke-dasharray="2 5"/>')
    todo = ["Building AI apps for desktop and mobile", "Running giant AI models on everyday machines",
            "Writing GPU kernels for AMD hardware", f"Publishing {d['n_models']} open models on Hugging Face"]
    for i, item in enumerate(todo):
        yy = y + 72 + i * 36
        o.append(t(36, yy, f"{i + 1:02d}", VT, 28, ACCENTS[i]) + t(76, yy, item, VT, 30, P))

    # right: system status box
    bx, by, bw = 744, 92, 384
    rows = [("HF DOWNLOADS, ALL TIME", f"{d['dl']:,}", 92, YEL), ("OPEN MODELS", str(d["n_models"]), 44, GRN),
            ("CONTRIBUTIONS, 12 MONTHS", f"{d['contrib']:,}", 44, MAG), ("GITHUB STARS", f"{d['stars']:,}", 44, ORG),
            ("RIG", "AMD Strix Halo  ·  128 GB", 30, P), ("STATUS", "Online, building", 30, P)]
    bh = 48 + sum(28 + cap(VT, s) + 22 for _, _, s, _ in rows) + 8
    o.append(f'<rect x="{bx + .5}" y="{by + .5}" width="{bw}" height="{bh:.0f}" fill="none" stroke="{CY}"/>'
             f'<rect x="{bx + 4.5}" y="{by + 4.5}" width="{bw - 8}" height="{bh - 8:.0f}" fill="none" stroke="{LOW}" stroke-opacity=".6"/>')
    o.append(inv(bx + 20, by - 13, "SYSTEM STATUS", MONO, 14, 3, 12, 26)[0])
    yy = by + 42
    for lab, val, s, col in rows:
        o.append(t(bx + 24, yy + 10, lab, MONO, 12, MID, 2))
        vb = yy + 22 + cap(VT, s)
        vx = bx + 24
        if lab == "STATUS":
            o.append(f'<rect class="pulse" x="{vx}" y="{vb - 15}" width="13" height="13" fill="{GRN}"/>')
            vx += 24
        o.append(t(vx, vb, val, VT, fit(val, VT, bx + bw - 24 - vx, s), col))
        yy = vb + 22
        if lab != "STATUS":
            o.append(f'<line x1="{bx + 24}" y1="{yy - 9.5}" x2="{bx + bw - 24}" y2="{yy - 9.5}" stroke="{LOW}" stroke-dasharray="2 5"/>')

    # bottom status bar in inverse video
    o.append(f'<rect x="24" y="{sh - 58}" width="{sw - 48}" height="34" fill="{BLU}"/>'
             + t(40, sh - 32, "READY.", VT, 28, HOT, 1)
             + f'<rect class="blink" x="{40 + width("READY.", VT, 28, 1) + 8:.0f}" y="{sh - 48}" width="12" height="18" fill="{HOT}"/>'
             + t(sw - 40, sh - 32, "SCROLL DOWN: PROJECTS, SKILLS, MODELS, ACTIVITY", VT, 28, HOT, 1, "end"))
    prof = f'<g class="prof">{"".join(o)}</g>'

    # ---- boot screen, shown only while the monitor starts (hidden at rest)
    boot_lines = ["VON BIOS 3.002    (C) 1987-2026", "MEMORY TEST ........ 131072 MB  OK",
                  "GRAPHICS ........... AMD RADEON 8060S", "NPU ................ AMD XDNA2",
                  "LOADING PROFILE: VON"]
    times = [.38, .46, .54, .62, .7]
    b = [f'<g class="bl{i}">' + t(40, 92 + i * 44, line, VT, 36, P if i else CY, 1) + "</g>" for i, line in enumerate(boot_lines)]
    b.append(f'<g class="bl4">' + t(40, 92 + 5 * 44 + 6, "[", VT, 36, P) + segbar(62, 92 + 5 * 44 - 18, 560, 1, "bootbar", fill=GRN) + t(632, 92 + 5 * 44 + 6, "]", VT, 36, P) + "</g>")
    boot = f'<g class="boot">{"".join(b)}</g>'

    css = [".boot{opacity:0;animation:on .01s both,off .01s .98s forwards}",
           *[f".bl{i}{{opacity:0;animation:on .01s {tm}s forwards}}" for i, tm in enumerate(times)],
           ".bar.bootbar{transform-box:fill-box;transform-origin:left;animation:grow .22s .72s steps(10) both}"
           "@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}",
           ".prof{animation:on .01s 1s both}",
           # power on: a bright line opens into the picture, with a short surge of brightness
           ".pon{transform-box:fill-box;transform-origin:50% 50%;animation:pon .26s .14s both cubic-bezier(.25,.8,.3,1)}"
           "@keyframes pon{0%{opacity:0;transform:scale(1,.004)}1%{opacity:1;transform:scale(1,.004)}100%{opacity:1;transform:none}}",
           ".pline{transform-box:fill-box;transform-origin:50% 50%;opacity:0;animation:pline .12s .02s both ease-out,off .03s .15s forwards}"
           "@keyframes pline{from{opacity:1;transform:scaleX(0)}to{opacity:1;transform:scaleX(1)}}",
           ".surge{opacity:0;animation:surge .6s .14s both ease-out} @keyframes surge{from{opacity:.22}to{opacity:0}}",
           ".surge2{opacity:0;animation:surge .4s 1s forwards ease-out}"]
    over = (f'<rect class="pline" x="{sx + 60}" y="{sy + sh / 2 - 2}" width="{sw - 120}" height="4" fill="{HOT}"/>'
            f'<rect class="surge" x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="#E6EEFF"/>'
            f'<rect class="surge2" x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="#E6EEFF"/>')
    return crt(w, h, boot + prof, "\n".join(css), defs, frame=case, box=(sx, sy, sw, sh), r=36, roll=8.0,
               extra_over=over, pon=" pon")


# ---------------------------------------------------------------- sections and cards


def section(num, title, sub, w=W, h=104):
    inset = 8
    sw, sh = w - 2 * inset, h - 2 * inset
    size = 56
    base = sh / 2 + cap(VT, size) / 2 + 1
    tab, r = inv(22, sh / 2 - 21, num, VT, 40, 1, 12, 42, bg=ACCENTS[(int(num) - 1) % len(ACCENTS)])
    o = (tab + t(r + 10, base, "C:\\VON>", VT, size, MID)
         + t(r + 18 + width("C:\\VON>", VT, size), base, title, VT, size, HOT, 2))
    o += cursor(r + 30 + width("C:\\VON>", VT, size) + width(title, VT, size, 2), base, size)
    o += t(sw - 26, sh / 2 - 4, sub, MONO, 14, MID, 3, "end") + t(sw - 26, sh / 2 + 18, f"SCREEN {num} / {len(SECTIONS):02d}", MONO, 12, LOW, 3, "end")
    return crt(w, h, o, inset=inset, r=14, roll=None)


def card(i, name, tag, desc, lang, stars, url, w=620, h=252):
    inset = 9
    sw, sh = w - 2 * inset, h - 2 * inset
    cta = "DOWNLOAD >" if url.startswith("http") else "SOURCE >"
    accent = ACCENTS[(i - 1) % len(ACCENTS)]
    tab, _ = inv(20, 18, tag, MONO, 13, 2, 10, 26, bg=accent)
    star = ""
    if stars:
        sx = sw - 24 - width(cta, VT, 28, 1) - 70
        star = (f'<path d="M{sx} {sh - 37}l3.2 6.6 7.2 1-5.2 5 1.2 7.2-6.4-3.4-6.4 3.4 1.2-7.2-5.2-5 7.2-1z" fill="{YEL}"/>'
                + t(sx + 14, sh - 21, str(stars), VT, 28, HOT))
    o = (tab + t(sw - 22, 36, f"{i:02d} / {len(PROJECTS):02d}", MONO, 13, LOW, 2, "end")
         + t(18, 104, name, VT, fit(name, VT, sw - 40, 64, 2), HOT, 2)
         + "".join(t(20, 140 + k * 28, line, VT, 28, P) for k, line in enumerate(desc))
         + f'<line x1="20" y1="{sh - 56.5}" x2="{sw - 20}" y2="{sh - 56.5}" stroke="{LOW}" stroke-dasharray="2 5"/>'
         + icon(LANG_ICON[lang], 20, sh - 41, 22, brand(LANG_ICON[lang]))
         + t(54, sh - 23, lang.upper(), MONO, 14, MID, 2)
         + star
         + t(sw - 22, sh - 21, cta, VT, 28, accent, 1, "end"))
    return crt(w, h, o, inset=inset, r=18, roll=None)


def skills(w=W):
    inset = 10
    sw = w - 2 * inset
    out, x0, y0, gap = [], 30, 80, 16
    tw, th = (sw - 60 - 3 * gap) / 4, 120
    for k, (lang, ic, where) in enumerate(LANGUAGES):
        x, y = x0 + (k % 4) * (tw + gap), y0 + (k // 4) * (th + gap)
        out.append(f'<rect x="{x + .5:.1f}" y="{y + .5}" width="{tw - 1:.1f}" height="{th - 1}" fill="none" stroke="{LOW}"/>'
                   + f'<rect x="{x}" y="{y + 18}" width="4" height="{th - 36}" fill="{brand(ic)}"/>'
                   + icon(ic, x + 24, y + 32, 56, brand(ic))
                   + t(x + 98, y + 64, lang, VT, fit(lang, VT, tw - 110, 46, 1), HOT, 1)
                   + t(x + 99, y + 94, where, VT, fit(where, VT, tw - 112, 25), MID))
    y = y0 + 2 * (th + gap) + 34
    for row, (label, items) in enumerate(STACK):
        out.append(t(30, y + 6, label, MONO, 15, ACCENTS[row], 3))
        x = 190
        for name, ic in items:
            iw = logo(ic, 0, 0, 20, 52, P)[1]
            cw = 14 + iw + (10 + width(name, VT, 26) + 16 if name else 14)  # a wordmark logo can stand alone
            if x + cw > sw - 30:
                x, y = 190, y + 54
            out.append(f'<rect x="{x + .5:.1f}" y="{y - 20.5}" width="{cw - 1:.1f}" height="40" fill="none" stroke="{LOW}"/>'
                       + logo(ic, x + 14, y - 1, 20, 52, brand(ic))[0] + t(x + 24 + iw, y + 7, name, VT, 26, P))
            x += cw + 10
        y += 66
    n = len(LANGUAGES) + sum(len(i) for _, i in STACK)
    sh = y - 20
    body = header(sw, "SKILLS  //  LOADOUT", f"{len(LANGUAGES)} LANGUAGES  ·  {n - len(LANGUAGES)} TOOLS") + "".join(out)
    return crt(w, sh + 2 * inset, body, inset=inset, roll=11.0)


# ---------------------------------------------------------------- live panels


def hf_panel(ranked, stamp, w=W, n_top=8):
    """Top models by all-time downloads and how the downloads split between them. The total lives in the hero only."""
    inset = 10
    total = sum(n for _, n in ranked) or 1
    top, rest = ranked[:n_top], ranked[n_top:]
    rows = [(name, n, ACCENTS[k % len(ACCENTS)]) for k, (name, n) in enumerate(top)]
    if rest:
        rows.append((f"All other {len(rest)} models", sum(n for _, n in rest), MID))
    sw = w - 2 * inset
    sh = 236 + len(rows) * 42 + 40
    o = [header(sw, "OPEN MODELS  //  TOP MODELS BY DOWNLOADS", f"HUGGINGFACE.CO/{HF_USER.upper()}")]
    o.append(icon("huggingface", 30, 80, 44, brand("huggingface")) + t(88, 116, "Open models, tuned for AMD", VT, 46, HOT, 1))
    tx = sw - 30
    for k, tg in reversed(list(enumerate(["LLM", "IMAGE", "VIDEO", "SPEECH ON NPU"]))):
        tw = width(tg, MONO, 13, 2) + 22
        tx -= tw
        o.append(f'<rect x="{tx + .5:.1f}" y="{88.5}" width="{tw:.0f}" height="28" fill="none" stroke="{ACCENTS[k]}" stroke-opacity=".6"/>'
                 + t(tx + 11, 108, tg, MONO, 13, ACCENTS[k], 2))
        tx -= 10
    o.append(t(30, 160, "Models I quantized to run fast on AMD GPUs and Strix Halo, every file scored against the original, "
                        "plus speech models ported to the AMD NPU.", VT, fit("Models I quantized to run fast on AMD GPUs and "
                        "Strix Halo, every file scored against the original, plus speech models ported to the AMD NPU.", VT, sw - 60, 28), P))
    o.append(t(30, 204, "MODEL", MONO, 13, MID, 3) + t(640, 204, "SHARE OF ALL DOWNLOADS", MONO, 13, MID, 3)
             + t(sw - 30, 204, "DOWNLOADS", MONO, 13, MID, 3, "end")
             + f'<line x1="30" y1="216.5" x2="{sw - 30}" y2="216.5" stroke="{LOW}" stroke-dasharray="2 5"/>')
    peak = max(n for _, n, _ in rows) or 1
    css = [BAR_CSS]
    for k, (name, n, col) in enumerate(rows):
        y = 256 + k * 42
        other = k == len(top)
        o.append((t(30, y, f"{k + 1:02d}", VT, 28, col) if not other else "")
                 + t(76 if not other else 30, y, clip(name, VT, 540, 28), VT, 28, P if not other else MID)
                 + segbar(640, y - 14, 340, n / peak, f"h{k}", 12, col)
                 + t(1076, y, f"{n / total * 100:.0f}%", VT, 30, col, anchor="end")
                 + t(sw - 30, y, f"{n:,}", VT, 30, HOT if not other else MID, anchor="end"))
        css.append(f".h{k}{{animation-delay:{.1 * k:.1f}s}}")
    o.append(t(sw - 30, sh - 22, f"SYNCED {stamp}", MONO, 12, LOW, 2, "end"))
    return crt(w, sh + 2 * inset, "".join(o), "".join(css), inset=inset, roll=10.0)


def gh_panel(n_repos, contrib, top, last, w=W, h=330):
    inset = 10
    sw, sh = w - 2 * inset, h - 2 * inset
    total = sum(n for _, n in top) or 1
    rows = ""
    for k, (lang, n) in enumerate(top):
        y = 124 + k * 36
        share = n / total
        col = brand(LANG_ICON.get(lang))
        rows += (icon(LANG_ICON.get(lang), 598, y - 19, 22, col)
                 + t(634, y, lang, VT, 28, P)
                 + segbar(790, y - 13, 342, share, f"b{k}", fill=col)
                 + t(sw - 30, y, f"{share * 100:.0f}%", VT, 30, HOT, anchor="end"))
    b = 164
    body = (header(sw, "ACTIVITY LOG  //  PUBLIC REPOS", "UPDATED DAILY")
            + t(30, b, str(n_repos), VT, 96, CY) + t(32, b + 30, "PUBLIC REPOS", MONO, 13, MID, 2)
            + t(210, b, f"{contrib:,}", VT, 96, GRN) + t(212, b + 30, "CONTRIBUTIONS, LAST 12 MONTHS", MONO, 13, MID, 2)
            + f'<line x1="30" y1="226.5" x2="536" y2="226.5" stroke="{LOW}" stroke-dasharray="2 5"/>'
            + t(32, 262, "LAST PUSH", MONO, 13, MID, 2) + t(160, 264, last, VT, fit(last, VT, 380, 28), P)
            + f'<line x1="566.5" y1="84" x2="566.5" y2="{sh - 30}" stroke="{LOW}" stroke-dasharray="2 5"/>'
            + t(598, 90, "TOP LANGUAGES IN MY OWN REPOS", MONO, 13, MID, 2) + rows)
    return crt(w, h, body, BAR_CSS, inset=inset, roll=10.0)


def automation(s, n_models, w=W, h=760):
    """The automation hub: automation in the middle, the parallel stacks that feed it, how they add up to autonomy, plus the real usage numbers
    from choom.json, synced daily. A calm screen: no flicker, no rolling bar, light static."""
    inset = 10
    sw, sh = w - 2 * inset, h - 2 * inset
    tok = f"{s['tokens'] / 1e9:.1f}B" if s["tokens"] >= 1e9 else f"{s['tokens'] / 1e6:.0f}M"
    hour = f"{s['peak_hour']:02d}:00"
    card_bg = "#0B1220"
    o, css = [], []

    # ---- left: automation is the hub; the parallel stacks around it feed it (dots flow in, results flow out)
    o.append(t(30, 94, "PARALLEL STACKS", MONO, 13, MID, 3))
    cx, cy = 255, 262
    stacks = [("QUANT FACTORY", "OWN LOCAL MODELS", 120, 150, GRN), ("MULTI-HARNESS", "AGENTS IN PARALLEL", 390, 150, CY),
              ("NIMBUS", "DESKTOP ASSISTANT", 120, 374, YEL), ("NIMBUS HUD", "SCREEN AGENT", 390, 374, MAG)]
    for k, (_, _, ax, ay, col) in enumerate(stacks):
        o.append(f'<line x1="{cx}" y1="{cy}" x2="{ax}" y2="{ay}" stroke="{col}" stroke-opacity=".45" stroke-width="2" stroke-dasharray="3 6"/>')
        dx, dy = ax - cx, ay - cy
        o.append(f'<circle class="in{k}" cx="{cx}" cy="{cy}" r="4.5" fill="{col}"/>'
                 f'<circle class="out{k}" cx="{cx}" cy="{cy}" r="3.5" fill="{HOT}"/>')
        css.append(f".in{k}{{opacity:0;animation:in{k} 2.8s {k * .7:.1f}s infinite linear}}"
                   f"@keyframes in{k}{{0%{{opacity:0;transform:translate({dx}px,{dy}px)}}12%{{opacity:1}}80%{{opacity:1}}"
                   f"100%{{opacity:0;transform:none}}}}"
                   f".out{k}{{opacity:0;animation:out{k} 2.8s {k * .7 + 1.4:.1f}s infinite linear}}"
                   f"@keyframes out{k}{{0%{{opacity:0;transform:none}}12%{{opacity:1}}80%{{opacity:1}}"
                   f"100%{{opacity:0;transform:translate({dx}px,{dy}px)}}}}")
    for name, sub, ax, ay, col in stacks:
        o.append(f'<rect x="{ax - 90}" y="{ay - 30}" width="180" height="60" rx="6" fill="{card_bg}" stroke="{col}" stroke-opacity=".8" stroke-width="1.5"/>'
                 + f'<rect x="{ax - 78}" y="{ay - 18}" width="7" height="7" fill="{col}"/>'
                 + t(ax + 6, ay + 6, name, VT, fit(name, VT, 140, 30, 1), col, 1, "middle")
                 + t(ax, ay + 22, sub, MONO, 10, MID, 2, "middle"))
    o.append(f'<rect x="{cx - 118}" y="{cy - 44}" width="236" height="88" rx="8" fill="{card_bg}" stroke="{HOT}" stroke-width="2"/>'
             + t(cx, cy + 6, "AUTOMATION", VT, fit("AUTOMATION", VT, 200, 46, 3), HOT, 3, "middle")
             + t(cx, cy + 30, "THE HUB  ·  PRIMARY FOCUS", MONO, 11, P, 2, "middle"))

    # ---- right: what it means, in plain words, and how the stacks build up to autonomy
    rx, rw = 528, sw - 30 - 528
    o.append(t(rx, 94, "MY PRIMARY AI FOCUS", MONO, 13, CY, 3))
    o.append(t(rx - 2, 158, "Automate everything.", VT, 62, HOT, 1))
    y = 204
    for line in wrap("Automation is my main AI focus. To keep it autonomous, I build the stack under it in parallel: "
                     "my own local models, many agent harnesses at once, and the apps that run it.", VT, 29, rw):
        o.append(t(rx, y, line, VT, 29, P))
        y += 32
    steps = [("MODELS", f"Quant factory: {n_models}", "open models, local"), ("AGENTS", "Many harnesses,", "run in parallel"),
             ("APPS", "Nimbus, Nimbus HUD", "and more"), ("AUTONOMY", "Runs on my own", "hardware, nonstop")]
    gap = 14
    bw = (rw - 3 * gap) / 4
    by = max(300, y + 4)
    for k, (step, l1, l2) in enumerate(steps):
        x = rx + k * (bw + gap)
        col = ACCENTS[k]
        o.append(f'<rect x="{x:.1f}" y="{by}" width="{bw:.1f}" height="104" rx="6" fill="{card_bg}" stroke="{LOW}"/>'
                 + f'<rect x="{x:.1f}" y="{by}" width="{bw:.1f}" height="4" rx="2" fill="{col}"/>'
                 + t(x + 16, by + 42, f"{k + 1:02d}", VT, 28, col)
                 + t(x + 50, by + 42, step, VT, fit(step, VT, bw - 62, 34, 2), HOT, 2)
                 + t(x + 16, by + 68, l1, MONO, 11, MID, 1) + t(x + 16, by + 85, l2, MONO, 11, MID, 1))
        if k < 3:
            o.append(f'<line x1="{x + bw:.1f}" y1="{by + 52}" x2="{x + bw + gap:.1f}" y2="{by + 52}" stroke="{col}" stroke-width="2"/>')

    # ---- the numbers, as tiles
    ty = 448
    o.append(f'<line x1="30" y1="{ty - 18}.5" x2="{sw - 30}" y2="{ty - 18}.5" stroke="{LOW}" stroke-dasharray="2 5"/>')
    stats = [("SESSIONS", f"{s['sessions']:,}"), ("MESSAGES", f"{s['messages']:,}"), ("TOOL CALLS", f"{s['tool_calls']:,}"),
             ("TOKENS", tok), ("ACTIVE DAYS", str(s["days_active"])), ("MOST ACTIVE", hour)]
    tw_ = (sw - 60 - 5 * 12) / 6
    for k, (lab, val) in enumerate(stats):
        x = 30 + k * (tw_ + 12)
        o.append(f'<rect x="{x:.1f}" y="{ty}" width="{tw_:.1f}" height="92" rx="6" fill="{card_bg}" stroke="{LOW}"/>'
                 + f'<rect x="{x + 16:.1f}" y="{ty + 14}" width="24" height="3" fill="{ACCENTS[k]}"/>'
                 + t(x + 16, ty + 36, lab, MONO, 11, MID, 2)
                 + t(x + 16, ty + 78, val, VT, fit(val, VT, tw_ - 32, 46), HOT))

    # ---- daily activity as a smooth area (7-day average, so it reads as a trend)
    daily = s["daily"][-120:]
    avg = [sum(daily[max(0, i - 6):i + 1]) / len(daily[max(0, i - 6):i + 1]) for i in range(len(daily))]
    peak = max(avg) or 1
    x0, x1, base, top = 30, sw - 30, sh - 46, ty + 150
    ch = base - top
    o.append(t(30, ty + 128, "AGENT ACTIVITY  ·  MESSAGES PER DAY, 7-DAY AVERAGE", MONO, 12, MID, 2))
    o.append("".join(f'<line x1="{x0}" y1="{base - ch * f:.1f}" x2="{x1}" y2="{base - ch * f:.1f}" stroke="{FAINT}"/>' for f in (.33, .66, 1)))
    pts = [(x0 + (x1 - x0) * i / (len(avg) - 1), base - ch * v / peak) for i, v in enumerate(avg)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    o.append(f'<polygon points="{x0},{base} {line} {x1},{base}" fill="url(#area)"/>'
             + f'<polyline points="{line}" fill="none" stroke="{GRN}" stroke-width="2.2" stroke-linejoin="round"/>'
             + f'<line x1="{x0}" y1="{base}.5" x2="{x1}" y2="{base}.5" stroke="{LOW}"/>'
             + f'<circle class="pulse" cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="5" fill="{GRN}"/>'
             + t(x0, base + 24, "120 DAYS AGO", MONO, 11, LOW, 2) + t(x1, base + 24, "TODAY", MONO, 11, LOW, 2, "end"))

    body = header(sw, "AUTOMATION HUB  //  PARALLEL STACKS, ONE GOAL", "SYNCED DAILY", "pulse") + "".join(o)
    defs = (f'<linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{GRN}" stop-opacity=".42"/>'
            f'<stop offset="1" stop-color="{GRN}" stop-opacity="0"/></linearGradient>')
    return crt(w, h, body, "".join(css), defs, inset=inset, roll=None, calm=True)


def footer(w=W, h=140):
    inset = 10
    sw, sh = w - 2 * inset, h - 2 * inset
    msg = "END OF TRANSMISSION"
    size = 50
    mw = width(msg, VT, size, 3)
    base = 62
    o = (t(sw / 2, base, msg, VT, size, HOT, 3, "middle") + cursor(sw / 2 + mw / 2 + 8, base, size)
         + t(sw / 2, base + 34, "VON  ·  STILL ONLINE  ·  NUMBERS REFRESH EVERY 6 HOURS", MONO, 13, MID, 3, "middle"))
    return crt(w, h, o, inset=inset, r=18, roll=None)


# ---------------------------------------------------------------- data and main


def readme_cards(ranked):
    """Rewrite the project links in README.md (between the cards markers) so they match the card order."""
    links = "\n".join(f'<a href="{repo if repo.startswith("http") else f"https://github.com/{GH_USER}/{repo}"}">'
                      f'<img src="assets/card-{i:02d}.svg" width="49%" alt="{escape(CARD_ALT[repo])}"></a>'
                      for i, (_, repo, _, _, _) in enumerate(ranked, 1))
    text = open("README.md", encoding="utf-8").read()
    new = re.sub(r"(<!-- cards -->\n).*?(\n<!-- /cards -->)", lambda m: m.group(1) + links + m.group(2), text, flags=re.S)
    if new != text:
        with open("README.md", "w", encoding="utf-8", newline="\n") as f:
            f.write(new)


def fetch():
    token = os.environ.get("GITHUB_TOKEN")
    repos = get(f"https://api.github.com/users/{GH_USER}/repos?per_page=100&type=owner", token)
    own = [r for r in repos if not r["fork"]]
    langs = {}
    for r in own:
        if r["name"] in VENDORED:
            continue
        for lang, n in get(r["languages_url"], token).items():
            if lang not in SKIP_LANGS:
                langs[lang] = langs.get(lang, 0) + n
    q = json.dumps({"query": f'{{user(login:"{GH_USER}"){{contributionsCollection{{contributionCalendar{{totalContributions}}}}}}}}'})
    req = urllib.request.Request("https://api.github.com/graphql", data=q.encode(),
                                 headers={"Authorization": f"Bearer {token}", "User-Agent": "profile-build"})
    with urllib.request.urlopen(req, timeout=60) as r:
        contrib = json.load(r)["data"]["user"]["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    models = get(f"https://huggingface.co/api/models?author={HF_USER}&limit=1000&expand[]=downloadsAllTime")
    return {"repos": [{k: r[k] for k in ("name", "fork", "stargazers_count", "pushed_at")} for r in repos],
            "langs": langs, "contrib": contrib,
            "models": [{"id": m["id"], "downloadsAllTime": m.get("downloadsAllTime", 0)} for m in models]}


def main():
    cache = os.environ.get("PROFILE_CACHE")
    if cache and os.path.exists(cache):
        data = json.load(open(cache, encoding="utf-8"))
    else:
        data = fetch()
        if cache:
            json.dump(data, open(cache, "w", encoding="utf-8"))
    repos, models = data["repos"], data["models"]
    own = [r for r in repos if not r["fork"]]
    stars = {r["name"]: r["stargazers_count"] for r in repos}
    hf_dl = sum(m["downloadsAllTime"] for m in models)
    last = max((r for r in own if r["name"] != GH_USER), key=lambda r: r["pushed_at"])
    last_date = datetime.fromisoformat(last["pushed_at"].replace("Z", "+00:00")).strftime("%d %b %Y")
    d = {"n_models": len(models), "dl": hf_dl, "contrib": data["contrib"], "last_repo": last["name"], "last_date": last_date,
         "stars": sum(stars.values())}
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    save("assets/hero.svg", hero(d))
    for num, title, sub in SECTIONS:
        save(f"assets/section-{num}.svg", section(num, title, sub))
    # cards in star order, most stars first (ties keep the PROJECTS order); the README links follow the same order
    ranked = sorted(PROJECTS, key=lambda p: -stars.get(p[1], 0))
    for i, (name, repo, tag, desc, lang) in enumerate(ranked, 1):
        save(f"assets/card-{i:02d}.svg", card(i, name, tag, desc, lang, stars.get(repo, 0), repo))
    readme_cards(ranked)
    save("assets/skills.svg", skills())
    ranked_models = sorted(((m["id"].split("/")[1], m["downloadsAllTime"]) for m in models), key=lambda m: -m[1])
    save("assets/hugging-face.svg", hf_panel(ranked_models, stamp))
    top = sorted(data["langs"].items(), key=lambda kv: -kv[1])[:5]
    save("assets/stats-github.svg", gh_panel(len(own), data["contrib"], top, f"{last_date}  ·  {last['name']}"))
    if os.path.exists("choom.json"):
        save("assets/assistant.svg", automation(json.load(open("choom.json", encoding="utf-8")), len(models)))
    save("assets/footer.svg", footer())
    print(len(own), data["contrib"], hf_dl, len(models), top)


if __name__ == "__main__":
    main()
