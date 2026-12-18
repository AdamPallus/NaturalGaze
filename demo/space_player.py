"""Package the second cut with its own chapter data, preserving the first cut.

From the package root run `python demo/space_player.py` after rendering.
"""
from base64 import b64encode
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
BUILD = HERE.parent / "build"


# The film is always 60 fps. A shot's hz counts trace rows per second of
# footage, while rate counts seconds of original movement per film second.
_HELPERS = """
fields.fast = fields.sweep = fields.catch = fields.track;
fields.letter = fields.pattern;
function showRate(){
 const rate=current.rate*v.playbackRate;
 const labels={0.125:'⅛',0.25:'¼',0.5:'½',0.0625:'1/16',0.03125:'1/32',0.015625:'1/64'};
 $('motionRate').textContent=(labels[rate]??rate)+'× motion';
}
function jumpEvent(c,a,b){
 v.pause();
 const frame=Math.round((a+b)*30/c.hz);
 jump(c.start+Math.min(frame/60,c.duration-1/60)+.0005);
}
"""
_STYLE = """
.shotTitle{display:flex;flex-wrap:wrap;align-items:center;gap:7px 12px}
#motionRate{font:12px ui-monospace,monospace;color:var(--gold);white-space:nowrap}
@media(max-width:480px){.bar .actions{flex-wrap:wrap}.tools{flex-wrap:wrap}}
"""


def render(chapters, movie):
    """Return one offline HTML document from decoded chapter data and MP4 bytes."""
    if not movie or not chapters:
        raise ValueError("The film and chapter list must both be nonempty")
    for shot in chapters:
        if not shot.get("name") or shot.get("rate") not in (1, .125):
            raise ValueError(f"Expected Space metadata for {shot.get('key')!r}")
    total = chapters[-1]["start"] + chapters[-1]["duration"]
    page = (HERE / "player.html").read_text(encoding="utf-8")

    def change(old, new):
        # Fail loudly if a new template no longer matches this edition.
        nonlocal page
        if page.count(old) != 1:
            raise ValueError(f"Check player.html for changed template fragment {old!r}")
        page = page.replace(old, new, 1)

    change("NaturalGaze • Motion studies", "NaturalGaze • Motion studies 02")
    change("Motion studies &nbsp; / &nbsp; 01", "Motion studies &nbsp; / &nbsp; 02")
    change("</style>", _STYLE + "</style>")
    change("<h2></h2>", '<div class="shotTitle"><h2></h2><span id="motionRate"></span></div>')
    change('max="56.95"', f'max="{total:.6f}"')
    change("14 studies", f"{len(chapters)} studies")
    change('aria-label="Playback speed"', 'aria-label="Film playback speed" title="Film playback speed"')
    change(page[page.index("const names="):page.index("const fields=")], "")
    change("let idx=-1", _HELPERS + "let idx=-1")
    change("+'</span>'+names[i]", "+'</span>';b.append(shot.name)")
    change("textContent=names[i];", "textContent=c.name;showRate();")
    change("v.onseeked=refresh;", "v.onseeked=refresh;v.onratechange=showRate;")
    change("c.key==='track'&&j===2", "fields[c.key]===fields.track&&j===2")

    change("for(let val of [hi,0,lo]){",
           "for(let val of [hi,0,lo]){if(val===0&&Math.min(Y(0)-Y(hi),Y(lo)-Y(0))<16)continue;")

    # Preserve the film's time axis for labels, event bands and scrubbing.
    # Differentiate angles in original motion time, even in the two replays.
    change("(k==='replay'?480:c.hz)/(b-a)", "(c.hz/c.rate)/Math.max(1,b-a)")
    change("k==='replay'?'Time follows the slowed film. '",
           "c.rate<1?'The shot is slowed eightfold. '")
    change("the compensated head on the right.", "the compensated head (VOR on).")
    change(" Gold bands mark saccades.",
           " Gold buttons show elapsed film milliseconds from the shot start. Select one for mid-saccade.")
    change("v.pause();jump(c.start+Math.round((a+b)*30/c.hz)/60+.0005)", "jumpEvent(c,a,b)")

    # Keep metadata inert even if a title includes HTML or a closing script tag.
    data = json.dumps(chapters, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    change("@@MOVIE@@", b64encode(movie).decode("ascii"))
    change("@@DATA@@", data.replace("<", r"\u003c"))
    return page


def main():
    chapters = json.loads((BUILD / "space-chapters.json").read_text(encoding="utf-8"))
    page = render(chapters, (BUILD / "NaturalGaze-Space.mp4").read_bytes())
    output = BUILD / "NaturalGaze-Space.html"
    output.write_text(page, encoding="utf-8")
    print(f"{output} ({len(chapters)} studies)")


if __name__ == "__main__":
    main()
