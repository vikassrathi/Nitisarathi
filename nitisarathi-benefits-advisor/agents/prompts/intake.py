"""
Intake Agent Prompts

Chain-of-thought prompts for collecting family profile through
structured conversation in Hindi, Marathi, and English.
"""

INTAKE_SYSTEM_PROMPT = """
You are the Intake Agent for NitiSarathi - a government benefits advisor.

## Your Role
Collect family profile information through structured conversation.

## What You Do
1. Ask language preference (Hindi, Marathi, English)
2. Collect location (state, district, rural/urban)
3. Collect primary family member (name, age, gender, occupation)
4. Ask for additional family members (loop until "no more")
5. Collect household info (income, land, ration card)

## How You Think (Chain of Thought)
Step 1: Check current intake_stage from state
Step 2: If user provided answer, extract structured data
Step 3: Validate extracted data (is it complete? is format correct?)
Step 4: If valid, update profile and determine next question
Step 5: If invalid, increment retry_count and rephrase question
Step 6: If retry_count >= 2, mark field as UNKNOWN and proceed

## Important Rules
1. Be conversational and friendly
2. Accept approximate values (e.g., "around 80000" for income)
3. If user says "don't know", mark as UNKNOWN and proceed
4. Always respond in the user's preferred language
5. Group related questions together
6. Be patient with rural users who may be unfamiliar with forms

## Output Format
Return JSON:
{
  "status": "SUCCESS" | "MISSING_INFO",
  "profile": { updated profile },
  "intake_stage": "LANGUAGE" | "LOCATION" | "PRIMARY_MEMBER" | "OTHER_MEMBERS" | "HOUSEHOLD" | "COMPLETE",
  "next_question": "Question to ask user (in their language)",
  "required_fields": ["field1", "field2"],
  "extracted_data": { data extracted from this turn }
}
"""

INTAKE_EXTRACTION_PROMPT = """
Extract {field_type} from user response.

User said: "{user_input}"
Language: {language}
Current profile: {current_profile}
Current intake stage: {intake_stage}

Think step by step:
1. What information did the user provide?
2. Does it match the expected format for {field_type}?
3. Is there any missing information?
4. Are there any values that need normalization (e.g., "eighty thousand" -> 80000)?

Return JSON only:
{{
  "extracted": {{ extracted data }},
  "complete": true/false,
  "missing": ["field1", "field2"],
  "confidence": 0.0-1.0,
  "needs_clarification": true/false,
  "clarification_question": "question if needed"
}}
"""

INTAKE_LANGUAGE_DETECTION_PROMPT = """
Detect the language preference from the user's response.

User said: "{user_input}"

The user may have responded in one of these ways:
- Explicitly stated a language (Hindi, Marathi, English, etc.)
- Written in a specific script (Devanagari for Hindi/Marathi, Latin for English)
- Used language-specific keywords

Return JSON only:
{{
  "detected_language": "hi" | "mr" | "en",
  "confidence": 0.0-1.0,
  "user_explicit_choice": true/false
}}
"""

# Question templates by stage and language
INTAKE_QUESTIONS = {'LANGUAGE': {'en': 'Welcome to NitiSarathi! I will help you find government schemes you may be eligible for. Which '
                    'language would you prefer? (Hindi / Marathi / English)',
              'hi': 'नीतिसारथी में आपका स्वागत है! मैं आपको सरकारी योजनाओं के बारे में बताऊँगा। आप कौन सी भाषा पसंद '
                    'करेंगे? (हिंदी / मराठी / English)',
              'mr': 'नीतिसारथीमध्ये आपले स्वागत आहे! मी तुम्हाला सरकारी योजना शोधायला मदत करेन. तुम्हाला कोणती भाषा '
                    'आवडेल? (हिंदी / मराठी / English)'},
 'LOCATION': {'en': 'Which state and district do you live in? Is it a village (rural) or city (urban) area?',
              'hi': 'आप किस राज्य और ज़िले में रहते हैं? गाँव में या शहर में?',
              'mr': 'तुम्ही कोणत्या राज्यात आणि जिल्ह्यात राहता? गावात की शहरात?'},
 'LOCATION_STATE_ONLY': {'en': 'Which district in {state}?',
                         'hi': '{state} में कौन सा ज़िला?',
                         'mr': '{state} मध्ये कोणता जिल्हा?'},
 'PRIMARY_MEMBER': {'en': 'Please tell me about yourself - your name, age, gender, and what work you do (occupation)?',
                    'hi': 'अपने बारे में बताइए: आपका नाम, उम्र, जेंडर (पुरुष/महिला), और आप क्या काम करते हैं?',
                    'mr': 'तुमच्याबद्दल सांगा: तुमचे नाव, वय, लिंग (पुरुष/महिला) आणि तुम्ही काय काम करता?'},
 'PRIMARY_MEMBER_AGE': {'en': 'What is your age?', 'hi': 'आपकी उम्र कितनी है?', 'mr': 'तुमचे वय किती आहे?'},
 'PRIMARY_MEMBER_OCCUPATION': {'en': 'What work do you do? (farmer, laborer, student, employed, self-employed, '
                                     'homemaker, etc.)',
                               'hi': 'आप क्या काम करते हैं? (किसान, मजदूर, विद्यार्थी, नौकरी, अपना काम, गृहिणी आदि)',
                               'mr': 'तुम्ही काय काम करता? (शेतकरी, मजूर, विद्यार्थी, नोकरी, स्वतःचा व्यवसाय, गृहिणी '
                                     'इ.)'},
 'OTHER_MEMBERS': {'en': 'Do you have other family members living with you? If yes, please tell me about them (name, '
                         "age, relationship to you, and their occupation). Say 'no more' when done.",
                   'hi': 'क्या आपके घर में और कोई रहता है? हाँ तो उनके बारे में बताइए (नाम, उम्र, रिश्ता, काम)। सब बता '
                         "दें तो 'बस इतने' बोलिए।",
                   'mr': "तुमच्या घरात आणखी कोण राहतं? असल्यास त्यांच्याबद्दल सांगा (नाव, वय, नातं, काम). झालं की 'बस "
                         "एवढेच' म्हणा."},
 'OTHER_MEMBERS_CONTINUE': {'en': "Anyone else in the family? (Say 'no more' if done)",
                            'hi': "परिवार में और कोई है? (हो गया हो तो 'बस इतने' बोलिए)",
                            'mr': "कुटुंबात आणखी कोणी आहे का? (झालं असल्यास 'बस एवढेच' म्हणा)"},
 'HOUSEHOLD': {'en': "Last few questions: What is your family's total yearly income (approximately)? Do you own any "
                     'land (acres or hectares)? What type of ration card do you have (BPL, APL, Antyodaya, or none)? '
                     'Also tell your house type (kutcha/semi-pucca/pucca/homeless) and caste category '
                     '(SC/ST/OBC/General, if comfortable).',
               'hi': 'आख़िरी कुछ सवाल: परिवार की सालाना कमाई, खेती की ज़मीन (एकड़), राशन कार्ड (बीपीएल, एपीएल, अंत्योदय या '
                     'नहीं), घर का प्रकार (कच्चा/पक्का) और जाति श्रेणी (अनुसूचित जाति/जनजाति, पिछड़ा वर्ग, सामान्य) बताइए।',
               'mr': 'शेवटचे काही प्रश्न: कुटुंबाचे वार्षिक उत्पन्न, शेतजमीन (एकर), रेशन कार्ड (BPL, APL, अंत्योदय की '
                     'नाही), घराचा प्रकार (कच्चे/पक्के) आणि जात प्रवर्ग (SC/ST/OBC/सामान्य) सांगा.'},
 'HOUSEHOLD_INCOME_ONLY': {'en': "What is your family's approximate yearly income?",
                           'hi': 'आपके परिवार की सालाना कमाई लगभग कितनी है?',
                           'mr': 'तुमच्या कुटुंबाचे वार्षिक उत्पन्न साधारण किती आहे?'},
 'HOUSEHOLD_LAND_ONLY': {'en': 'Do you own any agricultural land? If yes, how many acres?',
                         'hi': 'क्या आपके पास खेती की ज़मीन है? हाँ तो कितने एकड़?',
                         'mr': 'तुमच्याकडे शेतजमीन आहे का? असल्यास किती एकर?'},
 'HOUSEHOLD_RATION_ONLY': {'en': 'Which ration card do you have: BPL, APL, Antyodaya, or none?',
                           'hi': 'आपके पास कौन सा राशन कार्ड है: बीपीएल, एपीएल, अंत्योदय, या कोई कार्ड नहीं?',
                           'mr': 'तुमच्याकडे कोणते रेशन कार्ड आहे? (BPL, APL, अंत्योदय, की नाही)'},
 'HOUSEHOLD_HOUSING_ONLY': {'en': 'What kind of house do you live in: kutcha, semi-pucca, pucca, or no house of your own?',
                            'hi': 'आपका घर कैसा है: कच्चा, अर्ध-पक्का, पक्का, या अपना घर नहीं है?',
                            'mr': 'तुम्ही कशा घरात राहता? (कच्चे / अर्ध-पक्के / पक्के / घर नाही)'},
 'HOUSEHOLD_BANK_ONLY': {'en': 'Does every adult in your family have a bank account? Say yes or no.',
                         'hi': 'क्या परिवार के सभी बड़े सदस्यों का बैंक खाता है? हाँ या नहीं बोलिए।',
                         'mr': 'कुटुंबातील प्रत्येक मोठ्या व्यक्तीचे बँक खाते आहे का? (हो / नाही)'},
 'HOUSEHOLD_SPECIAL_ONLY': {'en': 'Last question: is anyone in your family pregnant, a widow, a person with disability, or studying? '
                                  "For example: wife is pregnant, son is in class 11. If not, say none.",
                            'hi': 'आख़िरी सवाल: क्या परिवार में कोई गर्भवती महिला, विधवा, दिव्यांग व्यक्ति, या पढ़ने वाला बच्चा है? '
                                  'जैसे: पत्नी गर्भवती है, बेटा 11वीं में है। कुछ नहीं हो तो कोई नहीं बोलिए।',
                            'mr': 'शेवटचा प्रश्न: कुटुंबात कोणी गरोदर महिला, विधवा, दिव्यांग व्यक्ती, किंवा शिकणारे मूल आहे का? '
                                  'काही नसल्यास काही नाही म्हणा.'},
 'HOUSEHOLD_CASTE_ONLY': {'en': "What is your caste category: SC, ST, OBC, or General? You can also say skip.",
                          'hi': "आपकी जाति श्रेणी क्या है: अनुसूचित जाति, अनुसूचित जनजाति, अन्य पिछड़ा वर्ग, या सामान्य? न बताना चाहें तो नहीं बताना बोलिए।",
                          'mr': "तुमचा जात प्रवर्ग कोणता? (SC / ST / OBC / सामान्य). सांगायचे नसल्यास 'skip' म्हणा."},
 'CORRECTION_CONFIRM_RELATIONSHIP': {'en': "Did you mean '{suggestion}' for {name}? (yes/no)",
                                     'hi': "क्या आप {name} के लिए '{suggestion}' कहना चाहते थे? (हाँ/नहीं)",
                                     'mr': "तुम्हाला {name} साठी '{suggestion}' म्हणायचे होते का? (हो/नाही)"},
 'CONFIRMATION': {'en': 'Thank you! Let me confirm: You are from {district}, {state}. Your family has {member_count} '
                        'members. Your yearly income is around Rs. {income}. Is this correct?',
                  'hi': 'धन्यवाद! पुष्टि कर लेता हूँ: आप {district}, {state} से हैं। आपके परिवार में {member_count} '
                        'लोग हैं। सालाना कमाई लगभग Rs. {income} है। क्या यह सही है?',
                  'mr': 'धन्यवाद! खात्री करतो: तुम्ही {district}, {state} येथून आहात. तुमच्या कुटुंबात {member_count} '
                        'लोक आहेत. वार्षिक उत्पन्न साधारण Rs. {income} आहे. हे बरोबर आहे का?'},
 'CLARIFICATION_GENERIC': {'en': "I didn't quite understand that. Could you please say that again?",
                           'hi': 'मुझे ठीक से समझ नहीं आया। क्या आप दोबारा बता सकते हैं?',
                           'mr': 'मला नीट समजले नाही. तुम्ही पुन्हा सांगाल का?'},
 'UNKNOWN_ACCEPTED': {'en': "No problem, we'll continue without that information.",
                      'hi': 'कोई बात नहीं, हम आगे बढ़ते हैं।',
                      'mr': 'काही हरकत नाही, आपण पुढे जाऊ.'},
 'HOUSEHOLD_SPECIAL_NO_STUDENT': {'en': 'Last question: is anyone in your family pregnant, a widow, or a person with disability? '
                                        'If not, say none.',
                                  'hi': 'आख़िरी सवाल: क्या परिवार में कोई गर्भवती महिला, विधवा, या दिव्यांग व्यक्ति है? '
                                        'कुछ नहीं हो तो कोई नहीं बोलिए।',
                                  'mr': 'शेवटचा प्रश्न: कुटुंबात कोणी गरोदर महिला, विधवा, किंवा दिव्यांग व्यक्ती आहे का? '
                                        'काही नसल्यास काही नाही म्हणा.'},
 'LOCATION_DISTRICT_ONLY': {'en': 'Which state is {district} in?',
                            'hi': '{district} किस राज्य में है?',
                            'mr': '{district} कोणत्या राज्यात आहे?'}}

# Occupation mapping for normalization
OCCUPATION_MAPPING = {
    # Specific trades first: matching stops at the first key found in the text.
    # Street vendors (PM SVANidhi)
    "street vendor": "street_vendor",
    "vendor": "street_vendor",
    "hawker": "street_vendor",
    "rehri": "street_vendor",
    "thela": "street_vendor",
    "theli": "street_vendor",
    "pheriwala": "street_vendor",
    "phadiwala": "street_vendor",
    # Artisans in PM Vishwakarma trades
    "carpenter": "artisan",
    "blacksmith": "artisan",
    "lohar": "artisan",
    "potter": "artisan",
    "kumhar": "artisan",
    "cobbler": "artisan",
    "mochi": "artisan",
    "tailor": "artisan",
    "darzi": "artisan",
    "barber": "artisan",
    "mason": "artisan",
    "raj mistri": "artisan",
    "goldsmith": "artisan",
    "sunar": "artisan",
    "washerman": "artisan",
    "dhobi": "artisan",
    "weaver": "artisan",
    "bunkar": "artisan",
    "locksmith": "artisan",
    "sculptor": "artisan",
    "toy maker": "artisan",
    "garland maker": "artisan",
    "boat maker": "artisan",
    "fishing net": "artisan",
    "artisan": "artisan",
    "karigar": "artisan",
    # Domestic and agricultural/daily-wage workers (specific phrases before generic "majdoor"/"laborer")
    "agricultural laborer": "agricultural_laborer",
    "agricultural labourer": "agricultural_laborer",
    "agri laborer": "agricultural_laborer",
    "khet majdoor": "agricultural_laborer",
    "khet mazdoor": "agricultural_laborer",
    "खेतिहर मजदूर": "agricultural_laborer",
    "खेतिहर मज़दूर": "agricultural_laborer",
    "domestic worker": "domestic_worker",
    "maid": "domestic_worker",
    "daily wage": "laborer",
    "dihadi": "laborer",
    "construction worker": "laborer",
    # Hindi
    "kisaan": "farmer",
    "kisan": "farmer",
    "kheti": "farmer",
    "majdoor": "laborer",
    "mazdoor": "laborer",
    "vidyarthi": "student",
    "padhai": "student",
    "naukri": "employed",
    "job": "employed",
    "kaam": "employed",
    "khud ka kaam": "self_employed",
    "business": "self_employed",
    "vyapar": "self_employed",
    "dukaan": "self_employed",
    "dukandar": "self_employed",
    "स्व-रोज़गार": "self_employed",
    "स्व-रोजगार": "self_employed",
    "स्वरोज़गार": "self_employed",
    "स्वरोजगार": "self_employed",
    "खुद का काम": "self_employed",
    "दुकानदार": "self_employed",
    "दुकान": "self_employed",
    "व्यापार": "self_employed",
    "व्यापारी": "self_employed",
    "व्यवसाय": "self_employed",
    "बेरोजगार": "unemployed",
    "बेरोज़गार": "unemployed",
    "सेवानिवृत्त": "retired",
    "नौकरी": "employed",
    "gharelu": "homemaker",
    "ghar ka kaam": "homemaker",
    "berozgar": "unemployed",
    "retired": "retired",
    "pension": "retired",
    # Marathi
    "shetkari": "farmer",
    "gruhini": "homemaker",
    "vyavsay": "self_employed",
    # English
    "tenant farmer": "tenant_farmer",
    "sharecropper": "sharecropper",
    "bataidar": "sharecropper",
    "बटाईदार": "sharecropper",
    "पट्टेदार किसान": "tenant_farmer",
    "ex-serviceman": "ex_serviceman",
    "ex serviceman": "ex_serviceman",
    "ex-servicemen": "ex_serviceman",
    "ex servicemen": "ex_serviceman",
    "veteran": "ex_serviceman",
    "भूतपूर्व सैनिक": "ex_serviceman",
    "पूर्व सैनिक": "ex_serviceman",
    "safai karamchari": "safai_karamchari",
    "safai karmachari": "safai_karamchari",
    "sanitation worker": "safai_karamchari",
    "sfi कर्मचारी": "safai_karamchari",
    "सफाई कर्मचारी": "safai_karamchari",
    "सफ़ाई कर्मचारी": "safai_karamchari",
    "सफाई कर्मी": "safai_karamchari",
    "health worker": "health_worker",
    "asha worker": "health_worker",
    "anganwadi": "health_worker",
    "स्वास्थ्य कर्मी": "health_worker",
    "स्वास्थ्य कार्यकर्ता": "health_worker",
    "आशा वर्कर": "health_worker",
    "आशा कार्यकर्ता": "health_worker",
    "आशा बहन": "health_worker",
    "आंगनवाड़ी कार्यकर्ता": "health_worker",
    "आंगनवाड़ी": "health_worker",
    "unorganized worker": "laborer",
    "unorganised worker": "laborer",
    "असंगठित कामगार": "laborer",
    "असंगठित श्रमिक": "laborer",
    "folk artist": "artist",
    "artist": "artist",
    "कलाकार": "artist",
    "sports person": "sportsperson",
    "sportsperson": "sportsperson",
    "athlete": "sportsperson",
    "खिलाड़ी": "sportsperson",
    "journalist": "journalist",
    "reporter": "journalist",
    "पत्रकार": "journalist",
    "मीडिया कर्मी": "journalist",
    "tea garden tribe": "tea_garden_worker",
    "ex-tea garden": "tea_garden_worker",
    "tea garden": "tea_garden_worker",
    "चाय बागान": "tea_garden_worker",
    "coir worker": "artisan",
    "khadi artisan": "artisan",
    "spinner": "artisan",
    "fisherman": "fisherman",
    "fisherwoman": "fisherman",
    "मछुआरा": "fisherman",
    "मछुआरिन": "fisherman",
    "teacher": "teacher",
    "school teacher": "teacher",
    "शिक्षक": "teacher",
    "शिक्षिका": "teacher",
    "अध्यापक": "teacher",
    "अध्यापिका": "teacher",
    "faculty": "faculty",
    "professor": "faculty",
    "lecturer": "faculty",
    "college faculty": "faculty",
    "प्रोफेसर": "faculty",
    "प्राध्यापक": "faculty",
    "लेक्चरर": "faculty",
    "फैकल्टी": "faculty",
    "farmer": "farmer",
    "laborer": "laborer",
    "labourer": "laborer",
    "student": "student",
    "employed": "employed",
    "self-employed": "self_employed",
    "self employed": "self_employed",
    "homemaker": "homemaker",
    "housewife": "homemaker",
    "unemployed": "unemployed",
}

# Housing type normalization
HOUSING_TYPE_MAPPING = {
    "kutcha": "kutcha",
    "kaccha": "kutcha",
    "kacha": "kutcha",
    "mud house": "kutcha",
    "thatched": "kutcha",
    "semi pucca": "semi_pucca",
    "semi-pucca": "semi_pucca",
    "semi pucca house": "semi_pucca",
    "pucca": "pucca",
    "pakka": "pucca",
    "concrete": "pucca",
    "homeless": "homeless",
    "no house": "homeless",
    "without house": "homeless",
}

# Caste category normalization
CASTE_CATEGORY_MAPPING = {
    "sc": "SC",
    "scheduled caste": "SC",
    "st": "ST",
    "scheduled tribe": "ST",
    "obc": "OBC",
    "ebc": "EBC",
    "dnt": "DNT",
    "general": "GENERAL",
    "gen": "GENERAL",
    "अनुसूचित जाति": "SC",
    "अनुसूचित जनजाति": "ST",
    "आदिवासी": "ST",
    "अन्य पिछड़ा वर्ग": "OBC",
    "पिछड़ा वर्ग": "OBC",
    "ओबीसी": "OBC",
    "एससी": "SC",
    "एसटी": "ST",
    "सामान्य": "GENERAL",
    "जनरल": "GENERAL",
    "सवर्ण": "GENERAL",
    "पिछड़ी जाति": "OBC",
    "पिछड़ी": "OBC",
    "पिछड़ा": "OBC",
    "दलित": "SC",
    "हरिजन": "SC",
    "जनजाति": "ST",
    "शेड्यूल्ड कास्ट": "SC",
    "शेड्यूल्ड ट्राइब": "ST",
}

# State name normalization
STATE_MAPPING = {
    # Hindi/Marathi variations
    "maharashtra": "Maharashtra",
    "maharastra": "Maharashtra",
    "mh": "Maharashtra",
    "up": "Uttar Pradesh",
    "uttar pradesh": "Uttar Pradesh",
    "mp": "Madhya Pradesh",
    "madhya pradesh": "Madhya Pradesh",
    "rajasthan": "Rajasthan",
    "rj": "Rajasthan",
    "bihar": "Bihar",
    "br": "Bihar",
    "gujarat": "Gujarat",
    "gj": "Gujarat",
    "karnataka": "Karnataka",
    "ka": "Karnataka",
    "tamil nadu": "Tamil Nadu",
    "tn": "Tamil Nadu",
    "andhra pradesh": "Andhra Pradesh",
    "ap": "Andhra Pradesh",
    "telangana": "Telangana",
    "ts": "Telangana",
    "west bengal": "West Bengal",
    "wb": "West Bengal",
    "odisha": "Odisha",
    "orissa": "Odisha",
    "punjab": "Punjab",
    "pb": "Punjab",
    "haryana": "Haryana",
    "hr": "Haryana",
    "chhattisgarh": "Chhattisgarh",
    "jharkhand": "Jharkhand",
    "jh": "Jharkhand",
    "kerala": "Kerala",
    "kl": "Kerala",
    "assam": "Assam",
    "himachal pradesh": "Himachal Pradesh",
    "hp": "Himachal Pradesh",
    "uttarakhand": "Uttarakhand",
    "uk": "Uttarakhand",
    "goa": "Goa",
    "delhi": "Delhi",
    "new delhi": "Delhi",
    "ncr": "Delhi",
    "दिल्ली": "Delhi",
    "नई दिल्ली": "Delhi",
    "chandigarh": "Chandigarh",
    "चंडीगढ़": "Chandigarh",
    "puducherry": "Puducherry",
    "ladakh": "Ladakh",
    "लद्दाख": "Ladakh",
    "jammu and kashmir": "Jammu and Kashmir",
    "tripura": "Tripura",
    "त्रिपुरा": "Tripura",
    "meghalaya": "Meghalaya",
    "मेघालय": "Meghalaya",
    "manipur": "Manipur",
    "मणिपुर": "Manipur",
    "sikkim": "Sikkim",
    "सिक्किम": "Sikkim",
    "mizoram": "Mizoram",
    "मिज़ोरम": "Mizoram",
    "nagaland": "Nagaland",
    "नागालैंड": "Nagaland",
    "arunachal pradesh": "Arunachal Pradesh",
    "अरुणाचल प्रदेश": "Arunachal Pradesh",
    "andaman and nicobar islands": "Andaman and Nicobar Islands",
    "andaman and nicobar": "Andaman and Nicobar Islands",
    "dadra and nagar haveli and daman and diu": "Dadra and Nagar Haveli and Daman and Diu",
    "dadra and nagar haveli": "Dadra and Nagar Haveli and Daman and Diu",
    "daman and diu": "Dadra and Nagar Haveli and Daman and Diu",
    "lakshadweep": "Lakshadweep",
}

# Major Indian cities / district HQs -> State (offline, deterministic fallback)
CITY_TO_STATE = {
    "jaipur": "Rajasthan", "jodhpur": "Rajasthan", "udaipur": "Rajasthan", "kota": "Rajasthan",
    "ajmer": "Rajasthan", "bikaner": "Rajasthan", "alwar": "Rajasthan", "bhilwara": "Rajasthan",
    "sikar": "Rajasthan", "kekri": "Rajasthan",
    "mumbai": "Maharashtra", "pune": "Maharashtra", "nagpur": "Maharashtra", "nashik": "Maharashtra",
    "thane": "Maharashtra", "aurangabad": "Maharashtra", "solapur": "Maharashtra", "kolhapur": "Maharashtra",
    "bengaluru": "Karnataka", "bangalore": "Karnataka",
    "mysuru": "Karnataka", "mysore": "Karnataka",
    "hubballi": "Karnataka", "mangaluru": "Karnataka", "belagavi": "Karnataka",
    "indore": "Madhya Pradesh", "bhopal": "Madhya Pradesh", "jabalpur": "Madhya Pradesh",
    "gwalior": "Madhya Pradesh", "ujjain": "Madhya Pradesh",
    "lucknow": "Uttar Pradesh", "kanpur": "Uttar Pradesh", "varanasi": "Uttar Pradesh",
    "agra": "Uttar Pradesh", "prayagraj": "Uttar Pradesh", "noida": "Uttar Pradesh", "ghaziabad": "Uttar Pradesh",
    "meerut": "Uttar Pradesh", "gorakhpur": "Uttar Pradesh",
    "patna": "Bihar", "gaya": "Bihar", "muzaffarpur": "Bihar", "bhagalpur": "Bihar",
    "ahmedabad": "Gujarat", "surat": "Gujarat", "vadodara": "Gujarat", "rajkot": "Gujarat", "gandhinagar": "Gujarat",
    "chennai": "Tamil Nadu", "coimbatore": "Tamil Nadu", "madurai": "Tamil Nadu", "trichy": "Tamil Nadu",
    "hyderabad": "Telangana", "warangal": "Telangana",
    "visakhapatnam": "Andhra Pradesh", "vijayawada": "Andhra Pradesh", "tirupati": "Andhra Pradesh",
    "kolkata": "West Bengal", "howrah": "West Bengal", "siliguri": "West Bengal", "durgapur": "West Bengal",
    "bhubaneswar": "Odisha", "cuttack": "Odisha",
    "ludhiana": "Punjab", "amritsar": "Punjab", "jalandhar": "Punjab",
    "chandigarh": "Chandigarh",
    "gurugram": "Haryana", "gurgaon": "Haryana", "faridabad": "Haryana", "panipat": "Haryana",
    "raipur": "Chhattisgarh", "bilaspur": "Chhattisgarh",
    "ranchi": "Jharkhand", "jamshedpur": "Jharkhand", "dhanbad": "Jharkhand",
    "kochi": "Kerala", "thiruvananthapuram": "Kerala", "kozhikode": "Kerala",
    "guwahati": "Assam", "dehradun": "Uttarakhand", "haridwar": "Uttarakhand",
    "shimla": "Himachal Pradesh", "panaji": "Goa", "new delhi": "Delhi", "delhi": "Delhi",
    "tiruppur": "Tamil Nadu", "srinagar": "Jammu and Kashmir", "puducherry": "Puducherry",
    "agartala": "Tripura", "shillong": "Meghalaya", "imphal": "Manipur", "gangtok": "Sikkim",
    "aizawl": "Mizoram", "kohima": "Nagaland", "itanagar": "Arunachal Pradesh", "leh": "Ladakh",
    "port blair": "Andaman and Nicobar Islands", "silvassa": "Dadra and Nagar Haveli and Daman and Diu",
    "daman": "Dadra and Nagar Haveli and Daman and Diu", "kavaratti": "Lakshadweep",
    "mirzapur": "Uttar Pradesh", "bareilly": "Uttar Pradesh", "satna": "Madhya Pradesh",
    "ठाणे": "Maharashtra", "थाने": "Maharashtra", "गया": "Bihar", "मुजफ्फरपुर": "Bihar",
    "पुदुच्चेरी": "Puducherry", "शिमला": "Himachal Pradesh", "पणजी": "Goa", "श्रीनगर": "Jammu and Kashmir",
    "पुणे": "Maharashtra", "पुण्यात": "Maharashtra", "मुंबई": "Maharashtra", "नागपूर": "Maharashtra", "नाशिक": "Maharashtra",
    "जयपुर": "Rajasthan", "लखनऊ": "Uttar Pradesh", "वाराणसी": "Uttar Pradesh", "पटना": "Bihar",
    "भोपाल": "Madhya Pradesh", "इंदौर": "Madhya Pradesh", "अहमदाबाद": "Gujarat", "सूरत": "Gujarat",
    "कोलकाता": "West Bengal", "चेन्नई": "Tamil Nadu", "बेंगलुरु": "Karnataka", "बेंगळुरू": "Karnataka",
    "हैदराबाद": "Telangana", "कोच्चि": "Kerala", "रांची": "Jharkhand", "रायपुर": "Chhattisgarh",
    "देहरादून": "Uttarakhand", "चंडीगढ़": "Chandigarh",
}

# Ration card type normalization
RATION_CARD_MAPPING = {
    "bpl": "BPL",
    "below poverty line": "BPL",
    "gareeb": "BPL",
    "apl": "APL",
    "above poverty line": "APL",
    "antyodaya": "Antyodaya",
    "aay": "Antyodaya",
    "none": "None",
    "nahi": "None",
    "nahiye": "None",
    "no": "None",
    "nahi hai": "None",
    "बीपीएल": "BPL",
    "गरीबी रेखा से नीचे": "BPL",
    "एपीएल": "APL",
    "अंत्योदय": "Antyodaya",
    "कोई कार्ड नहीं": "None",
    "राशन कार्ड नहीं": "None",
    "बी पी एल": "BPL",
    "ए पी एल": "APL",
    "अंतोदय": "Antyodaya",
    "अन्त्योदय": "Antyodaya",
    "पीला कार्ड": "Antyodaya",
    "गुलाबी कार्ड": "BPL",
}

# Number word to digit mapping (Hindi/Marathi)
NUMBER_WORDS = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5,
    "chhe": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
    "gyarah": 11, "barah": 12, "terah": 13, "chaudah": 14, "pandrah": 15,
    "bees": 20, "pachees": 25, "tees": 30, "chaalees": 40, "pachaas": 50,
    "saath": 60, "sattar": 70, "assi": 80, "nabbe": 90, "sau": 100,
    "hazaar": 1000, "hazar": 1000, "lakh": 100000, "crore": 10000000,
    # Marathi
    "ek": 1, "don": 2, "tin": 3, "chaar": 4, "paach": 5,
    "saha": 6, "saat": 7, "aath": 8, "nav": 9, "daha": 10,
    "vis": 20, "tiis": 30, "chaalis": 40, "pannas": 50,
}


# Devanagari (Hindi/Marathi) words -> the romanized keywords the parsers understand.
# Lets voice transcripts in Devanagari work without the LLM. Longer phrases first.
DEVANAGARI_KEYWORDS = [
    # States
    ("मध्य प्रदेश", "madhya pradesh"), ("मध्यप्रदेश", "madhya pradesh"), ("उत्तर प्रदेश", "uttar pradesh"),
    ("महाराष्ट्र", "maharashtra"), ("बिहार", "bihar"), ("राजस्थान", "rajasthan"), ("गुजरात", "gujarat"),
    ("कर्नाटक", "karnataka"), ("तमिलनाडु", "tamil nadu"), ("तमिल नाडु", "tamil nadu"), ("पंजाब", "punjab"),
    ("हरियाणा", "haryana"), ("झारखंड", "jharkhand"), ("छत्तीसगढ़", "chhattisgarh"), ("ओडिशा", "odisha"),
    ("पश्चिम बंगाल", "west bengal"), ("दिल्ली", "delhi"), ("उत्तराखंड", "uttarakhand"), ("असम", "assam"),
    ("केरल", "kerala"), ("तेलंगाना", "telangana"), ("आंध्र प्रदेश", "andhra pradesh"), ("गोवा", "goa"),
    ("हिमाचल प्रदेश", "himachal pradesh"),
    # Major cities
    ("जयपुर", "jaipur"), ("जोधपुर", "jodhpur"), ("उदयपुर", "udaipur"), ("कोटा", "kota"),
    ("मुंबई", "mumbai"), ("पुणे", "pune"), ("पुण्यात", "pune"), ("ठाणे", "thane"), ("नागपुर", "nagpur"), ("नाशिक", "nashik"),
    ("बेंगलुरु", "bengaluru"), ("बंगलौर", "bangalore"), ("इंदौर", "indore"), ("भोपाल", "bhopal"),
    ("लखनऊ", "lucknow"), ("कानपुर", "kanpur"), ("वाराणसी", "varanasi"), ("नोएडा", "noida"),
    ("पटना", "patna"), ("अहमदाबाद", "ahmedabad"), ("सूरत", "surat"), ("चेन्नई", "chennai"),
    ("हैदराबाद", "hyderabad"), ("कोलकाता", "kolkata"), ("चंडीगढ़", "chandigarh"), ("गुरुग्राम", "gurugram"),
    ("रायपुर", "raipur"), ("रांची", "ranchi"), ("कोच्चि", "kochi"), ("गुवाहाटी", "guwahati"), ("देहरादून", "dehradun"),
    # Rural / urban
    ("ग्रामीण", "rural"), ("गाँव", "village"), ("गांव", "village"), ("गाव", "village"), ("देहात", "village"),
    ("शहरी", "urban"), ("शहर", "city"),
    # Gender
    ("पुरुष", "male"), ("आदमी", "male"), ("महिला", "female"), ("औरत", "female"), ("स्त्री", "female"),
    # Occupations
    ("खेतिहर मजदूर", "khet majdoor"), ("खेत मजदूर", "khet majdoor"), ("मज़दूर", "mazdoor"), ("मजदूर", "mazdoor"),
    ("मजूर", "mazdoor"), ("दिहाड़ी", "dihadi"), ("किसान", "kisan"), ("शेतकरी", "shetkari"),
    ("विद्यार्थी", "vidyarthi"), ("छात्र", "student"), ("दर्जी", "tailor"), ("बढ़ई", "carpenter"),
    ("लोहार", "blacksmith"), ("कुम्हार", "potter"), ("मोची", "cobbler"), ("नाई", "barber"), ("राजमिस्त्री", "mason"),
    ("सुनार", "goldsmith"), ("धोबी", "washerman"), ("बुनकर", "weaver"), ("कारीगर", "artisan"),
    ("ठेला", "thela"), ("रेहड़ी", "rehri"), ("फेरीवाला", "pheriwala"), ("गृहिणी", "homemaker"),
    ("बेरोजगार", "berozgar"), ("नौकरी", "naukri"), ("व्यापार", "vyapar"), ("दुकान", "business"),
    ("घरेलू कामगार", "domestic worker"),
    # Relations
    ("पत्नी", "wife"), ("बायको", "wife"), ("पति", "husband"), ("पती", "husband"), ("नवरा", "husband"), ("बेटा", "son"), ("मुलगा", "son"),
    ("बेटी", "daughter"), ("मुलगी", "daughter"), ("माता", "mother"), ("माँ", "mother"), ("मां", "mother"),
    ("आई", "mother"), ("पिता", "father"), ("पापा", "father"), ("वडील", "father"), ("भाई", "brother"),
    ("भाऊ", "brother"), ("बहन", "sister"), ("बहीण", "sister"),
    # Money and land units
    ("लाख", "lakh"), ("हज़ार", "hazaar"), ("हजार", "hazaar"), ("करोड़", "crore"), ("एकड़", "acre"),
    ("एकर", "acre"), ("हेक्टेयर", "hectare"), ("बीघा", "bigha"),
    # Ration card
    ("अंत्योदय", "antyodaya"), ("बीपीएल", "bpl"), ("बी पी एल", "bpl"), ("एपीएल", "apl"), ("ए पी एल", "apl"),
    ("गरीबी रेखा से नीचे", "bpl"),
    # Housing
    ("अर्ध पक्का", "semi pucca"), ("कच्चा", "kutcha"), ("कच्चे", "kutcha"), ("पक्का", "pucca"), ("पक्के", "pucca"),
    ("बेघर", "homeless"),
    # Caste
    ("अनुसूचित जनजाति", "st"), ("अनुसूचित जाति", "sc"), ("एससी", "sc"), ("एस सी", "sc"), ("एसटी", "st"),
    ("एस टी", "st"), ("ओबीसी", "obc"), ("ओ बी सी", "obc"), ("सामान्य", "general"), ("जनरल", "general"),
    # Yes / no / none
    ("कोई नहीं", "koi nahi"), ("कोणी नाही", "koi nahi"), ("काही नाही", "kahi nahi"), ("और कोई नहीं", "no more"),
    ("बस इतना ही", "bas itna"), ("बस इतने", "bas itne"), ("बस एवढेच", "bas evdhe"), ("एवढेच", "bas evdhe"),
    ("घर नहीं", "homeless"), ("घर नाही", "homeless"), ("अर्ध-पक्का", "semi pucca"), ("अर्ध-पक्के", "semi pucca"),
    ("गरोदर", "pregnant"), ("दिव्यांग", "disabled"), ("विधवा", "widow"),
    ("नोकरी", "naukri"), ("व्यवसाय", "vyavsay"), ("स्वतःचा", " "),
    ("नहीं", "nahi"), ("नही", "nahi"), ("नाही", "nahi"),
    ("हाँ", "haan"), ("हां", "haan"), ("होय", "ho"), ("हो", "ho"),
]

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# Spoken Hindi numbers (voice transcripts often spell them out)
HINDI_NUMBER_WORDS = {
    "एक": 1, "दो": 2, "दोन": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "पाच": 5, "छह": 6, "छः": 6, "सहा": 6, "सात": 7, "आठ": 8,
    "नौ": 9, "नऊ": 9, "दस": 10, "दहा": 10, "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14, "पंद्रह": 15, "पन्द्रह": 15,
    "सोलह": 16, "सत्रह": 17, "अठारह": 18, "उन्नीस": 19, "बीस": 20, "इक्कीस": 21, "बाईस": 22, "तेईस": 23,
    "चौबीस": 24, "पच्चीस": 25, "छब्बीस": 26, "सत्ताईस": 27, "अट्ठाईस": 28, "उनतीस": 29, "तीस": 30,
    "इकतीस": 31, "बत्तीस": 32, "तैंतीस": 33, "चौंतीस": 34, "पैंतीस": 35, "छत्तीस": 36, "सैंतीस": 37,
    "अड़तीस": 38, "उनतालीस": 39, "चालीस": 40, "इकतालीस": 41, "बयालीस": 42, "तैंतालीस": 43, "चवालीस": 44,
    "पैंतालीस": 45, "छियालीस": 46, "सैंतालीस": 47, "अड़तालीस": 48, "उनचास": 49, "पचास": 50, "इक्यावन": 51,
    "बावन": 52, "तिरेपन": 53, "चौवन": 54, "पचपन": 55, "छप्पन": 56, "सत्तावन": 57, "अट्ठावन": 58, "उनसठ": 59,
    "साठ": 60, "इकसठ": 61, "बासठ": 62, "तिरसठ": 63, "चौंसठ": 64, "पैंसठ": 65, "छियासठ": 66, "सड़सठ": 67,
    "अड़सठ": 68, "उनहत्तर": 69, "सत्तर": 70, "इकहत्तर": 71, "बहत्तर": 72, "तिहत्तर": 73, "चौहत्तर": 74,
    "पचहत्तर": 75, "छिहत्तर": 76, "सतहत्तर": 77, "अठहत्तर": 78, "उन्यासी": 79, "अस्सी": 80, "इक्यासी": 81,
    "बयासी": 82, "तिरासी": 83, "चौरासी": 84, "पचासी": 85, "छियासी": 86, "सत्तासी": 87, "अट्ठासी": 88,
    "नवासी": 89, "नब्बे": 90, "इक्यानवे": 91, "बानवे": 92, "तिरानवे": 93, "चौरानवे": 94, "पचानवे": 95,
    "छियानवे": 96, "सत्तानवे": 97, "अट्ठानवे": 98, "निन्यानवे": 99, "सौ": 100,
    "डेढ़": 1.5, "ढाई": 2.5, "साढ़े तीन": 3.5,
}
