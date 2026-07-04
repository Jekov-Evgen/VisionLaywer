"""Розпізнавання фото юридичних документів (протокол, повістка, позов, штраф).

Фото -> мультимодальна модель витягує релевантний текст і номери статей ->
цей текст далі йде у звичайний RAG-пайплайн. Так відповідь лишається
заземленою на тексти кодексів, а не на «фантазію» моделі по картинці.
"""
from __future__ import annotations

import base64

from .config import VISION_MODEL, get_client

_VISION_PROMPT = (
    "На зображенні — юридичний документ (протокол, повістка, позов, постанова, штраф тощо) "
    "або його частина. Витягни СТИСЛО:\n"
    "1) тип документа;\n"
    "2) усі згадані статті та кодекси/закони (напр. «ст. 130 КУпАП»);\n"
    "3) суть ситуації 1-2 реченнями.\n"
    "Відповідай українською, лише фактами з документа. Якщо це не юридичний документ — "
    "так і напиши."
)


def extract_from_image(image_bytes: bytes, mime: str = "image/jpeg", client=None) -> str:
    """Повертає стислий текстовий опис документа на фото (українською)."""
    client = client or get_client()
    b64 = base64.b64encode(image_bytes).decode("ascii")
    data_url = f"data:{mime};base64,{b64}"
    resp = client.chat.completions.create(
        model=VISION_MODEL,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": _VISION_PROMPT},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
        max_completion_tokens=800,
    )
    return (resp.choices[0].message.content or "").strip()