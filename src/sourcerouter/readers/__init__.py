from . import hn, github, stackoverflow, reddit, web, social, youtube, monid

# monid is deliberately absent: it is an optional hosted fallback the reddit and youtube readers
# call only when SOURCEROUTER_MONID=1 and their own read came back empty. It is never a route.
READERS = {
    "hn": hn.read,
    "github": github.read,
    "stackoverflow": stackoverflow.read,
    "reddit": reddit.read,
    "web": web.read,
    "social": social.read,
    "youtube": youtube.read,
}
