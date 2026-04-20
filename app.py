from flask import Flask, render_template, request, jsonify
from google import genai
from pymongo import MongoClient
import json, re, os
from datetime import datetime

app = Flask(__name__)


API_KEY   = os.getenv("GEMINI_API_KEY", "AIzaSyBxOt4DqOjBO_yEQXb4XjYug9eedAoimcM")
MONGO_URI = os.getenv("MONGO_URI",
    "mongodb+srv://ap20071201_db_user:Acmi9UNupfL0nycA@cluster0.mongodb.net/"
    "?retryWrites=true&w=majority&appName=Cluster0"
)

# ─────────────────────────────────────────────
#  GEMINI CLIENT
# ─────────────────────────────────────────────
if API_KEY == "YOUR_GEMINI_API_KEY_HERE":
    print("⚠  WARNING: GEMINI_API_KEY set nahi hai! app.py mein API_KEY update karo.")

gemini = genai.Client(api_key=API_KEY)

# ─────────────────────────────────────────────
#  MONGODB
# ─────────────────────────────────────────────
history = None
try:
    db_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    db_client.admin.command('ping')
    history = db_client['QuizCyberDB']['records']
    print("✓ MongoDB Connected")
except Exception as e:
    print(f"✗ MongoDB Failed: {e} — DB ke bina chal raha hai.")

# ─────────────────────────────────────────────
#  ROUTES
# ─────────────────────────────────────────────
@app.route('/')
def index():
    return render_template('home.html')   # templates/home.html serve hoga


@app.route('/generate-quiz', methods=['POST'])
def generate_quiz():
    data  = request.get_json(silent=True) or {}
    topic = data.get('topic', '').strip()
    diff  = data.get('difficulty', 'medium').strip()

    if not topic:
        return jsonify({"error": "Topic required hai."}), 400

    prompt = (
        "Return ONLY a valid JSON array. No markdown, no explanation, no extra text.\n"
        f"Generate exactly 3 multiple-choice questions on: '{topic}', difficulty: '{diff}'.\n"
        'Format: [{"question":"...","options":["opt1","opt2","opt3","opt4"],"correct":0}]\n'
        '"correct" = 0-based index of the right answer.'
    )

    try:
        response = gemini.models.generate_content(
            model="gemini-2.5-flash-lite",
            contents=prompt
        )
        raw   = response.text or ""
        clean = re.sub(r"```(?:json)?|```", "", raw).strip()

        start = clean.find('[')
        end   = clean.rfind(']')
        if start == -1 or end == -1:
            raise ValueError("JSON array nahi mila response mein")
        quiz_data = json.loads(clean[start:end + 1])

        # MongoDB save (optional)
        if history is not None:
            try:
                history.insert_one({
                    "topic": topic, "difficulty": diff,
                    "quiz": quiz_data, "created_at": datetime.utcnow()
                })
            except Exception as db_err:
                print(f"DB save skip: {db_err}")

        return jsonify(quiz_data)

    except json.JSONDecodeError as e:
        print(f"JSON Error: {e} | Raw: {raw[:200]}")
        return jsonify({"error": "AI ka response parse nahi hua. Dobara try karo."}), 502

    except Exception as e:
        err = str(e).lower()
        print(f"Error: {err}")
        if any(k in err for k in ("network", "dns", "connection", "timeout")):
            return jsonify({"error": "Network error. Internet check karo."}), 503
        if "429" in err:
            return jsonify({"error": "API limit. 1 minute baad try karo."}), 429
        if "api_key" in err or "invalid" in err:
            return jsonify({"error": "Gemini API key galat hai. app.py mein check karo."}), 401
        return jsonify({"error": f"Error: {str(e)}"}), 500


# ─────────────────────────────────────────────
#  START
# ─────────────────────────────────────────────
if __name__ == '__main__':
    print("\n🚀 QuizCyber running at: http://localhost:5000\n")
    app.run(debug=True, port=5000, host='0.0.0.0')