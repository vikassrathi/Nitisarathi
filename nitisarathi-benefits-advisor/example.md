# NitiSarathi Test Scenarios

---

## HOUSING SCENARIOS

### Scenario H1: Housing - Rural BPL (Eligible)
**First message:** "ghar ke liye madad chahiye"
**Profile:**
- State: Madhya Pradesh, District: Indore, Location: Rural
- Head: Ramesh (45, male, laborer)
- Income: 2 lakh, Ration card: BPL, Housing: kutcha

**Expected:**
- Eligible: PMAY-G (Rs 1.2 lakh one-time)
- Response mentions housing grant details

### Scenario H2: Housing - Urban High Income (Not Eligible)
**First message:** "housing support needed"
**Profile:**
- State: Maharashtra, District: Mumbai, Location: Urban
- Head: Amit (40, male, private job)
- Income: 15 lakh, Ration card: None, Housing: rented

**Expected:**
- Not eligible for housing schemes
- Near-miss: "Income exceeds PMAY-U limit. Max income for MIG-II is Rs 18 lakh"

### Scenario H3: Housing - Missing Ration Card
**First message:** "मकान के लिए योजना"
**Profile:**
- Rural, kutcha house, income 3 lakh
- Ration card: None

**Expected:**
- Near-miss: "Get BPL/Antyodaya ration card from Tehsil office to qualify for PMAY-G"

---

## FARMER SCENARIOS

### Scenario F1: Farmer - Eligible for PM-KISAN
**First message:** "I am a farmer, need support" or "kisan hoon, madad chahiye"
**Profile:**
- State: Uttar Pradesh, District: Lucknow, Location: Rural
- Head: Suresh (55, male, farmer)
- Land: 2 hectares, Income: 4 lakh, Ration card: BPL

**Expected:**
- Eligible: PM-KISAN (Rs 6,000/year), PM-JAY
- Response highlights farmer-specific schemes

### Scenario F2: Farmer - Large Landowner (PM-KISAN Not Eligible)
**First message:** "किसान योजनाएं बताओ"
**Profile:**
- State: Punjab, District: Ludhiana, Location: Rural
- Head: Harpreet (50, male, farmer)
- Land: 10 hectares, Income: 12 lakh

**Expected:**
- Not eligible for PM-KISAN (land > threshold)
- Near-miss: "PM-KISAN is for farmers with land up to 2 hectares"

### Scenario F3: Farmer - No Land (Tenant Farmer)
**First message:** "खेती करता हूं पर जमीन नहीं"
**Profile:**
- Rural, laborer/tenant farmer, no land owned
- Income: 2 lakh, Ration card: BPL

**Expected:**
- Eligible: PM-JAY, labor schemes
- Near-miss: "PM-KISAN requires land ownership. Consider PM-SVANidhi if you have small business"

---

## STUDENT SCENARIOS

### Scenario S1: Student - Scholarship Eligible
**First message:** "scholarship for my daughter" or "beti ke liye scholarship"
**Profile:**
- State: Bihar, District: Patna
- Head: Mohan (45, male, laborer)
- Daughter: Priya (17, female, student)
- Income: 2.5 lakh, Ration card: BPL

**Expected:**
- Eligible: PM-JAY, girl child education schemes
- Response highlights education benefits

### Scenario S2: Student - Higher Education
**First message:** "college ke liye madad"
**Profile:**
- State: Tamil Nadu, District: Chennai
- Son: Karthik (19, male, student)
- Income: 6 lakh, Ration card: None

**Expected:**
- Shows education loans/scholarships if available
- Near-miss for income-based scholarships if income too high

### Scenario S3: Student - SC/ST Category
**First message:** "padhai ke liye yojana"
**Profile:**
- State: Rajasthan, District: Jaipur
- Category: SC/ST
- Daughter: Meena (16, female, student)
- Income: 3 lakh, Ration card: BPL

**Expected:**
- Eligible: SC/ST specific scholarships, PM-JAY
- Response mentions caste-based education benefits

---

## SENIOR CITIZEN / PENSION SCENARIOS

### Scenario P1: Senior - Pension Eligible
**First message:** "pension ke liye" or "vridha pension"
**Profile:**
- State: Kerala, District: Kochi
- Head: Lakshmi (68, female, widow)
- Income: 1 lakh, Ration card: AAY

**Expected:**
- Eligible: PM-JAY, Old age pension, Widow pension
- Response highlights pension schemes

### Scenario P2: Senior - High Income (Not Eligible)
**First message:** "बुढ़ापा पेंशन"
**Profile:**
- Head: Ramchandra (70, male, retired govt)
- Income: 8 lakh, Pension: Govt pension already

**Expected:**
- Not eligible for BPL-targeted pension
- Near-miss: "Already receiving government pension"

---

## HEALTH SCENARIOS

### Scenario M1: Health - PM-JAY Eligible
**First message:** "medical help needed" or "swasthya yojana"
**Profile:**
- State: Gujarat, District: Ahmedabad
- Head: Prakash (50, male, auto driver)
- Income: 3 lakh, Ration card: BPL

**Expected:**
- Eligible: PM-JAY (Rs 5 lakh health coverage)
- Response explains health insurance benefits

### Scenario M2: Health - Income Too High
**First message:** "hospital ke liye madad"
**Profile:**
- Income: 12 lakh, Ration card: None

**Expected:**
- Not eligible for PM-JAY
- Near-miss: "PM-JAY requires BPL/AAY ration card or SECC inclusion"

---

## GENERAL SCENARIOS

### Scenario G1: General Query (No Intent)
**First message:** "What schemes am I eligible for?"
**Profile:** Complete BPL family

**Expected:**
- Shows all eligible schemes
- No near-miss section (no specific category requested)

### Scenario G2: AAY Card - Maximum Benefits
**First message:** "योजनाएं बताओ"
**Profile:**
- Ration card: AAY (Antyodaya)
- Rural, kutcha house, farmer
- Income: 1.5 lakh

**Expected:**
- Eligible: PM-JAY, PMAY-G, PM-KISAN, and more
- Maximum number of schemes due to AAY status

### Scenario G3: Urban Professional - Few Schemes
**First message:** "government schemes for me"
**Profile:**
- Urban, pucca house, private job
- Income: 10 lakh, No ration card

**Expected:**
- Few/no BPL schemes
- May qualify for some universal schemes only
