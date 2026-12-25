"""The router: does the user want a tool, and which one?

Simple rules, no LLM. That makes it instant, offline and predictable: the same
words always do the same thing, and evals/tool_selection.py checks it.

If no rule matches, understand() returns None and the LLM answers instead.
The rules are strict on purpose. Missing a command only means the LLM answers
("I can't do that one yet"), but a wrong match would DO something you didn't ask for.
"""
import logging
import re
from dataclasses import dataclass, field

from homeboy.tools import apps
from homeboy.tools.base import private

log = logging.getLogger("homeboy")


@dataclass
class Command:
    tool: str                                   # a name from tools.TOOLS
    details: dict = field(default_factory=dict)  # passed to the tool, like {"name": "spotify"}
    # True when the rule is only fairly sure ("play it cool" might not mean YouTube).
    # Homeboy then asks first, and if you say no, the LLM answers instead.
    unsure: bool = False


# ----- Tidying up what was said -----

# Words at the start that don't change the meaning: "hey, can you please open spotify".
FILLER_AT_START = re.compile(
    r"^(?:(?:hey|hi|ok|okay|yo|so|um|uh|please|kindly|just|now|homeboy|home boy|homie|"
    r"can you|could you|would you|will you|can u|i want you to|i'd like you to|"
    r"i need you to|go ahead and)\s+)+"
)
# ...and at the end: "open spotify for me please".
FILLER_AT_END = re.compile(r"(?:\s+(?:please|for me|now|right now|thanks|thank you))+$")


def tidy(said: str) -> str:
    """Lowercase, drop punctuation and filler words: "Hey, open Spotify please!" -> "open spotify"."""
    text = said.lower().replace("’", "'")
    text = re.sub(r"\b([ap])\.\s?m\.?", r"\1m", text)  # "5 p.m." -> "5 pm"
    text = re.sub(r"[?!,;\"]", " ", text)
    text = re.sub(r"\.(?=\s|$)", " ", text)  # full stops, but not the dot in "github.com"
    text = re.sub(r"\s+", " ", text).strip()
    text = FILLER_AT_START.sub("", text)
    text = FILLER_AT_END.sub("", text)
    return text.strip()


# ----- The rules, one function per kind of command -----
# Each takes the tidied text and returns a Command, or None if it doesn't apply.

TIMER_WORDS = r"(?:timers?|reminders?|alarms?)"


def reminder_rule(text: str) -> Command | None:
    cancel = re.fullmatch(
        r"(?:cancel|stop|delete|clear|remove|turn off)(?P<all> all)?(?: of)?(?: my| the)? "
        r"(?P<kind>timer|reminder|alarm)(?P<plural>s)?",
        text,
    )
    if cancel:
        # "cancel my timer" cancels one (the newest), "cancel all timers" cancels them all.
        every = bool(cancel["all"] or cancel["plural"])
        return Command("reminder_cancel", {"kind": cancel["kind"], "every": every})

    if re.fullmatch(
        rf"(?:(?:what|which|any|list|show|tell me|do i have|are there|have i set|check)(?: me)?(?: my| the| all| any)?(?: my)? "
        rf"{TIMER_WORDS}(?: do i have| have i set| are set| are running| are there| left| running| set)?)|"
        r"how (?:much time|long) (?:is )?(?:left|remaining)(?: on| for)?(?: my| the)?(?: timer)?",
        text,
    ):
        return Command("reminder_list")

    # "remind me" must be followed by what or when: "remind me to...", "remind me in...".
    # ("remind me what we were talking about" is a question, not a reminder.)
    remind_me = r"remind me (?:to|that|about|in|at|after|on|tomorrow)\b"
    if re.match(
        rf"(?:{remind_me}|wake me(?: up)? (?:at|in)|"
        r"(?:set|start|create|put|make|add)(?: me)? (?:a|an|the|my|one more) (?:timer|reminder|alarm)|"
        r"(?:set|start)(?: a)? timer|timer for|alarm (?:for|at)|"
        r"(?:set|start) (?:a|an) .+? (?:timer|alarm)$)\b",
        text,
    ):
        return Command("reminder_set", {"text": text})

    # "in 10 minutes remind me to ...": the time comes first.
    if re.match(r"(?:in|at|after) .+? " + remind_me, text):
        return Command("reminder_set", {"text": text})
    return None


# A memory is about you, so what follows "remember" must start like a statement
# about you ("my ...", "i ...") or with "that". "remember when we..." is a question.
ABOUT_ME = r"(?:my|i|i'm|im|i've|i'd|i'll|we|we're|our|mine)\b"


def memory_rule(text: str) -> Command | None:
    save = re.fullmatch(
        rf"(?:remember|keep in mind|don't forget|do not forget|note) that (?P<fact>(?!(?:time|day|night|one)\b).+)|"
        rf"(?:remember|keep in mind) (?P<fact2>{ABOUT_ME}.+)",
        text,
    )
    if save:
        fact = save["fact"] or save["fact2"]
        if len(fact.split()) >= 2:
            return Command("memory_save", {"fact": fact})

    if re.fullmatch(
        r"what (?:do|did|have) you (?:remember|know|remembered|learned)(?: about me)?|"
        r"(?:tell me|list|show me|show)(?: all| everything)? (?:what you (?:remember|know)|"
        r"(?:everything )?you (?:remember|know))(?: about me)?|"
        r"(?:list|show|show me|tell me|read)(?: all)? (?:my|your) memor(?:y|ies)|"
        r"what(?:'s| is) in your memory|what are your memories(?: about me)?",
        text,
    ):
        return Command("memory_list")

    if re.fullmatch(
        r"forget (?:everything|all)(?: of it)?(?: you (?:know|remember))?(?: about me)?|"
        r"forget all (?:my |your |the )?memories|"
        r"(?:delete|clear|erase|wipe|remove|reset)(?: all)? (?:of )?(?:your|my|the) memor(?:y|ies)",
        text,
    ):
        return Command("memory_forget_all")

    # "forget that" alone forgets the newest memory. "forget it" means "never mind".
    if text in ("forget that", "forget what i just said", "forget the last thing i said"):
        return Command("memory_forget", {"what": ""})
    forget = re.fullmatch(
        rf"forget (?:that |about |what i said about |what i told you about )?(?P<what>(?:{ABOUT_ME}|what i).+)|"
        r"forget what i said about (?P<what2>.+)",
        text,
    )
    if forget:
        return Command("memory_forget", {"what": forget["what"] or forget["what2"]})
    return None


# The pieces of "do you know about the project we were working on":
OUR = r"(?:the|our|my|that|this|your|old|past|previous|earlier|last)"
CHAT = r"(?:chats?|conversations?|discussions?)"
WE_WERE = (r"(?:we|i|you and i) (?:(?:were|was|are|am|have been|had been) "
           r"(?:working|talking|building|planning|making|doing|discussing|writing|creating|learning|studying)"
           r"|talked|discussed|spoke|chatted)\b.*")
WE_SAID = r"(?:talk|talking|talked|discuss|discussing|discussed|say|saying|ask|decide|deciding|plan|planning|work|working)"

# When it was. The first group limits the search, the others are too vague for that.
CHAT_WHEN = re.compile(r"\b(?:(today|yesterday|last week|last month)|last time|earlier|before|recently|the other day)\b")
# "the project" or "that thing" doesn't say which one: then the latest chats are offered.
SAYS_NOTHING = re.compile(r"\b(?:the|our|my|that|this|a|an|old|project|thing|things|stuff|topic|you|we|i|where|talked|about)\b")


def chat_rule(text: str) -> Command | None:
    if re.fullmatch(r"(?:(?:start|open|begin|create) )?(?:a )?(?:new|fresh) (?:chat|conversation)|start over", text):
        return Command("chat_new")

    found = (
        # "find our chat about python", "continue our conversation about the resume"
        re.fullmatch(rf"(?:find|search|open|check|show me|go back to|go to|continue|resume|look (?:in|into|through|for))"
                     rf"(?: in| through)?(?: {OUR})+ {CHAT}(?:(?: (?:about|for|on|where))(?P<about> .+))?", text)
        # "do you remember the goa trip we were planning"
        or re.fullmatch(rf"(?:do you (?:still )?(?:know|remember|recall)|remember|remind me)(?: about| of)? "
                        rf"(?P<about>{OUR} .+?) (?:that )?{WE_WERE}", text)
        # "what did we decide about the wake word", "remind me what we were talking about"
        or re.fullmatch(rf"(?:do you (?:still )?remember |remind me |tell me )?what (?:(?:did|were) )?(?:we|i)(?: were)? "
                        rf"{WE_SAID}(?: you)?(?: about| on)?(?P<about> .+)?", text)
        or re.fullmatch(r"(?:let's )?(?:continue|carry on|pick up|go on) (?:from )?where we (?:left off|stopped)(?P<about>)", text)
    )
    if not found:
        return None
    tell = re.search(r"\bwhat (?:did|were|we|i)\b", text) is not None  # they want to know what was said
    about = found["about"] or ""
    when = CHAT_WHEN.search(text)
    about = SAYS_NOTHING.sub(" ", CHAT_WHEN.sub(" ", about))
    return Command("chat_find", {"about": " ".join(about.split()), "when": (when[1] or "") if when else "",
                                 "tell": tell})


# The pieces of "which laptop did you suggest me last time":
EARLIER = re.compile(r"\b(?:last time|the other day|(?:a few|some|a couple of) (?:days|weeks) ago|(?:a while|some time) ago|"
                     r"earlier(?: (?:today|this week|this month))?|before|yesterday|last (?:week|month)|once)\b")
YOU_SAID = re.compile(  # only the past: "can you tell me what happened last week" is a normal question
    r"\b(?:did you (?:suggest|recommend|tell|give|explain|mention|show|say)"
    r"|you (?:suggested|recommended|told|gave|explained|mentioned|showed|said|helped)"
    r"|i (?:told|asked) you)\b(?: me)?(?: (?:about|with))?")
WE_TALKED = re.compile(r"^we (?:once |already )?(?:talked|spoke|chatted|discussed)\b(?: about)?")
ASKS = re.compile(r"\b(?:what|which|when|who|where|how|again|remind)\b")
SMALL_WORDS = re.compile(r"\b(?:what|which|when|who|where|how|much|was|were|is|it|one|me|to|of|for|name|again|remind|"
                         r"any|idea|can|go|over|should|answer)\b")


def said_before_rule(text: str) -> Command | None:
    """Something from an earlier chat: "what was the hotel you recommended last week"."""
    said = WE_TALKED.search(text) or (ASKS.search(text) and YOU_SAID.search(text))
    earlier = EARLIER.search(text)
    if not said or not earlier:
        return None
    about = text
    for words in (WE_TALKED, YOU_SAID, EARLIER, SAYS_NOTHING, SMALL_WORDS):
        about = words.sub(" ", about)
    limit = CHAT_WHEN.search(text)
    when = (limit[1] or "") if limit else ""
    if earlier[0] in ("before", "earlier"):
        when = "earlier"  # that can also be a minute ago, in this chat
    return Command("chat_find", {"about": " ".join(about.split()), "when": when, "tell": True})


def media_rule(text: str) -> Command | None:
    if re.fullmatch(
        r"(?:pause|resume|unpause|play)(?: the| my)?(?: music| song| video| playback| media| it)?|"
        r"continue(?: the| my)? (?:music|song|video|playback|media)",
        text,
    ):
        return Command("media", {"button": "play_pause"})

    # A real stop, not play/pause: "stop the music" must never start music that was paused.
    if re.fullmatch(r"stop(?: the| my)? (?:music|song|video|playback|media)", text):
        return Command("media", {"button": "stop"})

    if re.fullmatch(
        r"(?:next|skip)(?: this| the)?(?: song| track| video| one)?|"
        r"(?:play|go to)(?: the)? next(?: song| track| video| one)?",
        text,
    ):
        return Command("media", {"button": "next"})

    if re.fullmatch(
        r"(?:previous|go back)(?: song| track| video)?|"
        r"(?:play|go to|go back to)(?: the)? (?:previous|last) (?:song|track|video|one)|"
        r"(?:previous|last) (?:song|track)",
        text,
    ):
        return Command("media", {"button": "previous"})
    return None


def volume_rule(text: str) -> Command | None:
    exact = re.fullmatch(
        r"(?:(?:set|change|put|make|turn)(?: the)? volume (?:to|at)|volume(?: to)?) (\d{1,3})\s*(?:%|percent)?",
        text,
    )
    if exact:
        return Command("volume_set", {"percent": int(exact.group(1))})

    if re.fullmatch(
        r"(?:turn|crank) (?:it|the volume|the sound|the music) up|turn up(?: the)? (?:volume|sound|music)|"
        r"(?:increase|raise)(?: the)? (?:volume|sound)|volume up|(?:make it |a bit |a little )?louder|speak louder",
        text,
    ):
        return Command("volume_change", {"direction": "up"})

    if re.fullmatch(
        r"(?:turn) (?:it|the volume|the sound|the music) down|turn down(?: the)? (?:volume|sound|music)|"
        r"(?:decrease|lower|reduce)(?: the)? (?:volume|sound)|volume down|"
        r"(?:make it |a bit |a little )?(?:quieter|softer)|speak (?:quieter|softer|more quietly)",
        text,
    ):
        return Command("volume_change", {"direction": "down"})

    mute = re.fullmatch(r"(mute|unmute)(?: the)?(?: volume| sound| audio| pc| computer| laptop| speakers)?", text)
    if mute:
        return Command("mute", {"on": mute.group(1) == "mute"})
    return None


def pc_info_rule(text: str) -> Command | None:
    if re.fullmatch(
        r"what(?:'s| is) (?:my |the )?battery(?: level| percentage| status)?|"
        r"how much battery(?: do i have| is left| left| do i have left)?|battery(?: level| status| percentage)?|"
        r"how(?:'s| is) (?:my |the )?battery(?: doing)?|is (?:my |the )?(?:laptop|pc|computer) charging|"
        r"how much charge(?: is left| do i have| left)?",
        text,
    ):
        return Command("battery")

    if re.fullmatch(
        r"what time is it|what(?:'s| is) the time|tell me the time|time|(?:the )?current time|"
        r"do you know what time it is|what's the time|what time it is",
        text,
    ):
        return Command("time")

    if re.fullmatch(
        r"what(?:'s| is) (?:the |today's )?date(?: today)?|what day is (?:it|today)(?: today)?|"
        r"what(?:'s| is) today|today's date|which day is (?:it|today)|what is the day today",
        text,
    ):
        return Command("date")
    return None


# "play" + these is a game or chat, not a YouTube video.
NOT_A_VIDEO = re.compile(r"\b(?:with me|game|games|quiz|trivia|riddle|riddles|pretend|role|part)\b")


def youtube_rule(text: str) -> Command | None:
    found = (
        re.fullmatch(r"(?:play|put on) (?P<query>.+?) on youtube", text)
        or re.fullmatch(r"(?:search|look up|find)(?: on)? youtube for (?P<query>.+)", text)
        or re.fullmatch(r"(?:search|look up|find) (?P<query>.+?) on youtube", text)
    )
    if found:
        return Command("youtube", {"query": found["query"]})

    # "play lofi beats": any "play X" left over (plain "play"/"play music" was a media key).
    # Without "on YouTube" it's a guess ("play it cool" isn't a video), so Homeboy asks first.
    found = re.fullmatch(r"(?:play|put on) (?:some |a |the )?(?P<query>.+)", text)
    if found and not NOT_A_VIDEO.search(text):
        return Command("youtube", {"query": found["query"]}, unsure=True)
    return None


def search_rule(text: str) -> Command | None:
    """When the user clearly asks to search: "search for ...", "google ...", "look up ..."."""
    found = re.fullmatch(
        r"(?:search(?: the web| online| the internet| google)?(?: for)|google|look up|look online for|"
        r"search up|find out|find online)\s+(?P<query>.+)",
        text,
    ) or re.fullmatch(
        # Plain "search X" only when X reads like something to look up:
        # "search who invented the telephone" yes, "search engines are interesting" no.
        r"search (?P<query>(?:who|what|when|where|why|how|which|is|are|does|do|did|can|the|a|an)\b.+)",
        text,
    )
    if found:
        return Command("search", {"query": found["query"]})
    return None


# "open it", "open up to me": these words aren't the name of anything.
NOT_A_NAME = re.compile(r"(?:it|this|that|them|to|me|you|him|her|your|a|an)\b")


def open_rule(text: str) -> Command | None:
    found = re.fullmatch(
        r"(?P<verb>open|launch|start|run|bring up|fire up|go to|visit)\s+(?:up\s+)?(?:the\s+|my\s+)?(?P<name>.+?)"
        r"(?:\s+(?:app|application|website|web site|site|page|on my (?:pc|computer|laptop)|in (?:the )?browser))*",
        text,
    )
    if not found:
        return None
    name = found["name"]
    thing = apps.find_thing(name)
    if thing is not None:
        if thing.loose:
            # Only a rough match ("visual studio" -> "Visual Studio Code"): ask
            # "Open Visual Studio Code?" first, using the app's real name.
            return Command("open", {"name": thing.name}, unsure=True)
        return Command("open", {"name": name})

    # Not a known app or website. "open zoom" still clearly means opening
    # something (Homeboy will say it can't find it, and do nothing). But other
    # verbs have other meanings ("start the story again"), and so do long
    # sentences ("open your mind and tell me something deep") and "open it".
    if (found["verb"] in ("open", "launch") and len(name.split()) <= 2
            and not NOT_A_NAME.match(name)):
        return Command("open", {"name": name})
    return None


WEATHER = re.compile(
    r"\b(?:weather|forecast|temperature|umbrella|raincoat|humidity|humid)\b|"
    r"\b(?:will|is|does|did|would) it (?:be |going to |gonna )?(?:rain|snow|drizzle|pour|storm)|"
    r"\b(?:will|is) it (?:be |going to be |gonna be )(?:hot|cold|warm|sunny|cloudy|windy|chilly|rainy)\b|"
    r"\bis it (?:raining|snowing|hot|cold|warm|sunny|cloudy|windy|chilly)\b|"
    r"\bhow (?:hot|cold|warm|chilly) (?:is it|will it be|is it going to be|is it gonna be)\b|"
    r"\bchances? of rain\b|\bgoing to be (?:hot|cold|sunny|rainy|cloudy)\b"
)
# Questions that use weather words but aren't asking for a forecast.
NOT_WEATHER = re.compile(
    r"\b(?:poem|story|song|joke|essay|write|explain|why|how does|how do|mars|moon|sun|planet|venus|"
    r"jupiter|saturn|space|climate|definition|define|meaning|mean|room|body|water|oven|cpu|gpu|"
    r"usually|typically|normally|generally|best time|season|summer|winter|monsoon|spring|autumn|"
    r"in here|just me|"
    r"january|february|march|april|june|july|august|september|october|november|december)\b"
)
# Words about WHEN. They're removed before looking for the city:
# "weather in paris tomorrow morning", "in the evening in pune".
WHEN_WORDS = re.compile(
    r"\b(?:day after tomorrow|today|tomorrow|tonight|right now|now|later|"
    r"(?:this|next|on|tomorrow) (?:week|weekend|morning|afternoon|evening|night|"
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday)|"
    r"in the (?:morning|afternoon|evening|night|day)|in (?:a|an|\d+) (?:hour|hours|minutes|while|bit)|"
    r"morning|afternoon|evening|night)\b"
)
# "in my area" or "in here" isn't a city name: it means the home city.
NOT_A_PLACE = re.compile(r"(?:my area|my city|my location|here|outside|this city|the city|the house)$")


def weather_rule(text: str) -> Command | None:
    if not WEATHER.search(text) or NOT_WEATHER.search(text):
        return None

    # The city is what follows the last "in", once the time words are gone.
    without_when = re.sub(r"\s+", " ", WHEN_WORDS.sub(" ", text)).strip()
    city = ""
    for found in re.finditer(r"\bin (?P<city>[a-z][a-z .'-]*?)(?= in |$)", without_when):
        if not NOT_A_PLACE.match(found["city"]):
            city = found["city"].strip()
    return Command("weather", {"city": city})


# Questions that need fresh information from the internet.
NEEDS_INTERNET = re.compile(
    r"\b(?:news|headlines)\b|\blatest\b|\bwho won\b|\bscores?\b|\bprice of\b|\bstock price\b|"
    r"\bhow much (?:is|are|does|do) .+ (?:cost|worth)\b|\bwhen is the next\b|\brelease date\b|"
    r"\bwho is the (?:current |new )?(?:ceo|president|prime minister|pm|captain|chief minister|cm) of\b|"
    r"\b(?:today|yesterday|tonight|last night)'?s? (?:match|game|news)\b"
)
NOT_SEARCH = re.compile(r"\b(?:poem|story|joke|write|explain|define|definition|meaning|mean|your|you)\b")


def needs_internet_rule(text: str) -> Command | None:
    if NEEDS_INTERNET.search(text) and not NOT_SEARCH.search(text):
        return Command("search", {"query": text})
    return None


# The order matters: the first rule that matches wins. Exact commands come
# first; the broader "sounds like a weather/news question" rules come last.
RULES = [
    memory_rule,
    chat_rule,
    reminder_rule,
    media_rule,
    volume_rule,
    pc_info_rule,
    youtube_rule,
    search_rule,
    open_rule,
    weather_rule,
    said_before_rule,  # after the commands: "remind me to call the plumber you suggested last week"
    needs_internet_rule,
]


def understand(said: str) -> Command | None:
    """Which tool does the user want? None means "no tool, just talk"."""
    text = tidy(said)
    for rule in RULES:
        command = rule(text)
        if command is not None:
            log.info("router: %s -> %s %s", private(said), command.tool, private(command.details))
            return command
    return None
