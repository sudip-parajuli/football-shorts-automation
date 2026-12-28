"""Preserve an explicit football variant without relaxing the unrelated-sport filter."""
import re

BEACH = frozenset(('beach socca', 'beach soccer', 'beach football', 'sand soccer'))
FUTSAL = frozenset(('futsal', 'futbol sala', 'indoor football', 'indoor soccer', 'seven-a-side', 'five-a-side'))
WOMEN = frozenset(('women', 'woman', 'female', 'ladies', 'girls', 'nwsl', 'wsl', 'nwt', "women's national", 'women football', 'women soccer', 'womens'))

def has_term(value, term):
    return bool(re.search(r'(?<!\w)' + re.escape(term) + r'(?!\w)', value, re.I))

def scope_for(text):
    text = str(text or '').lower()
    return ('beach' if any(has_term(text, key) for key in BEACH)
            else 'futsal' if any(has_term(text, key) for key in FUTSAL)
            else 'women' if any(has_term(text, key) for key in WOMEN)
            else 'standard')

def permitted_keywords(scope):
    return {'beach':BEACH, 'futsal':FUTSAL, 'women':WOMEN}.get(scope, frozenset())

def search_suffix(scope):
    return {'beach':'beach soccer', 'futsal':'futsal football', 'women':"women's association football soccer"}.get(scope, 'association football soccer men')

def negative_suffix(scope):
    result='-nfl -american -rugby -gridiron -cricket -hockey'
    if scope!='women': result+=' -women -nwsl -wsl'
    if scope!='beach': result+=' -beach'
    if scope!='futsal': result+=' -futsal'
    return result
