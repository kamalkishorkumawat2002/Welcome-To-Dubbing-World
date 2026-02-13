from pathlib import Path
from typing import Optional

from pydub import AudioSegment
from TTS.api import TTS

# Base project directory
PROJECT_DIR = Path(__file__).resolve().parents[1]

# Path to ffmpeg inside the project
FFMPEG_PATH = PROJECT_DIR / "ffmpeg" / "bin" / "ffmpeg.exe"
AudioSegment.converter = str(FFMPEG_PATH)


class XTTSEngine:
    """
    Wrapper around XTTS v2.

    Features:
    - Voice cloning from a voice sample (speaker_wav)
    - Multilingual (language code passed to XTTS)
    - Output as WAV or MP3 (MP3 via pydub conversion)
    """

    def __init__(self, default_language: str = "en"):
        # default_language is used when synthesize() is called without a language
        self.default_language = default_language

        # Load XTTS v2 model on CPU
        self.tts = TTS(
            model_name="tts_models/multilingual/multi-dataset/xtts_v2",
            gpu=False,
            progress_bar=True,
        )

    def _ensure_wav(self, voice_path: Path) -> Path:
        """
        Make sure we have a clean mono 16kHz WAV file for XTTS.
        If input is mp3/etc., convert it.
        """
        voice_path = Path(voice_path)
        tmp_dir = PROJECT_DIR / "data" / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)

        # If already WAV, just use it
        if voice_path.suffix.lower() == ".wav":
            return voice_path

        # Otherwise, convert with pydub
        wav_path = tmp_dir / f"{voice_path.stem}_clean.wav"
        audio = AudioSegment.from_file(str(voice_path))
        audio = audio.set_frame_rate(16000).set_channels(1)
        audio.export(str(wav_path), format="wav")
        return wav_path

    def synthesize(
        self,
        text: str,
        voice_sample: Path,
        output_path: Path,
        language: Optional[str] = None,
    ) -> Path:
        """
        Create speech in the cloned voice.

        - text: text to speak
        - voice_sample: path to voice recording (mp3/wav/etc.)
        - output_path: final desired file (can end with .wav or .mp3)
        - language: language code for XTTS (e.g. 'en', 'hi', 'es', 'de', 'te', 'ta')
                     if None, uses self.default_language

        If output_path is .mp3, we:
        - generate a temporary WAV with XTTS
        - convert WAV -> MP3 via pydub
        """
        voice_sample = Path(voice_sample)
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Convert voice sample if needed
        voice_wav = self._ensure_wav(voice_sample)

        lang = language or self.default_language
        ext = output_path.suffix.lower()

        # We always generate a WAV first
        if ext == ".wav":
            wav_path = output_path
        else:
            # for .mp3 or anything else, use a temp wav
            tmp_dir = PROJECT_DIR / "data" / "tmp"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            wav_path = tmp_dir / f"{output_path.stem}_gen.wav"

        # Call XTTS to generate the WAV file
        self.tts.tts_to_file(
            text=text,
            file_path=str(wav_path),
            speaker_wav=str(voice_wav),
            language=lang,
        )

        # If user wanted WAV, we're done
        if ext == ".wav":
            return output_path

        # If user wanted MP3, convert WAV -> MP3
        if ext == ".mp3":
            audio = AudioSegment.from_wav(str(wav_path))
            audio.export(str(output_path), format="mp3", bitrate="192k")
            return output_path

        # Fallback: just return the WAV
        return wav_path