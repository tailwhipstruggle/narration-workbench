"""Assemble ordered PCM chapters into a verified, chapter-marked M4B."""
import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import wave


def ffmeta(text):
    return re.sub(r"([\\=;#])", r"\\\1", " ".join(text.splitlines()))


def assemble(inputs, output, title, artist, ffmpeg):
    if output.suffix.lower() != ".m4b":
        raise ValueError("Choose an .m4b output filename.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as folder:
        work = Path(folder)
        listing = ["ffconcat version 1.0"]
        metadata = [";FFMETADATA1", "title=" + ffmeta(title), "artist=" + ffmeta(artist)]
        cursor, rate = 0, None
        for path in inputs:
            absolute = path.resolve(strict=True).as_posix()
            if "\n" in absolute or "\r" in absolute:
                raise ValueError("Chapter paths must fit on one line.")
            with wave.open(absolute, "rb") as chapter:
                if rate is None:
                    rate = chapter.getframerate()
                if (chapter.getnchannels(), chapter.getsampwidth(), chapter.getframerate()) != (1, 2, rate):
                    raise ValueError("Use mono 16-bit PCM chapters with a common sample rate.")
                count = chapter.getnframes()
                if not count:
                    raise ValueError(f"Empty chapter: {path.name}")
            listing.append("file '" + absolute.replace("'", "'\\''") + "'")
            metadata.extend(("[CHAPTER]", f"TIMEBASE=1/{rate}", f"START={cursor}",
                             f"END={cursor + count}", "title=" + ffmeta(path.stem)))
            cursor += count
        concat, tags, staged = work / "audio.ffconcat", work / "tags.ffmeta", work / "book.m4b"
        concat.write_text("\n".join(listing) + "\n", encoding="utf-8", newline="\n")
        tags.write_text("\n".join(metadata) + "\n", encoding="utf-8", newline="\n")
        subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-f", "concat", "-safe", "0",
                        "-protocol_whitelist", "file", "-i", str(concat), "-f", "ffmetadata", "-i", str(tags),
                        "-map", "0:a:0", "-map_chapters", "1", "-map_metadata", "1", "-c:a", "aac",
                        "-b:a", "80k", "-movflags", "+faststart", str(staged)], check=True)
        info = subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-i", str(staged), "-map", "0:a:0",
                               "-xerror", "-f", "null", "-"], check=True, capture_output=True,
                              encoding="utf-8", errors="replace").stderr
        header = info.split("Stream mapping:", 1)[0]
        duration = re.search(r"Duration: (\d+):(\d+):([\d.]+)", header)
        if duration is None or abs(sum(float(n) * scale for n, scale in
                                       zip(duration.groups(), (3600, 60, 1))) - cursor / rate) > .15:
            raise ValueError("Encoded duration differs from the chapter masters.")
        if len(re.findall(r"^\s*Chapter #\d+:\d+:", header, re.M)) != len(inputs):
            raise ValueError("Encoded chapter count differs from the input list.")
        staged.replace(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("chapters", type=Path, nargs="+", help="Ordered mono 16-bit PCM WAV files")
    parser.add_argument("--title", required=True)
    parser.add_argument("--artist", default="")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args()
    assemble(args.chapters, args.output, args.title, args.artist, args.ffmpeg)


if __name__ == "__main__":
    main()
