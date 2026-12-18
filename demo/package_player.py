"""Bundle the generated shots and their traces into a self-contained local file."""
from pathlib import Path
from base64 import b64encode

HERE = Path(__file__).resolve().parent
BUILD = HERE.parent / 'build'
html = (HERE / 'player.html').read_text()
html = html.replace('@@DATA@@', (BUILD / 'chapters.json').read_text())
html = html.replace('@@MOVIE@@', b64encode((BUILD / 'NaturalGaze.mp4').read_bytes()).decode())
(BUILD / 'NaturalGaze.html').write_text(html)
