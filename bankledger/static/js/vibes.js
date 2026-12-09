// Gen Z mode switch (shared) and the encouragement lines shown while categorising one by one.
// No AI: about 650 hand-written lines and templates, picked by fixed rules from your progress and the
// transaction on screen. A memory of the last 150 lines shown means nothing repeats for a long while.

export const genzOn = () => localStorage.getItem("bl.genz") !== "0";
export const setGenz = on => localStorage.setItem("bl.genz", on ? "1" : "0");

export function hash(s) {
  let h = 2166136261;
  for (const c of String(s)) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); }
  return h >>> 0;
}
export const pick = (arr, seed) => arr[hash(seed) % arr.length];

const G = {
  start: [
    "Let's get this bread categorised 🍞", "Lock in. Ledger era starts now 🔒", "Ok bestie, let's sort these out ✨",
    "Small steps, big glow-up 💅", "Vibe check on your spending, starting now 👀", "Chalo, let's do this 🚀",
    "New session, who dis? 📲", "Grab your chai, we're sorting money today ☕", "Time to romanticise budgeting 🌸",
    "Your future self is already proud 🫶", "Let him cook. Him = you 🍳", "First one's the hardest. Jk, it's easy 😌",
    "Main character walks into the ledger 🎬", "We ball. Financially. 🏀", "Clock in, bestie. Money won't sort itself ⏰",
    "Plot twist: you're the organised friend now 🌀", "Let's turn chaos into categories 🧩", "No thoughts, just categories 🧠",
    "Opening the books like it's a mystery novel 📖", "Today's agenda: being financially iconic 💼",
    "Shubh aarambh, let's go 🙏", "Ready, set, categorise 🏁", "Spreadsheet energy: activated 📊",
    "Unpacking your spending like a haul video 🛍️", "Sorting season is open 🍂", "Letsss gooo 🔥",
    "You opened the app. That's already a W 🏆", "One tap at a time, we glow up 💡", "Money diary, entry one ✍️",
    "Let's make your ledger make sense 🔍",
  ],
  early: [
    "Off to a strong start, no cap 💪", "You're cooking, keep going 🍳", "Main character energy, honestly",
    "Look at you being financially aware 🫡", "Momentum is giving ✨", "This is your organised arc 📈",
    "Lowkey impressed ngl 👏", "Smooth like butter 🧈", "You're on a roll and it's not even a sushi roll 🍣",
    "Speedrun mode unlocked 🎮", "Already better than last month's you 💅", "The ledger is vibing with you rn 🎧",
    "Ek dum mast chal raha hai 👌", "Fast fingers, clean books ⚡", "Keep the streak alive 🔥",
    "Your accountant era is showing 🧾", "This pace? Elite. 🏎️", "Sorting faster than a Blinkit delivery 🛵",
    "Quick maths, quick taps 🧮", "Nothing can stop you now (except lunch) 🍱", "Organised and thriving 🌱",
    "Calm, focused, unbothered 🧘", "That's how it's done 👌", "On a mission and it shows 🎯", "Mission: clean ledger. Status: loading 🎯",
    "Categories are falling into place like Tetris 🧱", "Big brain moves only 🧠", "Clean sweep incoming 🧹",
    "You make this look easy 😎", "Chef's kiss on that last one 🤌", "Absolute unit of productivity 💪",
    "Not you being this efficient 😳", "Okay pro, we see you 👀", "Keep tapping, keep slaying 💅",
    "Every tap = one less mystery 🔎", "The money map is getting clearer 🗺️", "Rupee by rupee, we rise 📈",
    "Productivity check: passed ✅", "Your ledger said thank you 🙏", "Locked in and loving it 🔐",
    "Easy peasy, paisa squeezy 🍋", "You're in the zone 🌀", "Flow state achieved 🌊", "Steady wins the race 🐢✨",
    "Ok this is actually kinda fun? 🤭",
  ],
  half: [
    "Halfway there, you're eating 🔥", "50% done. Understood the assignment 📝", "Half done and still slaying 💅",
    "Midway check: still killing it 😎", "You're in your organised era fr", "Half the job, double the vibes ✨",
    "Aadha kaam ho gaya, chill 😌", "Halftime show: starring you 🎤", "Glass half full, ledger half done 🥛",
    "We're at the interval. Samosa break? 🥟", "Halfway and the books look cleaner already 🧼",
    "Midpoint reached. Keep the energy 🔋", "50/50: done vs to-do. You're winning ⚖️", "Half a ledger, full main character 🎬",
    "Middle of the playlist, still bangers only 🎶", "Halfway up the mountain, view's nice 🏔️",
    "You've done the hard half. Probably 😅", "Midway and not a single L 🏆", "Half done. Hydrate and continue 💧",
    "Checkpoint saved 💾", "You're officially past the boring part 🥱➡️😎", "Half time, full focus 🎯",
    "The second half always goes faster 🏃", "You crossed the middle. No turning back 🚦", "Halfway: certified hard worker 📜",
    "Mid-season finale energy 📺", "Pause, stretch, slay 🙆", "Halfway hero 🦸", "The ledger is 50% less chaotic 🌪️➡️🌤️",
    "This is the part where the montage music plays 🎵", "Half done and looking expensive 💎", "Midway: vibes immaculate ✨",
    "You're doing amazing, sweetie 💖", "Halfway there, livin' on a budget 🎸", "Still going strong, no notes 📝",
  ],
  late: [
    "Almost there, don't fumble now 🏃", "The finish line is lowkey visible 👀", "Few more and you're free 🕊️",
    "Final boss: these last few rows 🎮", "So close it's giving victory lap 🏁", "Bas thoda sa aur 🤏",
    "Home stretch, bestie 🏠", "Final lap energy 🏎️", "Nearly done. Plan your celebration 🎉",
    "The end is near (in a good way) 🌅", "Last few. Don't ghost them now 👻", "You can smell the finish line 🍕",
    "Closing credits loading 🎬", "Few rows left, big feelings 🥹", "Clutch time ⏱️", "Finish strong, finish iconic 💅",
    "Nearly there and still slaying 🔥", "Endgame mode 🛡️", "Wrapping up like a burrito 🌯", "Almost done, almost legendary 🏛️",
    "The last stretch hits different 🧘", "Keep it up, the end is in sight 🔭", "Ledger nearly squeaky clean 🫧",
    "Finish this and touch grass 🌱", "One last push 💪", "The final chapter of your money story 📚",
    "Countdown has begun 🔟", "Nearly 100%, nearly iconic 💯", "You're in the last level 🎮", "Almost done, don't get distracted 📵",
    "The books are basically balanced ⚖️", "It's giving finish line ✨", "So close you could high five it ✋",
    "Bring it home 🏡", "Final stretch, full send 🚀", "Last few, best few 🌟", "Almost there, main character ending incoming 🎬",
    "Clean ledger loading… 87% 🔄", "Nearly done. Your future self is cheering 📣", "Last mile, like Swiggy 🛵",
    "Final round, champ 🥊", "Wrap it up, superstar ⭐", "The last few are the easiest. Trust 🤞", "Ending arc: elite 🏹",
    "Right at the finish, no fumbles 🏈",
  ],
  last: [
    "Last one. Make it count 🎯", "One left, no pressure (some pressure) 😅", "Final transaction. Slay it 👑",
    "The final boss has appeared 🐉", "Last one standing 🧍", "One more and you're done-done ✅", "Final answer? 🎤",
    "Last one, let's end on a W 🏆", "The grand finale 🎆", "Ek aur bas 👆", "Closing it out like a pro 🔚",
    "Final tap incoming 👇", "Last row, best row 🌟", "The finish line is literally right here 🏁",
    "Final piece of the puzzle 🧩", "Last one. Then it's snack time 🍿", "And for my final act… 🎩",
    "Cherry on top time 🍒", "Last but definitely not least 💫", "The last one always slaps 👋", "Final scene, roll it 🎥",
    "Wrap this one and you're free 🕊️", "Last transaction, legendary status pending ⏳", "End it with style 😎",
    "One left. You've got this 💪",
  ],
  done: [
    "All clear. Your ledger ate and left no crumbs 🧹✨", "Nothing left to sort. Certified organised icon 🏆",
    "Done done. Go touch grass, you earned it 🌱", "Inbox zero but for money. Iconic 💯",
    "Every rupee accounted for. Main character behaviour 🎬", "That's a wrap! 🎬", "Ledger: cleaned. Vibes: immaculate ✨",
    "You did that. No one else. You 🫵", "Sab set hai. Party time 🎉", "100% done. Frame this moment 🖼️",
    "Financially organised and emotionally thriving 💅", "Clean books, clear mind 🧘", "Achievement unlocked: Ledger Legend 🏅",
    "The books are balanced, as all things should be ⚖️", "You understood the assignment and then some 📝",
    "Mic drop 🎤⬇️", "Not a single mystery left. Sherlock who? 🕵️", "Completed it, mate ✅", "Speedrun complete. New PB? ⏱️",
    "Your money has a home now. All of it 🏠", "Organised era: fully unlocked 🔓", "Done and dusted 🧹", "Ledger glow-up complete 💫",
    "Take a bow 🙇", "Treat yourself (within budget) 🍦", "Hydrate, stretch, flex 💪", "Future you just sent a thank-you note 💌",
    "The vibes are certified clean ✅", "This is what peak performance looks like 📈", "Ab export karo aur relax 😌",
    "Everything sorted. You're that person now 😎", "Clean sweep. Not one row left 🧽", "The spreadsheet gods are pleased 📊",
    "Ten out of ten, no notes 🔟", "Victory lap time 🏃‍♀️", "You ate. Absolutely ate 🍽️", "W. Just a massive W 🏆",
    "Done! That was lowkey satisfying 😌", "Your ledger is giving fresh-out-the-salon ✂️", "Peak organised. Peak you 🗻",
    "No pending, no stress 🫶", "All done, superstar ⭐", "Finished like a true professional 💼", "Closing time, legend 🌙",
    "Zero left. Hero status 🦸",
  ],
  any: [
    "Categorising like it's a sport 🏅", "Your money, your rules 📏", "Budget bestie behaviour 🫶", "Less mystery, more clarity 🔍",
    "This is self-care, honestly 🛁", "Paisa ka hisaab, perfect 📒", "Sorting money is the new skincare 🧴",
    "Keep calm and categorise on 👑", "Financial literacy speedrun 📚", "You vs. chaos: you're winning 🥊",
    "Spending tea, served ☕", "Let's spill the money tea 🫖", "This ledger is about to be so clean 🧼",
    "Who needs an accountant? You do this now 🧾", "Every tap = a tiny W 🏆", "Nothing escapes you 👁️",
    "Money moves, but you're faster 🏃", "Turning UPI chaos into clarity 💡", "Your bank statement fears you 😤",
    "Rupee detective on duty 🕵️", "Making money make sense since today 📅", "Sorting it out, one swipe at a time 👆",
    "Vibes: organised. Mood: unbothered 😌", "Productive and pretty 💅", "You're giving CFO energy 💼",
    "This is the content we subscribed for 📺", "It's the consistency for me 📆", "It's the focus for me 🎯",
    "Not you making budgeting look cool 😎", "Iconic behaviour, truly 🌟", "Low effort, high reward 📈",
    "Mind your business. Literally, your money business 💸", "Chill, but make it productive 🧊", "Peak adulting 🧑‍💼",
    "Adulting level: expert 🎓", "Your parents would be proud (finally) 👨‍👩‍👧", "Mummy ko bata do, you're organised now 📞",
    "Swipe, tap, sorted ✅", "Ledger, but make it fashion 👗", "Money check, vibe check ✔️", "Making Excel jealous 📊",
    "The books are booking 📚", "Financially woke 🌞", "Budgeting is a love language 💌", "Track it, don't regret it 📍",
    "Tiny habits, big wealth 🌳", "Compound interest starts with knowing where it goes 📈", "You're building something here 🧱",
    "Knowledge is power, and so is a clean ledger ⚡", "Clarity looks good on you ✨", "Organised and slaying 💃",
    "This is giving responsible 🫡", "Wallet watcher mode 👀", "Money diary going strong ✍️", "Fewer surprises, more savings 🎁",
    "Category royalty behaviour 👑", "Unmatched focus 🎯", "You're basically a fintech app now 📱", "Do it for the dashboard 📊",
    "Do it for the Wrapped 🎁", "Your Analyse page will thank you 🙏", "This feeds the charts. Feed them 📈",
    "One tap closer to clarity 🔎", "Clean data, clean mind 🧠", "Sorting money is lowkey therapeutic 🌿",
    "This is your sign to keep going 🪧", "Main quest: categorise. Side quest: snacks 🍿", "XP gained +10 🎮",
    "Level up your money game ⬆️", "Combo multiplier active 🔥", "Bonus round 🎰 (no gambling, just categories)",
    "Achievement progress: climbing 🧗", "Your ledger is getting a glow-up ✨", "Before: chaos. After: you 🌈",
    "Money mindful, not money stressed 🧘", "Chill vibes, clean books 🌊", "Tracking is the first step to saving 👣",
    "It's not much, but it's honest work 🧑‍🌾", "Organising the bag 👜", "Securing the bag, then sorting the bag 💼",
    "Know your spends, own your spends 🔑", "This is financial glow-up content 💫", "Doing it for future-you 🔮",
    "Spending awareness: unlocked 🔓", "Kya baat hai, so organised 👏", "Ekdum first class 🥇", "Hisaab-kitaab king 👑",
    "Jugaad not needed, you're organised 🔧", "Full paisa vasool effort 💯", "Mast kaam, keep going 👌", "Bindaas sorting 😎",
    "Thoda thoda karke, sab ho jaayega 🌱", "Arre wah, nice pace 🏃", "Dil se categorising ❤️", "Ek number 🔢",
    "Sorting like a topper 📚", "Board exam focus, but for money 📝", "Class monitor of your finances 🧑‍🏫",
    "Your CA would cry happy tears 🥲", "ITR season will be so easy 🧾", "Tax time future-you says thanks 🙏",
    "Rent-free in your mind: clean books 🏠", "Living rent-free: your new organised habits 🧠", "No cap, this is productive 🧢",
    "Fr fr, you're crushing it 💯", "Seriously impressive 😤", "Big W energy 🏆", "Not a single L in sight 👀",
    "Main character moment 🎬", "Side character? Never 🙅", "It's giving accountant 🧾", "It's giving clarity 🔍",
    "It's giving control 🎛️", "Slay the ledger 🗡️", "Ate that one 🍽️", "Serve, slay, sort 💅", "Understood the assignment 📝",
    "Rizz, but make it financial 💸", "Unspoken rizz: a clean ledger 😏", "Glow-up in progress ⏳", "Era: organised 🗓️",
    "Delulu? No, just disciplined 🧘", "Manifesting savings 🔮", "Romanticising your budget 🌹", "That's on period(ic tracking) 📆",
    "Bestie, the books are booking 📚", "Periodt 💅", "Say less, sort more 🤐", "Bet. Next one 👉", "Sheesh, nice speed 🥶",
    "Lowkey a genius 🧠", "Highkey organised 📣", "Iykyk: clean books feel amazing 🤫", "POV: you're finally organised 🎥",
    "Tell me you're organised without telling me 🤭", "Caught in 4K being productive 📸", "The audacity to be this efficient 😤",
    "Sending me how fast you are 🚀", "Built different 🏗️", "This hits different 🎯", "No skips, just taps ⏭️",
    "Vibe check: passed ✅", "Green flag behaviour 🟢", "Absolutely no red flags here 🚩❌", "Certified classic: a clean ledger 🎵",
    "Touch grass later, categorise now 🌱", "NPC? Couldn't be you 🤖", "Skill issue? Not today 💪", "GG, next 🎮",
    "Respawning with clarity 🔄", "Inventory sorted 🎒", "Quest log updated 📜", "Tutorial complete, you're a pro now 🎓",
    "Speedrunner's mindset ⏱️", "Combo streak! 🔥", "Critical hit on chaos ⚔️", "Loot sorted by rarity 💎",
    "Every rupee has a story. You're the narrator 📖", "Plot armour: a clean ledger 🛡️", "This episode: The Great Sorting 📺",
    "Season finale of chaos 🎬", "Directed by you, produced by discipline 🎥", "Starring: your organised self ⭐",
    "Cameo by: your savings 💰", "In this house we categorise 🏠", "Money talks. You're listening 👂", "Wallet whisperer 🤫",
    "UPI unravelled 🧶", "Payments decoded 🔓", "Narrations translated 🗣️", "Bank jargon? Handled 🧠",
    "From NEFT to neat 🧹", "IMPS? Impressive 😮", "UPI? You, plus insight 💡", "ATM: Always Tracking Money 🏧",
    "Making sense of every ₹ 💸", "Every paisa, placed 📌", "Coins in their corners 🪙", "Notes in their folders 📁",
    "Neat like a fresh notebook 📓", "Clean like Sunday laundry 🧺", "Fresh like a new semester 🎒", "Crisp like a new ₹500 note 💵",
    "Smooth like UPI on good network 📶", "Fast like 5G 📡", "Quick like a Zepto order ⚡", "On time like salary day 📅",
    "Reliable like Maggi in 2 minutes 🍜", "Comforting like ghar ka khana 🍛", "Satisfying like peeling a sticker 🏷️",
    "As good as a full phone battery 🔋", "Better than a long weekend? Close 🏖️", "Calm like a Sunday morning ☀️",
    "Sorted like a Spotify playlist 🎧", "Curated like your Insta grid 📷", "Aesthetic ledger, aesthetic life 🎨",
    "Minimalist money, maximal clarity ⬜", "That clean aesthetic, but for finances 🧼", "Organised chaos? Just organised 🗂️",
    "Your bank app could never 📱", "Spreadsheets are hot now 🔥", "Budgeting is the new black 🖤", "Saving is the new flex, no cap 💸",
    "Financial wellness era 🧘", "Soft life, sorted ledger 🌸", "Hot-walk energy, but through your spends 🚶",
    "Do it scared, do it organised 😅", "Small wins add up 📈", "Progress over perfection 🌱", "Keep showing up 📆",
    "You're doing better than you think 💖", "Proud of you, honestly 🥹", "This is growth 🌿", "Look how far you've come 🛤️",
    "Discipline > motivation, and you have both 💪", "Habits make the human 🧱", "Consistency is your superpower ⚡",
    "Keep stacking those Ws 🏆", "Brick by brick 🧱", "Penny by penny 🪙", "Tap by tap 👆", "Row by row 📋",
    "Not all heroes wear capes. Some categorise 🦸", "Money manager of the month 🏅", "Employee of the month: you 🏆",
    "The board approves 📋", "Shareholders are pleased 📈", "Quarterly results: excellent 📊", "Audit-ready energy 🧾",
    "Balance sheet bestie ⚖️", "Profit and vibes 📈", "Assets: organised. Liabilities: none (emotionally) 💅",
    "Bull run on productivity 🐂", "Your focus is up 200% 📈", "Portfolio of good habits 💼", "Diversified into discipline 📊",
    "Compound habits, compound wealth 🌳", "SIP: Sorting In Progress 📈", "FD: Focus Deposited 🏦", "EMI: Every Moment Impressive ✨",
    "KYC: Know Your Categories 🪪", "OTP: Organised, Tidy, Productive 🔢", "GST: Getting Stuff Tidied 🧹", "CIBIL score of vibes: 900 💯",
    "Ledger looking more premium than a credit card 💳", "Black-card energy 🖤", "Platinum-tier organising 💎",
    "Cashback on effort: clarity 💰", "Reward points: unlocked 🎁", "Your money is finally talking sense 🗣️",
    "Today's horoscope: organised 🔮", "Mercury isn't in retrograde, your ledger is in order 🪐", "The stars say keep sorting ✨",
    "Universe approves of this ledger 🌌", "Cosmic level clarity 🌠", "Good karma, good books 🙏",
    "Breathe in clarity, breathe out chaos 🌬️", "Zen and the art of categorising 🧘", "Inner peace via outer organisation 🕊️",
    "Calm money, calm mind 🌊", "Low stress, high clarity 📉📈", "Peace of mind loading ⏳", "Serenity now 🌿",
    "That's the spirit 👻", "You've got this 🤞", "Keep slaying, keep saving 💅", "Onwards and upwards 🚀", "Next! 👉",
    "Swiping right on organisation ❤️", "It's a match: you and good habits 💘", "Date night with your finances 🕯️",
    "Relationship status: committed to budgeting 💍", "Situationship? No, a real relationship with your money ❤️",
    "Your ledger left you on read? Not anymore 📩", "Notifications: all good news 🔔", "Main feed: clean ledger 📲",
    "Story-worthy productivity 📸", "Post this energy on your close friends 💚", "Reel-worthy focus 🎞️", "Viral-level discipline 🦠",
    "Trending: your organised self 📈", "For You Page: financial glow-up 📱", "Algorithm approves 🤖", "Engagement: 100% 💯",
  ],
  spend: [
    "{payee}? Let's give it a home 🏠", "Where did {amt} go? Let's find out 🔍", "{amt} at {payee}. Story time 📖",
    "{payee} said 'thanks for the {amt}' 🙏", "Okay {payee}, we see you 👀", "{amt} out the door. Which category? 🚪",
    "{payee} hit your account for {amt} 💸", "Let's label this {amt} moment 🏷️", "{payee}: friend or foe? 🤔",
    "{amt}. Necessity or treat? Be honest 😅", "Sort {payee} and keep it moving 🏃", "Who's {payee}? You know. Categorise 👇",
    "Quick one: {payee} 👆", "{amt} adventure with {payee} 🧭", "Another {payee} moment, another category 📌",
    "{payee} lives rent-free in your statement 🏠", "{amt}? Worth it? Don't answer, just categorise 🤐",
    "Money left, memories made: {payee} 📸", "{payee} gets a label. Everyone gets a label 🏷️", "{amt} spent, {payee} sorted soon ✅",
    "Paisa gaya {payee} ke paas. Category? 🤷", "{payee} ka hisaab karo 📒", "{amt} ka kharcha. Kahan? 🤔",
    "Not {payee} taking {amt} again 😭", "{payee} really said 'mine now' 💸", "{amt}: the receipt you forgot about 🧾",
    "Caught {payee} in 4K 📸", "{payee}, explain yourself 🧐", "Main character spend: {amt} at {payee} 🎬",
    "{amt} for {payee}. Iconic or chaotic? 🌀", "Tap the right box for {payee} 👇", "Small or big, {amt} gets sorted 📦",
    "{payee}: the plot thickens 🍿", "This {amt} has a story. Label it 🏷️", "Let's put {payee} in its place 📍",
    "Chalo, {payee} ko sort karo 👉", "{amt} → which bucket? 🪣", "Bucket list for {amt}: pick one 🪣",
    "{payee}? Easy one, you know this 😌", "Your {amt} at {payee} wants a category 🙋", "Every {amt} counts, even at {payee} 💯",
    "Spent {amt}. Spend 2 seconds sorting it ⏱️", "{payee} transaction has entered the chat 💬", "Breaking news: {amt} at {payee} 📰",
    "Plot twist: {payee} again 🌀", "{payee} is giving 'regular' energy 🔁", "Track {payee}, thank yourself later 🙏",
    "Ka-ching: {amt} to {payee} 🛎️", "{payee} got the bag ({amt}) 💼", "Debit alert: {amt} 🚨 (relax, just sort it)",
    "{amt} gone. Clarity incoming 💡", "Where's {payee} from again? Pick the vibe 🎨", "{payee}: tap, sort, done ✅",
    "One {payee}, one box. Simple 📦", "Give {payee} its category glow-up ✨", "{amt} said bye-bye 👋 Let's tag it",
    "Retail therapy or necessity? {amt} at {payee} 🛍️", "Budget check: {amt} at {payee} 📏", "No judgement, just categories: {payee} 🙅",
    "{payee} deserves a label too 🏷️",
  ],
  recv: [
    "Money in! {amt} from {payee} 🤑", "{payee} sent {amt}. Love that for you 💖", "Ka-ching! +{amt} 🛎️",
    "Incoming: {amt} from {payee} 📥", "{payee} really said 'here's {amt}' 🎁", "Paisa aaya! {amt} 💰",
    "Credit alert: {amt}. We love to see it 😍", "{amt} landed. Where's it from? 🛬", "{payee} blessed your account 🙏",
    "W: +{amt} from {payee} 🏆", "That {amt} credit hits different 💫", "Money moves in your favour: {amt} 📈",
    "{payee} paying up, iconic 💅", "Refund? Salary? Gift? Label this {amt} 🏷️", "Received {amt}. Main character income 🎬",
    "{amt} in the bank, vibes in the sky ☁️", "{payee} said 'take this {amt}' 🤲", "Green number alert: +{amt} 🟢",
    "Bank balance going up, love that 📈", "Plot twist: money came IN 😮", "{amt} from {payee}. Say thank you 🙏",
    "Incoming funds, incoming smiles 😁", "+{amt}. Stack it, don't splurge it 🧱", "{payee} sent love in rupees 💌",
    "Credit where credit's due: {amt} 💳", "Money said 'hi' 👋: {amt} from {payee}", "{amt} arrived like Swiggy, on time 🛵",
    "{payee} just made your day: +{amt} ☀️", "Balance glow-up: +{amt} ✨", "Yay, +{amt}! Category please 🙏",
    "The bag arrived: {amt} 💼", "{payee} chipped in {amt} 🪙", "Cash in: {amt}. Vibes in: immaculate 🌈",
    "Income check: +{amt} from {payee} ✅", "{amt} credited. Your wallet is smiling 😊", "Ooh, {amt} from {payee} 👀",
    "That's what we like to see: +{amt} 💚", "Money came home: {amt} 🏠", "+{amt}. Saving it, right? Right? 👀",
    "{payee} said 'paisa wapas' 💸",
  ],
  prog: [
    "{done} down, {left} to go 🎳", "{pct}% done. Keep going 📈", "Only {left} left. You've got this 💪",
    "{done} sorted already. Who are you? 😳", "{left} more and you're free 🕊️", "{done}/{total}. Numbers don't lie 🔢",
    "{pct}% and climbing 🧗", "{left} to go. Easy work 😌", "You've sorted {done}. Massive 🏆", "{pct}% of the way to clean books 🧼",
    "{done} done. Don't stop now 🛑❌", "Just {left} more taps 👆", "{left} left. That's like nothing 🤏", "Progress: {pct}%. Vibes: 100% 💯",
    "{done} transactions closer to clarity 🔍", "{left} remaining. Finish line visible 🏁", "{pct}% complete, 100% iconic 💅",
    "{done} sorted, {left} waiting their turn 🧍", "Look at that bar: {pct}% 📊", "{left} left in the queue 🎟️",
    "{done} Ws so far 🏆", "Counting down: {left} 🔟", "Already {done}! Speedy 🏎️", "{pct}%. Halfway is history 🕰️",
    "{left} more. Then snacks 🍿", "{done} sorted like a pro 💼", "{pct}% done, keep the streak 🔥", "{left} to go, no cap 🧢",
    "Scoreboard: {done} sorted, {left} left ⚽", "{done} done in one sitting? Elite 🪑", "{left} left. Put on a song and finish 🎧",
    "{pct}% done. Hydration break? 💧", "{done} down. Momentum is real 🌊", "{left} remain. You will not be defeated ⚔️",
    "{pct}% there. Chef's kiss 🤌", "{done} out of {total}. Wow 😮", "{left} left. Smash it 💥", "{pct}% done. Your future self waves 👋",
    "Only {left}? Child's play 🧸", "{done} cleared. Map revealed 🗺️", "{pct}% complete. Loading legend status ⏳",
    "{left} to sort. Main character finale soon 🎬", "{done} done, {left} to go, 0 stress 🧘", "{pct}%! Look at you go 🏃",
    "{left} more to clean books 🫧", "{done} tagged. Ledger looking fresh ✨", "Progress report: {pct}%. Grade: A+ 📝",
    "{left} left. Bas ho gaya almost 🤏", "{done} done. Chai break deserved ☕", "{pct}% done. Ekdum solid 👌",
  ],
};

const PLAIN = {
  start: "Let's start categorising.", early: "Good progress.", half: "Halfway there.", late: "Almost done.",
  last: "Last one.", done: "All transactions in this view are reviewed.",
};

// ------------------------------------------------------------------ picking without repeats
const SEEN_KEY = "bl.cheerSeen", MEMORY = 150;
const memo = new Map();
function seen() { try { return JSON.parse(localStorage.getItem(SEEN_KEY) || "[]"); } catch { return []; } }
function remember(id) {
  const s = seen().filter(x => x !== id); s.push(id);
  localStorage.setItem(SEEN_KEY, JSON.stringify(s.slice(-MEMORY)));
}
const fill = (tpl, v) => tpl.replace(/\{(\w+)\}/g, (_, k) => v[k] ?? "");

/** One line for the card on screen. Stays the same while that card is open; a new card gets a line not seen recently. */
export function cheer({ id = "", left = 0, total = 0, payee = "", amt = "", credit = false } = {}) {
  const done = total - left, f = total ? done / total : 1;
  const stage = left === 0 ? "done" : left === 1 ? "last" : f < 0.1 ? "start" : f < 0.45 ? "early" : f < 0.7 ? "half" : "late";
  if (!genzOn()) return PLAIN[stage];
  const key = `${id}|${stage}`;
  if (memo.has(key)) return memo.get(key);
  const pools = stage === "done" || stage === "last" || stage === "start"
    ? [[G[stage], 1]]
    : [[G[stage], 0.25], [G.any, 0.4], [credit ? G.recv : G.spend, payee ? 0.2 : 0], [G.prog, 0.15]];
  const recent = new Set(seen());
  const vals = { payee: payee.length > 24 ? payee.slice(0, 22) + "…" : payee, amt, done, left, total, pct: total ? Math.floor(f * 100) : 0 };
  let line = null;
  for (let tries = 0; tries < 60 && !line; tries++) {
    let r = Math.random() * pools.reduce((a, p) => a + p[1], 0), pool = pools[0][0];
    for (const [p, w] of pools) { if ((r -= w) <= 0) { pool = p; break; } }
    const tpl = pool[Math.floor(Math.random() * pool.length)];
    if (!recent.has(tpl) || tries > 50) line = tpl;
  }
  remember(line);
  const out = fill(line, vals);
  memo.set(key, out);
  return out;
}

export const PHRASE_COUNT = Object.values(G).reduce((a, p) => a + p.length, 0);
