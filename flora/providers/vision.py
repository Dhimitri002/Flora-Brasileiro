"""Visão computacional: captura da tela / câmera e descrição por LLM multimodal."""
from __future__ import annotations

import base64
import io
from typing import Optional

from ..config import cfg


def _shrink(img, max_side: int, quality: int = 82) -> bytes:
    img = img.convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def _grab_pil(monitor=None, region=None, window=False):
    """Captura como imagem PIL. monitor: None/'auto' = monitor da janela ativa; 0 = todos; 1..n.
    region: (x0, y0, x1, y1) em frações 0..1 do monitor (zoom). window=True recorta só a janela ativa."""
    from PIL import Image
    try:
        import mss
    except ImportError:
        from PIL import ImageGrab
        img = ImageGrab.grab(all_screens=True)
        return _crop_frac(img, region)
    with mss.mss() as sct:
        mons = sct.monitors
        if monitor in (None, "auto"):
            monitor = cfg.get("vision.monitor", "auto")
        box = None
        if window:
            from .. import winutil
            fg = winutil.foreground()
            if fg and fg.get("rect"):
                l, t, r, b = fg["rect"]
                if r - l > 200 and b - t > 150:
                    box = {"left": l, "top": t, "width": r - l, "height": b - t}
        if box is None:
            if monitor in (None, "auto"):
                from .. import winutil
                fg = winutil.foreground()
                idx = 1
                if fg and fg.get("rect"):
                    cx = (fg["rect"][0] + fg["rect"][2]) // 2
                    cy = (fg["rect"][1] + fg["rect"][3]) // 2
                    for i, m in enumerate(mons[1:], 1):
                        if m["left"] <= cx < m["left"] + m["width"] and m["top"] <= cy < m["top"] + m["height"]:
                            idx = i
                            break
                box = mons[min(idx, len(mons) - 1)]
            else:
                box = mons[min(max(int(monitor), 0), len(mons) - 1)]
        shot = sct.grab(box)
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    return _crop_frac(img, region)


def _crop_frac(img, region):
    if region:
        w, h = img.size
        x0, y0, x1, y1 = [max(0.0, min(1.0, float(v))) for v in region]
        if x1 > x0 and y1 > y0:
            img = img.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h)))
    return img


def capture_screen(monitor=None, region=None, window=False, max_side: int | None = None) -> bytes:
    """Imagem JPEG da tela. Resolução maior que antes (padrão 1600px) para ler textos/HUD de jogos."""
    ms = max_side or cfg.get("vision.screen_max_side", 1600)
    return _shrink(_grab_pil(monitor, region, window), ms, cfg.get("vision.jpeg_quality", 82))


def capture_zoom(region=(0.25, 0.25, 0.75, 0.75), monitor=None) -> bytes:
    """Recorte ampliado (ex.: minimapa, vida, chat do jogo)."""
    return _shrink(_grab_pil(monitor, region), 1400, 88)


def frame_signature(jpeg: bytes) -> list[int]:
    """Assinatura minúscula (16x9 cinza) para detectar mudança de cena sem gastar a API de visão."""
    from PIL import Image
    im = Image.open(io.BytesIO(jpeg)).convert("L").resize((16, 9))
    return list(im.getdata())


def frame_diff(a: list[int], b: list[int]) -> float:
    if not a or not b or len(a) != len(b):
        return 1.0
    return sum(abs(x - y) for x, y in zip(a, b)) / (len(a) * 255.0)


def capture_camera(index: int = 0) -> bytes:
    import cv2
    from PIL import Image
    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW) if hasattr(cv2, "CAP_DSHOW") else cv2.VideoCapture(index)
    try:
        for _ in range(5):          # descarta frames escuros do início
            cap.read()
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError("não consegui ler a câmera")
        return _shrink(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), 1024)
    finally:
        cap.release()


def describe(router, image_jpeg: bytes, question: str = "Descreva o que você vê.",
             system: Optional[str] = None, max_tokens: int = 500) -> str:
    b64 = base64.b64encode(image_jpeg).decode()
    msgs = []
    if system:
        msgs.append({"role": "system", "content": system})
    msgs.append({"role": "user", "content": [
        {"type": "text", "text": question},
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
    ]})
    return router.chat(msgs, chain=cfg.get("vision.chain"), temperature=0.3, max_tokens=max_tokens)
