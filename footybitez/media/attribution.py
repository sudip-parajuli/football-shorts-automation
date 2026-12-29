"""Keep source credits attached to the rendered video across all callers."""
from pathlib import Path
from urllib.parse import unquote, urlparse


def credit_text(meta):
    creator = str(meta.get("creator") or meta.get("artist") or "").strip()
    license_name = str(meta.get("license") or "").strip()
    source = str(meta.get("source_page") or "").strip()
    license_url = str(meta.get("license_url") or "").strip()
    if not (creator and license_name and source and license_url):
        return ""
    return f"{creator} / {license_name} / {source} / {license_url}; displayed in context"


def on_screen_credit(meta):
    if not credit_text(meta):
        return []
    creator = str(meta.get("creator") or meta.get("artist")).strip()
    title = unquote(urlparse(meta["source_page"]).path.rsplit("/",1)[-1]).replace("_"," ")
    title = title.removeprefix("File:")
    site = urlparse(meta["source_page"]).netloc
    return [f"{creator} · {meta['license']}", f"{site}: {title}"]


def append_video_credits(path, description, limit=None):
    """Include all displayed, licensed images, including renderer-recovered photos."""
    credits = Path(str(path)+".visual-credits.txt")
    if not credits.is_file():
        return description
    lines = list(dict.fromkeys(line.strip() for line in credits.read_text(encoding="utf-8").splitlines() if line.strip()))
    if not lines:
        return description
    # The daily caller already attaches some credits. Avoid exact duplicates,
    # and reserve room for the required credits under platform caption limits.
    missing = [line for line in lines if not all(part.strip() in description for part in line.split(" / "))]
    suffix = ("\n\nVisual credits:\n" + "\n".join(missing)) if missing else ""
    if limit is not None:
        if len(suffix) > limit:
            raise ValueError("Visual credits exceed platform caption capacity")
        if len(description) + len(suffix) > limit:
            # Keep all source attribution even if the original text already includes it.
            suffix = "\n\nVisual credits:\n" + "\n".join(lines)
            if len(suffix) > limit:
                raise ValueError("Visual credits exceed platform caption capacity")
            description = description[:limit-len(suffix)]
    return description + suffix
