"""Does Homeboy find the right old chat? Run with:

    uv run python -m evals.chat_search          (needs Ollama with embeddinggemma)

30 made-up chats, some alike on purpose (two Goa trips, two interviews), and 60 questions,
the way Homeboy gets them after the router took out the filler words. A question can have
  - one right chat: it should be opened at once,
  - two that both fit: Homeboy should ask which one,
  - none: Homeboy should say it didn't find anything.
TUNED was used to set the limits in homeboy/chat_search.py. FRESH wasn't: it's the honest score.
"""
from homeboy import sandbox  # noqa: F401  (first: use temporary data, not yours)

from homeboy import chat_search, chats

CHATS = {
    "goa": ("Goa trip plan", "plan a trip to Goa with Rahul in January", "Take the night train and stay at Palolem beach."),
    "goa2": ("Goa with parents", "I'm taking my parents to Goa in summer", "Then pick a hotel with a pool near Calangute."),
    "wake": ("Homeboy wake word", "the wake word misses me when I speak softly", "Lower the detection threshold to 0.2."),
    "resume": ("Resume length", "my resume is two pages, is that okay", "One page is better for a student."),
    "rice": ("Tomato rice recipe", "what should I cook with rice and tomatoes", "Fry onions, add tomatoes, then the rice."),
    "decorators": ("Python decorators", "how do decorators work in python", "A decorator wraps a function with extra code."),
    "guitar": ("Guitar chords practice", "I can't switch from G to C fast enough", "Practice the change slowly with a metronome."),
    "battery": ("Laptop battery draining", "my laptop battery dies in two hours", "Lower the brightness and check background apps."),
    "gift": ("Mom's birthday gift", "what can I buy my mom for her birthday", "A saree or a photo book would be nice."),
    "tcs": ("Interview at TCS", "I have an interview at TCS on Monday", "Prepare your projects and basic SQL."),
    "infosys": ("Infosys interview questions", "what do they ask in an Infosys interview", "Mostly aptitude, Java and one project."),
    "gym": ("Gym routine", "I want to build muscle, three days a week", "Do squats, bench press and rows."),
    "wifi": ("Wifi router problem", "the internet keeps dropping in my room", "Move the router or change the channel."),
    "spanish": ("Learning Spanish", "how can I learn Spanish quickly", "Ten minutes a day, and watch shows with subtitles."),
    "bike": ("Bike brakes squeaking", "my bike makes a noise when I brake", "Clean the rims and sand the brake pads."),
    "exam": ("DBMS exam plan", "my database exam is in ten days", "Start with normalization and SQL joins."),
    "rent": ("Finding a flat in Pune", "I need a 1BHK in Pune under 15000", "Look around Wakad and Hinjewadi."),
    "cat": ("Cat not eating", "my cat hasn't eaten since yesterday", "If it lasts another day, see a vet."),
    "stocks": ("Starting with mutual funds", "should I put 5000 a month in the market", "An index fund is a simple start."),
    "wedding": ("Cousin's wedding speech", "I have to say a few words at my cousin's wedding", "Tell one funny story and one kind one."),
    "sleep": ("Can't fall asleep", "I lie awake until 2 every night", "No phone in bed, and get up at the same time."),
    "photo": ("Editing photos", "how do I make my pictures less dark", "Raise the shadows and the exposure a little."),
    "docker": ("Docker containers", "what's the difference between an image and a container", "An image is the recipe, a container the dish."),
    "plants": ("Dying money plant", "the leaves of my plant turn yellow", "You water it too much."),
    "coffee": ("Making cold coffee", "how do I make cold coffee like in a cafe", "Blend strong coffee, milk, ice and sugar."),
    "movie": ("Movies like Inception", "suggest something like Inception", "Try Predestination or Coherence."),
    "tax": ("Filing income tax", "do I need to file taxes as an intern", "Only if you earned above the limit, but it helps."),
    "game": ("Making a snake game", "I want to write a snake game in pygame", "Start with the grid and the moving head."),
    "car": ("Learning to drive", "I'm scared to drive in traffic", "Practice early on Sunday mornings."),
    "drawing": ("Drawing faces", "my portraits always look flat", "Study light and shadow on simple shapes."),
}

TUNED = [  # (what was asked about, the right chats)
    ("holiday", ["goa", "goa2"]), ("beach vacation", ["goa", "goa2"]), ("goa trip with rahul", ["goa"]),
    ("vacation with my mom and dad", ["goa2"]), ("speech detection problem", ["wake"]), ("cv", ["resume"]),
    ("dinner idea", ["rice"]), ("coding question wrapping functions", ["decorators"]), ("music lessons", ["guitar"]),
    ("computer running out of power", ["battery"]), ("present for my mother", ["gift"]),
    ("job interview", ["tcs", "infosys"]), ("workout", ["gym"]), ("bad connection at home", ["wifi"]),
    ("foreign language", ["spanish"]), ("wake word", ["wake"]), ("resume", ["resume"]), ("python decorators", ["decorators"]),
    ("guitar chords", ["guitar"]), ("tcs interview", ["tcs"]), ("database test", ["exam"]), ("apartment search", ["rent"]),
    ("sick pet", ["cat"]),
    ("quantum physics", []), ("knee surgery", []), ("football world cup", []), ("the french revolution", []),
    ("baby names", []), ("how to fix my washing machine", []), ("learning chess openings", []),
]

FRESH = [
    ("investing my money", ["stocks"]), ("toast for the marriage", ["wedding"]), ("insomnia", ["sleep"]),
    ("dark pictures", ["photo"]), ("containers", ["docker"]), ("yellow leaves", ["plants"]), ("iced drink", ["coffee"]),
    ("film recommendations", ["movie"]), ("government paperwork about my salary", ["tax"]), ("game i was coding", ["game"]),
    ("fear of driving", ["car"]), ("portrait sketches", ["drawing"]), ("cycle noise", ["bike"]), ("squeaky brakes", ["bike"]),
    ("infosys", ["infosys"]), ("pune flat", ["rent"]), ("trip to goa", ["goa", "goa2"]), ("campus placement interviews", ["tcs", "infosys"]),
    ("calangute hotel", ["goa2"]), ("building muscle", ["gym"]), ("internet dropping", ["wifi"]), ("spanish", ["spanish"]),
    ("what to gift mom", ["gift"]),
    ("solar panels", []), ("passport renewal", []), ("back pain", []), ("the history of rome", []), ("cricket score", []),
    ("starting a youtube channel", []), ("buying a new phone", []),
]

# One or two vague words. Written after "holiday" failed in a real try, before fixing it.
VAGUE = [
    ("trip", ["goa", "goa2"]), ("travel", ["goa", "goa2"]), ("hiring", ["tcs", "infosys"]), ("money", ["stocks", "tax"]),
    ("recipe", ["rice", "coffee"]), ("pet", ["cat"]), ("studies", ["exam"]), ("house hunting", ["rent"]),
    ("garden", ["plants"]), ("vehicle", ["car", "bike"]), ("art", ["drawing"]), ("fitness", ["gym"]),
    ("family celebration", ["gift", "wedding"]), ("cinema", ["movie"]), ("tiredness", ["sleep"]),
    ("politics", []), ("dentist", []), ("aliens", []), ("knitting", []), ("airport visa", []),
]


def main() -> None:
    names = {}
    for name, (title, question, answer) in CHATS.items():
        chats.start_new()
        chats.save_turn(question, answer)
        chats.set_title(chats.current.number, title)
        names[chats.current.number] = name
    chat_search.learn_new_messages()

    for heading, questions in (("Used to set the limits", TUNED), ("Fresh (the honest score)", FRESH),
                               ("Vague words (not tuned either)", VAGUE)):
        print(f"== {heading}")
        right = asked = close = needless = missed = wrong = 0
        for about, want in questions:
            found = chats.find(about)
            got = [names[chat["number"]] for chat in found]
            opens = len(found) == 1 and found[0]["sure"]
            offered = set(got[:3]) & set(want)
            if (opens and got[0] in want) or (not got and not want) or (len(want) > 1 and set(want) <= set(got[:3])):
                right += 1
                continue
            if opens:
                wrong += 1
                problem = "OPENS THE WRONG ONE"
            elif not want:
                needless += 1
                problem = "asks, but it isn't there"
            elif offered:
                asked += 1
                problem = "asks to be sure"
            elif set(want) & {names[chat["number"]] for chat in chats.closest(about)}:
                close += 1
                problem = "names it as one of the closest"
            else:
                missed += 1
                problem = "missed it"
            print(f"{problem:30} {about!r}: {got[:3]}, should be {want}")
        print(f"{right}/{len(questions)} right away. Asked, with the right one in it: {asked}. Not found, but "
              f"named as one of the closest three: {close}. Asked, but it isn't there: "
              f"{needless}. Missed: {missed}. Opened the wrong chat: {wrong}\n")


if __name__ == "__main__":
    main()
