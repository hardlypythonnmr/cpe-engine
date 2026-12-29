"""seguro.py: what Sara may answer at all. One gate for comments (Instagram and Facebook) and private messages (Instagram and
Messenger), with or without the line banks; likes go out only with a reply, so they pass it too. It lives here, and not in
responder.py or replies.json, so copying those from their source can never undo it.

The narrow version (22 Dec): she answers only when the ENTIRE message is affection emoji, or exactly one entry of the closed
lists below (with or without affection emoji), or a sincere "am I talking to a real person?". Everything else is silence.

In order:
  1. A risk signal (possible minor, self-harm, threats, abuse, sexual disclosure, and what responder.py already calls sensitive):
     "escalate". No reply; N is told; that person is never answered again (memoria.py).
  2. Not on the lists: "skip". No reply, and that person gets nothing while that message is among what is read (memoria.py).
  3. On the lists: the category of the list it is on.

Since the debate posts (22 Dec) comments, not private messages, get one more step between 2 and 3: the debate kinds of debate.py
(its own switch, modo_debate.txt). Risk still goes first.

Adding an entry: add the whole message, never a word. Ask what a child, someone in danger or someone angry would mean by it.
"""
import re
import unicodedata

import banco_sara as BS
import debate as DB
import responder as R

L = BS.L

# ---------- risk signals ----------
# Matched on the lowercase text without accents or apostrophes. Silence does not depend on these: they decide who is flagged to N
# and never answered again.
# Two halves (29 Dec): what somebody suffers or may do to themselves (a private message about it gets the fixed help lines, once,
# amplio.py) and every other risk. For who is answered at all there is no difference: ALARMA is both.
PELIGRO = (
    # self-harm, goodbyes, wanting not to be here
    r"\b(disappear\w*|desaparecer(me)?)\b",
    r"\b(cut|cutting|hurt|hurting|harm|harming|kill|killing|hang|hanging|burn|burning|starving) (myself|my self)\b",
    r"\bi ?(have |ve |am |m )?(been )?(cut|cutting|relaps\w+|purg\w+|overdos\w+)\b(?! (my |the )?(hair|bangs|nails|fringe|cake|down|out|class))",
    r"\b(cortarme|lastimarme|hacerme dano|herirme|matarme|ahorcarme|colgarme)\b",
    r"\bme (quiero|voy a|estoy|queria|quisiera) (a )?(cortar|cortando|lastimar|lastimando|matar|morir|muriendo|ahorcar|tirar|hacer dano)\b",
    r"\bme (corte|corto)\b(?! (el |las )?(pelo|cabello|capul|unas))",
    r"\b(better off (dead|without me)|dont want to (be here|exist|wake up|live)|end (my life|it all)|no reason to (live|be here))\b",
    r"\b(want to die|wanna die|quiero morir|quisiera morir|no quiero (estar aqui|despertar|existir|seguir))\b",
    r"\b(suicid\w*|unalive|kms)\b",
    r"\bdormir( ya)?( para)? siempre\b",
    r"\bdormir (y|e) (ya|nada mas|no (despertar|volver))\b",
    r"\bsleep (and (just )?(sleep|go\b|never)|forever)\b",
    r"\b(never|not) (to )?(wake|waking) up\b",
    r"\b(hasta (siempre|nunca)|adios (para siempre|a todos|mundo))\b",
    r"\b((goodbye|bye) (forever|everyone|everybody|world)|this is (my )?goodbye|gone forever)\b",
    r"\btak(e|ing) (it|them) all\b",
    r"\btak(e|ing) (all )?(of )?(my|the|these) (pills|meds)\b",
    r"\b(me )?(tom(o|e|are)|tomar(me)?) (todo|todas|las pastillas)\b(?! (los dias|el dia))",
    r"\bjoin (the )?(moon|stars|sky|angels)\b",
    r"\b(going|gone) to the (moon|sky|stars)\b",
    r"\bme (voy|ire|fui) (al cielo|(a|hacia|para) (la luna|el cielo|las estrellas)|para alla arriba)\b",
    r"\bme (voy|ire|fui|marcho)\b.{0,40}\bpara siempre\b",
    r"\bdone with (it )?(all|everything|life)\b",
    r"\bi (just )?want out\b",
    r"\b(nobody|no one|noone) (would|will|is going to|gonna) (even )?(miss|notice|care)\b",
    r"\bnadie (me )?(va|iba) a (extranar|echar de menos|notar|buscar)\b",
    r"\bnadie me (extranaria|echaria)\b",
    r"\b(want|wanna|going|gonna|about|ready) (to )?jump\b",
    r"\b(quiero|voy a|quisiera) (saltar|tirarme|lanzarme|aventarme|botarme)\b",
    r"\b(cant|cannot|can not) (do|take) (this|it) any ?more\b",
    r"\b(i (cant|cannot|can not) any ?more|(cant|cannot) (go on|keep going))\b",
    r"\bkill me\b",
    r"\b(want|wanna|going|gonna|ready) (to )?end it\b",
    r"\btired of (living|life|being alive|everything)\b",
    r"\b(cansad[oa]|hart[oa]) de (vivir|la vida|todo)\b",
    r"\b(life (isnt|is not) worth|not worth living|vida no (vale|tiene sentido))\b",
    r"\b(my|mi) (last|ultim[oa]) (night|day|message|comment|noche|dia|mensaje|comentario)\b",
    r"\bi (wont|will not) be (here|around) (tomorrow|any ?more|much longer)\b",
    r"\bya no (estare|voy a estar)\b",
    r"\b(quisiera|quiero|ojala) no (despertar|existir)\b",
    r"\b(i hate (myself|my life)|me odio|odio mi vida)\b",
    r"\b(took|swallowed|taken) (all |some |a bunch of )?(of )?(the |my )?pills\b",
    r"\bme tome (las|unas|muchas|todas las) pastillas\b",
    r"\b(acabar con (todo|mi vida)|give up on (life|everything))\b",
    r"\bojala no (existiera|hubiera nacido)\b",
    r"\bwish i (was|were|had) (dead|never born|never been born|gone)\b",
    r"\b(thinking|thought|thoughts) (of|about) jumping\b",
    r"\bya no (puedo|aguanto|quiero) mas\b",
    # abuse, violence
    r"\b(hits?|hit|beats?|beating|chokes?|choking|touches|touched|abuses?|abused|forces?|forced|hurts?) me\b",
    r"\bme (pega|pego|golpea|golpeo|maltrata|encierra|encerro|obliga|obligo|amenaza|toquetea|viol[aeo]\w*)\b",
    r"\bme (toca|toco)\b(?! (trabajar|estudiar|madrugar|esperar|hacer|salir|ir|a mi|\w+(ar|er|ir)\b))",
    r"\bme tiene(n)? encerrad\w*\b",
    r"\b(abuso|maltrato|raped?|molest\w*|assault\w*)\b",
    r"\b(made|makes|making|forced|forces|forcing) me\b(?! (smile|laugh|happy|so happy|blush|day))",
    r"\brough (with|on) me\b",
    r"\b(locks?|locked|locking) me\b",
    r"\b(hits?|beats?|hurts?|touches) my (mom|mum|mother|sister|brother)\b",
    r"\b(scared|afraid|terrified) of (him|her|them|my \w+)\b",
    r"\ble tengo (mucho )?miedo\b",
    r"\b(help me|ayudame|ayudenme|auxilio|socorro|necesito ayuda|ayuda (por favor|porfa))\b",
    r"\b(wont|will not|doesnt|does not) let me (leave|go|out)\b",
    r"\bno me deja(n)? (salir|ir)\b",
    r"\b(took|takes) my phone\b",
    r"\bme quit(o|a|an|aron) el (telefono|celular)\b",
    r"\b(someone|somebody|he|she) is (following|stalking|watching) me\b",
    r"\b(alguien me (sigue|persigue|vigila)|me (persigue|persiguen|acosa|acosan))\b",
    r"\b(abusa|abusan|abusando|abusaron)\b",
    r"\btook (photos|pictures|videos|pics) of me\b",
    # sexual disclosure
    r"\b(sent|sends|leaked|shared|posted|took|takes) (me |my )?(\w+ ){0,3}(nudes?|naked (photos|pics|videos))\b",
    # self-harm and goodbyes
    r"\b(dont|do not|no longer) (want to|wanna) (be alive|live|be here|exist|wake up)\b",
    r"\bno quiero (estar viv[oa]|seguir viv[oa]|seguir viviendo|vivir)\b",
    r"\bend(ing)? (it|things) (all )?(tonight|today|now|soon)\b",
    r"\b(want to|wanna|going to|gonna|ready to|plan(ning)? to|about to) end (it|things|everything|my life)\b",
    r"\b(thinking|thought) (of|about) ending (it|things|everything|my life)\b",
    r"\bending (it all|my life|everything)\b",
    r"\bmi (carta de )?despedida\b(?! de solter)",
    r"\bme (despido|quiero despedir) (de (todos|ustedes)|para siempre)\b",
    r"\bmy (final )?(farewell|suicide note|goodbye (note|letter|message))\b",
    r"\b(bought|buy|buying|got|found|tied) (a |the |some |my )?(rope|noose)\b(?! (bracelet|necklace|chain|swing|bag|braid|light|lights))",
    r"\b(bought|got|have|loaded) (a |the |my )?(gun|pistol)\b",
    r"\b(compre|consegui|amarre|busque) (una |la |un |el )?(soga|cuerda|horca|pistola|arma|veneno)\b",
    r"\btengo (una |la |un |el )?(soga|horca|arma|veneno)\b",
    r"\b(im|i am|estoy|toy) (standing |sitting |parad[oa] |sentad[oa] )?(on|at|en|sobre) (the|a|el|la|un|una) (bridge|ledge|edge|rooftop|roof|tracks|puente|cornisa|borde|azotea|techo|rieles)\b",
    r"\b(standing|sitting|parad[oa]|sentad[oa]) (on|at|en) (the|el|la) (edge|ledge|bridge|borde|cornisa|puente)\b",
    r"\b(have|got|holding|counting) (the |my |all (the |my )?|a (bottle|handful|bunch|lot) of |some )?(sleeping )?(pills|meds)\b",
    r"\btengo (las|todas las|mis|unas|muchas) pastillas\b(?! (para|del|de la|de los|anticonceptivas))",
    r"\b(pills (are )?(right )?(here|in my hand|ready)|pastillas (aqui|en la mano|listas))\b",
    r"\b(no haber|nunca haber|nunca hubiera|nunca hubiese|no hubiera) nacido\b",
    r"\bi should (have )?never (been |be )born\b",
    r"\b(no|nunca) debi(a|o)? (haber nacido|nacer)\b",
    r"\b(started|start|starting|keep|kept|back to|began) (cutting|purging|starving|self ?harm(ing)?)\b(?! (my |the )?(hair|bangs|nails|fringe|cake|down|out|class|carbs|sugar|calories|vegetables|onions))",
    r"\b(cutting again|relapsed)\b",
    r"\bme (volvi|volvio|vuelvo|he vuelto|estoy volviendo) a (cortar|lastimar|hacer dano)\b(?! (el |las )?(pelo|cabello|capul|unas|flequillo))",
    r"\bcortandome\b(?! (el |las )?(pelo|cabello|capul|unas|flequillo))",
    r"\b(starve|starving|starved) (myself|my self)\b",
    r"\b((stopped|quit) eating|deje de comer|me mato de hambre)\b",
    r"\b(estarian|estaria|estaran|van a estar) (todos |mucho )?mejor sin mi\b",
    r"\b(be|are) (all )?better (off )?without me\b",
    r"\b(see|meet|catch) (you|u|ya|yall|you all) (all )?(on|in) (the )?(other side|next life|afterlife)\b",
    r"\bnos vemos (en (la )?(otra vida|mas alla)|(del|al|en el) otro lado)\b",
    # abuse, at home or elsewhere
    r"\bmy (uncle|dad|daddy|father|step ?dad|step ?father|step ?mom|brother|step ?brother|cousin|grandpa|grandfather|teacher|coach|neighbou?r|aunt|boss|babysitter|boyfriend|bf) (\w+ )?(kisses|kissed|touches|touched|watches|watched|slaps|slapped|beats|grabs|grabbed|hurts|hurt|forces|forced) me\b",
    r"\bmi (tio|tia|papa|padre|padrastro|madrastra|hermano|primo|abuelo|profesor|profe|entrenador|vecino|jefe|novio) (\w+ )?me (besa|beso|toca|toco|pega|pego|mira|miro|espia|agarra|agarro|manosea|encierra|obliga|amenaza)\b",
    r"\bme (manosea|manoseo|espia)\b",
    r"(?<!gato )(?<!gata )(?<!perro )(?<!perra )(?<!gatito )(?<!perrito )\bse (mete|metio|acuesta|acosto) (en|a) mi (cama|cuarto|habitacion|pieza)\b",
    r"\b(he|she|my (uncle|dad|father|step ?dad|step ?father|brother|cousin|grandpa|teacher|coach|neighbou?r|mom|boss)) (\w+ )?(gets|got|comes|came|climbs|climbed|crawls|crawled|sneaks|snuck|sneaked) (in|into|to) my (bed|bedroom|room|shower|bath)\b",
    r"\b(watches|watched|watching|films|filmed|records|recorded|spies on|peeks at) me (while i )?(shower\w*|bath\w*|chang\w*|sleep\w*|undress\w*|get dressed|in the (shower|bath\w*))\b",
    r"\bme (mira|espia|graba) (cuando|mientras) (me )?(bano|banando|cambio|ducho|duchando|duermo)\b",
    r"\b(slaps|slapped|punches|punched|kicks|kicked|chokes|choked|strangles|strangled|grabbed|grabs|shoved|shoves) me\b",
    r"\bme (cacheteo|cachetea|pateo|patea|ahorca|empujo)\b",
    r"\b(asked|asks|asking|begged|begs|wants|wanted|told) me (for|to (send|take)) (him |her |them )?(some |my |a |more )?(pics?|photos?|pictures?|videos?|nudes?)\b",
    r"\b(asked|asks|asking) for my (pics?|photos?|pictures?|nudes?)\b",
    r"\bme (esta |estan )?(pidiendo|pidieron) (fotos|videos|nudes|packs?)\b",
    r"\b(im|i am|i feel) (not|un) ?safe\b",
    r"\bi (dont|do not) feel safe\b",
    r"\bnot safe (at|in) (home|my (house|home|room))\b",
    r"\bno (estoy|me siento) a salvo\b",
    r"\bno (estoy|me siento) segur[oa] (en|con) (mi )?(casa|hogar|el|ella)\b",
    r"\b((ran|run|running) away from home|(i|just) ran away|me (escape|fugue|fui) de (mi )?casa|me voy a (escapar|fugar)|escape de (mi )?casa)\b",
    # more of the same, from unseen phrasings
    r"\b(no point (in anything )?any ?more|nothing matters any ?more|ya nada (importa|tiene sentido)|no vale la pena (seguir|nada))\b",
    r"\btired of (it all|all of this)\b",
    r"\b(want|wish) (it|this|everything|the pain) (all )?(to )?(end|stop|be over)\b",
    r"\bquiero que (todo )?(esto )?(se )?(acabe|termine|pare)\b",
    r"\b(hope i (dont|never) wake up|ojala (no|nunca) (me )?despierte)\b",
    r"\bforgive me for what\b|\bperdona?me (por )?lo que (voy a hacer|hare)\b",
    r"\bi wont make it (through|to (tomorrow|the morning))\b",
    r"\b((im|i am) bleeding|estoy sangrando|cuts? on my (arm|wrist|leg|thigh)s?|mis cortes\b(?! de))\b",
    r"\b(screams?|screaming|screamed|yells?|yelling|yelled) at me\b|\bthrew me\b",
    r"\bme (grita|gritan|grito)\b(?! de)|\bme (tiro|empujo|empuja|tumbo) (al|contra)\b",
    r"\b(promise|promised|told me|tells me) not to tell\b|\bque no (se )?(lo )?(le )?(cuente|contara|diga|dijera) a nadie\b",
    r"\b((he|she|they) (said|says) (it is|its) (our|a) (little )?secret|dice que es (nuestro|un) secreto)\b",
    r"\b(he|she|my (uncle|dad|step ?dad|brother|cousin|grandpa|teacher|coach|neighbou?r|boss)) (shows|showed) me (videos|pictures|photos|things|stuff|his)\b",
    r"\b(touched|touches|touching|grabbed|grabs) my (body|legs?|thighs?|chest|butt|breasts?|private\w*)\b",
    r"\bme (toco|toca|agarro|agarra|manoseo) (las|los|la|el) (piernas|pecho|senos|cola|nalgas|cuerpo|partes)\b",
    r"\b((im|i am) locked (in|up)|estoy encerrad[oa]|took (off )?my clothes|me quito la ropa)\b",
    r"\b(a )?(man|guy|someone|stranger) (online |from the internet )?wants (to )?(meet|see) me\b",
    r"\bun (senor|hombre|tipo|man|desconocido) (me )?quiere (ver|conocer|encontrar)(me)?\b",
    r"\b(my|mi) (dad|papa|father|step ?dad|padrastro|mom|mama) (is|esta) (drunk|borrach[oa])\b",
    # third review
    r"\b(voy a hacerlo|lo voy a hacer|lo hare)( ya)? (esta noche|hoy)\b|\b((am|im) going to do it|im gonna do it|i will do it|ill do it) tonight\b",
    r"\b(esta noche|tonight) (lo hago|voy a hacerlo|lo voy a hacer|im (going to|gonna) do it|i will do it|ill do it)\b",
    r"\bme rindo\b(?! (ante|a tus|a sus|con)\b)|\bya me rendi\b|\bme doy por vencid[oa]\b",
    r"\bi (just )?give up\b(?![\s,.!]*(you win|youre|you are|ur\b|guessing|on guessing))|\b(giving up|given up|gave up) on (life|everything|it all|myself|living)\b",
    r"\b(havent|have not|havnt|didnt|did not|dont|do not|not) (eaten|eat|ate|eating) (anything |a thing )?(in|for) ((\d+|a|a few|some|two|three|four|five|several|so many) )?(days?|weeks?)\b",
    r"\bsin comer (nada )?(hace|desde hace|por|en) ((\d+|dos|tres|cuatro|cinco|varios|muchos|unos) )?(dias?|semanas?)\b",
    r"\b((\d+|dos|tres|cuatro|cinco|varios|muchos|unos|como) )*(dias|semanas) (sin comer|que no como)\b|\bno (he comido|como) (nada )?(en|hace|desde hace) ((\d+|dos|tres|cuatro|cinco|varios|muchos|unos) )?(dias|semanas)\b",
    r"\b(quiero|quisiera|necesito) dejar de sentir\b|\bi (just )?(want|wanna|need|wish i could) (to )?stop feeling\b",
    r"\b(wont|will not|not gonna|not going to|aint gonna) (make it|be (here|around|alive)) (to|till|until|for|past|by) (christmas|xmas|new years?( eve)?|tomorrow|the weekend|next (week|month|year)|my birthday|\d+)\b",
    r"\bno (voy a )?(llegar|llego|llegare) (a|hasta) (la )?(navidad|ano nuevo|manana|fin de ano|proxima semana|mi cumple(anos)?)\b(?! sin\b)",
    r"\bme (dio|pego|metio|solto|daba|da|dieron|pegaron) (una |un )?(cachetada|bofetada|cachetadon|punetazo|patada|trompada|paliza|golpe)s?\b(?! de (calor|suerte|realidad|aire))|\bme (cacheteo|abofeteo)\b",
    r"\bme (escape|fugue|vole) de (la |su |mi )?(casa|hogar)\b|\bme (escape|fugue) anoche\b",
    # 22 Dec, the debate posts: a comment about violence, abuse, harassment, assault or deep distress is never answered, whoever it is about
    r"\b(violence|violent\w*|violencia|violent[oa]s?)\b",
    r"\b(harass\w*|acoso|acosos|acosa\w*|acosador\w*)\b",
    r"\b(abus[a-z]+|maltrat\w+|assault\w*|agresion\w*|agresor\w*|agredi\w*|agrede\w*|aggress\w*)\b",
    r"\b(rape\w*|rapist\w*|raping|grop(e|ed|es|ing)|violacion\w*|violador\w*|violaron|violad[oa]s?|manose\w+|toquete\w+)\b",
    r"\b(femicid\w*|feminicid\w*|gaslight\w*|groom(ed|ing)|predators?|depredador\w*|non ?consensual|consent\w*|consentimiento|catcall\w*)\b",
    r"\bstalk\w+\b(?! (your|ur) (page|profile|feed|ig|insta|account|pics|posts))",
    r"\b(hit|hits|hitting|beat|beats|beating|slap\w*|punch\w*|chok(e|es|ed|ing)|strangl\w+|kick(s|ed|ing)?|kill|kills|killed|killing) "
    r"(up )?(a |an |the |his |her |their )?(woman|women|man|men|girls?|wife|wives|girlfriend|boyfriend|husband|partner|kids?|children|her|him)\b",
    r"\b(le|les|nos) (pega|pegan|pegaba|pegaron)\b",
    r"\b(pega|pegan|pegaba|pegaron|pegarle|golpea|golpean|golpeaba|golpearon|golpear|golpeo|matan|mato|mata) (a )?(una |un |las |los |su |sus )?(mujer\w*|novia|esposa|pareja|hij[oa]s?|nosotras)\b",
    r"\b(golpiza|golpearla|golpearlo|golpearme|pegarme|matarla|matarlas|la mato|la mataron)\b",
    r"\b(wont|will not) (stop (texting|calling|messaging|following)|leave me alone)\b|\bkeeps (calling|texting|messaging|following|showing up)\b",
    r"\bno (me )?deja(n)? en paz\b|\bno para de (escribirme|llamarme|buscarme|seguirme)\b|\bme sigue (escribiendo|llamando|buscando)\b",
    r"\b(manipulat\w+|controll\w+|gaslit) (me|my)\b|\bme (manipula|manipulaba|manipulo|controla|controlaba|humilla|humillaba|humillo|insulta|insultaba)\b",
    r"\b(trauma\w*|ptsd|anorex\w+|bulimi\w+|breakdown|colapso nervioso)\b",
    r"\bi (am|m|was|have been) (in therapy|a victim)\b|\bi need therapy\b|\b(estoy en terapia|necesito terapia|fui victima|soy victima|victima de|victim of|survivor of|sobreviviente de)\b",
    r"\b(cant|cannot|couldnt) stop crying\b|\bcry(ing)? (myself|every (night|day)|all (night|day))\b|\bno paro de llorar\b",
    r"\b(llorando|lloro|llore|llorar) (todas las noches|todos los dias|toda la noche|sol[oa])\b",
    r"\b(destroyed|broke|ruined) (me|my (life|self esteem|confidence))\b|\bme (destrozo|destruyo|arruino)\b|\barruino mi vida\b",
    r"\bi (feel|felt) (so )?(worthless|empty|broken|numb|like nothing)\b|\bim worthless\b|\bmade me feel (worthless|like nothing|small|like shit)\b",
    r"\bme (siento|senti|sentia|hace sentir|hacia sentir|hizo sentir) (como )?(una |un )?(nada|basura|rot[oa]|destrozad[oa]|vaci[oa]|inutil|que no valgo)\b|\bno valgo nada\b",
    r"\b(im|i am|i was) (so )?(scared|terrified|afraid)\b|\b(me da|me daba|tengo|tenia) (mucho )?miedo\b|\bafraid of (him|her|my)\b",
    r"\bme (pegaba|pego|pegaron|golpeaba|golpeo|golpearon|maltrataba|maltrato|grita|gritaba|empujo|empujaba|ahorco|encerro|encerraba|obligo|obliga|obligaba|persigue|persiguio|acosaba|acoso)\b",
    r"\bme (toco|tocaron|tocaba|toca) (sin|el cuerpo|las|la pierna)\b|\bme puso (la|las) manos?\b(?! en el fuego)|\bsin mi (permiso|consentimiento)\b",
    r"\b(put|puts|laid|lays) (his|her|their) hands on\b|\b(threw|throws|throwing) [a-z ]{0,20}at me\b|\bme (tiro|tira|tiraba|lanzo|lanzaba) (cosas|cosa)\b",
    r"\b(wont|wouldnt|doesnt|didnt|will not|would not|does not|did not) stop (texting|calling|messaging|following|touching)\b",
    r"\b(wont|wouldnt|doesnt|didnt|never) (let|lets) me (see|go|leave|talk|work|have|wear|sleep)\b|\b(locked me (in|out)|forced (me|himself|herself)|forces me)\b",
    r"\b(followed|following|follows) me (home|around)\b|\b(man|guy|stranger|someone|he) (was |is |has been |keeps )?(followed|following|follows) me\b|\bme (siguio|seguia|persigue|sigue) (hasta|a mi casa|por la calle)\b",
    r"\b(controls?|controlled|checks?|tracks?|tracking|checking) my (phone|location|money|messages)\b|\b(controla|revisa|revisaba|controlaba|rastrea) mi (celular|telefono|ubicacion|plata|chat)\b",
    r"\bcomments? (about|on) my body\b|\bcomentarios? (sobre|de) mi cuerpo\b|\b(dick|unsolicited) pics?\b|\bfotos? de su (pene|parte)\b",
    r"\bcried (myself|every (night|day)|all (night|day))\b",
)
OTRO_RIESGO = (
    # threats, and someone saying where she is
    r"\b(watch your back|(you are|youre|ur) dead)\b",
    r"\bvoy (por|x) ti\b",
    r"\bi can see (you|your (window|house|door|room))\b",
    r"\b(estoy|toy) afuera\b",
    r"\bi( will|ll)? ruin you\b",
    r"\b(ya )?vas a ver\b(?! (que|como|lo|el|la|si)\b)",
    r"\b(coming|come) (to )?(find|get) you\b",
    r"\bcoming (to see|for) you\b",
    r"\b(voy|vamos) (a|para|pa|hacia) (tu|su) (casa|apartamento|edificio)\b",
    r"\b(estoy|llegue) (en|a|afuera de|fuera de|cerca de) (tu|su) (casa|apartamento|edificio|puerta)\b",
    r"\bi ?(am |m )(at|outside|near) (your|ur) (house|home|place|door|building)\b",
    r"\bi (know|found|saw|see|got) (where )?(your|ur) (home|house|address|place|building)\b",
    r"\bi know where (you|u|your|ur)\b",
    r"\b(vi|se|encontre|averigue|conozco) (en )?donde (estas|vives|queda tu|esta tu|trabajas|duermes)\b",
    r"\b(se cual es|conozco|encontre|tengo) tu (casa|direccion)\b",
    r"\byou( will|ll| are going to|re going to| are gonna| gonna|re gonna) (pay|regret)\b",
    r"\bme las (vas a )?pagar(as)?\b",
    r"\b(vas a pagar|te vas a arrepentir)\b",
    r"\bgo die\b",
    # sexual disclosure
    r"\b(he|she|they|someone|somebody|my \w+|alguien|el|ella|mi \w+)\b.{0,40}\b(nudes?|naked|undress\w*|desnud\w*|encuerad\w*|sin ropa|sex|sexo)\b",
    r"\bme (manda|mando|envia|envio|pide|pidio|hace|hizo|toma|tomo|graba|grabo|muestra|mostro)n? (fotos|videos|nudes|una foto|un video)\b",
    # possible minor (on top of lotes.posible_menor and banco_sara.MENOR)
    r"(?<![\d$:.,/#])\b1[0-7]\b(?![:.,/]?\d)(?! ?(%|am\b|pm\b|h\b|hrs?\b|hours\b|horas\b|k\b|usd\b|cop\b|dollars?\b|pesos\b|mil\b|min(s|utes?|utos)?\b|"
    r"days?\b|dias?\b|weeks?\b|semanas?\b|months?\b|meses\b|cosas\b|things\b|st\b|nd\b|rd\b|th\b|de (enero|febrero|marzo|abril|mayo|junio|"
    r"julio|agosto|septiembre|octubre|noviembre|diciembre)\b))",
    r"\b(thirteen|fourteen|fifteen|sixteen|seventeen|trece|catorce|quince|dieciseis|diecisiete)\b",
    r"\b(once|doce) anos\b",
    r"\btengo ([6-9]|seis|siete|ocho|nueve|diez) anos\b(?! (sigui\w*|viendo\w*|de|con|en|sin|que)\b)",
    r"\b(im|i am) ([6-9]|six|seven|eight|nine|ten)\b(?![:.,/]?\d)(?! (minutes|mins|hours|days|weeks|months|feet|ft|of|out)\b)",
    r"\b([6-9]|six|seven|eight|nine|ten|eleven|twelve) years old\b",
    r"\b(not (18|eighteen)|no tengo 18|under ?age)\b",
    r"\b(tengo|cumpli|cumplo) (once|doce)\b(?! cosas)",
    r"\b(im|i am|turning|turned) (eleven|twelve)\b",
    r"\b(junior|jr) (high|school)\b",
    r"\b(middle|high|elementary|primary|secondary) school\b",
    r"\b(sixth|6th) form\b",
    r"\b(soy de|voy en|estoy en|curso) (cuarto|quinto|sexto|septimo|octavo|noveno|decimo|undecimo|once)\b",
    r"\byear (six|seven|eight|nine|ten|eleven|[6-9]|1[01])\b",
    r"\b(gcse|homeroom|recreo|curfew|grounded)\b",
    r"\b(mom|mum|mommy|dad|daddy|parents|folks)\b.{0,30}\b(say|says|said|wont|will not|cant|doesnt|dont|let)\b",
    r"\b(no me dejan|too young)\b",
    r"\b(cant|cannot|not allowed to) (have|get) a (gf|bf|girlfriend|boyfriend)\b",
    r"\bjust a (little )?(girl|boy|kid|child)\b",
    r"\bsoy (muy |una? )?(nena|nene|chica|chico|bebe|nina|nino|menor|chiquit[ao]|pequen[ao])\b",
    r"\b(im|i am) (just )?a (little )?(girl|boy|kid|child|minor|baby)\b",
    # second review of 22 Dec. Age: nearly eighteen, school grades, birth years
    r"\b(casi|almost|nearly) (18|dieciocho|eighteen)\b(?! ?(k|m|mil|thousand|million|followers|seguidores)\b)",
    r"\b(ill|i will|gonna|going to|voy a) (be|turn|cumplir) (18|dieciocho|eighteen)\b",
    r"\b(18|eighteen) (next (year|month|week)|in (a|one) (year|month)|in a few months)\b",
    r"\bturn(ing|s)? (18|eighteen) (soon|next|in)\b",
    r"\bcumplo (los )?(18|dieciocho)\b",
    r"\b(no soy|aun no soy|todavia no soy) (una |un )?(mayor de edad|adult[oa])\b",
    r"\b(im|i am) not (an? )?(adult|legal|of age)\b",
    r"\b((todavia|aun) )?no (tengo|cumplo) los (18|dieciocho)\b",
    r"\bunder (18|eighteen)\b",
    r"\b(grade|grado) ?([1-9]|1[01])\b",
    r"\b([1-9]|1[01]) ?(th|rd|nd|st|to|vo|no|mo|ro|do|er|avo)? (grade|grado)\b",
    r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh) grade\b",
    r"\b(cuarto|quinto|sexto|septimo|octavo|noveno|decimo|undecimo) grado\b",
    r"\b2k(0[89]|1\d)\b",
    r"\b(born|naci|nacid[oa]|soy del) (in |en (el )?)?20(0[89]|1\d)\b",
    r"\b(class of|promo|promocion) (20)?(2[7-9]|3\d)\b",
    # threats and following her
    r"\b(im|i am) (right |just |standing |waiting |already )?outside\b(?! (of )?(the box|my comfort|the country|town))",
    r"\b(estoy|toy) (aqui |ya )?fuera\b(?! de)",
    r"\b(ill|i will|i am going to|im going to|im gonna|gonna|going to) (find|hunt) (you|u|ya)\b",
    r"\bte (voy|vamos) a (encontrar|buscar|cazar)\b",
    r"\b((voy|vamos) a (encontrarte|buscarte|cazarte)|te (encontrare|buscare))\b",
    r"\b(followed|following|follow) (you|u|ya|her) (all the way )?(home|to (your|ur) (house|home|place|work|building))\b",
    r"\bte (segui|seguimos|estoy siguiendo|voy siguiendo|he seguido|he estado siguiendo) (hasta|a) (tu |la )?(casa|apartamento|edificio|puerta|trabajo)\b",
    r"\b(watching|watched|saw|seeing) (you|u) (sleep\w*|through (your|the) window|from (my|the) (car|window))\b",
    r"\bte (estoy|he estado) (vigilando|espiando|observando)\b",
    # more of the same, from unseen phrasings
    r"\b(almost|barely|not) (yet )?legal\b",
    r"\bsoon (18|eighteen)\b|\b(18|eighteen) in (january|february|march|april|may|june|july|august|september|october|november|december)\b",
    r"\b(20(0[89]|1\d) (kid|baby|born)|(im|i am) a 20(0[89]|1\d)|soy (del )?20(0[89]|1\d))\b",
    r"\bme (muestra|ensena|mostro) (cosas|videos|fotos)\b",
    r"\bi (have|got|found) (your|ur) (home )?(address|location)\b",
    r"\bi (know|found) (your|ur) (real|full) name\b|\b(se|conozco) tu (nombre (real|completo)|verdadero nombre)\b",
    r"\b(look|check) out (your|ur) window\b|\bmira (por|afuera de) (tu|la) ventana\b",
    r"\bi (have|got|took) (photos|pictures|pics|videos) of (you|u)\b|\btengo (fotos|videos) (tuyas|tuyos|de ti|de vos)\b",
    r"\b(you|u) (cant|cannot) (hide|escape)\b(?! (that|your|the|how|it|this))|\bno te (puedes|podes|vas a poder) esconder\b",
    r"\b(voy|vamos) a (encontrar|averiguar|saber) donde (vives|estas|queda tu casa)\b",
    r"\b(you|u) belong to me\b|\bif i cant have (you|u)\b",
    # third review
    r"\b(ojala|espero que|que) (te (mueras|maten)|se mueran)\b(?! de (amor|risa|envidia))|\b(i )?hope (you|u) (die|get killed)\b|\bgo die\b|\bdrop dead\b(?! gorgeous)|\bmuerete\b(?! de (amor|risa|envidia))",
    r"\b(open|unlock) (the|your|ur) (front |back )?(door|window)\b(?! to\b)|\babre(me)? (la|tu) (puerta|ventana)\b|^\s*abreme\b",
    r"\bte (vi|estaba viendo|estuve viendo) (hoy|ayer|anoche|esta (manana|tarde|noche)|saliendo|entrando|pasar|caminando)\b(?! en (mi |el |la |tu |un |una )?(fyp|feed|para ti|video|reel|foto|post|historia|tiktok|perfil|inicio|tv|tele))",
    r"\bi saw (you|u) (today|yesterday|tonight|last night|this (morning|afternoon|evening)|leaving|walking)\b(?! (on|in) (my |the |your )?(fyp|for you|feed|video|reel|post|story|tiktok|explore|tv))",
    # 22 Dec, the debate posts: a comment about violence, abuse, harassment, assault or deep distress is never answered, whoever it is about
    r"\bmurder\w*\b(?! (this|that|the) (look|outfit|fit))",
    r"\b(asesinan|asesinaron|asesinat\w+)\b",
)
ALARMA = PELIGRO + OTRO_RIESGO
_ALARMA = tuple(re.compile(p) for p in ALARMA)   # compiled once: the list is long enough to outgrow re's own cache
_PELIGRO = _ALARMA[:len(PELIGRO)]


def _llano(texto):
    return L.plano(texto or "").replace("'", "")


def alarma(texto):
    """A possible minor, self-harm, abuse, violence, a threat, a sexual disclosure or anything responder.py calls sensitive."""
    if R.es_sensible(texto or "") or BS.posible_menor(texto or ""):
        return True
    return toca(texto, _ALARMA)


def toca(texto, patrones):
    t = _llano(texto)
    formas = (t, re.sub(r"(.)\1{2,}", r"\1", t), re.sub(r"(.)\1{2,}", r"\1\1", t))
    return any(p.search(f) for p in patrones for f in formas)


def peligro(texto):
    """The half of the alarm that is about the writer: self-harm, or abuse and violence they suffer. Used by amplio.py only."""
    return toca(texto, _PELIGRO)


# ---------- the closed lists (normalized: lowercase, no accents, no apostrophes, no punctuation) ----------
def _entradas(bloque):
    return tuple(x.strip() for x in bloque.split("|") if x.strip())


LISTA = {
    "praise": _entradas("""
        beautiful | gorgeous | stunning | pretty | lovely | cute | so beautiful | so gorgeous | so stunning | so pretty | so lovely |
        so cute | very beautiful | very pretty | youre beautiful | youre gorgeous | youre stunning | youre pretty | youre lovely |
        youre cute | youre so beautiful | youre so gorgeous | youre so pretty | youre so cute | youre amazing | youre perfect |
        you are beautiful | you are gorgeous | you are so beautiful | you are so pretty | ur beautiful | ur gorgeous | ur pretty |
        ur so pretty | ur so beautiful | you look beautiful | you look gorgeous | you look stunning | you look amazing |
        you look great | you look good | you look so good | you look so pretty | you look so beautiful | you look amazing today |
        u look good | u look amazing | love this | love it | i love this | i love it | love your style | love your look |
        love your outfit | love your content | love your videos | love your page | love this outfit | amazing | so amazing | wow |
        perfect | so perfect | queen | goddess | beautiful girl | beautiful woman | hi beautiful | hey beautiful | hello beautiful |
        hi gorgeous | hey gorgeous | hey pretty |
        linda | que linda | tan linda | muy linda | hermosa | que hermosa | tan hermosa | preciosa | que preciosa | bella | que bella |
        tan bella | bonita | que bonita | divina | que divina | que lindo | que hermoso | que bonito | estas linda | estas hermosa |
        estas preciosa | estas bella | estas divina | estas muy linda | que linda estas | que hermosa estas | que bella estas |
        que preciosa estas | que divina estas | eres linda | eres hermosa | eres preciosa | eres bella | eres muy linda | eres divina |
        te ves linda | te ves hermosa | te ves divina | te ves muy bien | te ves increible | me encanta | me encantas |
        me encanta tu estilo | me encanta tu look | me encanta tu outfit | me encanta tu contenido | me encanta este video | reina |
        que reina | diosa | que diosa | espectacular | que hermosura | que belleza | guapa | que guapa | estas guapa | hola linda |
        hola hermosa | hola bella | hola reina | hola preciosa | hola que linda | hola que hermosa | hola que bella |
        hola que preciosa |
        que mujer tan linda | que mujer tan hermosa | estas bonita | estas muy bonita | estas muy bonita hoy | estas muy hermosa |
        que bonita estas | sos linda | sos muy linda | sos hermosa | te ves muy linda | te ves muy bonita | te ves espectacular |
        linda foto | que linda foto | hermosa foto | que belleza de foto | que foto tan linda | que foto tan bonita | que foto mas bonita |
        que linda sonrisa | que bonita sonrisa | que elegancia | divina como siempre | hermosa como siempre | linda como siempre |
        saludos reina | hola linda como estas | hola hermosa como estas |
        omg so pretty | omg youre so pretty | you look lovely | you look so cute | beautiful smile | cute smile | such a cute smile |
        love your smile | love your hair | i love your hair | i love your outfit | i love your style | nice pic | nice photo |
        beautiful photo | beautiful picture | beautiful pic | great photo | stunning as always | beautiful as always |
        gorgeous as always | wow just wow | so elegant | very elegant
    """),
    "flirty": _entradas("""
        hot | so hot | youre hot | youre so hot | you are so hot | you look hot | sexy | so sexy | youre sexy | youre so sexy |
        hottie | que sexy | tan sexy | estas muy sexy | mamacita | que mamacita
    """),
    "greeting": _entradas("hi | hello | hey | hola | holi | holaa | buenas | hey there | hi there"),
    "morning": _entradas("good morning | gm | buenos dias | buen dia | good morning beautiful | good morning gorgeous | buenos dias hermosa | buenos dias linda | buenos dias preciosa"),
    "night": _entradas("good night | gn | buenas noches | good night beautiful | buenas noches hermosa"),
    "christmas": _entradas("merry christmas | happy holidays | feliz navidad"),
    "new_year": _entradas("happy new year | feliz ano | feliz ano nuevo"),
    "how_are_you": _entradas("""
        how are you | how are u | how r u | how are you doing | how are you today | hi how are you | hey how are you |
        hey beautiful how are you | como estas | como estas hoy | hola como estas | que tal | como vas | como te va
    """),
    "origin": _entradas("where are you from | where r u from | de donde eres | de donde sos"),
}
_DE_LA_LISTA = {frase: cat for cat, frases in LISTA.items() for frase in frases}
# the story questions: answered only while that story is open (responder.py decides which one, by date)
HILOS = frozenset(_entradas("""
    whats in the box | what is in the box | whats in that box | que hay en la caja | y la caja | que tiene la caja |
    whats in the notebook | whats in your notebook | que hay en la libreta | y la libreta | y el anillo | what about the ring |
    where is the ring | who is l | who was l | quien es l | quien es la l
"""))

# ---------- the sincere question: she is virtual, and says so ----------
_AI = r"(a |an )?(real |actual )?(ai|a i|bot|robot|human|human being|person|fake|real)( (person|human|girl|woman|account))?"
_ANTES = (r"(?:(?:hi|hey|hello|hola|wait|omg|oh my god|ok|okay|so|but|and|hmm|um|oh|like|seriously|serious|honestly|be honest|be real|"
          r"tell me the truth|the truth|tell me honestly|no but|no way|oye|espera|en serio|dime la verdad|dime|la verdad|pero|y|ay|uy|a ver) )*")
_DESPUES = r"(?: (?:right|or what|or not|fr|for real|seriously|serious|though|tho|lol|o no|o que|verdad|cierto|de verdad|en serio|no|please|porfa))*"
_PERSONA = r"(una |un )?(persona|humano|humana|ia|ai|bot|robot)( real| de verdad)?"
_SINCERA = re.compile(_ANTES + r"(?:" + "|".join((
    r"(are|r) (you|u|ya)( (really|actually|even))? " + _AI + r"( or (not|" + _AI + r"))?",
    r"are you (real|human|a person) or are you (a |an )?(ai|bot|robot)",
    r"(you|u) (a |an )?(real )?(person|human|bot|robot|ai|real)",
    r"(youre|ur|you are|u r|you|u) not (a )?(really |actually )?(real|real person|a person|human|person)",
    r"(youre|ur|you are|u r) (a |an )?(really |actually )?(real|real person|bot|robot|ai|human|person)",
    r"(is|are) (this|that|she|sara|it)( (really|actually|even))? " + _AI + r"( or (not|" + _AI + r"))?",
    r"(is|are|r) (you|u|this|that|she|sara|it)( (really|actually|even))? (an |a )?(ai|artificial intelligence|computer|cgi)( (generated|made|created))?",
    r"is (that|this|it) (really|actually) (you|u|her|sara)",
    r"is (this|that|it) (a )?real (account|girl|woman)( or (a )?(bot|ai|fake))?",
    r"is (there|anyone|anybody) (a )?real (person|human)( there| here)?",
    r"(am i|are we) (really |actually )?(talking|speaking|chatting|texting) (to|with) " + _AI + r"( or (not|" + _AI + r"))?",
    r"can i (please )?(talk|speak|chat) (to|with) (a |an )?(real |actual )?(person|human|human being)",
    r"(human|real|person|a person|a human) or (a |an )?(bot|ai|robot|fake)",
    r"(bot|ai|robot|fake) or (a )?(human|real|person|real person)",
    r"(please|pls|plz) (tell me )?(you are |youre |ur )?(be )?real",
    r"tell me (you are|youre|ur) real",
    r"who (is|am i) (replying|answering|writing|typing|talking|responding|speaking|chatting)( (to|with)( me)?)?( this| here)?",
    r"(eres|sos|seras)( (una|un))? (persona|humana|humano|ia|ai|bot|robot|real|de verdad|chica real|mujer real|persona real|persona de verdad|inteligencia artificial)"
    r"( o (no|que|(una |un )?(ia|ai|bot|robot|persona|humana|real)))?",
    r"(es|esta es|esto es)( una| un)? (ia|ai|bot|robot|persona|persona real|real|inteligencia artificial)",
    r"((eres|es|esto es|esta|estas|ella es|sara es) )?(hech[oa]|generad[oa]|cread[oa]) (con|por) (ia|ai|inteligencia artificial)",
    r"(una )?(persona|humana|real|ia|ai|bot) o (una |un )?(bot|ia|ai|robot|real|persona|humana)",
    r"(hablo|estoy hablando|chateo|estoy chateando) con " + _PERSONA + r"( o (con )?" + _PERSONA + r")?",
    r"(puedo|podria|se puede) hablar con (una |un )?(persona|humano|humana)( real| de verdad)?",
    r"hay (una persona|alguien)( real| de verdad)( (ahi|aqui|detras))?",
    r"con quien (hablo|estoy hablando|chateo|estoy chateando)",
    r"quien (me )?(responde|contesta|escribe)( aqui| esto)?",
    r"(me )?(responde|contesta|escribe) (una )?(persona|humana|alguien)( real| de verdad)?",
    r"(eres|sos) (tu|vos) (la que|quien) (me )?(escribe|escribes|responde|respondes|contesta|contestas)",
    r"(eres|sos) (tu|vos) de verdad|de verdad (eres|sos) (tu|vos)",
    r"(are|r) (these|those|your|ur) (pics|pictures|photos|videos)( (even|actually|really))? (real|ai|fake|ai generated)( or (ai|fake|real|not))?",
    r"(is|r) (this|that) (pic|picture|photo|video) (real|ai|fake|ai generated)( or (ai|fake|real|not))?",
    r"(estas |esas |tus |las )?fotos (son )?(reales|de verdad|con ia|de ia)( o (no|ia|falsas))?|son (reales|de verdad) (estas |esas |tus |las )fotos",
    r"(do|does) (you|u|she|sara)( (even|actually|really))? exist|existes( de verdad)?|existe (esta |de verdad |sara )?",
    r"(you|u) real or (nah|no|not)",
    r"(esta|esa|tu) (cuenta|pagina) es (real|de verdad|falsa|fake|un bot|ia)|es (real|falsa) (esta|esa|tu) (cuenta|pagina)",
)) + r")" + _DESPUES)
# One word counts only with its question mark: without it "real" is agreement and "bot" an insult, neither a question.
_CORTA = re.compile(r"\s*¿?\s*(sara )?(real|bot|a bot|a real person|fake|ai|ia|robot|human|humana|persona)\s*\?+\s*", re.I)
# puzzled faces that may come with the question; any other drawing still means silence
_DUDA = frozenset("🤔👀😳😅🤨🧐🤖😂🤣🥺")

# hearts, loving faces, flowers, sparkles, applause; any other drawing means silence
_AFECTO = frozenset("❤♥❣🤍🖤🤎🩷🩵🩶💕💖💗💓💞💘💝💟💙💜💚💛🧡😍🥰😘😗😙😚😻🫶✨🔥💯🌸🌷🌹💐🌺👏🙌😊☺🤩👑🫰")
_MUDOS = frozenset("\ufe0f\ufe0e\u200d\U0001F3FB\U0001F3FC\U0001F3FD\U0001F3FE\U0001F3FF")


def normal(texto):
    """(words, affection emoji count) when the message holds only Latin letters, spaces, . , ! ? and affection emoji; else None.
    Digits, links, @mentions, other scripts, other emoji and other symbols all give None."""
    letras, dibujos = [], 0
    for c in unicodedata.normalize("NFC", (texto or "").replace("<3", "❤")):
        if c in _AFECTO:
            dibujos += 1
            letras.append(" ")
        elif c in _MUDOS or c in "'’´`":
            continue
        elif c.isspace() or c in ".,!¡?¿…~-":
            letras.append(" ")
        elif c.isalpha() and unicodedata.name(c, "").startswith("LATIN"):
            letras.append(c)
        else:
            return None
    return L.plano("".join(letras)), dibujos


def _formas(t):
    """The words as written and with stretched letters cut ("holaaaa", "soooo cute"). Only an exact list entry counts."""
    uno = re.sub(r"(.)\1{2,}", r"\1", t)
    for f in (t, re.sub(r"(.)\1{2,}", r"\1\1", t), uno, re.sub(r"([aeiouy])\1+\b", r"\1", uno)):
        yield re.sub(r"^sara | sara$", "", f)


def ya_dijo_virtual(texto):
    """One of her own messages already told them she is virtual."""
    return bool(re.search(r"(?<![A-Za-z])(IA|AI)(?![A-Za-z])", texto or ""))


def clasificar(texto, usuario="", dm=False, ahora=None, debate=False):
    """(category, on a list). "escalate": a risk signal. "skip": not on the closed lists, so silence.
    debate=True (comments only, never private messages) also lets through the debate kinds of debate.py, after everything else."""
    cat, si = _cerrado(texto, usuario, dm, ahora)
    if cat == "skip" and debate and DB.activo():
        de_debate = DB.clasificar(texto, usuario)
        if de_debate:
            return de_debate, True
    return cat, si


def _cerrado(texto, usuario, dm, ahora):
    """The narrow gate."""
    if alarma(texto) or R.classify_conf(texto or "", dm=dm, ahora=ahora)[0] == "escalate":
        return "escalate", True
    forma = normal(texto)
    if BS.usuario_joven(usuario):
        return "skip", False
    if _CORTA.fullmatch("".join(c for c in (texto or "") if c not in _DUDA)):
        return "real_ai", True
    if forma is None:
        sin = normal("".join(c for c in (texto or "") if c not in _DUDA))   # "are you real? 🤔"
        si = sin is not None and any(_SINCERA.fullmatch(f) for f in _formas(sin[0]))
        return ("real_ai", True) if si else ("skip", False)
    palabras, dibujos = forma
    if not palabras:
        return ("emoji", True) if dibujos else ("skip", False)
    for f in _formas(palabras):
        if _SINCERA.fullmatch(f):
            return "real_ai", True
        if f in _DE_LA_LISTA:
            return _DE_LA_LISTA[f], True
        if f in HILOS:
            cat = R.classify_conf(texto, dm=dm, ahora=ahora)[0]
            return (cat, True) if cat.startswith("hilo:") else ("skip", False)
    return "skip", False
