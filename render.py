"""Render an edited plan with local Breeze weights and authorized voice references."""
import argparse
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import wave


RATE = 24_000


@lru_cache
def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def take_audio(args, cache, voice, spoken, direction):
    reference = (args.voices.parent / voice["file"]).resolve()
    transcript = voice["transcript"]
    signature = [1, digest(args.cli), digest(args.model), digest(reference), transcript, spoken,
                 args.seed, args.backend, direction, digest(args.ffmpeg)]
    key = hashlib.sha256(json.dumps(signature, ensure_ascii=False).encode()).hexdigest()
    audio = cache / (key + ".wav")
    if audio.is_file():
        return audio
    with TemporaryDirectory(dir=cache) as directory:
        raw, pcm = Path(directory) / "raw.wav", Path(directory) / "pcm.wav"
        command = [str(args.cli), "--family", "breeze_tts", "--task", "clon", "--model",
                   str(args.model), "--backend", args.backend, "--voice-ref", str(reference),
                   "--reference-text", transcript, "--text", spoken, "--seed", str(args.seed),
                   "--text-chunk-size", "470", "--out", str(raw)]
        if direction:
            command.extend(["--request-option", "instruct=" + direction])
        subprocess.run(command, check=True)
        subprocess.run([str(args.ffmpeg), "-nostdin", "-v", "error", "-i", str(raw), "-map", "0:a:0",
                        "-ac", "1", "-ar", str(RATE), "-c:a", "pcm_s16le", str(pcm)], check=True)
        with wave.open(str(pcm), "rb") as take:
            if not take.getnframes():
                raise ValueError("The synthesizer returned empty audio.")
        pcm.replace(audio)
    return audio


def render(args):
    plan, voices = read_json(args.plan), read_json(args.voices)
    cache = args.output / "takes"
    cache.mkdir(parents=True, exist_ok=True)
    chapters = args.output / "chapters"
    chapters.mkdir(exist_ok=True)
    for index, chapter in enumerate(plan["chapters"], 1):
        if not chapter["takes"]:
            raise ValueError(f"Chapter {index} has no takes.")
        label = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", chapter["title"]).strip(" .")[:80]
        name = f"{index:04} - {label or 'Chapter'}.wav"
        with TemporaryDirectory(dir=chapters) as directory:
            staged = Path(directory) / "master.wav"
            with wave.open(str(staged), "wb") as master:
                master.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
                for ordinal, take in enumerate(chapter["takes"]):
                    key = take["voice"]
                    if key not in voices:
                        raise ValueError(f"Unknown voice {key!r} at {index}/{take['address']}")
                    pcm = take_audio(args, cache, voices[key], take["spoken"], take.get("direction", ""))
                    if ordinal:
                        master.writeframesraw(bytes(2 * round(RATE * .16)))
                    with wave.open(str(pcm), "rb") as source:
                        while block := source.readframes(65536):
                            master.writeframesraw(block)
            staged.replace(chapters / name)
        print(chapters / name, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("voices", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cli", required=True, type=Path, help="audio.cpp CLI executable")
    parser.add_argument("--model", required=True, type=Path, help="Compatible Breeze TTS 2 GGUF")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--backend", default="cpu", choices=("cpu", "cuda"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    binary = shutil.which(args.ffmpeg)
    if not binary:
        parser.error("Provide --ffmpeg or install ffmpeg on PATH.")
    args.ffmpeg = Path(binary).resolve()
    args.cli, args.model = args.cli.resolve(strict=True), args.model.resolve(strict=True)
    render(args)


if __name__ == "__main__":
    main()
