/**
 * Demo families for "Watch a demo". Each plays through the real pipeline.
 *
 * `spoken`: natural sentences as people actually speak (needs the Foundry understanding layer).
 * `answers`: short one-field answers that the keyless rule parser understands.
 */
export const sampleFamilies = [
  {
    id: 'farmer-family',
    emoji: '🌾',
    title: { en: 'Farmer family, Bihar', hi: 'किसान परिवार, बिहार' },
    subtitle: { en: 'Pregnant wife, son in class 11, widowed mother', hi: 'गर्भवती पत्नी, 11वीं में बेटा, विधवा माँ' },
    spoken: {
      hi: [
        'मैं बिहार के पटना ज़िले के एक गाँव में रहता हूँ',
        'मेरा नाम सुरेश है, बत्तीस साल का हूँ, खेती करता हूँ',
        'पत्नी सुनीता अट्ठाईस साल की है, घर संभालती है। बेटा राहुल सत्रह साल का है, ग्यारहवीं में पढ़ता है। और मेरी माँ कमला पैंसठ साल की हैं, वो विधवा हैं',
        'बस इतने ही लोग हैं',
        'कमाई करीब डेढ़ लाख सालाना है, दो एकड़ ज़मीन है',
        'बीपीएल कार्ड है और कच्चा घर है',
        'हम एससी हैं, सबके बैंक खाते हैं',
        'हाँ, पत्नी गर्भवती है'
      ],
      en: [
        'We live in a village in Patna district, Bihar',
        "I'm Suresh, thirty two years old, I'm a farmer",
        'My wife Sunita is 28 and looks after the home. Our son Rahul is 17, in class 11. And my mother Kamla is 65, she is a widow',
        "That's everyone",
        'About one and a half lakh a year, and we have two acres of land',
        'We have a BPL card and a kutcha house',
        'We are SC, and everyone has a bank account',
        'Yes, my wife is pregnant'
      ]
    },
    answers: [
      'Bihar, Patna, rural', 'Suresh 32 male farmer', 'Sunita 28 wife homemaker', 'Rahul 17 son student',
      'Kamla 65 mother', 'no more', '1.5 lakh', '2 acres', 'BPL', 'kutcha', 'SC', 'yes',
      'wife is pregnant, son is in class 11, mother is a widow'
    ]
  },
  {
    id: 'street-vendor',
    emoji: '🛒',
    title: { en: 'Street vendor, Lucknow', hi: 'रेहड़ी वाला, लखनऊ' },
    subtitle: { en: 'City worker without a bank account', hi: 'शहर में मज़दूर, बैंक खाता नहीं' },
    spoken: {
      hi: [
        'उत्तर प्रदेश, लखनऊ शहर',
        'मैं राजू हूँ, तीस साल, सब्ज़ी का ठेला लगाता हूँ',
        'अकेला रहता हूँ',
        'महीने के दस हज़ार कमा लेता हूँ, ज़मीन नहीं है',
        'एपीएल कार्ड है, अर्ध-पक्का घर',
        'ओबीसी, और मेरा बैंक खाता नहीं है',
        'कोई नहीं'
      ],
      en: [
        'Lucknow city, Uttar Pradesh',
        "I'm Raju, thirty, I run a vegetable cart",
        'I live alone',
        'I earn about ten thousand a month, no land',
        'APL card, semi-pucca house',
        "OBC, and I don't have a bank account",
        'None of these'
      ]
    },
    answers: ['Uttar Pradesh, Lucknow, urban', 'Raju 30 male street vendor', 'no', '1.2 lakh', 'no', 'APL',
      'semi-pucca', 'OBC', 'no', 'none']
  },
  {
    id: 'tailor',
    emoji: '🧵',
    title: { en: 'Woman tailor, Rajasthan', hi: 'दर्ज़ी महिला, राजस्थान' },
    subtitle: { en: 'Artisan in a poor rural household', hi: 'गाँव की गरीब कारीगर' },
    spoken: {
      hi: [
        'राजस्थान, जयपुर ज़िला, गाँव',
        'मेरा नाम मीना है, पैंतीस साल, सिलाई का काम करती हूँ',
        'और कोई नहीं',
        'साल के नब्बे हज़ार, ज़मीन नहीं',
        'अंत्योदय कार्ड, कच्चा घर',
        'एससी, बैंक खाता है',
        'कोई नहीं'
      ],
      en: [
        'Jaipur district in Rajasthan, a village',
        "I'm Meena, 35, I'm a tailor",
        "No one else, it's just me",
        'Ninety thousand a year, no land',
        'Antyodaya card, kutcha house',
        'SC, I have a bank account',
        'None'
      ]
    },
    answers: ['Rajasthan, Jaipur, rural', 'Meena 35 female tailor', 'no', '90000', 'no', 'Antyodaya', 'kutcha',
      'SC', 'yes', 'none']
  },
  {
    id: 'energy-startup',
    track: 'startup',
    emoji: '⚡',
    title: { en: 'Energy Startup, Jaipur', hi: 'ऊर्जा स्टार्टअप, जयपुर' },
    subtitle: { en: 'Solar & electricity Pvt Ltd, DPIIT + Udyam, ₹12L turnover', hi: 'सोलर व बिजली प्राइवेट लिमिटेड, ₹12 लाख टर्नओवर' },
    spoken: {
      hi: [
        'मैं सोलर और बिजली का स्टार्टअप शुरू कर रहा हूँ, जयपुर राजस्थान में, प्राइवेट लिमिटेड कंपनी है, डीपीआईआईटी और उद्यम दोनों हैं, 1 साल पुराना, 12 लाख टर्नओवर',
        'मेरा नाम रोहित, उम्र 38, पुरुष, सामान्य'
      ],
      en: [
        'I am starting a solar and electricity startup in Jaipur, Rajasthan, Pvt Ltd company, DPIIT and Udyam registered, 1 year old, 12 lakh turnover',
        'My name is Rohit, age 38, male, general'
      ]
    },
    answers: [
      'I am starting a solar and electricity startup in Jaipur Rajasthan, Pvt Ltd company, DPIIT and Udyam registered, 1 year old, 12 lakh turnover',
      'Rohit, age 38, male, general'
    ]
  },
  {
    id: 'ai-startup-idea',
    track: 'startup',
    emoji: '🤖',
    title: { en: 'AI Startup (Idea stage)', hi: 'AI स्टार्टअप (आइडिया स्टेज)' },
    subtitle: { en: 'Pre-revenue AI/DeepTech founder in Pune', hi: 'पुणे में नया AI स्टार्टअप आइडिया' },
    spoken: {
      hi: [
        'मैं एआई और सॉफ्टवेयर का स्टार्टअप शुरू करने की सोच रहा हूँ, पुणे महाराष्ट्र में, अभी सिर्फ आइडिया स्टेज है, 0 कमाई',
        'उम्र 29, महिला, सामान्य'
      ],
      en: [
        'I am planning an AI software startup in Pune Maharashtra, idea stage, zero revenue',
        'Age 29, female, general'
      ]
    },
    answers: [
      'AI software startup in Pune Maharashtra, idea stage, zero revenue',
      'Age 29, female, general'
    ]
  },
  {
    id: 'senior-kerala',
    emoji: '👴',
    title: { en: 'Senior couple (72+), Kerala', hi: 'वरिष्ठ नागरिक दंपति (72+), केरल' },
    subtitle: { en: 'Retired 72M & 68F, ₹2.5L income, pension & 70+ health cover', hi: '72 वर्ष रिटायर्ड, ₹2.5 लाख आय, 70+ आयुष्मान व बचत' },
    spoken: {
      hi: [
        'केरल, कोच्चि शहर',
        'मेरा नाम गोपालन है, 72 साल, पुरुष, सेवानिवृत्त हूँ',
        'पत्नी लक्ष्मी 68 साल की हैं, गृहिणी हैं, बस इतने ही लोग हैं',
        'साल के ढाई लाख रुपये, अपनी जमीन नहीं, पक्का घर, कोई राशन कार्ड नहीं, सामान्य वर्ग, बैंक खाता है',
        'कोई नहीं'
      ],
      en: [
        'Kochi city, Kerala',
        'My name is Gopalan, age 72, male, retired',
        'My wife Lakshmi is 68, homemaker, no one else',
        'Two lakh fifty thousand rupees yearly, no farmland, pucca house, no ration card, General, everyone has bank account',
        'None'
      ]
    },
    answers: ['Kerala, Ernakulam, urban', 'Gopalan 72 male retired', 'Lakshmi 68 wife homemaker', 'no more', '250000', '0', 'None', 'pucca', 'GENERAL', 'yes', 'none']
  },
  {
    id: 'girl-student-tn',
    emoji: '🎓',
    title: { en: 'SC College Student, TN', hi: 'SC कॉलेज छात्रा, तमिलनाडु' },
    subtitle: { en: '19yo female graduate student, rural ₹2L income', hi: '19 वर्षीय छात्रा, ग्रामीण ₹2 लाख आय' },
    spoken: {
      hi: [
        'तमिलनाडु, मदुरै जिला, गांव',
        'मेरा नाम प्रिया है, 19 साल, महिला, कॉलेज में पढ़ती हूँ',
        'पिता मुथु 48 साल किसान हैं, माता शांति 44 साल गृहिणी हैं, बस इतने',
        'दो लाख सालाना आय, 1 एकड़ जमीन, बीपीएल कार्ड, पक्का घर, अनुसूचित जाति (SC), बैंक खाता है',
        'कोई नहीं'
      ],
      en: [
        'Madurai district, Tamil Nadu, rural village',
        'My name is Priya, 19, female, graduate college student',
        'Father Muthu 48 farmer, mother Shanthi 44 homemaker, no more',
        'Two lakh annual income, 1 acre land, BPL ration card, pucca house, SC category, bank accounts yes',
        'None'
      ]
    },
    answers: ['Tamil Nadu, Madurai, rural', 'Priya 19 female student', 'Muthu 48 father farmer', 'Shanthi 44 mother homemaker', 'no more', '200000', '1 acre', 'BPL', 'pucca', 'SC', 'yes', 'none']
  },
  {
    id: 'maternity-mp',
    emoji: '🤱',
    title: { en: 'Expecting Mother, MP', hi: 'गर्भवती महिला परिवार, मध्य प्रदेश' },
    subtitle: { en: 'Rural kutcha house, ₹1.1L income, expecting first child', hi: 'ग्रामीण कच्चा घर, ₹1.1 लाख आय, पहला शिशु' },
    spoken: {
      hi: [
        'मध्य प्रदेश, सीहोर जिला, गांव',
        'मैं कविता हूं, उम्र 24, महिला, गृहिणी',
        'पति मोहन 27 साल मजदूर हैं, और कोई नहीं',
        'साल की कमाई 1 लाख 10 हजार, जमीन नहीं, बीपीएल कार्ड, कच्चा घर, ओबीसी, बैंक खाता है',
        'मैं गर्भवती हूँ'
      ],
      en: [
        'Sehore district, Madhya Pradesh, village',
        'My name is Kavita, 24, female, homemaker',
        'Husband Mohan is 27, daily wage laborer, no one else',
        'Annual income 1 lakh 10 thousand, no land, BPL card, kutcha house, OBC, bank account yes',
        'I am pregnant'
      ]
    },
    answers: ['Madhya Pradesh, Sehore, rural', 'Kavita 24 female homemaker', 'Mohan 27 husband laborer', 'no more', '110000', '0', 'BPL', 'kutcha', 'OBC', 'yes', 'pregnant']
  },
  {
    id: 'urban-salaried-gj',
    emoji: '🏠',
    title: { en: 'Salaried Urban Family (₹12L)', hi: 'शहरी नौकरीपेशा परिवार (₹12 लाख)' },
    subtitle: { en: 'Ahmedabad family, Solar Rooftop + EV + NPS/PPF', hi: 'अहमदाबाद शहर: सोलर रूफटॉप, EV और बचत' },
    spoken: {
      hi: [
        'गुजरात, अहमदाबाद शहर',
        'मेरा नाम अंकित है, उम्र 35, पुरुष, नौकरी करता हूँ',
        'पत्नी नेहा 32, नौकरी करती है, बेटी अनन्या 6 साल की है, बस इतने',
        'सालाना कमाई 12 लाख, जमीन नहीं, कोई राशन कार्ड नहीं, पक्का घर, सामान्य वर्ग, बैंक खाता है',
        'कोई नहीं'
      ],
      en: [
        'Ahmedabad city, Gujarat',
        'My name is Ankit, 35, male, employed',
        'Wife Neha 32 employed, daughter Ananya 6 years old, no one else',
        'Twelve lakh yearly income, no farmland, no ration card, pucca house, General, bank accounts yes',
        'None'
      ]
    },
    answers: ['Gujarat, Ahmedabad, urban', 'Ankit 35 male employed', 'Neha 32 wife employed', 'Ananya 6 daughter student', 'no more', '1200000', '0', 'None', 'pucca', 'GENERAL', 'yes', 'none']
  },
  {
    id: 'high-income-farmer-hr',
    emoji: '🚜',
    title: { en: 'Large Farmer (₹35L), Haryana', hi: 'बड़े किसान परिवार (₹35 लाख), हरियाणा' },
    subtitle: { en: 'Karnal 12-acre farmer: SMAM Tractor, KCC & Solar', hi: 'करनाल 12 एकड़ खेती: ट्रैक्टर सब्सिडी व KCC' },
    spoken: {
      hi: [
        'हरियाणा, करनाल जिला, गांव',
        'मेरा नाम हरजीत है, उम्र 46, पुरुष, किसान हूँ',
        'बेटा अमन 21 साल कॉलेज में पढ़ता है, बस इतने',
        'सालाना कमाई 35 लाख, 12 एकड़ खेती की जमीन, एपीएल कार्ड, पक्का घर, सामान्य वर्ग, बैंक खाता है',
        'कोई नहीं'
      ],
      en: [
        'Karnal district, Haryana, rural village',
        'My name is Harjeet, 46, male, farmer',
        'Son Aman 21 graduate student, no one else',
        'Thirty five lakh yearly income, 12 acres farmland, APL ration card, pucca house, General, bank account yes',
        'None'
      ]
    },
    answers: ['Haryana, Karnal, rural', 'Harjeet 46 male farmer', 'Aman 21 son student', 'no more', '3500000', '12 acres', 'APL', 'pucca', 'GENERAL', 'yes', 'none']
  },
  {
    id: 'ev-mobility-startup',
    track: 'startup',
    emoji: '🔋',
    title: { en: 'EV Mobility Startup, BLR', hi: 'EV चार्जिंग स्टार्टअप, बेंगलुरु' },
    subtitle: { en: 'LLP, DPIIT, 2 yrs, ₹35L turnover in Karnataka', hi: 'LLP, DPIIT, 2 साल, ₹35 लाख टर्नओवर' },
    spoken: {
      hi: [
        'कर्नाटक के बेंगलुरु में ईवी चार्जिंग स्टार्टअप है, एलएलपी कंपनी, डीपीआईआईटी है उद्यम नहीं, 2 साल पुरानी, 35 लाख टर्नओवर',
        'नाम अर्जुन, उम्र 31, पुरुष, ओबीसी'
      ],
      en: [
        'EV charging mobility startup in Bengaluru Karnataka, LLP, DPIIT registered, no Udyam, 2 years old, 35 lakh turnover',
        'Arjun, age 31, male, OBC'
      ]
    },
    answers: ['EV mobility startup in Bengaluru Karnataka, LLP, DPIIT registered, not Udyam, 2 years old, 35 lakh turnover', 'Arjun, age 31, male, OBC']
  },
  {
    id: 'biotech-startup-ts',
    track: 'startup',
    emoji: '🧬',
    title: { en: 'Biotech MedTech, Hyderabad', hi: 'बायोटेक स्टार्टअप, हैदराबाद' },
    subtitle: { en: 'Pvt Ltd, DPIIT + Udyam, 3 yrs, ₹80L turnover', hi: 'प्राइवेट लिमिटेड, BIRAC ग्रांट व 80-IAC' },
    spoken: {
      hi: [
        'तेलंगाना के हैदराबाद में बायोटेक और हेल्थटेक स्टार्टअप है, प्राइवेट लिमिटेड, डीपीआईआईटी और उद्यम दोनों, 3 साल पुरानी, 80 लाख टर्नओवर',
        'नाम स्नेहा, उम्र 34, महिला, सामान्य'
      ],
      en: [
        'Biotech and medtech startup in Hyderabad Telangana, Pvt Ltd company, DPIIT and Udyam registered, 3 years old, 80 lakh turnover',
        'Sneha, age 34, female, general'
      ]
    },
    answers: ['Biotech startup in Hyderabad Telangana, Pvt Ltd, DPIIT and Udyam registered, 3 years old, 80 lakh turnover', 'Sneha, age 34, female, general']
  },
  {
    id: 'food-micro-mh',
    track: 'startup',
    emoji: '🍲',
    title: { en: 'Food Processing Unit, Nashik', hi: 'फूड प्रोसेसिंग यूनिट, नासिक' },
    subtitle: { en: 'Proprietorship, Udyam, ₹18L turnover (PMFME + MUDRA)', hi: 'प्रोपराइटरशिप, उद्यम, ₹18 लाख टर्नओवर' },
    spoken: {
      hi: [
        'महाराष्ट्र के नासिक में फूड प्रोसेसिंग और मसाला यूनिट है, प्रोपराइटरशिप, उद्यम रजिस्ट्रेशन है डीपीआईआईटी नहीं, 2 साल पुरानी, 18 लाख टर्नओवर',
        'नाम पूजा, उम्र 36, महिला, एससी'
      ],
      en: [
        'Food processing unit in Nashik Maharashtra, Proprietorship, Udyam registered, no DPIIT, 2 years old, 18 lakh turnover',
        'Pooja, age 36, female, SC'
      ]
    },
    answers: ['Food processing startup in Nashik Maharashtra, proprietorship, Udyam registered, not DPIIT, 2 years old, 18 lakh turnover', 'Pooja, age 36, female, SC']
  },
  {
    id: 'textile-export-tn',
    track: 'startup',
    emoji: '🚢',
    title: { en: 'Textile Exporter (₹8 Cr), TN', hi: 'टेक्सटाइल एक्सपोर्टर (₹8 करोड़), TN' },
    subtitle: { en: 'Pvt Ltd, Udyam, Exporter: RoDTEP, PM MITRA, ECGC', hi: 'प्राइवेट लिमिटेड, उद्यम, एक्सपोर्ट लाभ' },
    spoken: {
      hi: [
        'तमिलनाडु के तिरुपुर में टेक्सटाइल और गारमेंट एक्सपोर्ट कंपनी है, प्राइवेट लिमिटेड, उद्यम है डीपीआईआईटी नहीं, 6 साल पुरानी, 8 करोड़ टर्नओवर',
        'नाम कार्तिक, उम्र 41, पुरुष, सामान्य'
      ],
      en: [
        'Textile and garment export company in Tiruppur Tamil Nadu, Pvt Ltd, Udyam registered, not DPIIT, 6 years old, 8 crore turnover',
        'Karthik, age 41, male, general'
      ]
    },
    answers: ['Textile export company in Tiruppur Tamil Nadu, Pvt Ltd, Udyam registered, not DPIIT, 6 years old, 8 crore turnover', 'Karthik, age 41, male, general']
  },
  {
    id: 'agritech-500cr-corp',
    track: 'startup',
    emoji: '🏢',
    title: { en: 'AgriTech Corporate (₹500 Cr)', hi: 'एग्री-टेक कंपनी (₹500 करोड़), जयपुर' },
    subtitle: { en: 'Pvt Ltd ₹500 Cr: AIF ₹2Cr loan, NHB Cold Chain, Budget 2025 MSME', hi: 'AIF ₹2 करोड़ लोन, NHB कोल्ड चेन व ₹500Cr उद्यम' },
    spoken: {
      hi: [
        'राजस्थान के जयपुर में एग्रीटेक कंपनी है, प्राइवेट लिमिटेड, डीपीआईआईटी और उद्यम दोनों नहीं, 1 साल पुरानी, 500 करोड़ टर्नओवर',
        'नाम रोहित, उम्र 38, पुरुष, सामान्य'
      ],
      en: [
        'AgriTech Pvt Ltd company in Jaipur Rajasthan, neither DPIIT nor Udyam registered, 1 year old, 500 crore turnover',
        'Rohit, age 38, male, general'
      ]
    },
    answers: ['AgriTech Pvt Ltd in Jaipur Rajasthan, neither DPIIT nor Udyam, 1 year old, 500 crore turnover', 'Rohit, age 38, male, general']
  }
]
