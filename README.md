🎬 AI Voice Cloning & Dubbing System
Multi-Character AI Dubbing with Voice Cloning (Local CPU, Web UI)

📖 What Does This Do?
This project lets you:

Clone any voice from a short audio sample
Dub entire scripts with multiple characters using their cloned voices
Translate dialogues into multiple languages (Hindi, English, Spanish, German, Telugu, Tamil, etc.)
Preview and regenerate each line until perfect
Merge everything into a final dubbed audio file
All running locally on your CPU - no cloud services needed (except Gemini API for translations)!

✨ Key Features
🎭 Multi-Character Support
Automatically detects characters from your script
Each character gets their own unique cloned voice
Maintains voice consistency throughout the dubbing
🗣️ Voice Cloning
Upload a 10-30 second voice sample per character
Or record directly through your browser
AI clones the voice and uses it for all that character's lines
🌍 Multi-Language Dubbing
Supported Languages: Hindi, English, Spanish, German, Telugu, Tamil, and more
AI translates and speaks in the target language
Preserves the original voice characteristics
🎬 Line-by-Line Control
Preview each dubbed line before accepting
Regenerate any line you don't like
Full control over the final output
🎵 Professional Audio Output
Automatic speed adjustment (1.15x for natural flow)
Normalized loudness across all lines
Clean merging with natural pauses between dialogues
🛠️ Technologies Used
Component	Technology
Backend	Flask (Python 3.10)
Voice Cloning & TTS	XTTS v2 (Coqui TTS)
Speech-to-Text	OpenAI Whisper
AI Translation	Google Gemini API
Audio Processing	pydub + FFmpeg
Frontend	Pure HTML/CSS/JavaScript
Runtime	CPU-only (Windows 10/11)
📦 Installation
Prerequisites
Windows 10/11
Python 3.10
FFmpeg installed and added to PATH
Step-by-Step Setup
Clone this repository:

Bash

git clone https://github.com/kamalkishorkumawat2002/Welcome-To-Dubbing-World.git
cd Welcome-To-Dubbing-World
Create virtual environment:

Bash

python -m venv venv
venv\Scripts\activate
Install dependencies:

Bash

pip install -r requirements.txt
Install FFmpeg:

Download from ffmpeg.org
Extract and add to system PATH
Or place ffmpeg.exe in project's ffmpeg/bin/ folder
Set up Gemini API key:

Get your API key from Google AI Studio
Set environment variable:
Bash

set GEMINI_API_KEY=your_api_key_here
Run the application:

Bash

cd backend
python app.py
Open your browser:

text

http://localhost:5000
🚀 How to Use
Step 1: Upload Your Script
Option A: Paste your text script (in any language)
Option B: Upload an audio file of the script
Click "Analyze Script"
AI will detect characters and extract dialogue lines
Step 2: Set Character Voices
For each detected character:
Upload a 10-30 second voice sample, OR
Record voice directly through browser
Voice samples should be clear with minimal background noise
Step 3: Review Dialogue Lines
Edit character names if needed
Modify dialogue text if AI made mistakes
Ensure lines are in the correct order
Step 4: Start Dubbing
Select your target language (Hindi, Spanish, etc.)
Click "Start Line-by-Line Dubbing"
For each line:
🎧 Listen to the preview
✅ Accept if it sounds good
🔄 Regenerate if you want to try again
After all lines are done, click "Merge & Download Final MP3"
📂 Project Structure
text

ai-dialogue-dubbing/
├── backend/
│   ├── app.py                  # Main Flask application
│   └── templates/
│       └── index.html          # Web interface
│
├── core/
│   └── tts_engine.py           # XTTS voice cloning engine
│
├── data/
│   ├── voices/
│   │   └── characters/         # Per-character voice samples
│   ├── scripts/                # Uploaded script files
│   └── output/
│       └── dubbed/
│           ├── scenes/         # Per-scene dubbed lines
│           └── welcome/        # Welcome audio
│
├── ffmpeg/                     # FFmpeg binaries (not in git)
├── venv/                       # Python virtual environment (not in git)
└── requirements.txt
🎯 Team & Development
This project was built with a 4-member team structure:

Member A: Backend & API (Flask routes, data flow)
Member B: AI & Audio Pipeline (XTTS, Whisper, Gemini, pydub)
Member C: Frontend & UX (HTML/JS interface, user flow)
Member D: QA & Performance (Testing, CPU optimization, docs)
⚠️ Important Notes
Gemini API Limits
Free tier: ~20 requests/day per model
If quota exceeded (429 error), wait or provide manual translations
Voice Sample Tips
Length: 10-30 seconds ideal
Quality: Clear speech, minimal background noise
Content: Natural speaking, not shouting or whispering
Performance
Runs on CPU only (no GPU required)
XTTS processing: ~5-15 seconds per line (depends on length)
Longer scripts may take several minutes
File Size Limits
venv and ffmpeg folders are excluded from git (too large)
Users must install dependencies separately
🐛 Troubleshooting
"FFmpeg not found"
Ensure ffmpeg is installed and in PATH
Or place in ffmpeg/bin/ folder
"Gemini API error"
Check your API key is set correctly
Verify you haven't exceeded free quota
"Audio not playing"
Browser may block autoplay - click anywhere to enable
Check browser console for errors
Slow processing
Normal on CPU - XTTS takes time
Reduce script length for faster results
📄 License
This project is for educational purposes. Please respect voice cloning ethics and only clone voices with permission.

👨‍💻 Author
Kamal Kishor Kumawat
GitHub: @kamalkishorkumawat2002

🙏 Acknowledgments
Coqui TTS for XTTS voice cloning
OpenAI for Whisper speech recognition
Google for Gemini AI API
FFmpeg for audio processing
🔮 Future Enhancements
 GPU support for faster processing
 More language support
 Batch processing for multiple scripts
 Video dubbing (sync audio with video)
 Cloud deployment option
