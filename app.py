
from flask import Flask, request, jsonify, send_from_directory, Response
from flask_cors import CORS
import re, time, os, requests, glob, json
from io import BytesIO

app = Flask(__name__, static_folder=".", static_url_path="")
CORS(app)

APP_PORT = 5001
REDIS_URL = "redis://localhost:6379"

# Hardcoded temporarily for local testing
DEEPGRAM_API_KEY = "d58a020aa102c3313470c994e7ac66c14cef0c5c"
DUFFEL_API_KEY = "duffel_test_ppg7uL5A9MKCr_ootGVMM-OYfyG-BOIx38AKJY9-kzY"
DUFFEL_LIVE_BOOKING = True
N8N_WEBHOOK = "https://aravind072.app.n8n.cloud/webhook/voice-assistant"
AZURE_OPENAI_KEY = "a823ef8205364125a194795f870da84c"
AZURE_OPENAI_ENDPOINT = "https://firstsenseai.openai.azure.com/"
AZURE_OPENAI_API_VERSION = "2024-08-01-preview"
AZURE_OPENAI_MODEL = "gpt-4o-mini"

DEEPGRAM_TTS_EN_US_MODEL = "aura-asteria-en"
DEEPGRAM_TTS_EN_UK_MODEL = "aura-luna-en"
GOOGLE_APPLICATION_CREDENTIALS_FILE = "google_service_account.json"

# Louder/faster voice
GOOGLE_SPEAKING_RATE = 1.08
GOOGLE_VOLUME_GAIN_DB = 8.0

SESSIONS = {}

def new_session():
    return {"language": None, "service": None, "phase": "language", "step": 0, "hotel": {}, "flight": {}, "guest": {}, "hotels": [], "flights": [], "sel_hotel": None, "sel_flight": None}

LANG = {
    "english": {"code":"en-US","stt_code":"en-US","tts_provider":"deepgram","intro":"Hey, I am AieA Concierge. Which language do you prefer — English US, English UK, Tamil, Telugu, Malayalam, or Hindi?","ok":"Great, we will continue in English. Do you want to book a hotel, a flight, or both flight and hotel?","confirm":"Demo booking confirmed. No real Duffel order was created."},
    "english_uk": {"code":"en-GB","stt_code":"en-GB","tts_provider":"deepgram","intro":"Hey, I am AieA Concierge. Which language do you prefer — English US, English UK, Tamil, Telugu, Malayalam, or Hindi?","ok":"Great, we will continue in English UK. Do you want to book a hotel, a flight, or both flight and hotel?","confirm":"Demo booking confirmed. No real Duffel order was created."},
    "tamil": {"code":"ta-IN","stt_code":"ta-IN","tts_provider":"google","intro":"வணக்கம், நான் AieA Concierge. நீங்கள் எந்த மொழியில் பேச விரும்புகிறீர்கள்? English US, English UK, Tamil, Telugu, Malayalam, அல்லது Hindi?","ok":"சரி, தமிழில் தொடரலாம். Hotel book செய்ய வேண்டுமா, flight book செய்ய வேண்டுமா, அல்லது இரண்டும் வேண்டுமா?","confirm":"டெமோ புக்கிங் உறுதிசெய்யப்பட்டது. உண்மையான Duffel order உருவாக்கப்படவில்லை."},
    "hindi": {"code":"hi-IN","stt_code":"hi-IN","tts_provider":"google","intro":"नमस्ते, मैं AieA Concierge हूँ। आप किस भाषा में बात करना पसंद करेंगे?","ok":"ठीक है। आप hotel, flight, या दोनों book करना चाहते हैं?","confirm":"डेमो बुकिंग कन्फर्म हो गई। वास्तविक Duffel order नहीं बनाया गया।"},
    "telugu": {"code":"te-IN","stt_code":"te-IN","tts_provider":"google","intro":"నమస్కారం, నేను AieA Concierge. మీరు ఏ భాషలో మాట్లాడాలనుకుంటున్నారు?","ok":"సరే. Hotel book చేయాలా, flight book చేయాలా, లేక రెండూ కావాలా?","confirm":"డెమో బుకింగ్ నిర్ధారించబడింది. నిజమైన Duffel order సృష్టించబడలేదు."},
    "malayalam": {"code":"ml-IN","stt_code":"ml-IN","tts_provider":"google","intro":"നമസ്കാരം, ഞാൻ AieA Concierge. ഏത് ഭാഷയിൽ സംസാരിക്കാൻ ആഗ്രഹിക്കുന്നു?","ok":"ശരി. Hotel book ചെയ്യണോ, flight book ചെയ്യണോ, രണ്ടും വേണോ?","confirm":"ഡെമോ ബുക്കിംഗ് സ്ഥിരീകരിച്ചു. യഥാർത്ഥ Duffel order സൃഷ്ടിച്ചിട്ടില്ല."}
}

HOTEL_Q = {
    "english":[("city","Which city do you want to book the hotel?"),("area","Which area do you want to book the hotel — city center, airport, beach, or any specific location?"),("check_in","When do you want to check in?"),("nights","How many nights do you want to stay?"),("guests","How many guests will be staying?"),("rooms","How many rooms do you need?"),("budget","What is your budget per night per room?")],
    "tamil":[("city","எந்த நகரில் ஹோட்டல் புக் செய்ய வேண்டும்?"),("area","எந்த பகுதியில் ஹோட்டல் வேண்டும் — city center, airport, beach அல்லது specific location?"),("check_in","எப்போது check-in செய்ய வேண்டும்?"),("nights","எத்தனை இரவுகள் தங்கப் போகிறீர்கள்?"),("guests","எத்தனை பேர் தங்கப் போகிறார்கள்?"),("rooms","எத்தனை rooms வேண்டும்?"),("budget","ஒரு room-க்கு ஒரு இரவுக்கு உங்கள் budget என்ன?")],
    "hindi":[("city","आप किस शहर में hotel book करना चाहते हैं?"),("area","किस area में hotel चाहिए — city center, airport, beach या specific location?"),("check_in","आप कब check-in करना चाहते हैं?"),("nights","कितनी रात रुकना है?"),("guests","कितने guests रहेंगे?"),("rooms","कितने rooms चाहिए?"),("budget","एक room के लिए per night budget क्या है?")],
    "telugu":[("city","ఏ నగరంలో hotel book చేయాలి?"),("area","ఏ area లో hotel కావాలి — city center, airport, beach లేదా specific location?"),("check_in","ఎప్పుడు check-in చేయాలి?"),("nights","ఎన్ని రాత్రులు ఉండాలి?"),("guests","ఎంత మంది guests ఉంటారు?"),("rooms","ఎన్ని rooms కావాలి?"),("budget","ఒక room కు ఒక్క రాత్రికి budget ఎంత?")],
    "malayalam":[("city","ഏത് നഗരത്തിൽ hotel book ചെയ്യണം?"),("area","ഏത് area-യിൽ hotel വേണം — city center, airport, beach അല്ലെങ്കിൽ specific location?"),("check_in","എപ്പോൾ check-in ചെയ്യണം?"),("nights","എത്ര nights താമസിക്കും?"),("guests","എത്ര guests ഉണ്ടാകും?"),("rooms","എത്ര rooms വേണം?"),("budget","ഒരു room-ന് ഒരു night budget എത്ര?")]
}
FLIGHT_Q = {
    "english":[("origin","Which city are you flying from?"),("destination","Which city are you flying to?"),("departure","What is your departure date?"),("return","Do you need a return flight? If yes, what return date?"),("passengers","How many passengers are travelling?"),("flight_budget","What is your flight budget?")],
    "tamil":[("origin","எந்த நகரிலிருந்து flight வேண்டும்?"),("destination","எந்த நகரத்திற்கு flight வேண்டும்?"),("departure","Departure date என்ன?"),("return","Return flight வேண்டுமா? வேண்டுமெனில் return date என்ன?"),("passengers","எத்தனை passengers?"),("flight_budget","Flight budget என்ன?")],
    "hindi":[("origin","आप किस शहर से flight लेना चाहते हैं?"),("destination","आप किस शहर जाना चाहते हैं?"),("departure","Departure date क्या है?"),("return","Return flight चाहिए? अगर हाँ, return date क्या है?"),("passengers","कितने passengers travel कर रहे हैं?"),("flight_budget","Flight budget क्या है?")],
    "telugu":[("origin","మీరు ఏ నగరం నుండి flight కావాలి?"),("destination","ఏ నగరానికి flight కావాలి?"),("departure","Departure date ఏమిటి?"),("return","Return flight కావాలా? అయితే return date ఏమిటి?"),("passengers","ఎంత మంది passengers?"),("flight_budget","Flight budget ఎంత?")],
    "malayalam":[("origin","ഏത് നഗരത്തിൽ നിന്നാണ് flight വേണ്ടത്?"),("destination","ഏത് നഗരത്തിലേക്കാണ് flight വേണ്ടത്?"),("departure","Departure date എന്താണ്?"),("return","Return flight വേണോ? വേണമെങ്കിൽ return date എന്താണ്?"),("passengers","എത്ര passengers travel ചെയ്യും?"),("flight_budget","Flight budget എത്ര?")]
}
GUEST_Q = {
    "english":[("name","Please tell me the guest name."),("phone","What mobile number should I use?"),("email","Which email should receive the confirmation?")],
    "tamil":[("name","Guest name சொல்லுங்கள்."),("phone","எந்த mobile number பயன்படுத்த வேண்டும்?"),("email","Confirmation எந்த email-க்கு அனுப்ப வேண்டும்?")],
    "hindi":[("name","Guest name बताइए."),("phone","कौन सा mobile number use करना है?"),("email","Confirmation किस email पर भेजना है?")],
    "telugu":[("name","Guest name చెప్పండి."),("phone","ఏ mobile number ఉపయోగించాలి?"),("email","Confirmation ఏ email కి పంపాలి?")],
    "malayalam":[("name","Guest name പറയൂ."),("phone","ഏത് mobile number ഉപയോഗിക്കണം?"),("email","Confirmation ഏത് email-ലേക്ക് അയക്കണം?")]
}

def get_session(sid):
    if sid not in SESSIONS: SESSIONS[sid] = new_session()
    return SESSIONS[sid]

def base_lang(lang):
    return "english" if lang == "english_uk" else (lang if lang in HOTEL_Q else "english")

def detect_lang(text):
    t=(text or "").lower()
    if "english uk" in t or "uk english" in t or "british" in t or t.strip()=="uk": return "english_uk"
    if "english us" in t or "us english" in t or t.strip()=="english": return "english"
    if "tamil" in t or "தமிழ்" in t: return "tamil"
    if "hindi" in t or "हिंदी" in t: return "hindi"
    if "telugu" in t or "తెలుగు" in t: return "telugu"
    if "malayalam" in t or "മലയാളം" in t: return "malayalam"
    return "english"

def detect_service(text):
    t=(text or "").lower()
    has_flight=any(x in t for x in ["flight","ticket","air","plane"])
    has_hotel=any(x in t for x in ["hotel","room","stay","accommodation"])
    if has_flight and has_hotel: return "combo"
    if has_flight: return "flight"
    return "hotel"

def parse_num(text, default=1):
    m=re.search(r"\d+", text or "")
    return int(m.group()) if m else default

def parse_option(text):
    t = (text or "").lower().strip()

    replacements = {
        "option to": "option two",
        "option too": "option two",
        "option tu": "option two",
        "option tree": "option three",
        "number to": "number two",
        "number too": "number two",
        "number tree": "number three"
    }
    for wrong, right in replacements.items():
        t = t.replace(wrong, right)

    if any(x in t for x in ["1", "one", "first", "option one", "number one"]):
        return 1
    if any(x in t for x in ["2", "two", "too", "second", "option two", "number two"]):
        return 2
    if any(x in t for x in ["3", "three", "tree", "third", "option three", "number three"]):
        return 3

    return None

def build_hotels(city, area, budget, nights, rooms):
    budget=max(1000, int(budget or 5000))
    prices=[int(budget*.62), int(budget*.82), budget]
    images=["https://images.unsplash.com/photo-1566073771259-6a8506099945?auto=format&fit=crop&w=1200&q=85","https://images.unsplash.com/photo-1551882547-ff40c63fe5fa?auto=format&fit=crop&w=1200&q=85","https://images.unsplash.com/photo-1564501049412-61c2a3083791?auto=format&fit=crop&w=1200&q=85"]
    names=[f"Smart Inn {city}",f"Comfort Residency {city}",f"Premium Stay {city}"]
    return [{"option":i+1,"name":names[i],"city":city,"area":area,"price_per_night":prices[i],"total":prices[i]*max(1,nights)*max(1,rooms),"image":images[i],"note":f"Within budget ₹{budget} per night per room"} for i in range(3)]

def build_flights(origin, destination, budget):
    budget=max(3000, int(budget or 8000))
    prices=[int(budget*.75), int(budget*.9), budget]
    return [{"option":i+1,"airline":["AieA Air Saver","AieA Connect","AieA Flex"][i],"origin":origin,"destination":destination,"price":prices[i],"duration":["2h 10m","2h 30m","2h 55m"][i],"note":f"Within budget ₹{budget}"} for i in range(3)]

def get_questions(s):
    lang=base_lang(s.get("language") or "english")
    return HOTEL_Q[lang], FLIGHT_Q[lang], GUEST_Q[lang]

def summary(s):
    return {"service":s["service"],"hotel":s["sel_hotel"],"flight":s["sel_flight"],"guest":s["guest"]}

def find_google_credentials_file():
    if os.path.exists(GOOGLE_APPLICATION_CREDENTIALS_FILE): return GOOGLE_APPLICATION_CREDENTIALS_FILE
    for p in glob.glob("*.json"):
        try:
            with open(p, "r", encoding="utf-8") as f: data=json.load(f)
            if data.get("type")=="service_account" and data.get("private_key") and data.get("client_email"): return p
        except Exception: pass
    return None

def deepgram_tts_audio(text, lang):
    model=DEEPGRAM_TTS_EN_UK_MODEL if lang=="english_uk" else DEEPGRAM_TTS_EN_US_MODEL
    r=requests.post(f"https://api.deepgram.com/v1/speak?model={model}", headers={"Authorization":f"Token {DEEPGRAM_API_KEY}","Content-Type":"application/json"}, json={"text":text}, timeout=25)
    if r.status_code>=400: raise RuntimeError(r.text[:300])
    return r.content

def google_tts_audio(text, lang):
    lang_map={"tamil":("ta-IN","ta"),"hindi":("hi-IN","hi"),"telugu":("te-IN","te"),"malayalam":("ml-IN","ml")}
    language_code,gtts_lang=lang_map.get(lang,("hi-IN","hi"))
    try:
        from google.cloud import texttospeech
        cred_file=find_google_credentials_file()
        if cred_file: os.environ["GOOGLE_APPLICATION_CREDENTIALS"]=os.path.abspath(cred_file)
        client=texttospeech.TextToSpeechClient()
        synthesis_input=texttospeech.SynthesisInput(text=text)
        voice=texttospeech.VoiceSelectionParams(language_code=language_code, ssml_gender=texttospeech.SsmlVoiceGender.FEMALE)
        audio_config=texttospeech.AudioConfig(audio_encoding=texttospeech.AudioEncoding.MP3, speaking_rate=GOOGLE_SPEAKING_RATE, volume_gain_db=GOOGLE_VOLUME_GAIN_DB)
        response=client.synthesize_speech(input=synthesis_input, voice=voice, audio_config=audio_config)
        return response.audio_content
    except Exception as e:
        print("[Google TTS failed, falling back to gTTS]", repr(e))
    from gtts import gTTS
    mp3=BytesIO()
    tts=gTTS(text=text, lang=gtts_lang, slow=False)
    tts.write_to_fp(mp3)
    mp3.seek(0)
    return mp3.read()

@app.route("/")
def home():
    return send_from_directory(".", "index.html")

@app.route("/tts", methods=["POST"])
def tts():
    data=request.json or {}
    text=data.get("text","")
    lang=data.get("lang","english")
    if not text: return jsonify({"error":"text is required"}),400
    try:
        if lang in ["english","english_uk"]: return Response(deepgram_tts_audio(text, lang), mimetype="audio/mpeg")
        if lang in ["tamil","hindi","telugu","malayalam"]: return Response(google_tts_audio(text, lang), mimetype="audio/mpeg")
        return Response(deepgram_tts_audio(text,"english"), mimetype="audio/mpeg")
    except Exception as e:
        print("[TTS failed completely]", repr(e))
        return jsonify({"error":str(e),"message":"TTS failed completely."}),502

@app.route("/diagnostics")
def diagnostics():
    cred=find_google_credentials_file()
    return jsonify({"google_json_found":bool(cred),"google_json_file":cred,"note":"If API was just enabled, wait 5-10 minutes then restart app.","deepgram_configured":bool(DEEPGRAM_API_KEY)})

@app.route("/reset", methods=["POST"])
def reset():
    sid=(request.json or {}).get("sid","default")
    SESSIONS[sid]=new_session()
    return jsonify({"reply":LANG["english"]["intro"],"phase":"language","lang":"english","lang_code":"en-US","stt_code":"en-US","tts_provider":"deepgram","auto_listen":True})

@app.route("/chat", methods=["POST"])
def chat():
    p=request.json or {}
    sid=p.get("sid","default")
    text=(p.get("text") or "").strip()
    s=get_session(sid)
    if not text: return jsonify({"reply":"I did not hear clearly. Please repeat.","lang":"english","lang_code":"en-US","stt_code":"en-US","auto_listen":True})
    if text.lower() in ["new","reset","restart","new session"]:
        SESSIONS[sid]=new_session()
        return jsonify({"reply":LANG["english"]["intro"],"phase":"language","lang":"english","lang_code":"en-US","stt_code":"en-US","auto_listen":True})
    if s["phase"]=="language":
        lang=detect_lang(text); s["language"]=lang; s["phase"]="service"; meta=LANG[lang]
        return jsonify({"reply":meta["ok"],"phase":"service","lang":lang,"lang_code":meta["code"],"stt_code":meta["stt_code"],"tts_provider":meta["tts_provider"],"auto_listen":True})

    lang=s["language"] or "english"; meta=LANG.get(lang, LANG["english"]); hq,fq,gq=get_questions(s)
    def response(reply, **extra):
        d={"reply":reply,"lang":lang,"lang_code":meta["code"],"stt_code":meta["stt_code"],"tts_provider":meta["tts_provider"],"auto_listen":True}
        d.update(extra); return jsonify(d)

    if s["phase"]=="service":
        s["service"]=detect_service(text); s["step"]=0
        if s["service"] in ["hotel","combo"]:
            s["phase"]="hotel"; return response(hq[0][1], phase="hotel")
        s["phase"]="flight"; return response(fq[0][1], phase="flight")

    if s["phase"]=="hotel":
        key=hq[s["step"]][0]; s["hotel"][key]=text; s["step"]+=1
        if s["step"]<len(hq): return response(hq[s["step"]][1], phase="hotel")
        city=s["hotel"].get("city","Chennai").title(); area=s["hotel"].get("area","Preferred Area")
        budget=parse_num(s["hotel"].get("budget","5000"),5000); nights=parse_num(s["hotel"].get("nights","1")); rooms=parse_num(s["hotel"].get("rooms","1"))
        s["hotels"]=build_hotels(city,area,budget,nights,rooms); s["phase"]="hotel_select"
        reply=f"I found 3 hotels within your budget of ₹{budget} per night per room. Please say Option 1, Option 2, or Option 3."
        if base_lang(lang)=="tamil": reply=f"₹{budget} budget-க்குள் 3 hotels கிடைத்துள்ளன. Option 1, Option 2 அல்லது Option 3 சொல்லுங்கள்."
        return response(reply, phase="hotel_select", hotels=s["hotels"])

    if s["phase"]=="hotel_select":
        option=parse_option(text)
        if not option: return response("Please choose only Option 1, Option 2, or Option 3.", phase="hotel_select", hotels=s["hotels"])
        s["sel_hotel"]=s["hotels"][option-1]
        if s["service"]=="combo":
            s["phase"]="flight"; s["step"]=0; return response(fq[0][1], phase="flight", selected_hotel=s["sel_hotel"])
        s["phase"]="guest"; s["step"]=0; return response(gq[0][1], phase="guest", selected_hotel=s["sel_hotel"])

    if s["phase"]=="flight":
        key=fq[s["step"]][0]; s["flight"][key]=text; s["step"]+=1
        if s["step"]<len(fq): return response(fq[s["step"]][1], phase="flight")
        origin=s["flight"].get("origin","Chennai").title(); destination=s["flight"].get("destination","Delhi").title(); budget=parse_num(s["flight"].get("flight_budget","8000"),8000)
        s["flights"]=build_flights(origin,destination,budget); s["phase"]="flight_select"
        return response(f"I found 3 flights within your budget of ₹{budget}. Please say Option 1, Option 2, or Option 3.", phase="flight_select", flights=s["flights"])

    if s["phase"]=="flight_select":
        option=parse_option(text)
        if not option: return response("Please choose only Option 1, Option 2, or Option 3.", phase="flight_select", flights=s["flights"])
        s["sel_flight"]=s["flights"][option-1]; s["phase"]="guest"; s["step"]=0
        return response(gq[0][1], phase="guest", selected_flight=s["sel_flight"])

    if s["phase"]=="guest":
        key=gq[s["step"]][0]; s["guest"][key]=text; s["step"]+=1
        if s["step"]<len(gq): return response(gq[s["step"]][1], phase="guest")
        s["phase"]="confirm"; return response("Please confirm. Shall I proceed with this booking?", phase="confirm", summary=summary(s))

    if s["phase"]=="confirm":
        if any(x in text.lower() for x in ["yes","ok","confirm","proceed","ஆம்","சரி"]):
            s["phase"]="done"; ref=f"AIEA-DEMO-{int(time.time())}"
            return jsonify({"reply":meta["confirm"],"phase":"done","booking":{"reference":ref,"real":False,"summary":summary(s)},"lang":lang,"lang_code":meta["code"],"stt_code":meta["stt_code"],"tts_provider":meta["tts_provider"],"auto_listen":False})
        return response("Say yes to confirm, or click New Session to start over.", phase="confirm")

    return jsonify({"reply":"Booking is completed. Click New Session to start again.","phase":"done","lang":lang,"lang_code":meta["code"],"stt_code":meta["stt_code"],"tts_provider":meta["tts_provider"],"auto_listen":False})

if __name__ == "__main__":
    print("AieA production voice fixed running")

    # Render provides PORT as an environment variable.
    # Locally it falls back to 5001.
    port = int(os.environ.get("PORT", 5001))

    print(f"Running on port: {port}")
    print("Diagnostics: /diagnostics")

    app.run(host="0.0.0.0", port=port, debug=False)
