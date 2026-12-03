"""
WhatsApp Formatter — Converte Markdown para formatação nativa do WhatsApp.

WhatsApp suporta:
  *bold*      _italic_      ~strikethrough~      ```monospace```
  
Markdown usa:
  **bold**    *italic*      ~~strikethrough~~     `code`
"""

import re


def markdown_to_whatsapp(text: str) -> str:
    """Converte Markdown para formatação WhatsApp."""
    if not text:
        return text

    result = text

    # 1. Code blocks: ```code``` permanece (WhatsApp suporta)
    # Proteger blocos de código contra outras transformações
    code_blocks: list[str] = []

    def _protect_code(match: re.Match) -> str:
        code_blocks.append(match.group(0))
        return f"__CODE_BLOCK_{len(code_blocks) - 1}__"

    result = re.sub(r"```[\s\S]*?```", _protect_code, result)

    # 2. Inline code: `code` → ```code```
    result = re.sub(r"`([^`]+)`", r"```\1```", result)

    # 3. Bold: **text** → *text*
    result = re.sub(r"\*\*(.+?)\*\*", r"*\1*", result)

    # 4. Italic: _text_ permanece (mesmo formato)
    # Markdown _italic_ = WhatsApp _italic_ ✓

    # 5. Strikethrough: ~~text~~ → ~text~
    result = re.sub(r"~~(.+?)~~", r"~\1~", result)

    # 6. Headings: ## Heading → *Heading*
    result = re.sub(r"^#{1,6}\s+(.+)$", r"*\1*", result, flags=re.MULTILINE)

    # 7. Unordered lists: - item ou * item → • item
    result = re.sub(r"^[\s]*[-*]\s+", "• ", result, flags=re.MULTILINE)

    # 8. Links: [text](url) → text (url)
    result = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", result)

    # 9. Imagens: ![alt](url) → url
    result = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r"\2", result)

    # 10. Horizontal rules: --- ou *** → ─────
    result = re.sub(r"^[-*_]{3,}$", "─────", result, flags=re.MULTILINE)

    # Restaurar blocos de código
    for i, block in enumerate(code_blocks):
        result = result.replace(f"__CODE_BLOCK_{i}__", block)

    return result.strip()


def split_message(text: str, max_length: int = 4096) -> list[str]:
    """
    Divide mensagem longa respeitando parágrafos e limites do WhatsApp.
    
    Estratégia:
    1. Tenta quebrar em parágrafos (\n\n)
    2. Se parágrafo é maior que o limite, quebra em linhas (\n)
    3. Se linha é maior que o limite, hard-cut
    """
    if len(text) <= max_length:
        return [text]

    chunks: list[str] = []
    current = ""

    paragraphs = text.split("\n\n")

    for para in paragraphs:
        # Se cabe no chunk atual
        candidate = f"{current}\n\n{para}" if current else para
        if len(candidate) <= max_length:
            current = candidate
            continue

        # Não cabe. Salvar chunk atual e começar novo
        if current:
            chunks.append(current.strip())
            current = ""

        # Se o parágrafo sozinho cabe
        if len(para) <= max_length:
            current = para
            continue

        # Parágrafo muito grande — quebrar por linhas
        lines = para.split("\n")
        for line in lines:
            candidate = f"{current}\n{line}" if current else line
            if len(candidate) <= max_length:
                current = candidate
            else:
                if current:
                    chunks.append(current.strip())
                # Se a linha sozinha é maior que o limite, hard-cut
                while len(line) > max_length:
                    chunks.append(line[:max_length])
                    line = line[max_length:]
                current = line

    if current.strip():
        chunks.append(current.strip())

    return chunks if chunks else [text[:max_length]]
