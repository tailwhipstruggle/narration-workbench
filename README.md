# Narration Workbench

Turn a DRM-free EPUB into an editable narration plan, render individual takes with local voice references, and assemble chapter masters into an M4B. Each command works independently. All Python code uses the standard library and requires Python 3.11 or later.

## Prepare the script

```sh
python prepare.py private/source.epub private/plan.json
```

The reader follows the EPUB spine, reads XHTML headings and paragraphs, and splits English double-quoted dialogue from narration. It creates a new plan and refuses to overwrite an existing edit. Review the chapter order, speech boundaries and speaker assignments. Each take keeps its source text and editable `spoken` text. Optional `--lexicon private/pronunciations.json` accepts a dictionary such as `{"Hz": "hertz"}` and updates the spoken text.

## Render a chapter

Set each take's `voice` to an entry in your private voice file. An optional `direction` gives delivery instructions. A voice entry contains a path relative to the voice file and a transcript of that reference. For example, if your own recording contains the sentence below, the file could contain

```json
{"narrator": {"file": "my-reference.wav", "transcript": "I marked the dial with a strip of blue tape."}}
```

Supply an audio.cpp CLI with the Breeze TTS 2 family, compatible GGUF weights and FFmpeg. The commands below use the audio.cpp 0.9.6 interface. Adjust the executable paths for your installation.

```sh
python render.py private/plan.json private/voices.json private/render --cli /path/to/audiocpp_cli --model /path/to/breeze-tts-2-q8_0.gguf
```

Use `--backend cuda` for a CUDA build, or the default CPU backend. Use `--ffmpeg` when the binary is outside PATH. Finished takes are cached by content. Re-running after an interruption reuses matching takes and assembles mono 24 kHz WAV chapters under `private/render/chapters`. When removing or renaming chapters, use a fresh output directory or select the current masters explicitly.

## Assemble a book

Pass chapter WAV files in the desired order. This command also works with your own recordings and needs only FFmpeg and Python. It takes chapter titles from filenames, writes seekable chapter marks, decodes the result and checks its duration and chapter count before replacing the destination.

```sh
python master.py private/book.m4b "private/render/chapters/0001 - Setup.wav" "private/render/chapters/0002 - Measurements.wav" --title "Workshop recordings" --artist "Workshop team"
```

## Rights and dependencies

The MIT license covers the project code owned by tailwhipstruggle. You supply the text, voice permissions, recordings, executables and any model weights. Check permission for adaptation, synthesis and distribution as applicable. The generated plan contains the source text. Git ignores new files by default, including plans and finished books. [MIT license](LICENSE)

The audio.cpp runtime carries Apache-2.0. FFmpeg licensing depends on its build and codecs. Breeze's published model terms restrict the weights and self-hosted outputs to research and non-commercial use under its public license. Obtain appropriate rights for other uses. [audio.cpp license](https://github.com/0xShug0/audio.cpp/blob/main/LICENSE) · [FFmpeg licensing](https://ffmpeg.org/legal.html) · [Breeze model terms](https://huggingface.co/BreezeBlue/Breeze-TTS-2)
