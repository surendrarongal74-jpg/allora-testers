"""Generate any number of distinct virtual people, each with a different background and taste."""
import hashlib, random
from dataclasses import dataclass, asdict

FIRST = ["Aarav","Priya","Liam","Sofia","Kenji","Amara","Mateo","Fatima","Noah","Mei","Ravi","Chloe","Omar","Ananya",
 "Lucas","Zara","Daniel","Yuki","Kwame","Elena","Arjun","Hana","Diego","Leila","Ivan","Grace","Tunde","Isla","Rohan","Nadia",
 "Sven","Lakshmi","Carlos","Aisha","Hiro","Maya","Ethan","Divya","Pedro","Sara"]
LAST = ["Sharma","Reddy","Smith","Garcia","Tanaka","Okafor","Rossi","Khan","Müller","Chen","Iyer","Dubois","Haddad","Nair",
 "Silva","Kim","Novak","Mensah","Petrov","Johnson","Rao","Lopez","Ali","Sato","Brown","Gupta","Costa","Cohen","Das","Nguyen"]
COUNTRIES = ["India (Tier-1 city)","India (Tier-2/3 town)","USA","UK","Germany","Brazil","Nigeria","Japan","Indonesia",
 "UAE","France","Kenya","Mexico","South Korea","Australia","Bangladesh","Philippines","Canada","Egypt","Vietnam"]
JOBS = ["college student","software engineer","small shop owner","nurse","school teacher","freelance designer","retired banker",
 "delivery rider","startup founder","marketing manager","farmer","homemaker","doctor","content creator","accountant",
 "factory supervisor","lawyer","gamer/streamer","sales executive","government clerk","data scientist","chef","taxi driver",
 "HR manager","musician","civil engineer","real-estate agent","pharmacist","researcher","high-school student"]
TECH = ["very low (needs help with apps)","low","average","high","expert / power user"]
DEVICES = ["budget Android phone, slow 4G","mid-range Android","flagship Android","iPhone","old iPhone","Windows laptop",
 "MacBook","shared family PC","tablet","Chromebook"]
BUDGET = ["very price-sensitive, only uses free apps","price-sensitive","pays for good value","happy to pay for premium",
 "company pays for tools"]
TASTES = ["minimal, clean design","bright, playful design","dark mode everything","speed over features","lots of features",
 "privacy first","social / sharing features","detailed data and charts","voice and chat interfaces","step-by-step guidance",
 "local language support","offline support","gamification","trust signals and reviews","fast onboarding","customisation",
 "AI automation","beautiful animations","accessibility","no ads"]
PERSONALITY = ["impatient, quits fast","patient and thorough","skeptical of new brands","early adopter, loves new tech",
 "brutally honest","polite but picky","detail-oriented","easily confused by jargon","price-hunter","loyal once impressed"]
LANGS = ["English","Hindi","Telugu","Tamil","Spanish","Portuguese","Japanese","French","Arabic","German","Bengali","Swahili",
 "Korean","Indonesian"]
ACCESS = ["none","low vision","colour blind","uses screen reader","limited hand mobility","dyslexia","none","none","none","none"]

@dataclass
class Persona:
    id: int
    name: str
    age: int
    country: str
    occupation: str
    tech_savviness: str
    device: str
    budget: str
    tastes: list
    personality: str
    language: str
    accessibility: str
    patience_seconds: float  # think time used in load tests

    def describe(self):
        return (f"{self.name}, {self.age}, {self.occupation} from {self.country}. Tech skill: {self.tech_savviness}. "
                f"Device: {self.device}. Budget: {self.budget}. Likes: {', '.join(self.tastes)}. "
                f"Personality: {self.personality}. Prefers {self.language}. Accessibility needs: {self.accessibility}.")

    def to_dict(self):
        return asdict(self)

def make_persona(i: int, seed: str = "allora") -> Persona:
    """Deterministic: persona #i is always the same person for a given seed. No upper limit on i."""
    r = random.Random(int(hashlib.sha256(f"{seed}:{i}".encode()).hexdigest(), 16))
    personality = r.choice(PERSONALITY)
    job = r.choice(JOBS)
    age = (r.randint(14, 18) if job == "high-school student" else r.randint(18, 26) if job == "college student"
           else r.randint(58, 82) if job.startswith("retired") else r.randint(22, 70))
    patience = {"impatient, quits fast": 0.5, "patient and thorough": 6}.get(personality, r.uniform(1, 4))
    return Persona(
        id=i, name=f"{r.choice(FIRST)} {r.choice(LAST)}", age=age, country=r.choice(COUNTRIES),
        occupation=job, tech_savviness=r.choice(TECH), device=r.choice(DEVICES), budget=r.choice(BUDGET),
        tastes=r.sample(TASTES, 3), personality=personality, language=r.choice(LANGS),
        accessibility=r.choice(ACCESS), patience_seconds=round(patience, 2))

def generate(n: int, seed: str = "allora"):
    """Lazily yield n personas. n can be as large as your machine (and AI budget) allows."""
    for i in range(n):
        yield make_persona(i, seed)
