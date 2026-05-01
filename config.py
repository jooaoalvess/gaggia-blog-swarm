import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
    OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "anthropic/claude-sonnet-4")

    # Tavily (pesquisa web — usado pelo CalendarPlanner e TopicPlanner)
    TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")

    SWARM_NAME = os.getenv("SWARM_NAME", "Gaggia Blog Swarm")
    COMPANY_NAME = os.getenv("COMPANY_NAME", "Gaggia Shop Brasil")
    COMPANY_TAGLINE = os.getenv(
        "COMPANY_TAGLINE",
        "Tradicao italiana de espresso com experiencia de barista em casa",
    )
    COMPANY_SITE_URL = os.getenv("COMPANY_SITE_URL", "https://gaggiashop.com.br/")
    COMPANY_BLOG_URL = os.getenv("COMPANY_BLOG_URL", "https://gaggiashop.com.br/blogs/blog")
    COMPANY_BLOG_URL_ALT = os.getenv("COMPANY_BLOG_URL_ALT", "https://blog.gaggiashop.com.br/")
    BRAND_VOICE = os.getenv(
        "BRAND_VOICE",
        "Apaixonado por cafe, tecnico e acessivel, sofisticado e educativo",
    )
    TARGET_AUDIENCE = os.getenv(
        "TARGET_AUDIENCE",
        "Amantes de cafe, iniciantes em espresso, baristas caseiros e compradores premium",
    )
    PRIMARY_TOPICS = os.getenv(
        "PRIMARY_TOPICS",
        "Espresso, cultura do cafe, tecnicas de preparo, bebidas, manutencao e guias de compra",
    )
    CONTENT_LANGUAGE = os.getenv("CONTENT_LANGUAGE", "pt-BR")

    DEFAULT_AUTHOR = os.getenv("DEFAULT_AUTHOR", "Equipe Gaggia Shop Brasil")
    DEFAULT_AUTHOR_ROLE = os.getenv("DEFAULT_AUTHOR_ROLE", "Especialistas em Espresso e Cultura do Cafe")
    DEFAULT_AUTHOR_BIO = os.getenv(
        "DEFAULT_AUTHOR_BIO",
        "Time especializado em maquinas de espresso, cultura italiana do cafe e preparo profissional em casa.",
    )
    DEFAULT_CTA_TITLE = os.getenv(
        "DEFAULT_CTA_TITLE",
        "Descubra qual maquina Gaggia combina com seu ritual de cafe",
    )
    DEFAULT_CTA_SUPPORT = os.getenv(
        "DEFAULT_CTA_SUPPORT",
        "Explore a linha completa de maquinas e acessorios para elevar sua experiencia de espresso em casa.",
    )
    DEFAULT_CTA_TEXT = os.getenv("DEFAULT_CTA_TEXT", "Conheca a linha Gaggia")
    DEFAULT_CTA_URL = os.getenv("DEFAULT_CTA_URL", "https://gaggiashop.com.br/collections/all")
    IMAGE_TOOL_NAME = os.getenv("IMAGE_TOOL_NAME", "sua ferramenta de geracao de imagens")

    OUTPUT_DIR = os.getenv("OUTPUT_DIR", "./output")
    OUTPUT_FORMAT = os.getenv("OUTPUT_FORMAT", "markdown")

    # Shopify
    SHOPIFY_SHOP_URL = os.getenv("SHOPIFY_SHOP_URL", "https://gaggia-shop.myshopify.com")
    SHOPIFY_ACCESS_TOKEN = os.getenv("SHOPIFY_ACCESS_TOKEN", "")
    SHOPIFY_BLOG_ID = os.getenv("SHOPIFY_BLOG_ID", "80989782091")
