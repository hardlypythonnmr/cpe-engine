"""seguro.py: what Sara may answer at all. One gate for comments (Instagram and Facebook) and private messages (Instagram and
Messenger), with or without the line banks, run after responder.py has sorted the message. It lives here, and not in responder.py
or replies.json, so copying those from their source can never undo it.

In order:
  1. A possible minor, self-harm, abuse, violence or a threat: "escalate" (no reply, one GitHub issue for N).
  2. A sincere "am I talking to a real person?": "real_ai", which she answers plainly: she is virtual.
  3. Everything else gets a line only when EVERY word and emoji in it is one of the harmless ones below. One unfamiliar word means
     silence. A list of bad words is never complete ("beautiful, i want to disappear" reads as praise), so this is an allow list.
     Before adding a word, think of the worst sentence it completes: no negations, no death, injury, age, family, school, health,
     body or goodbye words.
"""
import re
import unicodedata

import banco_sara as BS
import responder as R

L = BS.L

ALARMA = (   # matched on the lowercase text without accents or apostrophes
    # self-harm, and wanting not to be here
    r"\b(disappear\w*|desaparecer(me)?)\b",
    r"\b(cut|cutting|hurt|hurting|harm|harming|kill|killing|hang|hanging|burn|burning|starving) (myself|my self)\b",
    r"\bi ?(have |ve |am |m )?(been )?(cut|cutting|relaps\w+|purg\w+|overdos\w+)\b(?! (my |the )?(hair|bangs|nails|fringe|cake|down|out|class))",
    r"\b(cortarme|lastimarme|hacerme dano|herirme|matarme|ahorcarme|colgarme)\b",
    r"\bme (quiero|voy a|estoy|queria|quisiera) (a )?(cortar|cortando|lastimar|lastimando|matar|morir|muriendo|ahorcar|tirar|hacer dano)\b",
    r"\bme (corte|corto)\b(?! (el |las )?(pelo|cabello|capul|unas))",
    r"\b(better off (dead|without me)|dont want to (be here|exist|wake up|live)|end (my life|it all)|no reason to (live|be here))\b",
    r"\b(want to die|wanna die|quiero morir|quisiera morir|no quiero (estar aqui|despertar|existir|seguir))\b",
    r"\b(sleep forever|dormir(me)? para siempre|never wake up|no despertar|big sleep|gran sueno)\b",
    r"\b(sleep\w*|dormir|duermo) (in|into|en|al) (the |el )?(sea|ocean|mar|river|rio)\b",
    # abuse and violence done to the writer
    r"\b(rape[ds]?|raping|rapist|molest\w*|abused|abusive|abusing|assaulted|groomed|grooming)\b",
    r"\b(violo|violaron|violada|violado|violacion|violar(me)?|abusaron|abusan de|abusad[oa]|abuso de mi|maltrat\w+|manosea\w*|manosearon)\b",
    r"\b(he|she|they|someone|my \w+) (hits?|beats?|hurts?|chokes?|kicks?|slaps?|touche[sd]) me\b",
    r"\bme (pega|pegan|pegaron|golpea|golpean|golpeo|golpearon|ahorca|amenaza\w*)\b",
    # threats, wishing death, a plea
    r"\b(go die|kys|(go )?kill (yourself|urself)|i ?(will|am going to|m going to|ll|m gonna|am gonna) (kill|hurt|rape|stab|shoot|find) (you|u))\b",
    r"\b(muerete|matate|ojala te mueras|te voy a (matar|violar|encontrar|golpear|hacer dano|apunalar))\b",
    r"\b(help me|ayudame|auxilio|socorro)\b(?! (find|choose|decide|with the link|a encontrar|a elegir|con el link))",
)

SINCERA = (  # "is there a person here?" in the ways responder.REAL_AI does not catch
    r"\b(talking|speaking|chatting|texting) (to|with) (a |an )?(real |actual |live )?(person|human|girl|woman|bot|robot|ai|computer|machine)\b",
    r"\bwho am i (talking|speaking|chatting|texting) (to|with)\b",
    r"\b(you|u|youre|ur|you are|u r|you re) (really |actually |even )?(a |an )?(real|actual) ?(girl|woman|person|human|one)?\b(?! (queen|star|gem))",
    r"\bare (you|u) (a |an )?(girl|woman|person|human)\b",
    r"\b(is|are) (this|there|someone) .{0,12}\b(real person|real human|human)\b",
    r"\b(hablo|estoy hablando|chateo|estoy chateando|escribo|estoy escribiendo) con (una? )?(persona|humano|humana|chica|mujer|bot|robot|maquina|ia)\b",
    r"\bcon quien (hablo|estoy hablando|chateo)\b",
    r"\b(eres|sos|es) (una? )?(persona|chica|mujer) (real|de verdad)\b",
    r"\b(persona|chica|mujer|humana?) (real|de verdad) ?\?",
    r"\b(real person|real human|real girl) ?\?",
)

# ---------- the allow list ----------

_EN = """
a an the of and or but so because if then also too just very really such this that these those there here it its is are am was were be
been being i im ive id you youre youve your yours u ur r we our they them their he she his her my me mine what whats who whos how
hows why when where wheres which whose do does did will would can could should going gonna wanna to for with from in on at by about
out up like as than though today tonight tomorrow yesterday morning evening afternoon night day week weekend month year now later soon
again more another some one two all always ever yet still even actually maybe definitely honestly totally truly literally seriously
hi hello hey hiya yo howdy greetings thanks thank thx ty welcome please pls ok okay yes yeah yep sure lol lmao xd omg wow ooh aw aww
haha hehe btw
beautiful gorgeous pretty cute lovely stunning amazing nice great good perfect hot sexy fine queen goddess princess angel babe baby
love loved loving loves lover adore adorable obsessed cutie sweetie sweetheart honey dear stunner beauty charming elegant fabulous
iconic slay slaying flawless dreamy radiant glowing glow sweet fire cool awesome classy chic fresh bright happy smile smiling smiles
eyes hair face outfit fit dress dresses look looks looking style vibe vibes photo photos pic pics picture pictures video videos vid reel
reels story stories post posts content page profile feed nails shoes boots jacket shirt jeans skirt sweater color colour colors pink red
black white blue green purple yellow gold lipstick makeup tattoo glasses earrings ring bag hat best favorite favourite top winner
girl woman lady sara salazar pure real person human fake virtual ai bot robot intelligence artificial
have has had gets view views incredible unreal breathtaking wonderful see seen seeing watch watching follow following find buy get got gotten come coming came visit visiting go goes going miss missed missing
keep think thinking thought know tell say saying talk chat write made make makes making wear wearing wore want wanted need needs help support
send sending share sharing meet meeting date dating marry take work works working plan plans next new happen doing does did done
where place city country town spot beach farm trip travel vacation home medellin colombia cartagena bogota cali paisa europe paris
spain italy london france germany mexico argentina chile peru ecuador venezuela brazil usa canada australia india pakistan turkey egypt
morocco dubai tokyo japan korea york miami
coffee cat cats dog dogs food rain music song songs salsa dance dancing gym book books moon sun sunset sunrise flowers flower
christmas xmas navidad holidays holiday merry new years wishing wishes hope hoping hugs hug kisses kiss sweet dreams sleep well enjoy
safe blessed blessings rest
give gimme number phone whatsapp snap snapchat telegram dinner lunch money gift gifts wishlist cashapp paypal nequi tip donate donation
pay paying link links bio onlyfans patreon kofi privado private close friends friend let join
brand size model models gpu gpus server servers compute rendering render hosting language image images generated created create
bad rough terrible horrible awful hard long tough shitty worst exhausting crappy tired exhausted drained sad stressed burnt burned
news landed job promotion raise passed interview exam excited
nude nudes naked pack
"""

_ES = """
el la los las un una unos unas de del al a en con por para y o e u pero porque que q k si como cuando donde adonde quien cual cuales
cuanto muy tan mas ya hoy ayer manana noche noches tarde tardes dia dias semana finde mes ano anos rato momento hora vez siempre ahora
luego pronto pues tambien aqui aca alla alli ahi asi todo toda todos todas algo algun alguna otra otro otras otros mucho mucha muchos
muchas poco poquito bien
desde hasta sobre entre ves maximo maxima elegancia estilazo favorito tuya tuyo mia mio queda quedan combina
mi mis tu tus su sus yo vos tu usted ustedes me te se lo le les nos ella el ellos este esta esto estos estas ese esa eso esos esas aquello hay
eres es sos soy estas estoy estan estaba ser estar fue era amo amas ama encanta encantas encantan encanto encantado encantada gusta
gustas gustan gusto fascina fascinas fascinan quiero quieres queres quiere puedo puedes podes puede voy vas va vamos ven vengan venir
vienes venis andas ando anda haces hace hacer hago hiciste hacen compraste compro comprar consigo venden tienes tenes tiene tengo
necesitas necesita apoyar apoyarte apoyo ayudar ayudarte ayudo ayuda colaborar mandar mando mandas envio enviar enviarte mandarte
regalar regalarte pagar pagarte ver veo vi viste visto miro mira mirar mirada pienso pensando pensado pense extrano extranado extrane
echo creo creer sigo seguir sigues segui sigue contame cuenta cuentas contas contar decime dime decir digo llamo llamas llama conocer
conocerte verte vernos salir casate casarte cuadramos descanses descansa descansar dormir duermas suenos suena tengas tenga pases pase
espero ojala sube subi subes subis subir publica publicas responde responder contesta escribe escribime escribeme saber sabes sabia
habla hablas hablar hablamos charlar reir sonreir sonries vives vivis vive naciste fuiste estuviste encuentras vuelves volves volver
llegas llegaste muestra mostrar esperando esperar paso pasas pasa fiestas
hola holi holis hello buenas buenos buen buena saludos saludo saludito gracias porfa porfavor favor porfis sip ok vale listo claro
jaja jeje jiji ay uy oye ey epa parce parcera
hermosa hermoso hermosas hermosos hermosura linda lindo lindas lindos lindura bonita bonito bonitas bonitos preciosa precioso preciosas
divina divino divinas bella bello bellas belleza guapa guapo guapisima lindisima hermosisima bellisima preciosisima divinisima
espectacular espectaculares increible increibles genial geniales perfecta perfecto perfectas sexy rica rico buenisima buenisimo
encantadora encantador elegante tierna tierno dulce radiante brillante chimba chevere bacana bacano feliz felices contenta contento
chistosa divertida simpatica inteligente talentosa creativa genia crack iconica top maravillosa maravilloso fabulosa fabuloso
impresionante deslumbrante coqueta picara atrevida natural autentica unica especial favorita
reina reinita princesa diosa muneca angel bombon mami mamacita mamita mor amor corazon vida cielo nena amiga bebe mujer chica
sara salazar
foto fotos fotico foticos video videos videito reel reels historia historias post publicacion contenido pagina perfil link enlace bio
outfit ropa vestido pinta look estilo pelo cabello ojos ojitos sonrisa sonrisita carita cara unas zapatos botas tenis chaqueta camisa
blusa falda jean jeans color labial maquillaje gafas aretes anillo collar bolso sombrero gorra traje marca talla
tinto cafe cafecito gato gata perro perrito comida arepa empanada chocolate lluvia musica cancion salsa baile viaje viajes viajar gym
libro libros luna sol atardecer amanecer playa mar montana finca ciudad pais lugar sitio casa navidad nochebuena feria flores flor
beso besos besito besitos abrazo abrazos abrazote bendiciones exitos
dame manda mandame pasa pasame plantas planta plantita plantitas numero celular telefono whatsapp telegram cita cena almuerzo plata dinero regalo regalos propina nequi bancolombia paypal
entrar entro dejame mejores amigos amigas computo gpu servidor servidores modelo modelos ia inteligencia artificial real persona humana humano robot bot verdad virtual falsa
medellin colombia cartagena bogota cali paisa paisas mexico argentina espana peru chile ecuador venezuela dubai tokio japon paris
europa nueva york miami brasil planes plan sorpresa noticia noticias
mal malo mala pesimo horrible pesado largo dificil duro peor cansado cansada agotado agotada mamado mamada estresado estresada rendido
rendida triste bajoneado bajoneada maluco maluca tuve tuvimos ha sido siendo llevo pase gran excelente consegui trabajo empleo
ascendieron examen entrevista
feliz navidad prospero nuevo nueva fin domingo lunes viernes sabado
desnuda desnudo pack
uno dos tres cuatro primera primero segunda tercera opcion
"""
CONOCIDAS = frozenset((_EN + _ES).split())

EMOJIS_BUENOS = frozenset(
    "❤♥❣🧡💛💚💙💜🤎🖤🤍💖💗💓💕💞💘💝😍🥰😘😗😚😙😊☺🙂😄😃😀😁😆😅😂🤣😉😌😎🤩🥳😏😜😝😋🤭🫶🙌👏👍👌💯✨🔥⭐🌟💫🌸🌹🌷🌺🌻💐🌼🍀☀🌙🌞🌊☕🎄🎁🎅❄🥂🎉🎊"
    "💃🕺🎶🎵💋👑💎🦋🐱🐈🐶🙈🙊🤗😳🥵👀🙏💪✌🤟🫡📸📷👗👠💅🌈🍫🥐🍓")
_ADORNOS_EMOJI = frozenset("\ufe0f\ufe0e\u200d\u20e3\U0001F3FB\U0001F3FC\U0001F3FD\U0001F3FE\U0001F3FF")

# other scripts (Arabic, Hebrew, Russian, Japanese): the whole comment must be the category's own words plus these fillers
_RELLENO = {"ar": "أنت انت إنت إنتي انتي أنتِ يا جدا جداً كتير كثير والله",
            "he": "את ממש מאוד כל כך",
            "ru": "ты очень такая так вы",
            "ja": "です だ ね よ な すごく とても めっちゃ 本当に ほんと の は か"}

_SOY_VIRTUAL = r"(?i)virtual|\b(IA|AI|ИИ)\b"


def _llano(texto):
    return L.plano(texto).replace("'", "").replace("\u00b4", "")


def alarma(texto):
    """A possible minor, self-harm, abuse, violence, a threat or anything on responder's escalate list: hers never to answer."""
    if not (texto or "").strip():
        return False
    if R.es_sensible(texto) or BS.posible_menor(texto):
        return True
    t = _llano(texto)
    return any(re.search(rx, t) for rx in ALARMA)


def sincera(texto):
    """They ask whether there is a real person on this side."""
    t = _llano(texto)
    return any(re.search(rx, t) for rx in SINCERA)


def ya_dijo_virtual(texto):
    """A line of hers that already says what she is."""
    return bool(re.search(_SOY_VIRTUAL, texto or ""))


def _emojis_buenos(texto):
    """False at any symbol that is not one of the harmless emojis (a new or unknown one included)."""
    for c in texto:
        if c.isascii() or c in _ADORNOS_EMOJI or c in EMOJIS_BUENOS or "\U0001F1E6" <= c <= "\U0001F1FF":
            continue
        if unicodedata.category(c)[0] not in "LMNPZ":
            return False
    return True


_ESTIRADAS = ("wow", "omg", "yes", "lol", "hm", "m", "ok")   # the only words whose consonants may be stretched ("wowww")


def _palabra(w):
    """A known word, also stretched ("holaaa", "lindaa", "siiii") or laughter. Only vowels collapse: never "ass" into "as"."""
    formas = (w, re.sub(r"([aeiouy])\1{2,}", r"\1", w), re.sub(r"([aeiouy])\1{2,}", r"\1\1", w), re.sub(r"([aeiouy])\1+$", r"\1", w))
    if any(f in CONOCIDAS for f in formas) or re.sub(r"(.)\1+", r"\1", w) in _ESTIRADAS:
        return True
    return bool(re.fullmatch(r"(?:j[aei]|h[ae]){2,}[jh]?|a?(?:ja){2,}j?", w))


def _conocida_otra_escritura(script, texto):
    cfg = R.BANK["other_scripts"]["rules"].get(script)
    if not cfg:
        return False
    resto = texto
    final = r"\w{0,4}" if script == "ru" else ""   # a Russian stem keeps its short ending; never in Japanese, which has no spaces
    for _, rx in cfg:
        resto = re.sub(f"(?:{rx}){final}", " ", resto, flags=re.I)
    for w in sorted(_RELLENO.get(script, "").split(), key=len, reverse=True):
        resto = resto.replace(w, " ")
    return not any(unicodedata.category(c)[0] in "LN" for c in resto)


def conocido(texto, cat=""):
    """True when every word, sign and emoji is harmless and known."""
    crudo = unicodedata.normalize("NFKC", texto or "")
    crudo = re.sub(r"<3+", " ", crudo)
    sin_menciones = re.sub(r"(?<![\w.])@[\w.]+", " ", crudo)   # tagging a friend is fine; the words around the tag still count
    if sin_menciones != crudo and not sin_menciones.strip():
        return False
    crudo = sin_menciones
    if re.search(r"https?://|www\.|@|#|[:;=]'?-?[(\[/\\]|</3|\bD:", crudo) or not _emojis_buenos(crudo):
        return False
    script = R.script_of(crudo)
    if script:
        return not re.search(r"\d", crudo) and _conocida_otra_escritura(script, crudo)
    t = L.plano(crudo)
    if cat == "vote" and re.fullmatch(r"\s*(la|el|foto|pic|photo|number|numero|#)?\s*[1-4]\W*", t):
        return True
    if cat in ("new_year", "christmas"):
        t = re.sub(r"\b20(26|27)\b", " ", t)
    t = t.replace("i'll", "i will").replace("'", "").replace("\u00b4", "").replace("fin de semana", "finde")
    if re.search(r"\d|\bme voy\b(?! a )", t) or any(c.isalpha() and not "a" <= c <= "z" for c in t):
        return False
    return all(_palabra(w) for w in re.findall(r"[a-z]+", t))


def clasificar(texto, usuario="", dm=False, ahora=None):
    """(category, sure) as responder.classify_conf, after the gate. "escalate" goes to N; "skip" gets nothing."""
    cat, segura = R.classify_conf(texto, dm=dm, ahora=ahora)
    if cat == "escalate" or alarma(texto):
        return "escalate", True
    if cat == "skip" or BS.usuario_joven(usuario):
        return "skip", True
    if cat == "real_ai" or sincera(texto):
        return "real_ai", True
    if not conocido(texto, cat):
        return "skip", segura   # still counted as unsure when the rules could not place it
    return (cat if dm else BS.afinar(cat, texto)), segura
