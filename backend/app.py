import sys
import time
import re
import json
import os
from pathlib import Path
from typing import Optional

from flask import Flask, request, send_file, jsonify, render_template
import whisper  # local speech-to-text (script audio -> text)
from pydub import AudioSegment  # for merging / normalizing MP3 segments
import google.generativeai as genai  # Gemini LLM

# -----------------------------------------------------------------------------
# CONFIG: Gemini API (uses GEMINI_API_KEY environment variable)
# -----------------------------------------------------------------------------
gemini_api_key = os.environ.get("GEMINI_API_KEY")
gemini_model = None
gemini_model_name = None

if gemini_api_key:
    try:
        genai.configure(api_key=gemini_api_key)
        print("Gemini API key found, listing models...")
        all_models = list(genai.list_models())

        # Pick the first model that supports generateContent
        candidates = [
            m for m in all_models
            if "generateContent" in getattr(m, "supported_generation_methods", [])
        ]

        if not candidates:
            print("WARNING: No Gemini models support generateContent for this key.")
        else:
            gemini_model_name = candidates[0].name  # e.g. "models/gemini-2.5-flash"
            gemini_model = genai.GenerativeModel(gemini_model_name)
            print(f"Gemini model configured: {gemini_model_name}")
    except Exception as e:
        print("ERROR: Could not configure Gemini model:", e)
        gemini_model = None
        gemini_model_name = None
else:
    print("WARNING: GEMINI_API_KEY not set. /ai_process_script will not work.")
    gemini_model = None
    gemini_model_name = None

# -----------------------------------------------------------------------------
# Project & pydub / ffmpeg setup
# -----------------------------------------------------------------------------
PROJECT_DIR = Path(__file__).resolve().parents[1]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

FFMPEG_PATH = PROJECT_DIR / "ffmpeg" / "bin" / "ffmpeg.exe"
AudioSegment.converter = str(FFMPEG_PATH)

from core.tts_engine import XTTSEngine  # noqa: E402

# -----------------------------------------------------------------------------
# Folders
# -----------------------------------------------------------------------------
VOICE_DIR = PROJECT_DIR / "data" / "voices"
VOICE_DIR.mkdir(parents=True, exist_ok=True)

CHAR_VOICE_DIR = VOICE_DIR / "characters"
CHAR_VOICE_DIR.mkdir(parents=True, exist_ok=True)

# Global fallback voice (used by simple /tts if no character is specified)
DEFAULT_VOICE = VOICE_DIR / "my_sample.mp3"

OUTPUT_DIR = PROJECT_DIR / "data" / "output" / "dubbed"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

SCRIPTS_DIR = PROJECT_DIR / "data" / "scripts"
SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)

SCENES_DIR = OUTPUT_DIR / "scenes"
SCENES_DIR.mkdir(parents=True, exist_ok=True)

WELCOME_DIR = OUTPUT_DIR / "welcome"
WELCOME_DIR.mkdir(parents=True, exist_ok=True)

# -----------------------------------------------------------------------------
# Utility: language mapping
# -----------------------------------------------------------------------------
LANG_MAP = {
    # English
    "en": "en",
    "english": "en",

    # Hindi
    "hi": "hi",
    "hindi": "hi",

    # Spanish
    "es": "es",
    "spanish": "es",

    # German
    "de": "de",
    "german": "de",

    # Telugu
    "te": "te",
    "telugu": "te",

    # Tamil
    "ta": "ta",
    "tamil": "ta",
}

# For translation prompt (code -> human name)
LANG_CODE_TO_NAME = {
    "en": "English",
    "hi": "Hindi",
    "es": "Spanish",
    "de": "German",
    "te": "Telugu",
    "ta": "Tamil",
}


def normalize_language(lang_in: Optional[str]) -> str:
    if not lang_in:
        return "en"
    key = lang_in.strip().lower()
    return LANG_MAP.get(key, "en")


# -----------------------------------------------------------------------------
# Utility: character name -> file slug
# -----------------------------------------------------------------------------
def slugify(name: str) -> str:
    """
    Make a safe ID from a character name.
    e.g. "Kamal" -> "kamal", "Twinkle Sharma" -> "twinkle_sharma"
    """
    name = name.strip().lower()
    name = re.sub(r"[^a-z0-9]+", "_", name)
    name = name.strip("_")
    return name or "character"


def get_character_voice(character_name: str) -> Optional[Path]:
    """
    Find the voice file for a given character.
    Looks for files:  CHAR_VOICE_DIR / "<slug>_current.*"
    """
    slug = slugify(character_name)
    candidates = sorted(
        CHAR_VOICE_DIR.glob(f"{slug}_current.*"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return candidates[0] if candidates else None


def list_characters():
    """
    List characters that have voice samples.
    Returns [{ "id": slug, "name": slug }, ...]
    """
    chars = {}
    for path in CHAR_VOICE_DIR.glob("*_current.*"):
        stem = path.stem  # e.g. "kamal_current"
        if stem.endswith("_current"):
            slug = stem[:-len("_current")]
        else:
            slug = stem
        chars[slug] = {"id": slug, "name": slug}
    return list(chars.values())


def get_global_voice() -> Optional[Path]:
    """
    Return the global (single) voice if set, otherwise None.
    Used for simple /set_voice + /tts flow.
    """
    candidates = sorted(
        VOICE_DIR.glob("current_voice.*"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if candidates:
        return candidates[0]
    if DEFAULT_VOICE.exists():
        return DEFAULT_VOICE
    return None


def normalize_mp3(path: Path, target_dBFS: float = -4.0, speed_factor: float = 1.15) -> None:
    """
    Post-process an MP3 file:
    - Speed up playback slightly (speed_factor > 1.0) for snappier speech.
    - Normalize loudness to target_dBFS (less boomy, more controlled).
    """
    try:
        audio = AudioSegment.from_file(str(path), format="mp3")

        # Speed up: increase frame rate then bring it back
        if speed_factor != 1.0:
            new_frame_rate = int(audio.frame_rate * speed_factor)
            audio = audio._spawn(audio.raw_data, overrides={"frame_rate": new_frame_rate})
            audio = audio.set_frame_rate(audio.frame_rate)

        # Normalize loudness
        if audio.dBFS != float("-inf"):  # avoid issues with complete silence
            change = target_dBFS - audio.dBFS
            audio = audio.apply_gain(change)

        audio.export(str(path), format="mp3", bitrate="192k")
    except Exception as e:
        print(f"Warning: post-processing failed for {path}: {e}")


# -----------------------------------------------------------------------------
# App + models
# -----------------------------------------------------------------------------
app = Flask(__name__)

print("Starting server: loading XTTS model on CPU. This can take a while...")
tts_engine = XTTSEngine(default_language="en")
print("XTTS model loaded. Ready to synthesize!")

print("Loading Whisper model on CPU (for script transcription). This can also take a while...")
stt_model = whisper.load_model("base", device="cpu")
print("Whisper model loaded. Ready to transcribe!")


# -----------------------------------------------------------------------------
# Routes: basic UI
# -----------------------------------------------------------------------------
@app.route("/")
def home():
    """Serve the main web UI (index.html)."""
    return render_template("index.html")


# -----------------------------------------------------------------------------
# Routes: single global voice (optional)
# -----------------------------------------------------------------------------
@app.route("/set_voice", methods=["POST"])
def set_voice():
    """
    OLD API: Set a single global voice sample.
    Used by your existing UI (if needed) for 'current_voice'.
    """
    if "voice" not in request.files:
        return jsonify({"error": "No voice file uploaded."}), 400

    file = request.files["voice"]
    if file.filename == "":
        return jsonify({"error": "Empty file."}), 400

    ext = Path(file.filename).suffix.lower() or ".wav"
    dest = VOICE_DIR / f"current_voice{ext}"

    # Remove old current_voice.* files
    for old in VOICE_DIR.glob("current_voice.*"):
        try:
            old.unlink()
        except Exception:
            pass

    file.save(dest)

    return jsonify(
        {
            "status": "ok",
            "message": "New global voice sample saved. It will be used for simple dubbing.",
        }
    )


@app.route("/tts", methods=["GET", "POST"])
def tts_route():
    """
    Simple single-line TTS.

    - GET:  /tts?text=Hello+world&language=en
    - POST: form-data with 'text' and optional 'language'
    Uses global voice (current_voice.* or my_sample.mp3).
    Returns MP3.
    """
    if request.method == "POST":
        text = request.form.get("text", "").strip()
        lang_in = request.form.get("language", "")
    else:
        text = request.args.get("text", "").strip()
        lang_in = request.args.get("language", "")

    if not text:
        return jsonify({"error": "Please provide some text."}), 400

    language = normalize_language(lang_in)
    voice_sample = get_global_voice()
    if voice_sample is None:
        return jsonify(
            {
                "error": "No global voice sample found. "
                "Record or upload one, or add my_sample.mp3 in data/voices."
            }
        ), 500

    timestamp = int(time.time())
    output_path = OUTPUT_DIR / f"web_{timestamp}.mp3"

    tts_engine.synthesize(
        text=text,
        voice_sample=voice_sample,
        output_path=output_path,
        language=language,
    )
    normalize_mp3(output_path)

    return send_file(
        output_path,
        mimetype="audio/mpeg",
    )


# -----------------------------------------------------------------------------
# Routes: multi-character voice management
# -----------------------------------------------------------------------------
@app.route("/set_character_voice", methods=["POST"])
def set_character_voice():
    """
    Set a voice sample for a specific character.

    Form fields:
      - character: e.g. "Kamal" or "Twinkle"
      - voice: file (WAV/MP3/etc.)

    Saves to: data/voices/characters/<slug>_current.<ext>
    """
    character = (request.form.get("character") or "").strip()
    if not character:
        return jsonify({"error": "Missing 'character' name."}), 400

    if "voice" not in request.files:
        return jsonify({"error": "No voice file uploaded."}), 400

    file = request.files["voice"]
    if file.filename == "":
        return jsonify({"error": "Empty file."}), 400

    slug = slugify(character)
    ext = Path(file.filename).suffix.lower() or ".wav"
    dest = CHAR_VOICE_DIR / f"{slug}_current{ext}"

    # Remove old files for this character
    for old in CHAR_VOICE_DIR.glob(f"{slug}_current.*"):
        try:
            old.unlink()
        except Exception:
            pass

    file.save(dest)

    return jsonify(
        {
            "status": "ok",
            "character": slug,
            "message": f"New voice sample saved for character '{character}' (id: {slug}).",
        }
    )


@app.route("/characters", methods=["GET"])
def characters_route():
    """
    List characters that have voice samples set.

    Returns JSON:
      { "characters": [ { "id": "kamal", "name": "kamal" }, ... ] }
    """
    return jsonify({"characters": list_characters()})


# -----------------------------------------------------------------------------
# Simple transcription endpoint (not used by wizard, but available)
# -----------------------------------------------------------------------------
@app.route("/transcribe", methods=["POST"])
def transcribe_route():
    """
    Simple transcription endpoint.

    Receive an audio file containing script (single narrator),
    transcribe it to text using Whisper, return JSON: { "text": "..." }.
    """
    if "script" not in request.files:
        return jsonify({"error": "No script audio uploaded."}), 400

    file = request.files["script"]
    if file.filename == "":
        return jsonify({"error": "Empty script file."}), 400

    timestamp = int(time.time())
    ext = Path(file.filename).suffix.lower() or ".wav"
    script_path = SCRIPTS_DIR / f"script_{timestamp}{ext}"
    file.save(script_path)

    try:
        result = stt_model.transcribe(str(script_path))
        text = (result.get("text") or "").strip()
        return jsonify({"text": text})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# -----------------------------------------------------------------------------
# AI script processing: text or audio -> JSON (characters + English lines)
# using Gemini LLM
# -----------------------------------------------------------------------------
@app.route("/ai_process_script", methods=["POST"])
def ai_process_script_route():
    """
    Flexible script understanding using a Gemini model that supports generateContent.

    Accepts:
      - text_script (form field, any language), OR
      - script_audio (file, any language, multi-speaker)

    Output JSON:
      {
        "characters": [
          { "id": "kamal", "name": "Kamal" },
          { "id": "twinkle", "name": "Twinkle" },
          ...
        ],
        "lines": [
          {
            "character_id": "kamal",
            "character_name": "Kamal",
            "text_en": "Hey Twinkle, how are you?"
          },
          ...
        ]
      }
    """
    if gemini_model is None:
        return jsonify(
            {
                "error": "Gemini model not configured. "
                         "Check GEMINI_API_KEY and server startup logs."
            }
        ), 500

    text_script = (request.form.get("text_script") or "").strip()
    audio_file = request.files.get("script_audio", None)

    raw_text = ""

    if audio_file and audio_file.filename:
        # Transcribe audio first (Whisper on CPU)
        timestamp = int(time.time())
        ext = Path(audio_file.filename).suffix.lower() or ".wav"
        scene_path = SCRIPTS_DIR / f"scene_ai_{timestamp}{ext}"
        audio_file.save(scene_path)

        try:
            result = stt_model.transcribe(str(scene_path))
            raw_text = (result.get("text") or "").strip()
        except Exception as e:
            return jsonify({"error": f"Whisper transcription failed: {e}"}), 500
    else:
        raw_text = text_script

    if not raw_text:
        return jsonify({"error": "No script text or audio provided."}), 400

    system_prompt = """
You are an expert dialogue script analyzer and translator.

You receive a scene script or transcription in ANY language.
It contains dialogue between multiple characters. Some characters may speak
multiple times, including in long paragraphs.

Your tasks:
1. Understand how many distinct speaking characters are in the scene.
2. Assign each character:
   - a stable, short id (e.g. "kamal", "twinkle", "rahul", "narrator")
   - a human-readable name (e.g. "Kamal", "Twinkle", "Rahul", "Narrator").
3. Break the script into a sequence of utterances (dialogue lines), in correct order.
   A single character may have many utterances, and may speak multiple paragraphs.
4. For EACH utterance:
   - Decide which character is speaking (use your best judgment).
   - Translate the utterance into clear, natural ENGLISH, keeping meaning and style.
   - Do NOT add new content that wasn't implied in the original.
5. Output STRICT JSON with THIS EXACT structure:

{
  "characters": [
    {
      "id": "string_snake_case_id",
      "name": "Character Display Name"
    },
    ...
  ],
  "lines": [
    {
      "character_id": "one_of_the_ids_above",
      "character_name": "Display Name again",
      "text_en": "English version of this utterance."
    },
    ...
  ]
}

Rules:
- The "lines" array must preserve the actual spoken order in the scene.
- If characters have names in the script, reuse them.
- If names are not clear, invent generic ones like "Speaker 1", "Speaker 2".
- ALL texts in "text_en" must be English.
- Your ENTIRE reply MUST be ONLY that one JSON object, with no extra text.
    """.strip()

    prompt = system_prompt + "\n\nSCRIPT:\n" + raw_text + "\n\nJSON OUTPUT:\n"

    try:
        resp = gemini_model.generate_content(prompt)
        resp_text = resp.text

        # Try to parse as JSON directly
        try:
            data = json.loads(resp_text)
        except json.JSONDecodeError:
            # Try to extract JSON object between first '{' and last '}'
            start = resp_text.find("{")
            end = resp_text.rfind("}")
            if start != -1 and end != -1 and end > start:
                maybe_json = resp_text[start : end + 1]
                data = json.loads(maybe_json)
            else:
                raise

    except Exception as e:
        return jsonify(
            {
                "error": f"Gemini processing failed or JSON parse error: {e}",
                "model": gemini_model_name,
            }
        ), 500

    if "characters" not in data or "lines" not in data:
        return jsonify({"error": "AI response missing 'characters' or 'lines'."}), 500

    return jsonify(data)


# -----------------------------------------------------------------------------
# Repetition cleaner for translated short lines
# -----------------------------------------------------------------------------
def remove_simple_repetition(text: str) -> str:
    """
    Try to remove obvious repeated phrases in very short lines, e.g.
    'आप कैसे हो आप कैसे हो' -> 'आप कैसे हो'.

    Heuristic and conservative: only remove when structure is clearly duplicated.
    """
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return text

    words = text.split()
    n = len(words)

    # For very short lines, if the entire sequence is repeated twice or thrice,
    # collapse to just one copy.
    if 2 <= n <= 12:
        # 2x repeat
        if n % 2 == 0 and words[: n // 2] == words[n // 2 :]:
            return " ".join(words[: n // 2])
        # 3x repeat
        if n % 3 == 0 and words[: n // 3] == words[n // 3 : 2 * n // 3] == words[2 * n // 3 :]:
            return " ".join(words[: n // 3])

    # If the last few words repeat the previous few, trim one copy
    max_k = min(6, n // 2)
    for k in range(2, max_k + 1):
        if words[-k:] == words[-2 * k : -k]:
            return " ".join(words[:-k])

    return " ".join(words)


# -----------------------------------------------------------------------------
# Translation helper: one English line -> target language
# -----------------------------------------------------------------------------
def translate_text_to_language(text_en: str, target_lang: str) -> str:
    """
    Translate a single English sentence/line into target_lang.
    Returns the translated text (no extra decoration, no repetition hacks).
    """
    if target_lang == "en" or gemini_model is None:
        return text_en

    lang_name = LANG_CODE_TO_NAME.get(target_lang, target_lang)

    system_prompt = f"""
You are a precise, conservative translator.

Translate the following text from ENGLISH into {lang_name} (language code: {target_lang}).

Rules:
- Return ONLY the translated text, with no explanation, no quotes, and no extra words.
- Do NOT repeat the sentence or any phrase to make it longer.
- If the input is short, keep the translation short as well.
- Do NOT add emphasis, fillers, or extra repetitions (no echoing).
- Output exactly one natural-sounding translation.
    """.strip()

    prompt = system_prompt + "\n\nENGLISH TEXT:\n" + text_en + "\n\nTRANSLATED TEXT:\n"

    try:
        resp = gemini_model.generate_content(prompt)
        resp_text = resp.text.strip()
        translated = re.sub(r"\s+", " ", resp_text).strip()
        translated = remove_simple_repetition(translated)
        return translated
    except Exception as e:
        print("Translation with Gemini failed, using original English text. Error:", e)
        return text_en


# -----------------------------------------------------------------------------
# Parse "Name: text" script format
# -----------------------------------------------------------------------------
def parse_scene_script(script_text: str):
    """
    Parse a multi-line script into list of (character_name, line_text).

    Expected format, one dialogue per line:
        Kamal: Hey, Twinkle how are you.
        Twinkle: I am good. Kamal, what about you.

    Also supports 'Name --> text' as separator.
    """
    lines = []
    for raw in script_text.splitlines():
        line = raw.strip()
        if not line:
            continue

        # Try "Name --> text"
        if "-->" in line:
            left, right = line.split("-->", 1)
        # Else try "Name: text"
        elif ":" in line:
            left, right = line.split(":", 1)
        else:
            continue

        char_name = left.strip()
        text = right.strip()
        if not char_name or not text:
            continue

        lines.append((char_name, text))

    return lines


# -----------------------------------------------------------------------------
# Line-by-line TTS for interactive preview (/tts_line)
# -----------------------------------------------------------------------------
@app.route("/tts_line", methods=["POST"])
def tts_line_route():
    """
    Generate TTS for a single line (interactive preview).

    Form fields:
      - scene_id: string (required)
      - line_index: integer (0-based or 1-based index as string)
      - character: display name (must match voice set by /set_character_voice)
      - text_en: English text of this line
      - language: target language code ('en', 'hi', 'es', 'de', 'te', 'ta')

    Behavior:
      - Translate text_en to target language (if not 'en').
      - TTS that translated text with the character's cloned voice.
      - Normalize loudness & speed.
      - Save as: data/output/dubbed/scenes/<scene_id>/line_<index>_<slug>.mp3
      - Return the MP3 to the client for preview.
    """
    scene_id = (request.form.get("scene_id") or "").strip()
    line_index_str = (request.form.get("line_index") or "").strip()
    character = (request.form.get("character") or "").strip()
    text_en = (request.form.get("text_en") or "").strip()
    lang_in = (request.form.get("language") or "").strip()

    if not scene_id:
        return jsonify({"error": "Missing 'scene_id'."}), 400
    if not line_index_str.isdigit():
        return jsonify({"error": "Invalid 'line_index'."}), 400
    if not character:
        return jsonify({"error": "Missing 'character'."}), 400
    if not text_en:
        return jsonify({"error": "Missing 'text_en'."}), 400

    line_index = int(line_index_str)
    target_lang = normalize_language(lang_in)

    voice_sample = get_character_voice(character)
    if voice_sample is None:
        return jsonify(
            {
                "error": f"No voice sample found for character '{character}'. "
                         "Set it in Step 2 first."
            }
        ), 400

    # Translate text if needed (this is where e.g. Hindi "आप कैसे हो" is generated)
    text_for_tts = translate_text_to_language(text_en, target_lang)

    # Prepare scene folder and output path
    scene_dir = SCENES_DIR / scene_id
    scene_dir.mkdir(parents=True, exist_ok=True)

    slug = slugify(character)
    filename = f"line_{line_index:02d}_{slug}.mp3"
    out_path = scene_dir / filename

    # Generate and normalize this line
    tts_engine.synthesize(
        text=text_for_tts,
        voice_sample=voice_sample,
        output_path=out_path,
        language=target_lang,
    )
    normalize_mp3(out_path)

    return send_file(
        out_path,
        mimetype="audio/mpeg",
    )


# -----------------------------------------------------------------------------
# Merge all approved lines for a scene into one MP3 (/merge_scene)
# -----------------------------------------------------------------------------
@app.route("/merge_scene", methods=["POST"])
def merge_scene_route():
    """
    Merge all line_* MP3 files for a given scene_id into a single MP3.

    Form fields:
      - scene_id: string (must match the one used for /tts_line calls)

    The files are expected to be stored at:
      data/output/dubbed/scenes/<scene_id>/line_XX_*.mp3

    Files are merged in filename-sorted order with short pauses between them.
    """
    scene_id = (request.form.get("scene_id") or "").strip()
    if not scene_id:
        return jsonify({"error": "Missing 'scene_id'."}), 400

    scene_dir = SCENES_DIR / scene_id
    if not scene_dir.exists():
        return jsonify({"error": f"No scene folder found for scene_id '{scene_id}'."}), 400

    files = sorted(scene_dir.glob("line_*.mp3"))
    if not files:
        return jsonify({"error": "No line MP3 files found for this scene."}), 400

    silence_between = AudioSegment.silent(duration=400)  # 400 ms pause between lines
    full_audio: Optional[AudioSegment] = None

    for path in files:
        try:
            segment = AudioSegment.from_file(str(path), format="mp3")
        except Exception as e:
            print(f"Warning: could not load segment {path}: {e}")
            continue

        if full_audio is None:
            full_audio = segment
        else:
            full_audio += silence_between + segment

    if full_audio is None:
        return jsonify({"error": "Failed to build merged audio."}), 500

    final_path = scene_dir / f"{scene_id}_final.mp3"
    full_audio.export(str(final_path), format="mp3", bitrate="192k")

    return send_file(
        final_path,
        mimetype="audio/mpeg",
        as_attachment=True,
        download_name=final_path.name,
    )


# -----------------------------------------------------------------------------
# Welcome audio: "Welcome to dubbing world" (uses current voice)
# -----------------------------------------------------------------------------
@app.route("/welcome_audio", methods=["GET"])
def welcome_audio_route():
    """
    Generate (once) and serve a short welcome audio:
    "Welcome to dubbing world" using the global voice or first character voice.
    """
    welcome_path = WELCOME_DIR / "welcome_to_dubbing_world.mp3"

    if not welcome_path.exists():
        # Choose a voice sample: global voice, otherwise first character
        voice_sample = get_global_voice()
        if voice_sample is None:
            chars = list_characters()
            if chars:
                voice_sample = get_character_voice(chars[0]["name"])
        if voice_sample is None:
            return jsonify(
                {"error": "No voice sample available for welcome audio."}
            ), 500

        text = "Welcome to dubbing world"
        tts_engine.synthesize(
            text=text,
            voice_sample=voice_sample,
            output_path=welcome_path,
            language="en",
        )
        # Slightly quieter and a bit faster than regular lines
        normalize_mp3(welcome_path, target_dBFS=-6.0, speed_factor=1.1)

    return send_file(
        welcome_path,
        mimetype="audio/mpeg",
    )


# -----------------------------------------------------------------------------
# Main
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    app.run(debug=True)