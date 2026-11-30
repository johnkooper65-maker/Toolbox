"""Details for the files the YouTube converter makes: who the artist is, the song title, the album, a square
cover picture.  yt-dlp itself writes what it knows (title, upload date, description ...); this fills the gaps -
most YouTube videos have no 'artist' field, only a channel name - and tidies things like "Artist - Topic".
The pure functions here are tested on their own."""
import re

# "(Official Video)", "[Lyrics]", "(HD)" ... after a song title
NOISE = re.compile(
    r"\s*[\(\[\{]\s*(?:official\s*(?:music\s*)?(?:video|audio|lyric\s*video|visuali[sz]er|mv)|"
    r"lyrics?(?:\s*video)?|lyric\s*video|audio|music\s*video|video\s*oficial|hd|hq|4k|1080p|visuali[sz]er)"
    r"\s*[\)\]\}]", re.I)
SPLIT = re.compile(r"^(?P<artist>.+?)\s+[-–—]\s+(?P<song>.+)$")
FEAT_TAIL = re.compile(r"\s*[\(\[]\s*(?:feat|ft)\.?[^\)\]]*[\)\]]\s*$", re.I)


def clean_song(title):
    """'Song (Official Video)' -> 'Song'."""
    out = NOISE.sub("", title or "").strip(" -–—\t")
    return re.sub(r"\s{2,}", " ", out) or (title or "").strip()


def clean_channel(name):
    """'Some Artist - Topic' -> 'Some Artist';  'SomeArtistVEVO' -> 'SomeArtist'."""
    name = (name or "").strip()
    name = re.sub(r"\s*-\s*Topic$", "", name, flags=re.I)
    if len(name) > 6 and name.upper().endswith("VEVO") and not name.upper().endswith(" VEVO"):
        name = name[:-4]
    elif name.upper().endswith(" VEVO"):
        name = name[:-5]
    return name.strip()


def tidy_info(info, guess=True):
    """Fill artist / track / album in yt-dlp's info dict (in place) where YouTube didn't say.
    Anything YouTube *did* say (YouTube Music uploads carry artist, track and album) is left alone."""
    if not isinstance(info, dict):
        return info
    if not info.get("artist"):
        title = info.get("title") or ""
        m = SPLIT.match(title) if guess else None
        channel = clean_channel(info.get("channel") or info.get("uploader") or "")
        if m and not info.get("track"):
            info["artist"] = m.group("artist").strip()
            info["track"] = clean_song(m.group("song"))
        elif channel:
            info["artist"] = channel
        if not info.get("track") and title:
            info["track"] = clean_song(title)
    elif not info.get("track") and info.get("title"):
        info["track"] = clean_song(info["title"])
    # a playlist becomes an album, in playlist order
    if info.get("playlist_title") and info.get("playlist_index") and not info.get("album"):
        info["album"] = info["playlist_title"]
        if not info.get("track_number"):
            info["track_number"] = info["playlist_index"]
    return info


def crop_square(path, size_limit=1400):
    """Centre-crop a picture file to a square, in place (a 16:9 thumbnail -> a square cover)."""
    from PIL import Image
    with Image.open(path) as im:
        im.load()
        w, h = im.size
        if w == h:
            return False
        side = min(w, h)
        left, top = (w - side) // 2, (h - side) // 2
        sq = im.crop((left, top, left + side, top + side)).convert("RGB")
        if side > size_limit:
            sq = sq.resize((size_limit, size_limit), Image.LANCZOS)
        fmt = (im.format or "JPEG").upper()
    sq.save(path, "PNG" if fmt == "PNG" else "JPEG", **({} if fmt == "PNG" else {"quality": 92}))
    return True


def attach(ydl, guess=True, square=False, tidy=True):
    """Add the two small post-processors to a yt_dlp.YoutubeDL object (call before extract_info)."""
    from yt_dlp.postprocessor.common import PostProcessor

    class TidyDetails(PostProcessor):
        def run(self, information):
            tidy_info(information, guess)
            return [], information

    class SquareCover(PostProcessor):
        def run(self, information):
            for thumb in information.get("thumbnails") or []:
                path = thumb.get("filepath")
                if path:
                    try:
                        crop_square(path)
                    except Exception as exc:          # noqa: BLE001 - a cover is nice-to-have, never fatal
                        self.report_warning(f"Couldn't crop the cover picture: {exc}")
            return [], information

    if tidy:
        ydl.add_post_processor(TidyDetails(ydl), when="pre_process")
    if square:
        ydl.add_post_processor(SquareCover(ydl), when="before_dl")
