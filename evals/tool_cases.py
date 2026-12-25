"""Things the user might say, and which tool each one should pick.

Each case: (what was said, the tool it should pick, details it must have).
  tool None   = no tool; the LLM should just answer.
  details {}  = don't check the details, only the tool.

Phrases are written the way Google speech recognition gives them back:
mostly lowercase, little punctuation, numbers as digits.
"""

CASES = [
    # ----- Timers and reminders -----
    ("set a timer for 5 minutes", "reminder_set", {}),
    ("set a timer for 10 minutes", "reminder_set", {}),
    ("timer for 30 seconds", "reminder_set", {}),
    ("remind me in 20 minutes to drink water", "reminder_set", {}),
    ("remind me to call my mom at 5:30 p.m.", "reminder_set", {}),
    ("Remind me at 7 to take my medicine", "reminder_set", {}),
    ("can you remind me in an hour to check the oven", "reminder_set", {}),
    ("set an alarm for 6 a.m.", "reminder_set", {}),
    ("wake me up at 7", "reminder_set", {}),
    ("start a timer for 15 minutes", "reminder_set", {}),
    ("what timers do I have", "reminder_list", {}),
    ("do I have any reminders", "reminder_list", {}),
    ("how much time is left on my timer", "reminder_list", {}),
    ("cancel my timer", "reminder_cancel", {}),
    ("cancel all reminders", "reminder_cancel", {}),
    ("stop the alarm", "reminder_cancel", {}),

    # ----- Opening apps and websites -----
    ("open Chrome", "open", {"name": "chrome"}),
    ("open notepad", "open", {"name": "notepad"}),
    ("can you open spotify", "open", {"name": "spotify"}),
    ("launch VS Code", "open", {"name": "vs code"}),
    ("open youtube", "open", {"name": "youtube"}),
    ("open github.com", "open", {"name": "github.com"}),
    ("please open the calculator", "open", {"name": "calculator"}),
    ("open file explorer", "open", {"name": "file explorer"}),
    ("open WhatsApp", "open", {"name": "whatsapp"}),
    ("open settings", "open", {"name": "settings"}),
    ("go to gmail", "open", {"name": "gmail"}),
    ("start notepad", "open", {"name": "notepad"}),
    ("open the Word app", "open", {"name": "word"}),

    # ----- YouTube -----
    ("play lofi beats on YouTube", "youtube", {"query": "lofi beats"}),
    ("play Arijit Singh songs", "youtube", {"query": "arijit singh songs"}),
    ("search YouTube for python tutorials", "youtube", {"query": "python tutorials"}),
    ("put on some relaxing music", "youtube", {"query": "relaxing music"}),

    # ----- Media keys -----
    ("pause", "media", {"button": "play_pause"}),
    ("pause the music", "media", {"button": "play_pause"}),
    ("resume", "media", {"button": "play_pause"}),
    ("play", "media", {"button": "play_pause"}),
    ("play music", "media", {"button": "play_pause"}),
    ("stop the music", "media", {"button": "stop"}),
    ("next song", "media", {"button": "next"}),
    ("skip this song", "media", {"button": "next"}),
    ("previous song", "media", {"button": "previous"}),
    ("play the previous track", "media", {"button": "previous"}),

    # ----- Volume -----
    ("volume up", "volume_change", {"direction": "up"}),
    ("turn the volume down", "volume_change", {"direction": "down"}),
    ("louder", "volume_change", {"direction": "up"}),
    ("make it quieter", "volume_change", {"direction": "down"}),
    ("set volume to 40", "volume_set", {"percent": 40}),
    ("set the volume to 75%", "volume_set", {"percent": 75}),
    ("mute", "mute", {"on": True}),
    ("unmute the sound", "mute", {"on": False}),

    # ----- Battery, time, date -----
    ("how much battery is left", "battery", {}),
    ("what's my battery level", "battery", {}),
    ("is my laptop charging", "battery", {}),
    ("what time is it", "time", {}),
    ("what's the time now", "time", {}),
    ("what's the date today", "date", {}),
    ("what day is it today", "date", {}),

    # ----- Weather -----
    ("will it rain tomorrow", "weather", {"city": ""}),
    ("how hot is it in Delhi right now", "weather", {"city": "delhi"}),
    ("do I need an umbrella today", "weather", {"city": ""}),
    ("what's the weather like in Pune this weekend", "weather", {"city": "pune"}),
    ("is it cold outside", "weather", {"city": ""}),
    ("what's the weather", "weather", {"city": ""}),
    ("weather in New York tomorrow", "weather", {"city": "new york"}),
    ("is it going to rain in the evening", "weather", {"city": ""}),
    ("what's the temperature in Mumbai", "weather", {"city": "mumbai"}),

    # ----- Web search -----
    ("search for the best laptops under 50000", "search", {"query": "the best laptops under 50000"}),
    ("google how tall is the Burj Khalifa", "search", {"query": "how tall is the burj khalifa"}),
    ("look up the IPL schedule", "search", {"query": "the ipl schedule"}),
    ("who won yesterday's India match", "search", {}),
    ("what's the latest news about SpaceX", "search", {}),
    ("what's the price of bitcoin", "search", {}),
    ("who is the CEO of OpenAI now", "search", {}),
    ("when is the next iPhone launching", "search", {}),

    # ----- No tool: the LLM should answer these -----
    ("tell me a joke", None, {}),
    ("what is the capital of France", None, {}),
    ("how are you doing", None, {}),
    ("explain what an API is", None, {}),
    ("what's 15 times 12", None, {}),
    ("thanks man", None, {}),
    ("write me a short poem about rain", None, {}),
    ("what's the weather like on Mars", None, {}),
    ("what does open source mean", None, {}),
    ("I'm opening a shop next month", None, {}),
    ("start the story again", None, {}),
    ("why is it so hot in summer", None, {}),
    ("let's play a game", None, {}),
    ("play a game with me", None, {}),
    ("how do I cook rice", None, {}),
    ("who wrote Harry Potter", None, {}),
    ("what time zone is London in", None, {}),
    ("what's your name", None, {}),
    ("can you help me with my homework", None, {}),
    ("I want to learn to play guitar", None, {}),
    ("what is a timer in programming", None, {}),
    ("how does a battery work", None, {}),
    ("should I stop eating sugar", None, {}),
    ("what's the temperature of the sun", None, {}),
    ("tell me about the history of the internet", None, {}),
    ("what are your latest features", None, {}),
]


# Second round, written after the first rules were done. First score: 40/49
# (6 of the 9 misses would have done something unasked). The rules were then
# fixed, so these are now "known" cases too.
SECOND_ROUND = [
    ("set timer 3 minutes", "reminder_set", {}),
    ("remind me after 45 minutes to take the clothes out", "reminder_set", {}),
    ("set a reminder for 9 pm to submit the assignment", "reminder_set", {}),
    ("in 10 minutes remind me to check the rice", "reminder_set", {}),
    ("any timers running", "reminder_list", {}),
    ("delete the reminder", "reminder_cancel", {}),
    ("open microsoft edge", "open", {"name": "microsoft edge"}),
    ("launch the terminal", "open", {"name": "terminal"}),
    ("open instagram", "open", {"name": "instagram"}),
    ("could you open up netflix", "open", {"name": "netflix"}),
    ("open wikipedia.org", "open", {"name": "wikipedia.org"}),
    ("play shape of you", "youtube", {"query": "shape of you"}),
    ("play some lofi music on youtube", "youtube", {"query": "some lofi music"}),
    ("skip", "media", {"button": "next"}),
    ("pause it", "media", {"button": "play_pause"}),
    ("go back to the last song", "media", {"button": "previous"}),
    ("turn it up", "volume_change", {"direction": "up"}),
    ("lower the volume", "volume_change", {"direction": "down"}),
    ("volume 30", "volume_set", {"percent": 30}),
    ("mute the speakers", "mute", {"on": True}),
    ("how's my battery", "battery", {}),
    ("what's the time", "time", {}),
    ("what's today's date", "date", {}),
    ("what's the forecast for tomorrow", "weather", {"city": ""}),
    ("is it raining in Bangalore", "weather", {"city": "bangalore"}),
    ("how cold will it be tonight", "weather", {"city": ""}),
    ("will it be sunny in Goa on Saturday", "weather", {"city": "goa"}),
    ("search who invented the telephone", "search", {}),
    ("look up the meaning of serendipity", "search", {}),
    ("what's the score of the India Australia match", "search", {}),
    ("latest news", "search", {}),
    ("what's the stock price of Tesla", "search", {}),
    ("who won the election", "search", {}),
    # Should NOT use a tool:
    ("what is the weather usually like in Goa in December", None, {}),
    ("tell me a story about a dragon", None, {}),
    ("open your mind and tell me something deep", None, {}),
    ("how do I open a bank account", None, {}),
    ("can you play the role of a teacher", None, {}),
    ("what does pause mean in music", None, {}),
    ("I'm feeling cold", None, {}),
    ("give me a riddle", None, {}),
    ("what should I eat tonight", None, {}),
    ("remind me what we were talking about", "chat_find", {}),  # was: no tool, until chats were saved
    ("what time should I go to bed", None, {}),
    ("search engines are interesting", None, {}),
    ("who is your creator", None, {}),
    ("run a quick summary of our chat", None, {}),
    ("next question", None, {}),
    ("play it cool", None, {}),
    # Found by the code review:
    ("cancel my timer", "reminder_cancel", {"kind": "timer", "every": False}),
    ("cancel all reminders", "reminder_cancel", {"kind": "reminder", "every": True}),
    ("go to the desktop", None, {}),
    ("start the game", None, {}),
    ("open it", None, {}),
    ("open up to me", None, {}),
    ("open visual studio", "open", {}),  # rough match: asks "Open Visual Studio 2022?" first
    ("how cold is it going to be in the morning in pune", "weather", {"city": "pune"}),
    ("how's the weather in paris tomorrow morning", "weather", {"city": "paris"}),
    ("weather in delhi day after tomorrow", "weather", {"city": "delhi"}),
    ("will it rain later in the day", "weather", {"city": ""}),
    ("remind me tomorrow at 9 am to call mom", "reminder_set", {}),
    # Moved here from FRESH after fixing them:
    ("set a 20 minute timer", "reminder_set", {}),
    ("what's the weather like in summer in Rajasthan", None, {}),
    ("is it hot in here or is it just me", None, {}),
]


# Fresh phrasings, written after the second round of fixes and never tuned to.
# This is the honest score: how the rules handle wording they haven't seen.
# Its first run (2026-12-16) scored 42/45; the 3 misses were fixed and moved up.
# When you find a miss here and fix it, move the case up into SECOND_ROUND
# and write new fresh ones.
FRESH = [
    ("remind me at 8:15 a.m. to join the meeting", "reminder_set", {}),
    ("remind me tomorrow at 9 to pay the electricity bill", "reminder_set", {}),
    ("wake me up in 30 minutes", "reminder_set", {}),
    ("show my reminders", "reminder_list", {}),
    ("remove all timers", "reminder_cancel", {}),
    ("open the calculator app", "open", {"name": "calculator"}),
    ("launch chrome", "open", {"name": "chrome"}),
    ("open google", "open", {"name": "google"}),
    ("open linkedin", "open", {"name": "linkedin"}),
    ("go to amazon", "open", {"name": "amazon"}),
    ("play kesariya song on youtube", "youtube", {"query": "kesariya song"}),
    ("next track", "media", {"button": "next"}),
    ("resume the music", "media", {"button": "play_pause"}),
    ("stop the video", "media", {"button": "stop"}),
    ("decrease the volume", "volume_change", {"direction": "down"}),
    ("a bit louder", "volume_change", {"direction": "up"}),
    ("set volume to 100", "volume_set", {"percent": 100}),
    ("unmute", "mute", {"on": False}),
    ("battery percentage", "battery", {}),
    ("tell me the time", "time", {}),
    ("which day is today", "date", {}),
    ("what's the weather in Chennai today", "weather", {"city": "chennai"}),
    ("will it rain today", "weather", {"city": ""}),
    ("how warm is it going to be tomorrow", "weather", {"city": ""}),
    ("is it humid outside", "weather", {"city": ""}),
    ("search for cheap flights to Delhi", "search", {"query": "cheap flights to delhi"}),
    ("google the population of Japan", "search", {}),
    ("what are today's headlines", "search", {}),
    ("who won the match last night", "search", {}),
    ("what's the price of gold today", "search", {}),
    # Should NOT use a tool:
    ("tell me a fun fact", None, {}),
    ("open the conversation with a joke", None, {}),
    ("how do I set a timer on my phone", None, {}),
    ("what's the best time to visit Kerala", None, {}),
    ("I'm going to play cricket later", None, {}),
    ("can you search your memory for my name", None, {}),
    ("what's the meaning of life", None, {}),
    ("my battery died yesterday", None, {}),
    ("what does a volume knob do", None, {}),
    ("how long does it take to boil an egg", None, {}),
    ("who is the best cricketer of all time", None, {}),
    ("pause for a second and think", None, {}),
]

# ----- Memory (step 3): written before the memory rules, so FRESH stays honest -----
MEMORY_CASES = [
    ("remember that my sister's name is Priya", "memory_save", {"fact": "my sister's name is priya"}),
    ("remember my wifi network is called homenet", "memory_save", {"fact": "my wifi network is called homenet"}),
    ("can you remember that I'm allergic to peanuts", "memory_save", {"fact": "i'm allergic to peanuts"}),
    ("keep in mind that I work night shifts", "memory_save", {"fact": "i work night shifts"}),
    ("what do you remember about me", "memory_list", {}),
    ("what do you know about me", "memory_list", {}),
    ("show my memories", "memory_list", {}),
    ("forget that my sister's name is Priya", "memory_forget", {"what": "my sister's name is priya"}),
    ("forget my wifi network", "memory_forget", {"what": "my wifi network"}),
    ("forget that", "memory_forget", {"what": ""}),
    ("forget everything", "memory_forget_all", {}),
    ("forget everything you know about me", "memory_forget_all", {}),
    # Should NOT use a tool:
    ("do you remember what we talked about", "chat_find", {}),  # was: no tool, until chats were saved
    ("I can't remember where I put my keys", None, {}),
    ("remember when we went to Goa", None, {}),
    ("can you remember what I said earlier", None, {}),
    ("forget it", None, {}),
    ("forget about it", None, {}),
    ("what's my sister's name", None, {}),
    ("I always forget my passwords", None, {}),
]

MEMORY_FRESH = [
    ("remember that my car is a white Swift", "memory_save", {}),
    ("please remember I prefer tea over coffee", "memory_save", {}),
    ("homeboy remember that my birthday is on 5th May", "memory_save", {}),
    ("don't forget that my dog's name is Bruno", "memory_save", {}),
    ("what have you remembered about me", "memory_list", {}),
    ("tell me what you remember", "memory_list", {}),
    ("list everything you know about me", "memory_list", {}),
    ("forget about my dog", "memory_forget", {}),
    ("forget what I said about coffee", "memory_forget", {}),
    ("delete all your memories", "memory_forget_all", {}),
    ("clear your memory", "memory_forget_all", {}),
    # Should NOT use a tool:
    ("remember the name of that movie with the blue aliens", None, {}),
    ("do you remember my name", None, {}),
    ("I remember my first phone", None, {}),
    ("what do you remember about the french revolution", None, {}),
    ("forget the last thing and tell me a joke", None, {}),
    ("how do I forget someone", None, {}),
    ("remember to drink water", None, {}),
]

# ----- Old chats: written before the chat rules, so FRESH stays honest -----
CHAT_CASES = [
    ("new chat", "chat_new", {}),
    ("start a new chat", "chat_new", {}),
    ("can you start a new conversation", "chat_new", {}),
    ("do you know about the project we were working on", "chat_find", {"about": ""}),
    ("do you know about the project we are working on", "chat_find", {"about": ""}),
    ("do you remember the Goa trip we were planning", "chat_find", {"about": "goa trip", "tell": False}),
    ("what did we talk about yesterday", "chat_find", {"about": "", "when": "yesterday"}),
    ("what did we decide about the wake word", "chat_find", {"about": "wake word", "tell": True}),
    ("find our chat about python decorators", "chat_find", {"about": "python decorators"}),
    ("search my old chats for pasta", "chat_find", {"about": "pasta"}),
    ("continue our chat about the resume", "chat_find", {"about": "resume"}),
    ("continue where we left off", "chat_find", {"about": ""}),
    ("go back to our conversation about guitar chords", "chat_find", {"about": "guitar chords"}),
    # Should NOT look in old chats:
    ("continue the story", None, {}),
    ("tell me about the project manager role", None, {}),
    ("do you know about the French revolution", None, {}),
    ("what should we talk about", None, {}),
    ("how do I start a new chat on WhatsApp", None, {}),
]

CHAT_FRESH = [
    ("hey do you know about that app we were building last week", "chat_find", {}),
    ("what were we discussing last time", "chat_find", {}),
    ("can you find the conversation where we talked about my diet", "chat_find", {}),
    ("open our old chat on machine learning", "chat_find", {}),
    ("remember the recipe we talked about", "chat_find", {}),
    ("start a fresh conversation", "chat_new", {}),
    ("what did I ask you yesterday", "chat_find", {}),
    ("pick up where we stopped", "chat_find", {}),
    ("look through our past chats for the router problem", "chat_find", {}),
    # Should NOT look in old chats:
    ("let's talk about something new", None, {}),
    ("do you know the song we built this city", None, {}),
    ("what did we do wrong in the exam", None, {}),
    ("is there a chat app for windows", None, {}),
    ("do you remember the movie Titanic", None, {}),
    ("what did Gandhi talk about in his speeches", None, {}),
]

# ----- "last time you suggested...": the 3B model missed all of these (0 of 8) -----
SAID_BEFORE_CASES = [
    ("which laptop did you suggest me last time", "chat_find", {"about": "laptop", "when": "earlier", "tell": True}),
    ("we once talked about fixing my bike", "chat_find", {"about": "fixing bike"}),
    ("you gave me a pasta recipe a few days ago, what was it", "chat_find", {"about": "pasta recipe"}),
    ("earlier this week you explained recursion to me, can we go over it again", "chat_find", {"about": "recursion"}),
    ("what was the name of that hotel you recommended before", "chat_find", {"about": "hotel", "when": "earlier"}),
    ("I told you about my interview the other day, any idea when it was", "chat_find", {"about": "interview"}),
    ("last time you helped me with a budget, how much was left", "chat_find", {}),
    # Should NOT look in old chats:
    ("can you tell me what happened last week", None, {}),
    ("you said it would rain yesterday", None, {}),
    ("what did you say", None, {}),
]

SAID_BEFORE_FRESH = [  # written before the rule
    ("what was that movie you recommended last week", "chat_find", {"when": "last week"}),
    ("which phone did you tell me to buy yesterday", "chat_find", {"when": "yesterday"}),
    ("you told me a trick for sleeping better a while ago, what was it", "chat_find", {}),
    ("hey what was the book you mentioned the other day", "chat_find", {}),
    ("remind me which exercise you suggested for back pain last time", "chat_find", {}),
    ("we discussed my thesis topic last month", "chat_find", {"when": "last month"}),
    ("how did you say I should cook the rice the other day", "chat_find", {}),
    ("I asked you about visas some time ago, what was the answer", "chat_find", {}),
    ("can you explain that sorting thing again, the one you showed me last week", "chat_find", {}),
    # Should NOT look in old chats:
    ("what did you do yesterday", None, {}),
    ("my doctor told me last week to drink more water, why", None, {}),
    ("what should I check before you start the timer", None, {}),
    ("who won the match yesterday", "search", {}),  # the web, not our chats
    ("I told you to stop", None, {}),
    ("what did they say about the budget last week", None, {}),
    ("why did you wake up before I called you", None, {}),
    ("we went hiking last week, what should I pack next time", None, {}),
]
