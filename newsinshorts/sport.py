"""Which sport a story is about, so its reel shows that sport's ground, court or equipment and nothing else.

A football story once ran over a cricket ground, a parliament and a newspaper press. The section of the outlet's own web
address says the sport most reliably, then the headline, then the text. Each sport has its own scene in
config/library.yaml. When no sport is clear, neutral sport pictures are used: lights, empty seats, a trophy."""
import re
from urllib.parse import urlsplit

ANY = "sports arena"
# scene in the library: (the section in a web address, words in a headline or text)
SPORTS = {
    "american football field": (r"nfl|american-football", r"nfl|super bowl|touchdowns?|quarterbacks?|american football|wide receiver"),
    "rugby pitch": (r"rugby(?:-union|-league)?", r"rugby|six nations|scrums?|fly-half|scrum-half|hooker|prop|lock forward|saracens|all blacks|wallabies|springboks|super league|british (?:and|&) irish lions|twickenham"),
    "cricket ground": (r"cricket|ipl", r"cricket\w*|test match|wickets?|odis?|t20i?s?|ipl|ashes|bcci|ranji|batsm[ae]n|batters?|bowlers?|spinners?|innings|boxing day test"),
    "football pitch": (r"football|soccer|premier-league|champions-league", r"football\w*|soccer|premier league|champions league|europa league|la liga|serie a|bundesliga|ligue 1|mls|isl|fifa|uefa|afcon|fa cup|carabao|goalkeepers?|strikers?|midfielders?|relegation|hat-?trick|penalty shoot-?out|"
                       r"man(?:chester)? (?:utd|united|city)|liverpool|arsenal|chelsea|tottenham|spurs|everton|newcastle|aston villa|nottingham forest|west ham|real madrid|barcelona|atletico|bayern|dortmund|juventus|inter milan|ac milan|psg|messi|ronaldo|mbapp[eé]|haaland"),
    "tennis court": (r"tennis", r"tennis|grand slam|wimbledon|(?:australian|french|us) open|roland garros|atp|wta|davis cup|djokovic|alcaraz|sinner|sabalenka|swiatek|gauff"),
    "badminton court": (r"badminton", r"badminton|shuttlers?|bwf|thomas cup|uber cup|sindhu|lakshya sen|satwik\w*"),
    "table tennis": (r"table-tennis", r"table tennis|paddlers?|ittf|wtt"),
    "basketball court": (r"basketball|nba", r"basketball|nba|wnba|euroleague|lakers|celtics|warriors|knicks"),
    "ice hockey rink": (r"ice-hockey|nhl", r"ice hockey|nhl|stanley cup|pucks?"),
    "hockey pitch": (r"hockey", r"(?<!ice )hockey|fih|drag-?flick\w*"),
    "volleyball court": (r"volleyball", r"volleyball"),
    "kabaddi mat": (r"kabaddi", r"kabaddi|pkl"),
    "wrestling mat": (r"wrestling", r"wrestl\w+"),
    "boxing ring": (r"boxing|mma|ufc", r"box(?:ing|ers?)(?! day)|heavyweight|knock-?out punch|ufc|mma|bouts?|wbc|wba"),
    "racing circuit": (r"formula-?1|f1|motorsport", r"formula (?:1|one)|f1|grand prix|motorsport|verstappen|hamilton|norris|leclerc|nascar|indycar|le mans|rally"),
    "motorcycle racing": (r"motogp|motorcycling", r"motogp|superbikes?|motorcycle rac\w+|marc marquez|bagnaia"),
    "runners": (r"athletics", r"athletics|marathon\w*|sprint(?:er|ers|s)?|hurdl\w+|javelin|long jump|high jump|pole vault|shot put|decathlon|[1-9]\d{2,3} ?m(?:et(?:re|er)s)?|neeraj chopra"),
    "cyclists": (r"cycling", r"cycling|cyclists?|tour de france|giro|vuelta|velodrome|peloton|pogacar"),
    "swimming pool": (r"swimming|aquatics", r"swim\w*|freestyle|butterfly|backstroke|breaststroke|aquatics|diving"),
    "golf course": (r"golf", r"golf\w*|ryder cup|pga|liv golf|the masters|birdies?|mcilroy|scheffler"),
    "baseball field": (r"baseball|mlb", r"baseball|mlb|world series|home runs?|yankees|dodgers"),
    "dartboard": (r"darts", r"darts|pdc|luke littler|oche"),
    "snooker table": (r"snooker|billiards", r"snooker|billiards|the crucible"),
    "gymnastics hall": (r"gymnastics", r"gymnast\w*|simone biles|vault final|uneven bars"),
    "ski slope": (r"winter-sports|skiing|winter-olympics", r"ski(?:ing|er|ers)?|slalom|biathlon|snowboard\w*|ski jump\w*"),
    "weightlifting": (r"weightlifting", r"weightlift\w*|snatch|clean and jerk|mirabai"),
    "archery range": (r"archery", r"archer\w*|recurve"),
    "horse racing": (r"horse-racing|racing", r"horse rac\w+|jockeys?|derby winner|steeplechase|grand national|cheltenham|ascot"),
    "chess board": (r"chess", r"chess|grandmasters?|fide|gukesh|carlsen|praggnanandhaa|candidates tournament"),
}
SPORTS = {k: (re.compile(rf"(?:^|/)(?:{u})(?:/|$)", re.I), re.compile(rf"(?<!\w)(?:{w})(?!\w)", re.I)) for k, (u, w) in SPORTS.items()}
HOSTS = {"chessbase.com": "chess board", "fide.com": "chess board", "espncricinfo.com": "cricket ground"}


def about(story):
    """True for a sport story: the feed's topic says so, or the headline does."""
    from . import ai
    if story.get("domain") in ("AI", "Trending"):          # "an AI that plays chess" is an AI story
        return False
    title = story.get("title") or story.get("hook") or ""
    return "sports" in (story.get("topics") or [])[:2] or ai.sport(title)


def setting(story):
    """The library scene of the story's sport, ANY when it is sport but not clear which, or None for other stories."""
    if not about(story):
        return None
    title = " . ".join([story.get("title") or "", story.get("hook") or ""] + [s.get("title") or "" for s in story.get("sources") or []])
    text = " . ".join(b["text"] for b in story.get("beats") or [])
    points = dict.fromkeys(SPORTS, 0)
    for s in story.get("sources") or []:
        u = urlsplit(s.get("url") or "")
        for host, scene in HOSTS.items():
            points[scene] += 5 * ((u.hostname or "").removeprefix("www.").removeprefix("en.") == host)
        for scene, (section, _) in SPORTS.items():
            points[scene] += 5 * bool(section.search(u.path))
    for scene, (_, words) in SPORTS.items():
        points[scene] += 3 * len({m.lower() for m in words.findall(title)}) + len({m.lower() for m in words.findall(text)})
    best = max(points, key=points.get)
    return best if points[best] >= 2 else ANY
