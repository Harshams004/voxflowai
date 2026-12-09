"""Reference sentences for synthetic evaluation (TTS voices from edge-tts).
plain = single language, mixed = native language + English words in Latin script.
NOTE: written by a non-native author; synthetic speech != real speakers."""
VOICES = {
    "en": "en-IN-NeerjaNeural", "hi": "hi-IN-SwaraNeural", "kn": "kn-IN-SapnaNeural",
    "ta": "ta-IN-PallaviNeural", "te": "te-IN-ShrutiNeural", "bn": "bn-IN-TanishaaNeural",
    "mr": "mr-IN-AarohiNeural", "ml": "ml-IN-SobhanaNeural", "gu": "gu-IN-DhwaniNeural",
    "ur": "ur-IN-GulNeural", "ne": "ne-NP-HemkalaNeural",
}
PLAIN = {
    "en": "Tomorrow I have a meeting in the office, so please send me the report.",
    "hi": "कल मेरी ऑफिस में बैठक है, इसलिए कृपया मुझे रिपोर्ट भेज दीजिए।",
    "kn": "ನಾಳೆ ನನಗೆ ಕಚೇರಿಯಲ್ಲಿ ಸಭೆ ಇದೆ, ದಯವಿಟ್ಟು ನನಗೆ ವರದಿಯನ್ನು ಕಳುಹಿಸಿ.",
    "ta": "நாளை எனக்கு அலுவலகத்தில் கூட்டம் இருக்கிறது, தயவுசெய்து எனக்கு அறிக்கையை அனுப்புங்கள்.",
    "te": "రేపు నాకు ఆఫీసులో సమావేశం ఉంది, దయచేసి నాకు నివేదిక పంపండి.",
    "bn": "আগামীকাল আমার অফিসে একটি সভা আছে, দয়া করে আমাকে প্রতিবেদনটি পাঠিয়ে দিন।",
    "mr": "उद्या माझी ऑफिसमध्ये बैठक आहे, कृपया मला अहवाल पाठवा.",
    "ml": "നാളെ എനിക്ക് ഓഫീസിൽ ഒരു യോഗം ഉണ്ട്, ദയവായി എനിക്ക് റിപ്പോർട്ട് അയക്കൂ.",
    "gu": "આવતીકાલે મારે ઓફિસમાં બેઠક છે, કૃપા કરીને મને અહેવાલ મોકલો.",
    "ur": "کل میرا دفتر میں اجلاس ہے، اس لیے براہ کرم مجھے رپورٹ بھیج دیں۔",
    "ne": "भोलि मेरो कार्यालयमा बैठक छ, कृपया मलाई प्रतिवेदन पठाउनुहोस्।",
}
MIXED = {
    "hi": "आज मेरी meeting है, please project की report भेज दीजिए।",
    "kn": "ನಾಳೆ ನನ್ನ meeting ಇದೆ, please project report ಕಳುಹಿಸಿ.",
    "ta": "நாளை என்னுடைய meeting இருக்கிறது, please project report அனுப்புங்கள்.",
    "te": "రేపు నా meeting ఉంది, please project report పంపండి.",
    "bn": "আগামীকাল আমার meeting আছে, please project report পাঠিয়ে দিন।",
    "mr": "उद्या माझी meeting आहे, please project report पाठवा.",
    "ml": "നാളെ എന്റെ meeting ഉണ്ട്, please project report അയക്കൂ.",
    "gu": "કાલે મારી meeting છે, please project report મોકલો.",
    "ur": "کل میری meeting ہے، please project report بھیج دیں۔",
    "ne": "भोलि मेरो meeting छ, please project report पठाउनुहोस्।",
}
# Style prompts (code-switched, different words from the test sentences) used to keep English in Latin script.
CS_PROMPT = {
    "hi": "आज office में team meeting है, उसके बाद मैं email भेज दूँगा।",
    "kn": "ಇವತ್ತು office ನಲ್ಲಿ team meeting ಇದೆ, ನಂತರ email ಕಳುಹಿಸುತ್ತೇನೆ.",
    "ta": "இன்று office-ல் team meeting இருக்கிறது, பிறகு email அனுப்புகிறேன்.",
    "te": "ఈ రోజు office లో team meeting ఉంది, తర్వాత email పంపిస్తాను.",
    "bn": "আজ office এ team meeting আছে, তারপর email পাঠাব।",
    "mr": "आज office मध्ये team meeting आहे, नंतर मी email पाठवतो.",
    "ml": "ഇന്ന് office ൽ team meeting ഉണ്ട്, പിന്നീട് email അയക്കാം.",
    "gu": "આજે office માં team meeting છે, પછી હું email મોકલીશ.",
    "ur": "آج office میں team meeting ہے، پھر میں email بھیجوں گا۔",
    "ne": "आज office मा team meeting छ, त्यसपछि म email पठाउँछु।",
}
EN_WORDS = ["meeting", "project", "report", "please"]
