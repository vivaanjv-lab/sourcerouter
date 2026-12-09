from . import hn, github, stackoverflow, reddit, web, social

READERS = {
    "hn": hn.read,
    "github": github.read,
    "stackoverflow": stackoverflow.read,
    "reddit": reddit.read,
    "web": web.read,
    "social": social.read,
}
