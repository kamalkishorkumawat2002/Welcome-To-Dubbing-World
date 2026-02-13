from pathlib import Path

from core.tts_engine import XTTSEngine


def main():
    # Project folder (where this file is)
    project_dir = Path(__file__).resolve().parent

    # Input voice sample
    voice_sample = project_dir / "data" / "voices" / "my_sample.mp3"

    # Where we will save the generated voice
    output_audio = project_dir / "data" / "output" / "dubbed" / "line1.mp3"

    # Text you want the cloned voice to speak
    text = (
        "Hello, this is a test. "
        "I am speaking with your cloned voice, running only on the CPU."
    )

    if not voice_sample.exists():
        print("Voice sample is missing! I expected this file:")
        print(voice_sample)
        return

    print("Loading XTTS model on CPU. The first time can take several minutes...")
    engine = XTTSEngine()

    print("Generating audio... This can be slow on CPU. Please wait.")
    output_path = engine.synthesize(
        text=text,
        voice_sample=voice_sample,
        output_path=output_audio,
    )

    print("Done!")
    print("Generated audio saved to:")
    print(output_path)


if __name__ == "__main__":
    main()