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
  }
]
