# Gaggia Blog Swarm

Swarm de agentes para criar artigos de blog da Gaggia Shop Brasil com foco em:

- Espresso e cultura do cafe
- SEO orientado a intencao de busca
- Linkagem interna contextual para produtos Gaggia
- Tom tecnico, educativo e apaixonado por cafe

## Base editorial aplicada

Este projeto ja foi configurado com o briefing:

- `clients/gaggia_shop_agent_briefing.md`

Regras criticas ja incorporadas:

- Nao recomendar/linkar moedores de cafe
- Priorizar temas de espresso, preparo, cultura e manutencao
- Inserir 2 a 4 links internos reais da Gaggia quando fizer sentido
- Gerar bloco final `SEO METADATA` no arquivo final

## Agentes

1. `SEO Researcher`
2. `Content Writer`
3. `FAQ Generator`
4. `SEO Reviewer`
5. `Image Prompter`
6. `Orchestrator`

## Instalacao

```bash
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

## Uso

Modo direto:

```bash
python main.py "Como extrair espresso perfeito em casa"
python main.py "Automatica ou manual qual maquina de espresso escolher" --contexto "foco em iniciantes"
```

Modo interativo:

```bash
python main.py --interativo
```

## Output

Cada execucao gera uma pasta em `output/` com:

1. `*_FINAL.md` (artigo pronto + FAQ + CTA + SEO metadata)
2. `*_IMAGENS.md` (prompts e alt texts)
3. `*_PROCESSO.md` (pesquisa SEO + revisao)
