"""Gera o ícone do app (gato preto sobre gradiente rosa->violeta). Uso: python scripts/make_icon.py"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

S = 1024
ROOT = Path(__file__).resolve().parents[1]


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def make() -> Image.Image:
    bg = Image.new("RGB", (S, S))
    px = bg.load()
    c1, c2, c3 = (255, 154, 200), (178, 140, 255), (110, 170, 255)
    for y in range(S):
        for x in range(S):
            t = (x * .45 + y * .75) / (S * 1.2)
            px[x, y] = lerp(c1, c2, t * 2) if t < .5 else lerp(c2, c3, (t - .5) * 2)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, S - 1, S - 1), radius=230, fill=255)
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste(bg, (0, 0), mask)
    # brilho suave no topo
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((-200, -420, S + 200, 380), fill=(255, 255, 255, 70))
    glow = glow.filter(ImageFilter.GaussianBlur(40))
    out = Image.alpha_composite(out, Image.composite(glow, Image.new("RGBA", (S, S), (0, 0, 0, 0)), mask))
    d = ImageDraw.Draw(out)
    ink = (22, 18, 30, 255)
    # sombra do gato
    sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse((190, 360, 834, 880), fill=(60, 20, 90, 90))
    out = Image.alpha_composite(out, sh.filter(ImageFilter.GaussianBlur(30)).transform((S, S), Image.AFFINE, (1, 0, 0, 0, 1, -24)))
    d = ImageDraw.Draw(out)
    # orelhas
    d.polygon([(212, 470), (232, 188), (452, 352)], fill=ink)
    d.polygon([(812, 470), (792, 188), (572, 352)], fill=ink)
    d.polygon([(268, 410), (278, 276), (386, 358)], fill=(255, 150, 190, 255))
    d.polygon([(756, 410), (746, 276), (638, 358)], fill=(255, 150, 190, 255))
    # cabeça
    d.ellipse((172, 306, 852, 846), fill=ink)
    # olhos
    for cx in (392, 632):
        d.ellipse((cx - 82, 520, cx + 82, 684), fill=(255, 255, 255, 255))
        d.ellipse((cx - 50, 548, cx + 50, 662), fill=(255, 190, 70, 255))
        d.ellipse((cx - 20, 556, cx + 20, 656), fill=ink)
        d.ellipse((cx - 44, 556, cx - 8, 592), fill=(255, 255, 255, 255))
    # nariz e boca
    d.polygon([(512, 706), (478, 676), (546, 676)], fill=(255, 140, 180, 255))
    d.arc((452, 700, 512, 760), 10, 170, fill=(255, 255, 255, 220), width=9)
    d.arc((512, 700, 572, 760), 10, 170, fill=(255, 255, 255, 220), width=9)
    # bigodes
    for sgn in (-1, 1):
        for dy, dx in ((-14, 190), (22, 205), (58, 180)):
            x0 = 512 + sgn * 120
            d.line((x0, 726 + dy, 512 + sgn * dx + sgn * 150, 716 + dy * 2), fill=(255, 255, 255, 150), width=7)
    # florzinha (Flora) na orelha
    fx, fy = 700, 262
    for k in range(5):
        import math
        a = k * 2 * math.pi / 5
        d.ellipse((fx + 40 * math.cos(a) - 28, fy + 40 * math.sin(a) - 28, fx + 40 * math.cos(a) + 28, fy + 40 * math.sin(a) + 28), fill=(255, 236, 246, 255))
    d.ellipse((fx - 22, fy - 22, fx + 22, fy + 22), fill=(255, 205, 90, 255))
    return out


if __name__ == "__main__":
    im = make()
    sizes = [16, 24, 32, 48, 64, 128, 256]
    targets = {
        "flora/assets": ["icon.ico", "icon.png", "icon_256.png"],
        "installer": ["icon.ico"],
        "desktop/src-tauri/icons": ["icon.ico", "icon.png", "32x32.png", "128x128.png"],
        "flora/ui": ["icon.png"],
    }
    for folder, names in targets.items():
        p = ROOT / folder
        p.mkdir(parents=True, exist_ok=True)
        for n in names:
            if n.endswith(".ico"):
                im.resize((256, 256), Image.LANCZOS).save(p / n, sizes=[(s, s) for s in sizes])
            elif n == "32x32.png":
                im.resize((32, 32), Image.LANCZOS).save(p / n)
            elif n == "128x128.png":
                im.resize((128, 128), Image.LANCZOS).save(p / n)
            elif n == "icon_256.png":
                im.resize((256, 256), Image.LANCZOS).save(p / n)
            else:
                im.resize((512, 512), Image.LANCZOS).save(p / n)
    print("ok")
