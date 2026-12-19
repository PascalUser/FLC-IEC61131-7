"""Serve the shared local Review Manager presentation without new routes or dependencies."""
from pathlib import Path


def render_review_page(page: Path, token: str) -> str:
    template = page.read_text(encoding='utf-8')
    if template.count('</head>') != 1:
        raise ValueError('Invalid Review Manager page template')
    css = Path(__file__).with_suffix('.css').read_text(encoding='utf-8')
    js = Path(__file__).with_suffix('.js').read_text(encoding='utf-8')
    # Only trusted, versioned presentation assets are embedded. Keep the existing
    # inline-only CSP; never insert agent text or a repository-derived path here.
    return template.replace('__CSRF_TOKEN__', token).replace(
        '</head>', f'<style>\n{css}\n</style>\n<script>\n{js}\n</script>\n</head>', 1)
