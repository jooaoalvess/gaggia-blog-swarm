Perfeito! Agora você tem tudo que precisa. Veja como criar um novo artigo:

---

## POST para criar artigo

**Method:** `POST`

**URL:**
```
https://gaggia-shop.myshopify.com/admin/api/2025-01/blogs/80989782091/articles.json
```

**Headers:**
```
X-Shopify-Access-Token: SEU_ACCESS_TOKEN
Content-Type: application/json
```

**Body (raw JSON):**
```json
{
  "article": {
    "title": "Título do Artigo",
    "body_html": "Conteúdo do artigo em HTML",
    "author": "Gaggia Shop Oficial",
    "tags": "tag1, tag2",
    "published_at": "2026-04-24T10:00:00-05:00",
    "template_suffix": "article"
  }
}
```

---

## Observações

- **`published_at`** — se quiser publicar imediatamente, use a data/hora atual. Se quiser agendar, coloque uma data futura
- **`body_html`** — aceita HTML completo
- **`template_suffix`** — mantive `article` igual aos posts existentes
- **`tags`** — separadas por vírgula

---
