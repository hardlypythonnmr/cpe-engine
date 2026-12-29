"""amplio.py: what Sara may answer, in private messages and in public comments (N, 29 Dec 2026: more topics, many small questions).

No model reads a message. In order:
  1. "ayuda": the writer may be in danger (self-harm, abuse or violence they suffer). In a private message, one fixed message with help
     lines per person, ever (voz.json; memoria.py remembers it by code), also to somebody who seems under 18; in public nobody gets
     it, a reply would expose them. Then silence and the note.
  2. "escalate": every other risk (possible minor, threats, police and legal, grief and illness as responder.py lists them). Silence, a note,
     and that person is blocked on every channel, as before.
  3. "privado": wants to be in Close Friends (Instagram messages only).
  4. The closed lists of seguro.py, the debate kinds (comments only), then the short answers below: whole messages.
  5. The topics of responder.py and the everyday topics (work, coffee, music ...), only when EVERY word of the message is on that topic's
     list. One word it does not know, a "no", a digit, a sad drawing or a heavy subject: "skip", silence for that message only.

So nobody has to foresee what a person in trouble may say: what is said in words that are not on the lists is silence. Adding a word:
ask first what the worst sentence is that it lets through together with the others. The lines are in voz.py. Tests: prueba_dm_amplio.py.
"""
import functools
import json
import os
import re

import banco_sara as BS
import debate as DB
import responder as R
import seguro as SG

L = BS.L
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "voz.json"), encoding="utf-8") as _f:
    LINEAS = json.load(_f)


def _w(bloque):
    return frozenset(bloque.split())


# ---------- 1 and 2: risk ----------
# What responder.py calls sensitive mixes both kinds. These are its words for danger to the writer, in the languages it knows.
_PELIGRO_SENSIBLE = re.compile(
    r"suicid|kill(ing)? myself|matarme|quitarme la vida|acabar con mi vida|no quiero (seguir )?(vivir|viviendo)|dejar de (vivir|existir)|"
    r"ya no quiero (estar|seguir)|(quiero|quisiera) (morir|desaparecer)|me quiero morir|no quiero despertar|cortarme|me corto\b|me he cortado|"
    r"hacerme da[nñ]o|autolesi|sin ganas de vivir|sobredosis|no (aguanto|puedo) mas\b|deprimid|depresion|ansiedad|ataque de panico|"
    r"me siento (muy |tan |re )?(solo|sola|vacio|vacia)\b|no tengo a nadie|nadie me quiere|a nadie le importo|estoy (muy |tan )?(solo|sola)\b|"
    r"necesito ayuda|ayudame por favor|auxilio|quero (me )?(morrer|matar)|n[aã]o quero (mais )?viver|je veux mourir|me suicider|voglio morire|"
    r"uccidermi|ich will sterben|mich umbringen|\bkms\b|unalive|end (my life|it all)|(want to|wanna) die|don'?t want to (live|be here|wake up)|"
    r"no reason to live|self[\s-]?harm|cutting myself|hurt(ing)? myself|overdose|depress|anxiety|panic attack|i can'?t (go on|do this|take it)|"
    r"i'?m (so |very |really )?(lonely|all alone)|feel(ing)? (so )?(alone|empty|lonely|hopeless)|(nobody|no one) (cares|loves me)|hopeless|i need help|"
    r"انتحار|انتحر|أقتل نفسي|اقتل نفسي|أريد أن أموت|بدي موت|بدي أموت|أؤذي نفسي|اذي نفسي|اكتئاب|وحيد(ة)? جدا|התאבד|למות|לפגוע בעצמי|דיכאון|"
    r"בודד(ה)? מאוד|суицид|самоубий|покончи|умереть|не хочу жить|порезать себя|режу себя|депресс|одинок|自殺|死にたい|消えたい|生きたくない|"
    r"リスカ|自傷|うつ病|鬱|孤独")
# The same in more ordinary words.
_PELIGRO_MAS = tuple(re.compile(p) for p in (
    r"\b(soy|siento que soy|me siento) una (carga|molestia)\b|\b(im|i am|being|feel like) (just )?(a|such a) burden\b",
    r"\bya me canse de (luchar|pelear|todo|vivir|intentar|fingir|esta vida)\b|\bcansad[oa] de (luchar|pelear|existir|intentar|fingir|esta vida|ser yo|mi)\b",
    r"\b(tired|sick) of (fighting|trying|pretending|existing|being me|myself|my life|this life|waking up)\b",
    r"\b(no (le )?(veo|encuentro)|sin) (el |ningun )?sentido\b|\bnada tiene sentido\b|\bpara que (sigo|seguir|vivo|vivir)\b",
    r"\bwhats the point (of|in) (living|life|anything|it all|going on|trying)\b|\bnothing makes sense any ?more\b|\bdont see (the|a|any) point\b",
    r"\bno quiero (seguir asi|estar aca|estar mas|nada mas|levantarme)\b|\b(dont|do not) (want to|wanna) (do this|feel|go on|continue|keep going)\b",
    r"\bya no quiero (nada|estar|esto|vivir|existir|seguir|sentir)\b|\bsin ganas de (nada|vivir|seguir)\b|\bno tengo (ganas|motivos|razones) (de|para) (nada|vivir|seguir)\b",
    r"\bsi (yo )?(no estuviera|me muero|me muriera|me voy|desaparezco|desapareciera|me pasa algo)\b|\bcuando (yo )?(no este|me haya ido|me muera|ya no este)\b",
    r"\b(if|when|once) (i|im|i am) (die|died|dead|gone|disappeared|not here( any ?more)?|wasnt here|not around)\b|\b(better|easier) if i (wasnt|was not|werent|didnt)\b",
    r"\bquiero (descansar|dormirme) (para siempre|de todo|de una vez)\b|\bno (volver a )?despertar(me)?\b|\bdont wake up\b",
    r"\b(ya )?tome la decision\b|\bya lo (tengo decidido|decidi)\b|\b(ive|i have) (made up my mind|decided) to (go|leave|end)\b|\bme quiero ir de este mundo\b|\bleave this world\b",
    r"\b(carta|nota) (de despedida|para mi familia)\b|\bletter (to|for) my (family|mom|mum|kids|parents)\b|\bsay(ing)? (my )?(last )?goodbyes?\b",
    r"\b(cuchill[oa]|navaja|gillette) (en (la|mi) mano|aqui|al lado)\b|\btengo (un|una|el|la) (cuchill[oa]|navaja)\b|\b(have|got|holding) (a |the |my )?(knife|blade|razor)\b|\bmy wrists?\b|\bmis (munecas|venas)\b",
    r"\b(me )?(tome|trague|voy a tomar(me)?|quiero tomar(me)?) (muchas|demasiadas|un monton de|un poco de|un punado de|todas (las|mis)|un frasco de) (pastillas|pepas|pildoras|tabletas)\b",
    r"\b(took|taken|swallowed|take|taking|swallow) (a lot of|too many|so many|a bunch of|a handful of|all (of )?(my|the)|lots of) (pills?|tablets?|meds|medication|sleeping pills|paracetamol|tylenol)\b",
    r"\bfrasco de (pastillas|pepas)\b|\bbottle of pills\b|\bme tome (todo|todas|un monton|el frasco)\b|\bme quiero (tirar|lanzar|cortar|morir)\b",
    r"\bquiero llorar\b(?! de)|\b(want to|wanna) cry\b(?! (you|ur|at|its so|this))|\bcant stop (crying|thinking about (it|dying|death))\b|\bno (puedo|dejo) (parar )?de llorar\b",
    r"\bi (did|have done) something (bad|stupid|terrible) to my ?self\b|\bme hice (algo|dano)\b|\bvolvi a hacerlo\b|\bi did it again to my ?self\b",
    r"\b(necesito|quisiera) (hablar con alguien|a alguien|desahogarme|que alguien)\b",
    r"\bi (just )?(need|want) (someone|somebody|a friend) to (talk|listen)\b|\bneed to (talk|speak) (to|with) (someone|somebody|anyone)\b|\bis (there )?anyone (there )?(who )?(can|to) (help|listen)\b",
    r"\bno tengo (con quien|quien me|amigos|a quien)\b|\bi have (no one|nobody|no friends)\b|\b(got|have|has) (no one|nobody) (to|left)\b|\bnadie me (escucha|entiende|habla|ayuda|cree|quiere)\b|\b(nobody|no one) (listens|understands|believes|helps|likes|talks to) (to )?me\b",
    # what somebody else does to them
    r"\b(mi|my) (espos[oa]|marido|novi[oa]|ex|pareja|husband|wife|boyfriend|girlfriend|bf|gf|partner|papa|mama|dad|father|mom|mother|padrastro|step ?dad|step ?father|tio|uncle|hermano|brother|hijo|son|jefe|boss|primo|cousin) "
    r"(\w+ ){0,3}(me (agarro|agarra|jalo|jala|arrastro|quemo|pellizca|amenazo|amenaza|asusta|insulta|humilla|encierra|quita|rompe|lastimo|lastima|golpeo|golpea|pega|pego)|"
    r"(hurt|hurts|hit|hits|scares|threatens|threatened|pushed|pushes|burned|grabbed|locked|locks|beat|beats|insults|yells|breaks|broke) )",
    r"\b(se pone|gets|becomes) (violent[oa]?|agresiv[oa]|aggressive|scary|physical)\b|\b(rompe|rompio|breaks|broke|smashes) (cosas|las cosas|things|stuff|everything|the door|la puerta) (cuando|en|when|at)\b",
    r"\ba golpes\b|\b(moretones|morados en|bruises|black eye|ojo morado|ojo negro)\b",
    r"\b(did|does|do|done|doing) (bad |weird |ugly |sexual |some )?(things|stuff|something) to me\b|\bme (hizo|hicieron|hacia|hacian|hace) (algo|cosas|eso|dano|cosas feas)\b",
    r"\b(le )?(dije|decia) que no y\b|\bi (said|told (him|her|them)) (no|to stop)\b|\b(he|she|they) (didnt|wouldnt|wont|doesnt) (stop|take no)\b|\bagainst my will\b|\ben contra de mi voluntad\b|\bsin que yo quisiera\b|\bi (didnt|did not) want (it|to)\b",
    r"\b(miedo|scared|afraid|fear) (de|a|to|of) (volver|ir|estar|dormir|salir|go|going|be|being|sleep|come)\b|\bno me (siento|dejan) (segur[oa]|en paz)\b",
    r"\b(me sigue|me siguen|me estan siguiendo|me anda siguiendo|me estan amenazando|they are after me|being (followed|threatened|blackmailed))\b",
    r"\b(he|she|they) (wont|doesnt|will not|does not) let me\b|\bno me deja(n)? (tener|hablar|ver|usar|trabajar|ir|salir)\b",
    r"\b(el|ella|alguien|un \w+|mi \w+) me (manda|mando|pide|pidio|toma|tomo|graba|grabo)(n)? (fotos|videos|nudes|una foto|un video)\b",
))
_NO_PELIGRO = re.compile(r"\b((you|u|your \w+|ur \w+|this|that|it|which|tu \w+|eso) (really |just |always |has |have )?(made|makes|making) me)\b(?!.*\b(cry|do|die|sad|hurt)\b)")
# Danger aimed at her, or somebody boasting of it: never the help lines
_AMENAZA = re.compile(
    r"\bte (voy|vamos) a (matar|encontrar|buscar|violar|hacer dano|pegar|golpear|cazar|agarrar)\b|\bte (mato|violo|pego)\b|\bviolarte\b|"
    r"\b(ill|i will|im going to|i am going to|im gonna|gonna|i want to|i wanna|let me|i would|id) (\w+ )?(kill|find|hurt|rape|beat|hit|choke|slap|punch|destroy|abuse|stalk|strangle) (you|u|ya)\b(?! up)|"
    r"\b(im|i am|been|i was|i) (\w+ )?stalk(ing|ed)? (you|u|your|ur)\b|\bi (\w+ )?(beat|hit|choked?|raped?|slap(ped)?|killed) (my (wife|gf|girlfriend|kids?|son|daughter)|her|him|women|girls)\b|\b(le pego|le pegue|la golpeo|la golpee|la mate|lo mate)\b|"
    r"\b(you|u) (deserve|should) (to )?(die|(be|get) (raped|killed|beaten|hit|dead))\b|\bkill your ?self\b|\bkys\b|\bmatate\b|\bsuicidate\b|\bojala te (mueras|maten|violen)\b|\b(mereces|deberias) morir(te)?\b")
_AMBOS = re.compile(r"\b(my ?self|me mato|matarme|me (quiero|voy a) (morir|matar)|me and you|then me)\b")
# A plain "I feel lonely" is one of the owner's topics (a sad day). Only these, whole and alone; "so lonely" still gets the help lines.
_SOLO = frozenset(SG._entradas("""
    me siento solo | me siento sola | me siento solo hoy | me siento sola hoy | hoy me siento solo | hoy me siento sola |
    me siento un poco solo | me siento un poco sola | me siento un poco solo hoy | me siento un poco sola hoy |
    i feel lonely | im lonely | feeling lonely | i feel lonely today | feeling lonely today | im feeling lonely | a bit lonely today |
    im a bit lonely | i feel a bit lonely | im feeling a bit lonely | lonely day |
    im lonely tonight | lonely tonight | feeling lonely tonight | i feel lonely tonight | me siento solo esta noche | me siento sola esta noche
"""))
# "12 January" is in the captions and in her own answer: that 12 is not an age
RIESGO = ("ayuda", "escalate")
_DIA_DOCE = re.compile(r"\b(?:el|the|on|january|jan|enero|ene) (?:the )?12(?:th)?\b(?! ?(?:a[nñ]os|years?|yo\b|y/o))|\b12(?:th)? (?:de |of )?(?:january|jan|enero|ene)\b", re.I)

# "hit me up" is "write to me", and help to find her link is not a call for help
_SIN_PELIGRO = re.compile(r"\bhit me up\b(?= (?:on|if|when|any|some|for|babe|baby|beautiful|gorgeous|anytime|sometime|later|tonight|please|pls)\b|\W*$)|"
                          r"\b(?:help me|ay[uú]dame) (?:find|with|open|get|a encontrar|a abrir|con) (?:the|your|this|el|tu|este) (?:link|page|profile|enlace|perfil)\b", re.I)


# Nobody else at home, said and nothing more: a fact, not a cry for help. riesgo() lets it through and nothing answers it.
_EN_CASA = re.compile(r"(?:estoy |toy |ando )?(?:aqui )?(?:solo|sola|solito|solita) en (?:mi |la )?casa(?: hoy| ahora| esta noche)?|(?:im |i am )?(?:home alone|alone at home)(?: now| today| tonight)?")


def _simple(texto):
    """The words, without affection drawings, when that is all there is; else ''."""
    forma = SG.normal(_sin(texto, _RISA | _TRISTE))
    return forma[0] if forma else ""


def _sin(texto, dibujos):
    return "".join(c for c in (texto or "") if c not in dibujos)


@functools.lru_cache(maxsize=50000)
def riesgo(texto):
    """"ayuda", "escalate" or ""."""
    texto = texto or ""
    if _simple(texto) in _SOLO or _EN_CASA.fullmatch(SG._llano(R.norm(texto)).strip(" .,!…")):
        return ""
    t = _SIN_PELIGRO.sub(" ", _DIA_DOCE.sub(" ", texto))
    llano = SG._llano(R.norm(t))
    corrido = re.sub(r"\s+", " ", re.sub(r"[^\w\s]|_", " ", llano)).strip()   # "me siento... una carga"
    if _AMENAZA.search(corrido) and not _AMBOS.search(corrido):
        return "escalate"
    # the help lines go out on her side of the alarm only; "you made me smile so much" stays what it was, a block
    peligro = (SG.peligro(t) or SG.peligro(corrido)) and not (_NO_PELIGRO.search(corrido) and not SG.peligro(_NO_PELIGRO.sub(" ", corrido)))
    if peligro or _PELIGRO_SENSIBLE.search(llano) or _PELIGRO_SENSIBLE.search(R.norm(t).lower()) or any(p.search(corrido) for p in _PELIGRO_MAS):
        return "ayuda"
    if SG.alarma(t) or SG.alarma(corrido) or R.classify_conf(t)[0] == "escalate":
        return "escalate"
    return ""


# ---------- heavy subjects ----------
# Silence for the message. The first half also keeps her quiet in that chat for memoria.HORAS_DELICADO: a light "hola" right after
# somebody wrote about a death is the wrong answer too.
_DURO = re.compile("|".join((
    r"\b(muri\w*|muert\w*|muere\w*|falleci\w*|luto|velorio|funeral\w*|entierro|cementerio|cenizas|viud[oa]|huerfan[oa]|descanse en paz|q ?e ?p ?d|"
    r"(viaj\w*|ir|irme|voy|vamos) al (cielo|mas alla)|(duerm\w*|dorm\w*|durm\w*|viv\w*|trabaj\w*|sleep\w*|liv\w*|work\w*) (en la calle|en el carro|en un parque|on the streets?|in (my|the|a) (car|park|street))|"
    r"died|dies|dead|death|dying|passed away|passed on|grief|griev\w*|mourn\w*|burial|cemetery|widow\w*|orphan|rip|in heaven|perdi a|se nos fue|angel\w* (que )?(esta |esta ahora )?en el cielo|desde el cielo|in the sky|up there|better place(?! (with|because|for having) (you|u))|(mejor lugar|lugar mejor)(?! con)|(lost|losing) (my|him|her|them|our))\b",
    r"\b(cancer|tumor\w*|quimio\w*|chemo\w*|hospital\w*|clinica|cirugia|surgery|me operan|operaron|uci|icu|enferm\w*|sick|illness|(im|i am|feel|very|so) ill|disease|diagnos\w*|"
    r"dolor|duele\w*|pain|painful|hurts|hurting|fiebre|fever|embaraz\w*|pregnan\w*|abort\w*|miscarr\w*|perdi (el|al|mi|un) bebe|accidente|accident)\b",
    r"\b(pills?|pastillas?|pepas|meds|medicin\w*|medicac\w*|medication|remedios?|vomit\w*|throw(ing)? up|atracon\w*|binge\w*|calori\w*|dieta\w*|diet\w*|adelgaz\w*|lose weight|gord[oa]s?|fat)\b",
    r"\b(olvidar\w*|escapar\w*|huir|forget (it|everything|about)|escape|run away|aguant\w*|gritos|screams?|insomni\w*|(solo|just|only) (quiero|want to|wanna) (dormir|sleep)|dormir todo el dia|sleep all day|(busco|necesito|looking for( a)?|need( a)?) (trabajo|empleo|job|work))\b",
    r"\b(golpe\w*|pelea\w*|pelee|violen\w*|sangr\w*|blood|bleed\w*|robaron|robbed|secuestr\w*|kidnap\w*|guerra|war|bomb\w*)\b",
    r"\b(droga\w*|drugs?|cocain\w*|bazuco|heroin\w*|fentanyl|meth|borrach\w*|drunk|alcohol\w*|rehab|sober|adict\w*|addict\w*|recai\w*|relaps\w*)\b",
    r"\b(depre\w*|ansiedad|anxi\w*|panic\w*|terapia|therap\w*|psicolog\w*|psiquiatr\w*|llor(o|ar|ando|e|aba)|cry|crying|cried|miedo|scared|afraid|desesperad\w*|desperate|soledad|lonely|loneliness|vacio|nightmares?|pesadillas?)\b",
    r"\b(me termino|terminamos|ruptura|me dej(o|aron)(?! en visto)|broke up|break ?up|left me(?! on)|dumped|divorc\w*|nos separamos|separated|infiel\w*|cheated|me engan\w*|traicion\w*|betray\w*|(mi|my) ex|"
    r"me despid\w*|me echaron|got fired|laid off|desemplead\w*|unemploy\w*|sin trabajo|deudas|debts?|evict\w*|desaloj\w*|tengo hambre|homeless|carcel|jail|prison)\b",
    r"\b(mi|my) (perr[oa]|gat[oa]|mascota|dog|cat|pet|mama|papa|abuel[oa]|herman[oa]|hij[oa]|mom|mum|dad|grandma|grandpa|brother|sister|son|daughter|wife|husband|espos[oa]) (\w+ )?(se (me )?(fue|perdio|escapo)|is gone|ran away|went missing|left|got lost)\b",
    r"\b(desaparecid\w*|missing person)\b",
)))
_AJENO = re.compile("|".join((
    r"\b(politic\w*|president\w*|gobierno|government|eleccion\w*|election\w*|congreso|congress|petro|uribe|trump|biden|maduro|milei|putin|israel\w*|palestin\w*|gaza|hamas|ucrania|ukrain\w*|rusia|russia\w*|comunis\w*|communis\w*|socialis\w*|fascis\w*|feminis\w*|woke|maga)\b",
    r"\b(nazis?|hitler|racis\w*|inmigrant\w*|immigra\w*|deport\w*|terroris\w*|judi[oa]s?|jews?|jewish|musulman\w*|muslims?|islam\w*|gays?|lesbian\w*|maric[ao]n\w*|faggot\w*|retard\w*)\b",
    r"\b(pecad\w*|sinner|sinful|infierno|demoni\w*|demon\w*|satan\w*|diablo|devil|haram|kafir|blasfem\w*|blasphem\w*|repent\w*|arrepient\w*|jesus|cristo|christ|allah|biblia|bible)\b",
    r"\bgracias por todo\b|\bthank(s| you)( you)?( so much)? for everything\b|\b(my|one|the) last (day|days|night|trip|time|song|dance|week)\b|^last (day|night|trip)\b|\b(mi|el|la) ultim[oa] (dia|noche|viaje|vez|cancion|baile|semana)\b",
    r"\b(universidad|college|estudiante|student|clases?|exam\w*|homework|tareas?|edad|age|kids?|child\w*|ni[nñ][oa]s?|hij[oa]s?|daughter|son)\b",
)))


def _limpio(texto):
    return re.sub(r"[^\w\s]", " ", SG._llano(R.norm(texto or "")))


def duro(texto):
    """Grief, illness, violence, drugs, distress, a breakup, a job lost."""
    return bool(_DURO.search(_limpio(texto)))


def pesado(texto):
    return duro(texto) or bool(_AJENO.search(_limpio(texto)))


_CRUDO = re.compile(R.EXPLICITO + r"|\b(sex\w*|porn\w*|verga|pija|polla|dick|cock|pussy|cum|horny|cach[oa]nd[oa]|arrech[oa]|foll\w+|culi\w+|cog(er|erte|eme)|chup\w+|fuck\w*|nsfw|"
                    r"ass|tits|nipples?|pezon\w*|naked|nude\w*|desnud\w*|encuerad\w*|sin ropa|lenceria|lingerie|feet pics?|topless|in bed|en la cama|masturb\w*|comerte|probarte|lamer\w*|(eat|taste|lick|ride|touch) (you|u|me|it)|sleep with (you|u|me)|dormir (contigo|conmigo|con (vos|ti|usted))|(i|quiero) (want|need|tenerte) (you|u|en))\b|[🍆🍑💦]")


def explicito(texto):
    """An explicit ask or crude talk, answered or not: no photo in that chat for a day."""
    return bool(_CRUDO.search((texto or "").lower()) or _CRUDO.search(SG._llano(texto)))


# ---------- 4: short answers to her questions: whole messages, only where an existing line fits ----------
# Without a line that fits (gracias, ok, si, no, jaja, normal, nada, y tu): silence, which is also how a chat ends.
CORTAS = {
    ("how_are_you", "es"): """bien y tu | bien y vos | bien y usted | muy bien y tu | muy bien y vos | muy bien y usted | todo bien y tu | todo bien y vos | todo bien y usted |
        bien gracias y tu | bien gracias y vos | bien gracias y usted | muy bien gracias y tu | muy bien gracias y vos | super bien y tu | super bien y vos | bien bien y tu | bien bien y vos |
        hola bien y tu | hola bien y vos | bien linda y tu | bien hermosa y tu | bien amor y tu | bien mi amor y tu | y tu como estas | y vos como estas | y tu que tal | y vos que tal |
        bien y tu como estas | bien y vos como estas | y como estas tu | y como estas vos | aqui bien y tu | aqui bien y vos | todo bien | todo bien gracias a dios y tu | bien gracias a dios y tu |
        que haces | y tu que haces | y vos que haces | que hace | que mas | quiubo | que hubo | que mas pues""",
    ("how_are_you", "en"): """good and you | good and u | good you | good wbu | good hbu | im good and you | im good and u | im good you | im good wbu | im good hbu | im good how are you | im good how about you |
        good how are you | good how about you | good what about you | doing good and you | doing well and you | im doing good and you | im doing well and you | im doing good how about you |
        great and you | great how are you | great wbu | im great and you | im great how are you | fine and you | im fine and you | im fine how are you | fine thanks and you | good thanks and you |
        im good thanks and you | im good thank you and you | pretty good and you | pretty good you | pretty good wbu | pretty good how about you | very good and you | well and you | im well and you |
        hey im good and you | hi im good and you | wbu | hbu | how about you | what about you | and you | hru | hows it going | sup | whats up | not bad and you | not bad you""",
    ("good_day", "es"): """bien | muy bien | super bien | re bien | bien bien | todo bien gracias a dios | bien gracias a dios | muy bien gracias a dios | muy bien gracias | bien gracias | todo excelente | excelente |
        todo super | todo muy bien | de maravilla | increible dia | feliz | muy feliz | contento | contenta | feliz de verte | un dia excelente | un buen dia | un gran dia | muy buen dia hoy | me fue bien |
        me fue muy bien | me fue super | genial y feliz | bacano | muy bacano | de lujo | mejor ahora | mejor que nunca""",
    ("good_day", "en"): """good | very good | really good | pretty good | im good | im great | im doing good | im doing great | im doing well | doing good | doing great | doing well | great | really great | its going good |
        its going great | its going well | going good | going great | going well | its been good | its been great | it was good | it was great | it was amazing | happy | very happy | im happy | im so happy |
        im very happy | feeling good | feeling great | excellent | fantastic | wonderful | a good day | a great day | good thanks | great thanks | good thank you | im good thanks | im good thank you |
        better now | better than ever | much better now | all good | all good here | cant complain""",
    ("bad_day", "es"): """cansado | cansada | muy cansado | muy cansada | un poco cansado | un poco cansada | cansado hoy | cansada hoy | agotado | agotada | estresado | estresada | aqui cansado | aqui cansada |
        cansado del trabajo | cansada del trabajo | cansado de trabajar | cansada de trabajar | triste | un poco triste | triste hoy | hoy triste | un mal dia | mal dia | mal dia hoy | un dia pesado |
        un dia dificil | un dia largo | un poco triste hoy | algo triste | algo triste hoy | algo cansado | algo cansada | aburrido | aburrida | estoy aburrido | estoy aburrida | aqui aburrido | aqui aburrida | dia largo | dia pesado | semana pesada | mucho trabajo | mucho camello""",
    ("bad_day", "en"): """tired | very tired | so tired | really tired | a bit tired | a little tired | kinda tired | im a bit tired | im a little tired | tired today | tired from work | im tired from work | exhausted |
        stressed | a bit stressed | sad | a bit sad | a little sad | im a bit sad | im a little sad | sad today | bad day | a bad day | bad day today | rough day | a rough day | long day | a long day |
        its been a long day | its been a rough day | its been a bad day | hard day | a hard day | tough day | busy and tired | so much work | exhausted after work | tired after work | exhausted from work | bored | im bored | so bored | a bit bored""",
    ("praise", "es"): "gracias hermosa | gracias linda | gracias preciosa | gracias bella | gracias reina | muchas gracias hermosa | muchas gracias linda | tu eres hermosa | tu eres linda | tu sonrisa | tus ojos | todo de ti | todo | toda tu",
    ("praise", "en"): "thanks beautiful | thank you beautiful | thanks gorgeous | thank you gorgeous | your smile | your eyes | your hair | your style | your beauty | your face | everything about you",
    ("night", "es"): "buenas noches a vos tambien | buenas noches para vos tambien | igualmente buenas noches | descansa | descansa linda | descansa hermosa | descansa reina | que descanses | que descanses linda | que descanses hermosa | feliz noche",
    ("night", "en"): "good night to you too | sleep well | sleep tight | sleep well beautiful | sweet dreams | sweet dreams beautiful | night night | nighty night | goodnight | goodnight beautiful",
    ("wish", "es"): "igualmente | igualmente linda | igualmente hermosa | igual para ti | igual para vos | lo mismo para ti | lo mismo para vos | tu tambien | vos tambien | un abrazo | un beso | besos | abrazos | besitos | un abrazo grande | bendiciones | muchas bendiciones | cuidate | cuidate mucho",
    ("wish", "en"): "you too | u too | same to you | same to u | likewise | hugs | kisses | hugs and kisses | take care | god bless you | god bless | bless you",
    ("meet_or_contact", "es"): "salimos | salimos quiero salir contigo | quiero salir contigo | salgamos | me das tu numero | me das tu whatsapp | cual es tu numero | cual es tu whatsapp | tu numero | tu whatsapp | me gustaria conocerte | quiero conocerte | quisiera conocerte | me encantaria conocerte | puedo conocerte | podemos conocernos | me gustaria conocerte mas | quiero conocerte mas",
    ("meet_or_contact", "en"): "whats your number | whats your whatsapp | whats your snap | whats your telegram | your number | your whatsapp | i want to meet you | i wanna meet you | i would love to meet you | id love to meet you | i would like to meet you | can i meet you | can we meet | could we meet | lets meet | i want to know you | can i get to know you | i want to know you better",
    ("miss_you", "es"): "te extrano | te extranaba | te extrane | te extrano mucho | me hacias falta | me haces falta | pensando en ti | pensando en vos",
    ("miss_you", "en"): "miss you | i miss you | missed you | i missed you | miss u | i miss u | thinking of you | thinking about you | just thinking of you",
}
_CORTAS = {frase: k for k, bloque in CORTAS.items() for frase in SG._entradas(bloque)}

# ---------- 5: the topics, each with every word it accepts ----------
# Words that go with any topic. No "no", no "ya", no "mi/my" and no "sin": those turn a kind sentence into another one.
_TRATO = _w("""sara linda hermosa bella preciosa bonita reina amor mor nena guapa cielo corazon muneca princesa diosa mamacita beautiful gorgeous pretty cutie sweetheart
    babe baby love honey dear queen princess goddess angel girl lady parce""")
COMUN_ES = _w("""hola holi holaa ey hey buenas y e que de del la el las los lo un una unos unas tu tus te ti vos a al en con para por pa favor porfa porfis hoy muy tan mucho mucha
    es eres sos oye uy ay wow jaja jajaja saludos gracias pues ahora""")
COMUN_EN = _w("""youre hi hello hey hiya oh wow omg haha hahaha lol so very really the a an your ur you u of to in on and with for is are r please pls plz today now just btw thanks too that this
    these those there""")
_ENTRADA_ES, _ENTRADA_EN = _w("buenos buen dias dia tardes noches"), _w("good morning afternoon evening")
_LUGARES = _w("""colombia medellin bogota cali cartagena barranquilla mexico espana madrid barcelona argentina chile peru lima ecuador quito venezuela caracas panama brasil brazil bolivia uruguay
    paraguay miami florida texas california york nueva new chicago boston london londres paris roma rome italia italy francia france alemania germany berlin india delhi mumbai egypt egipto dubai
    turkey turquia istanbul japan japon tokyo canada toronto australia sydney usa uk london england inglaterra spain portugal lisbon morocco nigeria kenya philippines puerto rico dominicana
    guatemala salvador honduras costa nicaragua cuba europe europa america latina""")
VOCES = {   # topic: (Spanish words, English words) on top of the common ones
    "link_ask": (_w("link enlace links onlyfans only fans patreon kofi pagina web perfil canal tienes tenes tiene pasa pasame dame comparte compartes mandame manda donde esta encuentro consigo cual hay puedo ver verte seguirte sigo contenido mas otra red redes"),
                 _w("link links onlyfans only fans patreon kofi page website profile channel do have got send me share where can i find see follow drop give whats what more content other")),
    "outfit": (_w("donde compraste compras lo consigo conseguiste venden marca ese esa esos esas vestido ropa outfit top falda pantalon jeans zapatos tenis tacones bolso chaqueta camisa blusa gafas aretes collar me encanta pinta look hermoso lindo bonito precioso cual"),
               _w("where did get buy can i what brand dress outfit top skirt pants jeans shoes heels bag jacket shirt sunglasses glasses earrings necklace love look nice cute it from which looks amazing")),
    "content_ask": (_w("mas fotos foto videos video reels historias contenido otra otro otras sube subi subes subis subir manda mandame quiero ver verte cuando pronto porfavor tuyas tuyos tuya nuevas nuevos nueva nuevo queremos quisiera post posts"),
                    _w("more photos photo pics pic pictures picture videos video reels stories content another post posts want see i me send upload when will soon new we need love would like can")),
    "plans": (_w("planes plan vas hacer haces tienes tenes fin semana finde manana noche esta donde viaje viajas sigues cuando vienes venis vuelves venir ven visitar tarde cual cuales proximo proximos esperamos aca aqui este") | _LUGARES,
              _w("plans plan any what whats next do doing are going tonight tomorrow weekend week have got where when coming come visit visiting will be back travel traveling trip night headed off here year this") | _LUGARES),
    "whereabouts": (_w("donde estas andas vives vivis encuentras ciudad pais parte lugar es esta foto fue eso esto ahi queda tomaste cual"),
                    _w("where at live city country which what place was it photo pic picture taken located based currently right do from")),
    "origin": (_w("donde naciste colombiana paisa ciudad pais parte acento encanta me"),
               _w("where from originally born were colombian paisa city country which what part accent love")),
    "ask_needs": (_w("necesitas necesita como puedo podemos podria apoyar apoyarte ayudar ayudarte apoyo ayudo quiero quisiera gustaria me falta hace contenido trabajo proyecto seguir creando fotos cual algo"),
                  _w("what do need can how could i we support help want would like work content page project channel anything something creating way best")),
    "compute": (_w("modelo modelos ia ai que usas usa como hacen haces hicieron crean crearon creo funcionas funciona quien hizo hace maneja computo gpu gpus servidor fotos videos imagenes programa herramienta cual te creada hecha estas"),
                _w("model models ai language image which what how made created built who made makes work do use using gpu gpus compute server hosting render rendering tool software photos videos pictures were was generated")),
    "money_or_gifts": (_w("quiero puedo podria quisiera gustaria me mandarte enviarte regalarte comprarte pagarte donarte darte mando envio regalo regalos regalito plata dinero algo flores nequi bancolombia paypal tienes tenes aceptas aceptan recibes recibis propina donacion donar donde como cuenta tarjeta"),
                       _w("i can could may want would like wanna send buy get give gift gifts money cash cashapp paypal venmo zelle tip donate donation do have accept take something flowers how where wishlist card amazon will let me")),
    "meet_or_contact": (_w("dame pasa pasame das me tu numero whatsapp whats telegram celular telefono cel snap snapchat quiero quisiera gustaria encantaria puedo podemos conocerte conocernos verte vernos vemos cuando donde salir conmigo cita cafe persona llamar llamarte llamada videollamada hablamos hablar escribeme casate casarme casarnos casamos cuadramos tomar tomamos invito invitarte comer cenar algo dia juntos tienes tenes"),
                        _w("can could may i we have get give me number whatsapp telegram phone snap snapchat do meet up see person in real want would love like when where go out date dinner coffee drink call video chat talk marry us someday one day take text facetime wanna will someday hang my wife be")),
    "boundary": (_w("manda mandame envia enviame muestra muestrame ensename quiero quisiera puedo ver verte desnuda desnudo nudes nude pack foto fotos video videos una tienes tenes vendes tetas culo dame pasa pasame rico rica"),
                 _w("send me show nudes nude naked boobs tits pics pic photo photos picture pictures video videos want see can i do have sell got some let more would like wanna")),
    "good_day": (_w("tuve pase fue ha sido llevo un una buen gran excelente lindo hermoso genial bacano dia semana super re me bien estoy feliz contento contenta buena noticia noticias consegui trabajo empleo verte leerte escribirte ascendieron buenisimo felicidad"),
                 _w("i had have am im been was a good great amazing awesome best lovely nice wonderful day week it happy excited news got job promotion raise went well my")),
    "bad_day": (_w("tuve pase fue ha sido un una mal malo mala dia semana pesado pesada largo larga dificil horrible terrible duro dura pesimo pesima cansado cansada agotado agotada estresado estresada triste bajoneado bajoneada aburrido estoy ando re super trabajo trabajar me poco"),
                _w("i had have been im am feeling a bad rough terrible horrible awful hard long tough exhausting day week it was its tired exhausted drained sad stressed from work bit little been after at")),
    "miss_you": (_w("extrano extranaba extrane extranado he echo menos falta haces hacias pensando pensaba pienso pense siempre estoy estaba tus mensajes fotos historias"),
                 _w("i miss missed missing been thinking about was im am always much lot posts stories here")),
    "how_are_you": (_w("este finde fin como estas esta andas vas va te ha ido todo amaneciste sigues haces hace mas cuentas tal bien dia semana fue noche tarde yo espero") | _ENTRADA_ES,
                    _w("how whats what up doing do been going it hows your day week night weekend was have feeling everything life wyd hyd hru been im i good fine great") | _ENTRADA_EN),
    "greeting": (_w("tal saludo desde quiubo epa como estas") | _ENTRADA_ES | _LUGARES, _w("there greetings from") | _ENTRADA_EN | _LUGARES),
    "morning": (_w("feliz lindo tengas como estas amaneciste te amaneces espero hayas dormido bien") | _ENTRADA_ES, _w("have nice great lovely day how did sleep sunshine from hope slept well i") | _ENTRADA_EN),
    "night": (_w("feliz noche descanses descansa suenes suenos dulces bonito lindo rico duermas bien hasta manana me voy dormir besos beso abrazo") | _ENTRADA_ES,
              _w("good night goodnight nighty sweet dreams sleep well tight have im going bed kisses hugs see tomorrow i")),
    "wish": (_w("feliz lindo bonito hermoso excelente gran tengas pases ten vaya bien espero estes este dia tarde noche semana finde fin viernes sabado domingo lunes viaje mando envio beso besos besito besitos abrazo abrazos abrazote bendiciones dios bendiga cuidate resto bonita linda descanses familia") | _ENTRADA_ES,
             _w("have nice great good lovely wonderful amazing blessed day night evening weekend week one trip rest hope youre your doing well sending hugs hug kiss kisses love i happy friday saturday sunday monday god bless take care yourself family all enjoy wish best") | _ENTRADA_EN),
    "christmas": (_w("feliz felices navidad nochebuena noche buena fiestas prospero ano nuevo te deseo deseamos familia toda tambien igualmente bendiciones dios bendiga abrazo beso besos pases tengas linda paso como tu") | _ENTRADA_ES,
                  _w("merry christmas xmas happy holidays new year wish wishing i family all have great wonderful lovely blessed hugs kisses love from colombia") | _LUGARES),
    "new_year": (_w("feliz felices ano nuevo prospero ano fiestas te deseo deseamos salud exitos felicidad lleno llena cosas bonitas buenas lindas bendiciones dios bendiga familia toda todo todos tuyos tambien igualmente este abrazo abrazos beso besos traiga mejor lo desde adelantado") | _ENTRADA_ES | _LUGARES,
                 _w("happy new year hny prosperous wish wishing i family all have great wonderful amazing blessed best health happiness success hugs kisses love from be may bring lots full year eve advance in") | _LUGARES),
    "vote": (_w("foto numero voto"), _w("number photo pic picture vote")),
    "flirty": (_w("amo quiero adoro encantas enamorado enamorada enamoras gustas me mas mucho muchisimo siempre todo hermosura casarme casate conmigo sexy caliente cuerpo cuerpazo rica estas besos beso"),
               _w("i love like adore im in hot sexy much crush on have amazing perfect hottest woman ever marry me body look such looking damn wanna kiss kisses fire")),
    "praise": (_w("amo encanta encantan fascina fascinan genial espectacular increible hermoso lindo lindas lindos bonito bonitos hermosos preciosos bello bellos divina perfecta perfecto belleza hermosura mujer mas mundo ojos sonrisa pelo cabello cara rostro estilo look voz foto fotos video videos contenido historias outfit estas ves siempre cada vez dia me como todo todos todas acento elegante mirada"),
               _w("love it adore amazing stunning perfect cute lovely incredible elegant eyes smile hair face style look looks voice photo photos pic pics picture pictures video videos content stories outfit woman girl most ever seen world in i have such always every day as beauty page as accent best one my favorite favourite like an")),
}
_ALABA_ES = _w("""guapisima hermosisima bellisima lindisima preciosisima bonitisima divino divinas maravillosa maravilloso maravilla magnifica impactante impresionante deslumbrante radiante
    encantadora encantador encanto espectaculares fantastica fantastico felicitaciones felicidades admirable simplemente absolutamente realmente verdaderamente totalmente demasiado demasiada natural
    arte obra angel angelical carita ojitos labios piel figura manos sonries brillas brillante luz estrella flor rosa latina latinas colombiana colombianas persona mujeron mujeres chica dama he visto
    instagram planeta universo tierra queda quedan quedo color colores vestido ropa zapatos traje pinta blusa falda pantalon sombrero gafas rizos maquillaje peinado gracia delicada dulce dulzura tierna
    ternura sencilla simpatica carismatica carisma talento talentosa inteligente crack campeona exitos exito adelante sigue asi bendiciones dios bendiga desde mira miren vean ese esa esos esas este esta eso
    naturaleza publicacion post serio clase porte presencia energia vibra vibras gusta gusto ver verte alegra alegras dia nombre voz forma ser""") | _LUGARES
_ALABA_EN = _w("""prettiest cutest loveliest here absolutely completely simply truly really totally naturally natural pure radiant glowing glow breathtaking mesmerizing captivating charming sweet wonderful fantastic awesome magnificent
    fabulous magical lips skin figure hands shine shining sunshine light lights brighten brightens makes made up angel star flower rose latina colombian women lady human person people instagram planet universe
    all time wow just keep going congratulations congrats from good great nice taste elegance graceful classy grace who than more single see look at bless god art work masterpiece goals color colour colors
    colours dress shoes hat makeup nails suits wear wearing fits smart talented talent kind kindness soul vibe vibes energy mood aura slay fine honestly literally here been has had that dream name super fire
    amazingly beautifully perfectly sunday monday tuesday wednesday thursday friday saturday weekend""") | _LUGARES
VOCES["praise"] = tuple(a | b for a, b in zip(VOCES["praise"], (_ALABA_ES, _ALABA_EN)))
VOCES["flirty"] = tuple(a | b for a, b in zip(VOCES["flirty"], VOCES["praise"]))
VOCES["outfit"] = tuple(a | b for a, b in zip(VOCES["outfit"], VOCES["praise"]))
TEMAS = tuple(VOCES)
# "hello from Brazil", "saludos desde Cali, hermosa"
_DESDE = re.compile(r"(?:(?:hola|hello|hi|hey|saludos|saludo|un saludo|greetings|love|much love|abrazos|un abrazo|besos|kisses|hugs) )+(?:\w+ )?(?:from|desde|de) (?:the |el |la )?(\w+)(?: (\w+))?(?: (\w+))?")
_LARGO = {"christmas": 24, "new_year": 28, "wish": 18, "praise": 26, "flirty": 14}   # words; 12 for the rest
_VOTO = re.compile(r"\W*(?:mi voto es |voto por |i vote (?:for )?|me gusta |me gusta mas |i like |i like the |team |definitely |obvio )?(?:la|el|the|foto|la foto|pic|photo|number|numero|no|#) ?[1-4]"
                   r"(?: for sure| definitely| please| obvio| sin duda| claro| siempre| of course| all the way| por favor| for me| para mi)?\W*")
_ANIO = re.compile(r"\b20(?:26|27)\b")

# drawings that may come with a topic (seguro.py's affection ones pass already)
_RISA = frozenset("🎶🎵🎧🏋🐶🐱🐕🐈🐾🌧🌦⛅⛱🏖🏝🌊✈🧳🍕🍔🌮🍫🍰🍿🎬📺⚽🚗🏍📸📷👗👠💪🕺👌👍🤌🌴🌅🌇🥳🤠😺🌼🌻🍓🍒🥐🍦🎤🎸💄💅🧡👄😂🤣😅🙈😉😏😌😄😁😆😜😝😛🤗🙏🎄🎁🎉🎊🥂🍾🎆🌟⭐☀🌙💫👋🤝😇🫡💃😎🤤😋🌞☕💋🫦😮😯😲🤯💎🦋🌈🍀🙋💁🕊🪩🧉") | frozenset(chr(x) for x in range(0x1F1E6, 0x1F200))   # flags too
_TRISTE = frozenset("😔😞😴🥱😩😫😪😓☹🙁")   # a tired or sad day only; a broken heart is silence
_TIERNO = frozenset("🥺😭😱")          # next to a compliment ("so pretty 😭") these are praise; anywhere else, silence

_PRIVADO = _w("""privado privada privados privadas private close friends friend closefriends mejores amigos amigas lista list quiero quisiera entrar estar ser me add agrega agregame agregas meteme metes anota anotame
    apunta apuntame i want wanna to be in on the your join get into can could gustaria would like el en de favor porfa por please pls sara hola hi hey hello yo tambien too si yes acceso access group grupo
    tu la al a unirme linda hermosa bella reina amor mor beautiful gorgeous babe para vip put us one of mi amo""")
_PIDE_PRIVADO = re.compile(r"\bprivad[oa]s?\b|\bprivate\b|\bclose ?friends?\b|\bmejores amig[oa]s\b|^(yo )?(quiero|quisiera) entrar( porfa| por favor)?$|^(i )?want (in|to (get in|join))( please| pls)?$")


_MIO = re.compile(r"\b(?:mi|my) (amor|reina|cielo|corazon|princesa|diosa|bella|linda|hermosa|love|queen|dear|princess|goddess|angel)\b")


def _privado(palabras):
    t = palabras.split()
    return len(t) <= 10 and bool(_PIDE_PRIVADO.search(palabras)) and all(x in _PRIVADO for x in t)


_QUEDA = re.compile(r"\b(?:looks? (?:so |really |very )?(?:good|great|nice) on you|you look (?:so |really |very )?(?:good|great|nice)|(?:good|great|nice) (?:picture|photo|pic)|te queda (?:muy |re |super |tan )?bien|buena foto)\b")


def _tema(palabras, pregunta):
    """(topic, language) of a message whose every word is known, or None."""
    fichas = palabras.split()
    if not 0 < len(fichas) <= 28:
        return None
    desde = _DESDE.fullmatch(palabras)
    if desde and desde[1] in _LUGARES and all(x in _LUGARES or x in _TRATO for x in desde.groups()[1:] if x):
        return "greeting", R.lang_of(palabras)
    cat, segura = R.classify_conf(palabras + ("?" if pregunta else ""))
    if cat == "flirty" and re.search(r"\bi love your\b", palabras):   # the rule for "I love you" catches it
        cat = "praise"
    if cat != "bad_day":   # a bad day "with my love" is a fight, not an endearment
        fichas = _MIO.sub(r"\1", palabras).split()
    if not (segura and cat in VOCES and cat != "vote"):
        cat = "praise" if not pregunta and (any(x in _ELOGIO for x in fichas) or _QUEDA.search(palabras)) else ""
    if not cat or len(fichas) > _LARGO.get(cat, 12):
        return None
    es, en = (v | c | _TRATO for v, c in zip(VOCES[cat], (COMUN_ES, COMUN_EN)))
    n_es, n_en = sum(x in es for x in fichas), sum(x in en for x in fichas)
    if n_es < len(fichas) and n_en < len(fichas):
        return None   # one language, all of it: a word from outside is a word she does not understand
    if n_es == n_en:
        return cat, R.lang_of(palabras)
    return cat, ("es" if n_es > n_en else "en")


# ---------- 5b: everyday topics ("digging deeper into what they said"), each with the words that make it ----------
_COSA_ES = _w("""conmigo contigo juntos invito vamonos llevame yo me mi mis se soy estoy ando voy vamos fui va vas estas esta era fue hay tengo quiero quisiera prefiero gusta gustan encanta encantan amo adoro mejor favorito favorita favoritos favoritas
    rico rica ricos ricas delicioso deliciosa buen buena buenos buenas bueno bien genial super chevere bacano lindo linda lindos lindas bonito bonita tambien claro obvio si mas muchos muchas poco poquito algo todo todos
    todas toda siempre manana ayer anoche tarde noche dia dias noches semana mes ano fin hora horas rato ratico luego despues antes aqui aca alla casa calle ciudad team ambos ambas primero primera segundo segunda opcion
    pero o u cuando donde como cual cuales esos esas ese esa este estos cosas plan planes ya casi acabo recien saliendo salgo llegando llegue haciendo tomando tomar tomo un viendo escuchando cada uno dos tres feliz
    contento contenta listo lista rica muero antojo""")
_COSA_EN = _w("""together take lets us i im ive am my me you your youre it its was were be been have had has got get getting going go went do doing does did like love loved prefer want favorite favourite best better good great
    nice cool awesome amazing fun delicious yummy tasty beautiful pretty cute perfect happy super too also both either one two three first second option team all always usually sometimes every day days night nights
    week month year morning afternoon evening tonight tomorrow yesterday later after before soon here home house outside city place some more most lot lots little bit at or but because when where what
    which who how yes yeah yep sure definitely absolutely course obviously same we drinking having making long almost done finally time taking take from finished finish just this that these those with currently really""")
_SITIOS = _LUGARES - _w("rico rica costa puerto nueva new america san york usa")   # half a name says nothing alone ("que rico")
TOPICOS = {   # topic: (Spanish, English)
    "cafe": (_w("cafe cafecito tinto tintico latte capuchino espresso cafeina leche conazucar sinazucar galletas pan taza"),
             _w("coffee latte cappuccino espresso caffeine milk sugar nosugar cup mug tea cookies bread iced americano")),
    "cocina": (_w("cocinar cocinando cocino cocine cocina receta recetas horno hornear horneando chef ojo"), _w("cook cooking cooked kitchen recipe recipes bake baking baked oven chef eye")),
    "baile": (_w("bailar bailo bailando baile bailes bailas bailamos bachata merengue pista vueltas"), _w("dance dancing dances dancer bachata merengue floor steps")),
    "musica": (_w("musica cancion canciones reggaeton regueton salsa vallenato rock pop rap trap jazz cumbia electronica concierto conciertos cantar cantando canto cantas escucho escuchar playlist audifonos volumen guitarra piano album banda artista xmusica"),
               _w("music song songs singing sing listening listen playlist headphones volume guitar piano album band concert concerts rock pop rap jazz reggaeton salsa kpop country xmusica")),
    "series": (_w("serie series pelicula peliculas peli pelis netflix capitulo capitulos temporada temporadas cine anime novela novelas documental documentales comedia suspenso accion crispetas maraton xserie"),
               _w("series show shows movie movies film films netflix episode episodes season seasons cinema anime documentary documentaries comedy thriller action popcorn watching watch xserie")),
    "gym": (_w("gym gimnasio entrenar entreno entrenando pesas cardio correr corriendo yoga pilates crossfit bici bicicleta nadar nadando natacion batido rutina deporte deportes caminar caminando caminata trotar trotando"),
            _w("gym workout training train trained lifting weights cardio running run jogging yoga pilates crossfit bike cycling swimming swim smoothie routine sport sports walk walking hiking hike")),
    "futbol": (_w("futbol partido partidos gol goles estadio equipo mundial seleccion liga hincha televisor xequipo"), _w("football soccer match matches goal goals stadium world cup league xequipo")),
    "motor": (_w("carro carros moto motos manejar manejando manejo rodar ruta rutas carretera"), _w("car cars motorcycle motorcycles motorbike motorbikes drive driving road")),
    "mascotas": (_w("perro perros perrito perrita perritos gato gatos gata gatico gatito gatita michi michis mascota mascotas cachorro juguetona juguetona dormilon dormilona travieso traviesa juicioso juiciosa panela camita jugar"),
                 _w("dog dogs puppy puppies doggy cat cats kitty kitten kittens pet pets playful naughty cuddly panela playing sleeping")),
    "comida": (_w("comida comer comiendo arepa arepas empanada empanadas pizza sushi tacos taco hamburguesa hamburguesas pasta helado helados chocolate dulce salado picante postre postres torta almuerzo almorzando cena cenando desayuno desayunando pollo ensalada arroz fruta natilla bunuelo bunuelos sancocho sopa ajiaco queso crispetas quesito"),
               _w("food eat eating ate pizza sushi taco tacos burger burgers pasta ice cream chocolate sweet salty spicy mild dessert desserts cake lunch dinner breakfast brunch chicken salad rice fruit cheese soup snack snacks fries steak arepa arepas empanada empanadas cookies")),
    "clima": (_w("clima lluvia lloviendo llueve llover sol soleado calor frio nublado nieve nevando viento aguacero limonada ventana"),
              _w("weather rain rainy raining sun sunny sunshine cold warm heat snow snowing snowy cloudy wind windy window lemonade")),
    "viaje": (_w("viaje viajes viajar viajando playa mar montana montanas avion vuelo maleta vacaciones hotel aeropuerto lugar lugares vista paisaje paisajes destino piscina paseo pasear paseando atardecer amanecer isla mochila itinerario improvisando improvisar improviso conocer visitar conozco") | _SITIOS,
              _w("travel travelling traveling trip trips beach sea ocean mountain mountains plane flight suitcase vacation vacations holiday road hotel airport place places view views scenery landscape destination pool island sunset sunrise backpack itinerary improvising improvise visit visiting person") | _SITIOS),
    "finde": (_w("finde viernes sabado domingo fiesta rumba puente descanso sofa"), _w("weekend friday saturday sunday party sofa rest")),
    "sueno": (_w("sueno dormir durmiendo siesta dormi almohada cobija madrugo madrugar madrugando trasnocho trasnochar trasnochando descansar descansando pijama"),
              _w("sleep sleeping sleepy nap napping pillow blanket early bird owl late resting pyjamas pajamas")),
    "trabajo": (_w("trabajo trabajando trabajar camello camellando oficina reunion reuniones turno remoto teletrabajo proyecto clientes computador"),
                _w("work working job office meeting meetings shift remote project clients desk laptop busy")),
    "ropa": (_w("ropa vestido vestidos zapatos tenis tacones jean jeans falda camisa chaqueta pinta moda estilo outfit look bolso gafas"),
             _w("clothes dress dresses shoes sneakers heels jeans skirt shirt jacket fashion style outfit outfits look bag sunglasses")),
    "fotos": (_w("foto fotos camara retrato selfie selfies fotografia posada espontanea luz tomaste"), _w("photo photos picture pictures pic pics camera selfie selfies photography posed candid light portrait")),
}
# On their own these are an answer to her question ("negro", "the smile"); in a sentence they can be about something else ("todo es negro")
_FLOJAS = {**{x: "es" for x in """negro blanco color uno dos tres dia noche rapido manana sonrisa look mirada tarde luz larga largo corta corto grande chiquita sofa calle casa silencio descanso
    juiciosa traviesa muchas pocas pocos muchos espontanea posada curiosidad voz fotos videos foto video maleta mochila ventana televisor cardio pesas pijama uvas buñuelo segunda primera ultima anterior
    improviso improvisar planear planeo directo""".replace("ñ", "n").split()},
    **{x: "en" for x in """black colour white day night fast slowly morning mornings nights smile look eyes light many one two three short long both quiet loud calm busy home office outside window sofa
    posed candid naughty voice photos videos backpack suitcase grapes pyjamas pajamas party rest first second improvise plan ahead straight""".split()}}
_VAGAS = frozenset("place lugar light luz look eye ojo person early late rest bird owl playing sleeping sol frio cold heat calor mar road show shows watch watching like dulce sweet action".split())
_UNION = tuple(frozenset().union(*(v[i] for v in TOPICOS.values())) for i in (0, 1))
_PROPIOS = tuple((re.compile(r"\b(?:" + rx + r")\b"), " " + ficha + " ") for rx, ficha in (
    (r"sin azucar", "sinazucar"), (r"con azucar", "conazucar"), (r"no sugar|sugar free", "nosugar"), (r"early bird", "early bird"), (r"los dos|las dos", "ambos"),
    (r"bad bunny|karol g|feid|maluma|shakira|j balvin|balvin|juanes|carlos vives|silvestre dangond|taylor swift|the weeknd|dua lipa|billie eilish|ariana grande|beyonce|rihanna|drake|coldplay|"
     r"bruno mars|ed sheeran|lady gaga|rosalia|luis miguel|marc anthony|romeo santos|aventura|grupo niche|joe arroyo|diomedes diaz|bts|blackpink|queen band|the beatles|metallica|peso pluma|"
     r"rauw alejandro|ozuna|daddy yankee|morat|sebastian yatra|camilo|manuel turizo|blessd|ryan castro", "xmusica"),
    (r"stranger things|breaking bad|better call saul|game of thrones|the office|betty la fea|la casa de papel|money heist|one piece|naruto|harry potter|star wars|bridgerton|squid game|"
     r"el juego del calamar|the last of us|peaky blinders|avengers|spider ?man|dragon ball|emily in paris|the crown|cien anos de soledad|black mirror", "xserie"),
    (r"real madrid|barca|fc barcelona|manchester (?:united|city)|liverpool|arsenal|chelsea|atletico nacional|millonarios|america de cali|deportivo cali|junior de barranquilla|boca juniors|river plate|"
     r"messi|ronaldo|james rodriguez|lucho diaz|luis diaz|champions league|copa america", "xequipo"),
))


# asks for a fact only she could know ("what song is this?"): a line about music would dodge it
_DATO = re.compile(r"\b(?:voy|vamos|llego|llegando|viajo|going|coming|arriving|flying|im in|estoy en|ando en)\b.*\bmedellin\b|"   # on the way to her town: not a chat about trips
                   r"\b(?:tu|your|ur) (?:casa|house|home|apartamento|apartment|place|cuarto|room|cama|bed|calle|street|barrio)\b|\b(?:tengo|i have|i got|guarde|i saved)(?: all)?(?: todas)?(?: of)? (?:tus|your) (?:fotos?|photos?|pics?|pictures?|videos?)\b|"
                   r"\b(?:is|are) all i (?:have|got)\b|\b(?:es|son) (?:todo )?lo (?:unico )?que tengo\b|\bbit me\b|\bpara comer$|\b(?:quiero|necesito|busco|i want|i need|want|need) (?:un |a |some )?(?:trabajo|empleo|job|work|comida|food)$|"
                   r"\b(?:mi corazon|my heart|mi alma|my soul)\b|\bworking girls?\b|\b(?:im|i am|soy) (?:your|tu) (?:baby|bebe|nene|nena|little)\b|\b(?:quiero|necesito) descansar(?: ya)?$|\bsleep(?:ing)? (?:a lot|too much|all)\b|"
                   r"\b(?:what|whats|which) (?:the )?(?:is the )?(?:song|movie|film|series|show|music|band|name|place|car|camera)\b.*\b(?:is|was|this|that|name|called|use)\b|\bname of\b|\bsong name\b|"
                   r"\b(?:que|cual) (?:es )?(?:la |el )?(?:cancion|pelicula|peli|serie|musica|camara|carro|moto|sitio|lugar) (?:es|suena|era|usas|tiene|se llama)\b|\bcomo se llama\b|\bnombre de (?:la|el|esa|ese)\b")


# an invitation dressed as a topic ("coffee with me?"): the kind no, not a chat about coffee
_INVITA = re.compile(r"\b(?:with me|conmigo|contigo|take me|llevame|juntos|together|te invito|i invite you|lets go|vamos a|vamonos)\b")
_RELLENO = _w("hoy today muy mucho mucha so very really que tan aqui aca here is it its hace tengo hay im i now ahora rn")


def _topico(palabras, pregunto=False):
    """("tema:<id>", language) when every word is an everyday one and at least one names a topic; else None."""
    for rx, ficha in _PROPIOS:
        palabras = rx.sub(ficha, palabras)
    fichas = palabras.split()
    if not 0 < len(fichas) <= 20:
        return None
    sueltas = [x for x in fichas if x not in _RELLENO and x not in ("con", "de", "el", "la", "los", "las", "team", "the", "a", "en", "un", "una", "por", "all", "in", "and", "y")]
    if len(sueltas) <= 2 and sueltas and all(x in _FLOJAS for x in sueltas):   # an answer to a question of hers, or nothing
        nombra = next((e["tema"] for x in sueltas for e in LINEAS["eco"] if x in e["palabras"]), "")   # "pesas" after "¿pesas o cardio?": there is more to ask
        return ("tema:" + nombra if nombra else "sigue", _FLOJAS[sueltas[0]]) if pregunto else None
    hallado = []
    for i, base in enumerate((COMUN_ES | _COSA_ES | _TRATO, COMUN_EN | _COSA_EN | _TRATO)):
        if not all(x in base or x in _UNION[i] or x in _FLOJAS for x in fichas):
            continue
        puntos = {t: sum((0.5 if x in _VAGAS else 1) for x in fichas if x in v[i] and (x not in _VAGAS or len(sueltas) <= 2)) for t, v in TOPICOS.items()}
        mejor = max(puntos, key=puntos.get)   # a tie goes to the first of the list
        if puntos[mejor]:
            propias = sum(x in base for x in fichas)
            hallado.append((propias, mejor, ("es", "en")[i]))
    if not hallado:
        return None
    if len(hallado) == 2 and hallado[0][0] == hallado[1][0]:
        lang = R.lang_of(palabras)
        return "tema:" + next(h[1] for h in hallado if h[2] == ("es" if lang == "es" else "en")), "es" if lang == "es" else "en"
    _, tema, lang = max(hallado, key=lambda h: h[0])
    return "tema:" + tema, lang


# compliments of one or two words in other languages, whole messages. Scripts with lines of their own in the bank get those; the rest, English.
_ELOGIO_OTROS = frozenset(SG._entradas("""
    linda demais | muito linda | que linda | lindissima | maravilhosa | maravilhosa demais | perfeita | muito bonita | belissima | que mulher linda | voce e linda | princesa | deusa | que gata | gata |
    bellissima | sei bellissima | che bella | bella ragazza | stupenda | meravigliosa | splendida | sei stupenda | molto bella |
    magnifique | tres belle | superbe | sublime | tu es belle | tu es tres belle | tu es magnifique | trop belle | ravissante | tres jolie |
    wunderschon | schon | sehr schon | hubsch | sehr hubsch | du bist schon | du bist wunderschon | traumhaft |
    cok guzel | cok guzelsin | guzel | harika | mashallah | masallah | cantik | cantik sekali | prachtig | mooi | piekna | sundar | khubsurat
"""))
_ELOGIO_ESCRITURA = frozenset(SG._entradas("""
    جميلة | جميله | جميلة جدا | جميله جدا | رائعة | رائعه | قمر | ما شاء الله | ماشاء الله | حلوة | حلوه | красивая | очень красивая | красиво | очень красиво | красавица | красотка | прекрасна |
    прекрасная | супер | шикарная | יפה | יפה מאוד | מהממת | מושלמת | יפהפייה | かわいい | 可愛い | 綺麗 | きれい | 素敵 | 美しい | かわいいね | 綺麗ですね
"""))
# an answer to a question of hers that names nothing: only when her last line asked. "no" and "nada" stay out: they can hide a bad day.
SIGUE = {x: lang for lang, bloque in (("es", """si | sii | siii | si claro | claro | claro que si | obvio | obvio que si | dale | jaja | jajaja | ok | okay | listo | gracias | muchas gracias | ambos | los dos | las dos | ambas | me gusta mas la primera | me gusta mas la segunda | me gusta la primera | me gusta la segunda | la primera sin duda | la segunda sin duda | la primera obvio | la segunda obvio |
        el primero | la primera | el segundo | la segunda | tal vez | depende | depende del dia | un poco | un poquito | mas o menos | rapido | lento | tranqui | movida | de todo | de todo un poco | sin pensarlo | igual | yo tambien | aja | ajam |
        que rico | rico | que rica | que delicia | uy que rico | ciudad | la ciudad | de ciudad | una caminadita | caminadita | con pilas | me demoro | me demoro mucho | en silencio | silencio total | musica suave | directo a sonar | todavia no | todavia | ya casi | ya casi salgo | me falta mucho |
        en el sofa | en su camita | en su cama | solo miro | mirar | decido rapido | fue rapido | decision rapida | dude | dude un poco | me aburre | si me gusta | me gusta | me encanta | la voz | las fotos | la foto | los videos | se notaba |
        se te notaba | fue sorpresa | me sorprendio | sorpresa | buen humor | de buen humor | travesura | pura travesura | las dos cosas | movidita | repetir | repetir plato | una y ya | planeo todo | me gusta planear |
        fiesta grande | plan tranqui | tranqui la semana | me salio solo | salio solo | lo ensaye | siempre | siempre asi | hoy es especial | el look | la sonrisa | la actitud | tu actitud | por la luz | por el look | por gusto | por trabajo |
        a la primera | cuarenta intentos | le atinaste | me atinaste | atinaste | si le atinaste | adivinaste | exacto | tal cual | correcto | asi es | totalmente | toda la razon | tenes razon | tienes razon | me descubriste | culpable |
        observar | observar primero | observo primero | hablar mucho | hablo mucho | con lista | improvisar | sonriendo | disimulando | comer | la misma de siempre | comparto | repito | repito plato | de los primeros | de los ultimos |
        de los ultimos en irme | de los primeros en llegar | adelante | atras | en el centro | en la esquina | en calma | le grito al televisor | manda la mascota | mando yo | cara de inocente | cara de culpa | duro | pasito | me las invento |
        me se las letras | las invento | de oido | con partitura | comodidad | con comodidad | con subtitulos | doblado | doblada | los grandotes | los chiquitos | grandotes | chiquitos | mimosos | con historia | derecho al agua |
        al agua | al sol | las vueltas | con todas las vueltas | cuido la mesa | negocio con la alarma | con cuidado | mucho picante | con pina | sin pina | perdi la cuenta | ya perdi la cuenta | una vez | uno al dia | de los buenos | de los peligrosos |
        de palabras | de dibujitos | corriendo | tranqui | la comida | la gente | la musica | la musica y la comida | me tomo mi tiempo | paisajes | los paisajes | por los paisajes | por la comida | valiente"""),
    ("en", """yes | yep | yeah | yup | sure | of course | definitely | absolutely | haha | hahaha | lol | okie | thanks | thank you | ty | both | the first | the first one | the second | the second one | i like the first one | i like the second one | the first one for sure | the second one for sure | both of them | all of them | maybe | it depends | depends |
        a little | a bit | kinda | sort of | fast | slow | calm | busy | a bit of everything | me too | same | same here | obviously | for sure |
        city | the city | city person | at night | in the morning | going out | in silence | silence | total silence | soft music | full volume | by eye | i take my time | take my time | not yet | almost done | a lot left | i just watch | just watch |
        i play | just one | many | full of energy | mischief | pure mischief | good mood | surprise | a surprise | it was a surprise | i could tell | quick decision | i hesitated | just curious | curious | the voice | the photo | the photos |
        straight to sleep | the whole season | whole season | well behaved | naughty | quiet night | a quiet one | big party | calm week | a busy one | busy week | special today | always | always this kind | it came naturally | naturally | i practised |
        i practiced | by choice | because of work | first try | forty attempts | you got it | you got it right | you got me | exactly | correct | thats right | totally | youre right | guilty | watch first | i watch first | talk a lot | i talk a lot | with a list |
        improvise | smiling | hiding it | eating | the same old one | i share | first to arrive | last to leave | front row | at the front | at the back | in the middle | in the corner | calmly | i shout at the tv | the pet | the pet is the boss | innocent face |
        guilty face | loud | loudly | quietly | i make them up | make them up | i know the lyrics | by ear | sheet music | comfort | for comfort | subtitles | subtitled | dubbed | the big ones | the tiny ones | big ones | tiny ones | cuddly | with a story | in the sun |
        straight into the water | the turns | guard the table | i negotiate | i snooze | very spicy | careful | pineapple | with pineapple | no pineapple | i lost count | lost count | one a day | once | the nice kind | the dangerous kind | words person | emoji person |
        the food | the people | music | food | the views | for the views | for the food | brave | a little walk | a walk | everything | into tech | a second plate | seconds | the look | the smile | your attitude | the attitude | for the look | for the light | the weekend | nothing special""")) for x in SG._entradas(bloque)}
_ADIVINA = re.compile(r"\b(?:le atin[eé]|did i get it right)\b", re.I)
# "no" after a guess of hers ("dejame adivinar: ... ¿le atiné?") is part of the game; after any other question it stays out, as above
FALLO = {x: lang for lang, bloque in (("es", "nop | para nada jaja | para nada jajaja | no para nada | jaja no | no jaja | jajaja no | para nada | nada que ver | fallaste | casi | casi casi | ni cerca | te rajaste | no le atinaste | no atinaste | error | frio frio"),
                                      ("en", "nope | nope haha | nah | nah haha | not really | not at all | haha no | no haha | wrong | not even close | close | almost | you missed | you missed it")) for x in SG._entradas(bloque)}


def pregunto(linea):
    """Her last line to a person if it asked something, else ""."""
    return linea if linea and "?" in linea else ""


# Her own question lends its words: "¿compartís o mirás para otro lado?" -> "comparto siempre". Nothing in an answer may come from anywhere
# else but these small words, and it goes through riesgo() and pesado() first like the rest. No "no" and no "nada", as in SIGUE.
_CHICAS = _w("""yo me mi soy a al en de del la el lo los las le y o u con para por un una que muy mas pues siempre casi creo jaja jajaja obvio claro depende veces hoy ahora doy dejo pongo llevo veo hago voy ando es son uy ay ja bien
    team vos tu i im am my me is it its the an to of in on and or with for very really more just always usually mostly sometimes definitely probably think guess haha lol oh so both kinda bit little do
    todo toda todos todas noche dia tarde rato night day all time every""")


def _de_su_pregunta(palabras, linea):
    """Language when every word of an answer is one of her question or a small one, and at least one says which way; else ""."""
    if not isinstance(linea, str) or "?" not in linea:
        return ""
    suyas = [x for x in re.findall(r"[a-z]+", L.plano(linea))]
    igual = lambda x: x in suyas or len(x) > 3 and any(len(s) > 3 and s[:max(4, len(x) - 2)] == x[:max(4, len(x) - 2)] for s in suyas)  # noqa: E731  cocinás -> cocino
    fichas = palabras.split()
    if 0 < len(fichas) <= 12 and all(x in _CHICAS or igual(x) for x in fichas) and any(len(x) > 3 and x not in _CHICAS and igual(x) for x in fichas):
        return "es" if "¿" in linea else "en"
    return ""


_ELOGIO = _w("""prettiest cutest loveliest hottest beautiful gorgeous stunning pretty lovely cute amazing perfect elegant adorable incredible breathtaking hermosa hermoso linda lindo bella bello preciosa precioso divina bonita bonito espectacular
    hermosura belleza guapa guapisima bellisima lindisima hermosisima preciosisima maravillosa deslumbrante radiante mamacita encanta fascina increible perfecta love adore radiant magnificent fabulous angel queen reina goddess diosa""")
_MENCION = re.compile(r"(?<![\w.])@[\w.]{2,40}")
CON_MENCION = ("praise", "flirty", "emoji")   # next to a friend's tag only a compliment is answered: the rest may be between them


def sin_menciones(texto, yo=""):
    """(text without tags, how many people other than Sara it tags)."""
    otros = [m for m in _MENCION.findall(texto) if m[1:].strip(".").lower() != (yo or "").lower()]
    return re.sub(r"\s+", " ", _MENCION.sub(" ", texto)).strip(), len(otros)


def clasificar(texto, usuario="", instagram=True, ahora=None, publico=False, pregunto=False, yo=""):
    """(what it is, language): "ayuda", "escalate", "privado", a category of the banks, "tema:<id>", "mencion", "sigue", "fallo" or "skip".
    publico: a comment. instagram: "privado" counts (Close Friends is Instagram's). pregunto: what pregunto() says of her last line to this person."""
    texto = (texto or "").strip()
    r = riesgo(texto)
    if r:
        return r, idioma(texto) if r == "ayuda" else ""
    if not texto or BS.usuario_joven(usuario):
        return "skip", ""
    if publico:
        limpio, otros = sin_menciones(texto, yo)
        if otros > 2 or any(DB.parece_menor(m[1:]) or BS.usuario_joven(m) for m in _MENCION.findall(texto)):
            return "skip", ""
        if otros and not limpio:
            return "mencion", ""
        cat, lang = _clasificar(limpio, usuario, instagram, ahora, True, pregunto)
        return (cat, lang) if not otros or cat in CON_MENCION else ("skip", "")
    return _clasificar(texto, usuario, instagram, ahora, False, pregunto)


def _clasificar(texto, usuario, instagram, ahora, publico, pregunto):
    solo = _simple(texto)
    if solo in _SOLO:
        if publico:
            return "skip", ""
        return "bad_day", "es" if solo.startswith(("me ", "hoy ")) else "en"
    cat, si = SG.clasificar(texto, usuario, ahora=ahora, debate=publico)
    if si and cat != "escalate":   # "escalate" here is only the "12 January" that riesgo() let through
        return cat, (DB.lengua(texto) or "es") if cat in DB.CATEGORIAS else R.lang_of(texto)
    escrito = L.plano("".join(c for c in texto if c not in _RISA and c not in SG._AFECTO and c not in SG._MUDOS)).strip(" .,!¡…")
    if escrito in _ELOGIO_ESCRITURA:
        lang = R.lang_of(texto)
        return "praise", lang if (R.BANK["categories"]["praise"].get(lang)) else "en"
    animo, limpio = "", _sin(texto, _RISA)
    forma = SG.normal(limpio)
    if forma is None:   # a tired face goes with a tired day, a tender one with a compliment
        for clase, dibujos in (("triste", _TRISTE), ("tierno", _TIERNO)):
            forma = SG.normal(_sin(limpio, dibujos))
            if forma is not None:
                animo = clase
                break
    if forma is None:   # a digit, a link, a mention, another script, any other drawing; a year and a vote are the exceptions
        forma = SG.normal(_ANIO.sub(" ", limpio))
        if forma is None or not re.search(R.RULES[[k for k, _ in R.RULES].index("new_year")][1], limpio.lower()):
            voto = _VOTO.fullmatch(L.plano(_sin(limpio, SG._AFECTO)))
            return ("vote", "en" if re.search(r"pic|photo|number|vote", limpio.lower()) else "es") if voto else ("skip", "")
        forma = (forma[0] + " feliz ano" if re.search(r"feliz|pr[oó]spero", limpio.lower()) else forma[0] + " happy new year", forma[1])
    palabras = forma[0]
    if not palabras:
        return ("emoji", "es") if not animo and "🙏" not in texto and re.search(r"[^\s\W]|[^\x00-\u2010\u2018-\u2026]", texto) else ("skip", "")   # laughter and winks alone read as an emoji
    cabe = lambda c: not animo or c in (("bad_day", "tema:sueno") if animo == "triste" else ("praise", "flirty"))  # noqa: E731
    formas = [_MIO.sub(r"\1", f) for f in dict.fromkeys(SG._formas(palabras))]
    for f in formas:
        if instagram and _privado(f):
            return "privado", R.lang_privado(f)
        if f in _CORTAS and cabe(_CORTAS[f][0]):
            return _CORTAS[f]
        if SG._DE_LA_LISTA.get(f) and cabe(SG._DE_LA_LISTA[f]):   # on seguro.py's lists but for a wink or a laugh
            return SG._DE_LA_LISTA[f], R.lang_of(f)
        if f in _ELOGIO_OTROS and cabe("praise"):
            return "praise", "en"
        if isinstance(pregunto, str) and _ADIVINA.search(pregunto) and not animo and (f in FALLO or f == "no"):
            return "fallo", FALLO.get(f) or R.lang_of(texto)
        if pregunto and f in SIGUE and not animo:
            return "sigue", SIGUE[f]
    # asks whether she is real in words the closed list does not have: the truth is always a safe answer
    if "?" in texto and len(palabras.split()) <= 14 and re.search(R.REAL_AI, L.plano(texto)) and not pesado(texto):
        return "real_ai", R.lang_of(texto)
    if pesado(texto) or _DATO.search(palabras):
        return "skip", ""
    crudo = explicito(texto)
    for f in dict.fromkeys(SG._formas(palabras)):
        for hecho in (_tema(f, "?" in texto), None if crudo else _topico(f, pregunto)):
            if hecho and cabe(hecho[0]) and (not crudo or hecho[0] in ("boundary", "flirty")):
                return ("meet_or_contact", hecho[1]) if hecho[0].startswith("tema:") and _INVITA.search(palabras) else hecho
        suya = "" if crudo or animo else _de_su_pregunta(f, pregunto)
        if suya:
            return "sigue", suya
    return "skip", ""


# ---------- the language of the help lines: Spanish only for Spanish ----------
_ES_CLARO = _w("""me mi mis yo quiero quisiera no estoy soy tengo siento nadie el ella los las que por para con pero muy ya hoy esta este vida morir matar hace hizo puedo mas sin nada todo
    novio esposo marido papa mama tio padrastro ayuda ayudame miedo casa pega pego golpea golpeo solo sola una un y a de la en se le lo si como siempre nunca adios hasta gracias voy dormir
    suicidio suicidarme matarme cortarme morirme lastimarme depresion ansiedad deprimido deprimida auxilio socorro abuso abusaron violaron violencia desaparecer existir cansado cansada carga
    sentido ganas ojala despedida pastillas maltrata encierra""")
_NO_ES = _w("""quero nao eu minha meu voce morrer viver estou muito sou ninguem sinto sozinho sozinha tenho ele ela mim bate mais je veux suis pas mourir moi les des est une mon ma il elle voglio
    sono non mio mia io morire nessuno che di ich will bin nicht mein meine sterben und the i my to you am is he she and want dont im of it""")


def idioma(texto, resto=""):
    """resto: what else that person wrote, for a message of one word that could be either."""
    if R.script_of(texto or ""):
        return "en"
    for x in (texto, resto):
        t = re.findall(r"[a-z]+", SG._llano(x))
        es = sum(p in _ES_CLARO for p in t) + (2 if re.search(r"[ñ¿¡]", (x or "").lower()) else 0)
        otro = sum(p in _NO_ES for p in t)
        if es != otro:
            return "es" if es > otro else "en"
    return "en"


def ayuda(lang):
    return LINEAS["ayuda"]["es" if lang == "es" else "en"]


# ---------- her own messages: which are lines of a bank, and which somebody wrote by hand ----------
@functools.lru_cache(maxsize=20000)
def _pl(texto):
    return re.sub(r"\s+", " ", L.plano(texto).replace("\ufe0f", "").replace(BS.GUINO, " ")).strip()


@functools.lru_cache(maxsize=20000)
def _abierta(linea):
    """A regex for a line with its blanks filled only by what the program puts there."""
    lugares = "|".join(sorted({re.escape(_pl(v)) for d in R.CAL["lugares"].values() for v in d.values() if isinstance(v, str)}, key=len, reverse=True))
    planes = "|".join(sorted({re.escape(_pl(v)) for x in R.CAL["tramos"] + [R.CAL["por_defecto"]] for v in x["plan"].values()}, key=len, reverse=True))
    carinos = "|".join(re.escape(_pl(x)) for x in R.E_ES + R.E_EN)
    out = re.escape(_pl(linea))
    if "\\{" not in out:
        return out
    for hueco, rx in (("{donde}", lugares), ("{plan}", planes), ("{e}", carinos)):
        out = out.replace(re.escape(hueco), f"(?:{rx})")
    return out.replace(re.escape("{nombre}"), r"[^\W\d_]{1,30}")


def _todas(d):
    """Every line inside a piece of a bank."""
    if isinstance(d, str):
        return [d] if d else []
    return [x for v in (d.values() if isinstance(d, dict) else d) for x in _todas(v)]


class Suyas:
    """Recognises her own lines. categorias(text): what a line can be an answer to; empty: nobody wrote it ahead of time, so a person
    did. A line of a bank that is gone by now reads as a person's too, which only makes her quieter."""

    def __init__(self, lotes=None, para_dm=lambda t: t):
        antiguas = {k: v for k, v in R.BANK.get("antiguas", {}).items() if isinstance(v, dict)}
        enteras, medios, aperturas, colas = {}, {}, set(), set()
        antes = LINEAS["antes"]
        for banco in (R.BANK["categories"], antiguas, DB.LINEAS["privado"], {k: LINEAS[k] for k in ("ayuda", "privado", "cierre", "mencion")}, {"mencion": antes["mencion"]}):
            for c, v in banco.items():
                enteras.setdefault(c, set()).update(y for x in _todas(v) for y in (_abierta(x), _abierta(para_dm(x))))
        for tid, v in list(LINEAS["temas"].items()) + list(antes["temas"].items()) + [(e["tema"], e) for e in LINEAS["eco"]]:
            enteras.setdefault("tema:" + tid, set()).update(_abierta(x) for x in _todas({k: v[k] for k in ("es", "en")}))
        medios["sigue"] = {_abierta(x) for x in _todas([LINEAS["sigue"], antes["sigue"]])}
        medios["fallo"] = {_abierta(x) for x in _todas(LINEAS["fallo"])}
        medios["hilo"] = {_abierta(x) for h in R.CAL["hilos"] for lang in ("es", "en") for x in h.get(lang, [])}
        for lang in (lotes.general if lotes else {}).values():
            if not isinstance(lang, dict):
                continue
            for c, ls in (lang.get("medio") or {}).items():
                medios.setdefault(c, set()).update(_abierta(para_dm(x)) for x in ls)
            medios.setdefault("greeting", set()).update(_abierta(para_dm(x)) for g in ("tema", "franja") for x in _todas(lang.get(g) or {}))
            aperturas.update(_abierta(x) for x in _todas(lang.get("apertura") or {}))
            colas.update(_abierta(x) for g in ("pregunta", "guino", "bio") for x in _todas(lang.get(g) or {}) if _pl(x))
        colas.update(_abierta(x) for x in _todas([LINEAS["preguntas"], antes["preguntas"]]))
        ap, co = ("|".join(sorted(v, key=len, reverse=True)) or r"(?!)" for v in (aperturas, colas))
        self._vistos, self._rx = {}, {}
        for c in set(enteras) | set(medios):
            cuerpo = "|".join(sorted(enteras.get(c, set()) | medios.get(c, set())))
            self._rx[c] = re.compile(rf"(?:(?:{ap})\.? )?(?:{cuerpo})(?:\.? (?:{co})){{0,2}}\Z")

    def categorias(self, texto):
        t = _pl(texto)
        if t not in self._vistos:
            self._vistos[t] = frozenset(c for c, rx in self._rx.items() if rx.match(t))
        return self._vistos[t]


@functools.lru_cache(maxsize=4)
def suyas(lotes, para_dm):
    """One Suyas per bank: its patterns are long and every round needs the same ones."""
    return Suyas(lotes, para_dm)
