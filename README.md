<img alt="A következő 36 óra Budapesten egyetlen égbolt-panorámán: hőmérsékleti görbe, naplemente, holdas éjszaka, másnapi eső, sárga ködfigyelmeztetés, csapadékvalószínűség és szélsebesség" src="https://raw.githubusercontent.com/FabianGabor/ha-idokep-hu/main/docs/images/panorama-sotet.webp">

<h1 align="center">Időkép a Home Assistantban</h1>

<p align="center">
  <strong>Magyarország időjárása a saját okosotthonodban.</strong><br>
  Előrejelzés, riasztások, radar és valódi mérések egyetlen integrációban, ingyen, regisztráció nélkül.
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=FabianGabor&repository=ha-idokep-hu&category=integration"><img alt="Időkép hozzáadása a HACS-hoz" src="https://my.home-assistant.io/badges/hacs_repository.svg"></a>
</p>

<p align="center">
  <a href="#telepítés-hacs-on-keresztül">Telepítés</a> ·
  <a href="#beállítás">Beállítás</a> ·
  <a href="#kártyák">Kártyák</a> ·
  <a href="#entitások">Entitások</a> ·
  <a href="#felhasználási-példák">Automatizálási példák</a>
</p>

## Tervezz három hétre előre

A következő 36 órát óránként látod hőmérséklettel, csapadékeséllyel és széllel, a következő 21 napot naponta, és azt is, mikor várható köd, hidegfront vagy szeles nap.

## Tudd meg, mielőtt odaér

Zivatar, szél, eső, ónos eső, hófúvás, havazás, köd, fagy és hőség: mind a kilenc veszélyt külön figyelheted, a saját sárga, narancs vagy piros szintjével. Külön szenzor jelzi, ha a következő órában vihar várható.

<img alt="Az érvényes figyelmeztetések szintenként, a vihar-előrejelzés, és a kilenc riasztástípus, köztük a sárga ködriasztás" src="https://raw.githubusercontent.com/FabianGabor/ha-idokep-hu/main/docs/images/riasztasok-sotet.webp">

## Bízd az otthonodra

Az időjárásból automatizálás lesz, te pedig foglalkozhatsz mással.

| Ha… | …akkor az otthonod |
|---|---|
| zivatar várható a következő órában | behúzza a napellenzőt |
| mára eső várható | kihagyja az öntözést |
| narancs vagy piros riasztás lép életbe | értesítést küld a telefonodra |
| mára fagyriasztás van érvényben | emlékeztet, hogy vidd be a növényeket |

Az első kettőt készen kimásolhatod a [felhasználási példák](#felhasználási-példák) közül, a riasztásokhoz pedig a [WEATHER_ALERTS.md](WEATHER_ALERTS.md) ad mintákat.

## Mérés a szomszédból

Az Időkép felhasználóinak időjárás-állomásai helyben mért adatokat adnak a környékedről. Vedd fel a sajátodat vagy a legközelebbit, és adj mellé tartalékot: ha az egyik leáll, a tartalék automatikusan átveszi a helyét.

<img alt="Két budapesti időjárás-állomás mérései: hőmérséklet, páratartalom, légnyomás, szél és csapadék, a tartalék állomás jelölésével" src="https://raw.githubusercontent.com/FabianGabor/ha-idokep-hu/main/docs/images/allomasok-sotet.webp">

## Nézd, merre tart az eső

A radarkép az ország pillanatnyi csapadékát mutatja, a radarvideó pedig az elmúlt másfél órát és a következő másfél óra előrejelzését.

<img alt="Az Időkép országos radarképe és mellette a radarvideó" src="https://raw.githubusercontent.com/FabianGabor/ha-idokep-hu/main/docs/images/radar-sotet.webp">

## Lásd, amit az észlelők látnak

Az Időkép észlelőinek friss jelentései a Home Assistant saját Térkép kártyáján jelennek meg, a választott területen.

<img alt="Budapest környéki Időkép-észlelések a Térkép kártyán" src="https://raw.githubusercontent.com/FabianGabor/ha-idokep-hu/main/docs/images/terkep-sotet.webp">

## Otthon, nyaraló, nagyszülők

Annyi települést veszel fel, amennyit szeretnél, a budapesti kerületeket is külön. Elég bemásolnod a település oldalának címét az idokep.hu-ról. Mindegyik saját előrejelzést, riasztásokat és állomásokat kap.

<img alt="Győr és Debrecen aktuális időjárása egymás mellett, a helyi állomásokon mért hőmérséklettel" src="https://raw.githubusercontent.com/FabianGabor/ha-idokep-hu/main/docs/images/helyszinek-sotet.webp">

<details>
<summary><strong>Így néz ki telefonon</strong></summary>

<img alt="A bemutató irányítópult telefonon, sötét módban" src="https://raw.githubusercontent.com/FabianGabor/ha-idokep-hu/main/docs/images/mobil.webp" width="390">

</details>

## Kezdd el most

1. Keresd meg a HACS-ban (vagy nyisd meg az alábbi gombbal), és töltsd le.
2. Indítsd újra a Home Assistantot.
3. Vedd fel az Időkép integrációt, és írd be a településed nevét, vagy másold be az idokep.hu-s oldalának címét.

Nem kell hozzá felhasználói fiók, API-kulcs vagy YAML. Ha az Időkép tartósan nem érhető el, a riasztások „nem elérhető” állapotba kerülnek, és nem jeleznek tévesen.

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=FabianGabor&repository=ha-idokep-hu&category=integration"><img alt="Időkép hozzáadása a HACS-hoz" src="https://my.home-assistant.io/badges/hacs_repository.svg"></a>
</p>

<sub>A képek egy bemutató irányítópultról készültek, valódi Időkép-adatokkal. A rajtuk látható kártyák nagy része külön telepíthető, lásd: [Kártyák](#kártyák). Az integráció közösségi fejlesztés, nem az Időkép hivatalos terméke.</sub>

---

## Követelmények

- Home Assistant **2026.10.0** vagy újabb
- A Python-függőségeket a Home Assistant kezeli; külön telepítésük nem szükséges
- Magyarországi település, amelyet az idokep.hu ismer

> **A korábbi Időkép integrációt használod?** A helyszíneid, az előzményeid és az automatizálásaid megmaradnak, lásd: [Átállás a korábbi Időkép integrációról](#átállás-a-korábbi-időkép-integrációról).

## Telepítés HACS-on keresztül

[![Időkép hozzáadása a HACS-hoz](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=FabianGabor&repository=ha-idokep-hu&category=integration)

Az integráció benne van a HACS alaplistájában, ezért nem kell egyedi repóként hozzáadni.

1. **Megnyitás:** kattints a fenti gombra, vagy keresd meg a HACS-ban (Home Assistant 2026.11-től: Marketplace) az „Időkép” integrációt. Ha több ilyen nevűt látsz, a `FabianGabor/ha-idokep-hu` repót válaszd.
2. **Telepítés:** kattints a **Letöltés** gombra, majd indítsd újra a Home Assistantot.

### Kézi telepítés

Másold a `custom_components/idokep_hu` mappát a Home Assistant konfigurációs könyvtárának `custom_components` mappájába, majd indítsd újra a Home Assistantot.

## Beállítás

1. Menj a **Beállítások > Eszközök és szolgáltatások** oldalra.
2. Kattints a **+ Integráció hozzáadása** gombra, és keresd meg az „Időkép” integrációt.
3. Add meg a helyszínt: írd be a település nevét, vagy másold be az oldalának címét a böngészőből, pl. `https://www.idokep.hu/idojaras/Győr`. Az óránkénti és a 30 napos előrejelzés oldalának címe is jó.

| Paraméter | Leírás |
|---|---|
| **Helyszín** | A település neve úgy, ahogy az idokep.hu címében szerepel, pl. `Budapest`, `Győr`, `Szentendre` (a `https://www.idokep.hu/idojaras/Győr` oldal alapján). Ékezetekkel és anélkül is megadható, vagy bemásolhatod az oldal teljes címét. Budapesti kerület: `Budapest XI. ker`; a `Budapest XI. kerület`, `Budapest 11. kerület` és `XI. kerület` alak is jó. |

Mentéskor az integráció lekéri a helyszín előrejelzését. Ha az Időkép nem érhető el, vagy nem ismeri a települést, hibaüzenetet kapsz. Sikeres beállításkor az integráció kiírja a felismert helyszínt, és a bejegyzés is ezt a nevet kapja.

Több helyszín is felvehető, mindegyik külön bejegyzésként. Ugyanaz a helyszín csak egyszer adható hozzá. A budapesti kerületek külön helyszínek, saját adatokkal.

### Helyszín módosítása

A bejegyzés menüjében (**⋮ > Újrakonfigurálás**) a helyszín módosítható. Az entitások és az entitásazonosítók megmaradnak, az eszköz neve az új helyszínre változik.

### Időjárás-állomás hozzáadása

Egy helyszínhez az Időkép felhasználóinak időjárás-állomásait is felveheted, a sajátodat vagy bárki másét:

1. Keresd meg az állomást az idokep.hu oldalon, és nyisd meg az oldalát, pl. `https://www.idokep.hu/automata/felhasznalonev`.
2. A **Beállítások > Eszközök és szolgáltatások > Időkép** oldalon a helyszín **⋮** menüjében válaszd az **Időjárás-állomás hozzáadása** lehetőséget.
3. Add meg a felhasználónevet (a cím `automata/` utáni részét), vagy másold be a teljes címet.

Egy helyszínhez több állomás is tartozhat, és az állomásnak nem kell a településen lennie. Törölni ugyanitt, az állomás **⋮** menüjében tudod.

Ha több állomást adsz hozzá, a helyszín közös mérési szenzorai automatikusan átváltanak a következőre, amikor egy állomásnak már nincs 1 óránál frissebb adata. Alapból a hozzáadás sorrendje számít. Ha mást szeretnél, az állomásnál válaszd a **Sorrend módosítása** lehetőséget, és add meg, hányadik legyen az állomás.

### Észlelések területe

A bejegyzés **Beállítás** (fogaskerék) gombjával térképen megadhatod, melyik terület észleléseit mutassa az integráció. Alapból ez a Home Assistantban beállított otthon 80 km-es környezete. Ha a helyszín máshol van, vagy több helyszínt használsz, mozgasd a középpontot a településre.

## Entitások

Minden helyszínhez egy „Időkép <település>” szolgáltatás-eszköz tartozik a következő entitásokkal.

### Entitásazonosítók

Az új helyszínek entitásainak azonosítója `<típus>.idokep_<település>_<entitás neve>`, például `sensor.idokep_nyiregyhaza_homerseklet`. Az entitások neve magyar nyelvű Home Assistantban magyar, más nyelven angol; a leírás a magyar neveket használja. Ha az eszköz helyiséghez van rendelve, a Home Assistant alapból a helyiség nevét is az azonosító elejére teszi (például `sensor.nappali_idokep_nyiregyhaza_homerseklet`). Ez a később létrejövő entitásokra és az azonosítók újragenerálására is igaz. Ha átnevezted az eszközt, az „Időkép <település>” helyett a saját neved kerül az azonosítóba.

A korábban létrehozott entitások megtartják az azonosítójukat, ezért a kártyák és az automatizálások frissítés után is működnek. Ha a régieket is az új formára állítanád, nyisd meg az „Időkép <település>” eszközt, és a **⋮** menüben válaszd az **Entitásazonosítók újragenerálása** (angolul *Recreate entity IDs*) lehetőséget. A Home Assistant előbb megmutatja a régi és az új azonosítókat. A kártyákban, automatizálásokban és sablonokban használt azonosítókat ezután kézzel kell átírni.

### Időjárás

| Entitás | Leírás |
|---|---|
| `weather.idokep_<település>` | Aktuális állapot és hőmérséklet, óránkénti és napi előrejelzés (`weather.get_forecasts` akcióval kérhető le). Napnyugta után a derült idő `clear-night`-ként jelenik meg, a jelenlegi állapotnál és az óránkénti előrejelzésben is, a részben felhős idő ikonján pedig a nap helyén hold van. |

Az óránkénti előrejelzés a szelet is tartalmazza: `wind_bearing` az irány fokban (ahonnan a szél fúj), `wind_speed` a szélsebesség km/h-ban.

További attribútumok: `precipitation_probability` (az aktuális órára, %), `short_forecast` (rövid szöveges előrejelzés).

### Szenzorok

| Entitás | Leírás |
|---|---|
| Hőmérséklet | Aktuális hőmérséklet (°C) |
| Időjárási állapot | Időjárási állapot (Home Assistant állapotkód, pl. `cloudy`) |
| Időjárás leírása | Az állapot az Időkép saját szavaival, pl. „Erősen felhős”. **Alapértelmezetten kikapcsolva.** |
| Napkelte / Napnyugta | Napkelte és napnyugta időpontja |
| Rövid előrejelzés | Rövid szöveges előrejelzés |
| Napi előrejelzés | Az állapot az Időkép napi előrejelzésének címe. Attribútumok: `title`, `text` (a teljes szöveg), `author`, `updated` (a frissítés ideje az Időkép megfogalmazásában), `dress_title` („Mit vegyek fel?”) és `dress_image` (a hozzá tartozó kép címe) |
| Mai / Holnapi időjárási jelenség | A napi előrejelzésben mára, illetve holnapra jelzett időjárási jelenség az Időkép saját szövegével, pl. „Köd” vagy „Szeles nap”. Ha nincs ilyen, „Nincs” (`none`). A `phenomena` attribútumban a jelenségek dátuma (`date`), típusa (`type`) és szövege (`description`) szerepel |
| Következő időjárási jelenség | A legközelebbi (akár mai) jelzett jelenség. A napja a `date` attribútumban van, a `phenomena` attribútum a következő három hét összes jelenségét felsorolja |
| Zivatar-, Szél-, Eső-, Ónoseső-, Hófúvás-, Havazás-, Köd-, Fagy- és Hőségriasztás | Típusonként egy szenzor, állapota az adott riasztás szintje: „Nincs” (`none`), „Sárga” (`yellow`), „Narancs” (`orange`) vagy „Piros” (`red`). A `now` attribútum a pillanatnyi, a `today` a mai szint, az állapot a kettő közül a magasabb. Részletek: [WEATHER_ALERTS.md](WEATHER_ALERTS.md) |

### Eső 1 órán belül

A `binary_sensor.idokep_<település>_eso_1_oran_belul` be van kapcsolva, ha az Időkép szerint a következő órában esik a településen. A `starts_at` attribútum az eső kezdete, a `forecast` a hátralévő percek listája (`datetime`, `intensity`). Az `intensity` az Időkép saját, mértékegység nélküli skálája, 0 = nem esik; nem mm. Az adat 5 percenként frissül, és csak bekapcsolt entitásnál töltődik le. Magyarországon kívüli településnél az érzékelő nem elérhető, mert oda az Időkép nem ad adatot.

### Radar (kamera)

| Entitás | Leírás |
|---|---|
| Radarkép | Az Időkép aktuális országos radarképe |
| Radarvideó | Az Időkép radarvideója: az elmúlt kb. másfél óra csapadékmozgása és a következő kb. másfél óra előrejelzése, folyamatosan ismételve |

A radar az egész országot mutatja, ezért minden helyszínnél ugyanaz. A képet és a videót a Home Assistant csak akkor tölti le, amikor valaki megnézi (legfeljebb 5 percenként), és több helyszín esetén is csak egyszer. A videó az entitás részletes nézetében vagy élő nézetre állított kártyán indul el, máshol az állókép látszik:

```yaml
type: picture-entity
entity: camera.idokep_budapest_radarvideo
camera_view: live
show_state: false
```

### Időjárás-állomások

Minden hozzáadott állomás külön „Időkép <hely> (<felhasználónév>)” eszköz. Csak azokhoz az értékekhez jön létre szenzor, amelyeket az állomás ténylegesen mér.

| Entitás | Leírás |
|---|---|
| Hőmérséklet | °C |
| Páratartalom | % |
| Légnyomás | hPa |
| Szélirány | Fokban, ahonnan a szél fúj |
| Szélerő / Széllökés | Alapból km/h-ban, az entitás beállításainál átváltható |
| Csapadékintenzitás | mm/h |
| 24 órás csapadék | Az elmúlt 24 óra csapadéka (mm) |
| Utolsó mérés | Diagnosztikai szenzor: az állomás legutóbbi mérésének időpontja |

Az 1 óránál régebbi mérés nem jelenik meg: ha az állomás leáll, a szenzorai „nem elérhető” állapotba kerülnek, az *Utolsó mérés* pedig mutatja, mikor küldött adatot utoljára (legfeljebb egy napra visszamenőleg).

Legalább két állomásnál a helyszín „Időkép <település>” eszközén közös szenzorok is létrejönnek: *Mért hőmérséklet*, *Páratartalom*, *Légnyomás*, *Szélirány*, *Szélerő*, *Széllökés*, *Csapadékintenzitás* és *24 órás csapadék*. A „mért” szó csak a hőmérsékletnél szerepel, mert ott az Időkép saját, *Hőmérséklet* nevű értékétől különbözteti meg az állomásokét. Mindegyik közös szenzor a sorrendben az első olyan állomás értékét mutatja, amelyiknek 1 óránál frissebb mérése van, ezért a különböző értékek más-más állomásról is származhatnak. A `station` attribútum mutatja, melyikről. Ha az előrébb álló állomás újra küld adatot, a szenzor visszavált rá. Egy-egy sikertelen lekérdezés miatt nem vált. Ha csak egy állomás marad, a közös szenzorok törlődnek.

### Észlelések (térkép)

Az [Időkép-térkép](https://www.idokep.hu/idokep) nagyjából az elmúlt egy órában beküldött észlelései. Csak a beállított területen belüliek jelennek meg.

| Entitás | Leírás |
|---|---|
| `geo_location.idokep_<település>_<észlelés helye>` | Egy-egy észlelés a térképen. Neve az észlelés helye, állapota a távolság (km), mert a Home Assistant ennél a típusnál mást nem enged. Az időjárás az ikonon és az attribútumokban látszik: `place`, `description`, `temperature` (ha van), `observed_at` |
| Legközelebbi észlelés (szenzor) | A legközelebbi észlelés időjárási állapota. Attribútumai: `place`, `distance` (km), `observed_at`, `description`, `temperature` |

Az észlelések az Időkép ikonjaival jelennek meg a **Térkép** kártyán, amely mozgatható és nagyítható. A forrás neve `idokep_` és a helyszín neve ékezet nélkül:

```yaml
type: map
geo_location_sources:
  - idokep_budapest
entities:
  - zone.home
```

Az ikonokat a böngésző közvetlenül az idokep.hu-ról tölti be. Az észlelések folyamatosan cserélődnek, ezért automatizáláshoz a szenzort használd, ne az egyes `geo_location` entitásokat.

### Bináris szenzorok

| Entitás | Leírás |
|---|---|
| Időjárási riasztás | Bármilyen figyelmeztetés aktív. Attribútumok: `alert_count`, `yellow_alerts`, `orange_alerts`, `red_alerts`, `alert_text`, `alerts` |
| Sárga / Narancs / Piros időjárási riasztás | Az adott szintű figyelmeztetés aktív. Attribútumok: `alert_count`, `alerts` |
| Vihar várható az elkövetkező órában | Zivatar várható a következő órában |
| Elérhetőség | Diagnosztikai szenzor: sikeres volt-e az utolsó frissítés |

A figyelmeztetésekről és az automatizálási példákról bővebben a [WEATHER_ALERTS.md](WEATHER_ALERTS.md) fájlban olvashatsz.

## Kártyák

A képeken látható irányítópult-kártyák külön telepíthetők a HACS-ból: [Skyscape Weather Cards](https://github.com/FabianGabor/ha-skyscape-cards). A telepítésük és a beállításuk ott olvasható.

A radarhoz és az észlelések térképéhez a Home Assistant saját **Kép entitás** és **Térkép** kártyáját használd, ezek is grafikusan szerkeszthetők. A beállításuk a [Radar](#radar-kamera) és az [Észlelések](#észlelések-térkép) résznél található.

## Honnan származnak az adatok?

Az Időkép nem kínál hivatalos, nyilvános API-t. Az integráció az Időkép mobilalkalmazásának nem hivatalos API-jából kéri le az időjárást, az előrejelzést, a riasztásokat és az állomások méréseit; a weboldalakat nem dolgozza fel. A radar és az észlelések az idokep.hu kész kép-, videó- és adatfájljaiból származnak. Hogy ez mivel jár, az [Ismert korlátok](#ismert-korlátok) között olvasható.

## Adatfrissítés

| Forrás | Tartalom | Frissítés |
|---|---|---|
| Mobil API (`current_weather`) | Aktuális időjárás és riasztási szintek | 15 percenként |
| Mobil API (`weather`) | Óránkénti és napi előrejelzés, időjárási jelenségek, napkelte és napnyugta | 30 percenként, és az óraforduló után pár perccel |
| Mobil API (`station_measurements`) | Az időjárás-állomások mérései | 10 percenként, állomásonként |
| Időkép-térkép | Észlelések | 5 percenként, minden helyszínhez együtt egyszer |
| Radarkép és radarvideó | Országos radar | Csak megtekintéskor, legfeljebb 5 percenként |

Az Időkép az órás előrejelzést az óraforduló körül újítja meg, az API ezt akár 5 perccel később adja, ezért a Home Assistant néhány percig, legfeljebb nagyjából 20 percig eltérhet a weboldaltól. A feldolgozás a Home Assistant eseményhurkán kívül fut, és csak a ténylegesen megváltozott adatok kerülnek az adatbázisba.

Ha az előrejelzés átmenetileg nem érhető el, az utolsó sikeres óránkénti adat legfeljebb 1 óráig, a napi legfeljebb 26 óráig használható; ezután kimarad, és a vihart előre jelző bináris szenzor „nem elérhető” állapotba kerül. Ha az aktuális időjárás nem érhető el, az időjárási entitás és a riasztások is „nem elérhető” állapotba kerülnek, és a következő sikeres frissítéskor maguktól helyreállnak.

## Felhasználási példák

- Értesítés narancs vagy piros figyelmeztetés esetén
- Redőny vagy napellenző behúzása, ha zivatar várható a következő órában
- Öntözés kihagyása, ha ma valószínűleg esik
- Időjárás-kártya a műszerfalon óránkénti vagy napi előrejelzéssel

```yaml
automation:
  - alias: "Napellenző behúzása zivatar előtt"
    triggers:
      - trigger: state
        entity_id: binary_sensor.idokep_budapest_vihar_varhato_az_elkovetkezo_oraban
        to: "on"
    actions:
      - action: cover.close_cover
        target:
          entity_id: cover.napellenzo

  - alias: "Öntözés kihagyása esős napon"
    triggers:
      - trigger: time
        at: "06:00:00"
    actions:
      - action: weather.get_forecasts
        target:
          entity_id: weather.idokep_budapest
        data:
          type: hourly
        response_variable: elorejelzes
      - condition: template
        value_template: >
          {% set forecast = elorejelzes.get('weather.idokep_budapest', {}).get('forecast') or [] %}
          {% set esely = forecast | selectattr('datetime', 'search', '^' ~ now().date().isoformat())
             | map(attribute='precipitation_probability') | select('number') | list %}
          {{ esely | length > 0 and esely | max < 50 }}
      - action: switch.turn_on
        target:
          entity_id: switch.ontozes
```

Az előrejelzés lekérése sablonhoz (a példa magyarországi időzónára állított Home Assistantot feltételez):

```yaml
actions:
  - action: weather.get_forecasts
    target:
      entity_id: weather.idokep_budapest
    data:
      type: daily
    response_variable: elorejelzes
  - action: notify.mobile_app
    data:
      message: >
        {% set forecast = elorejelzes.get('weather.idokep_budapest', {}).get('forecast') or [] %}
        {% set holnap = (now().date() + timedelta(days=1)).isoformat() %}
        {% set nap = forecast | selectattr('datetime', 'eq', holnap) | first | default({}) %}
        {% if nap.get('temperature') is number %}
          Holnap: {{ nap.temperature }} °C
        {% else %}
          A holnapi előrejelzés nem érhető el.
        {% endif %}
```

## Ismert korlátok

- Az adatok az Időkép mobilalkalmazásának nem hivatalos API-jából származnak, amely bármikor megváltozhat vagy megszűnhet. Ha a válasz nem olvasható, az időjárási adatok nem érhetők el, és a Home Assistant naplója jelzi a hibát.
- Az API nem ad várható csapadékmennyiséget (mm), csak óránkénti csapadékesélyt, és az előrejelzése 21 napos.
- Este az Időkép már a holnapi nappal kezdheti a napi előrejelzést. Az integráció ilyenkor éjfélig megőrzi a mai jelenségeket, a napkeltét és a napnyugtát; ha este indul újra a Home Assistant, ezek éjfélig ismeretlenek lehetnek.
- Az állomások magánszemélyek műszerei, a méréseiket az integráció csak a nyilvánvalóan hibás értékek kiszűrésével adja tovább.
- Csak magyarországi települések támogatottak. Ismeretlen helyszínnél az integráció javítási figyelmeztetést jelenít meg.
- A helyszín hőmérsékletei egész fokban érhetők el (az állomások mérései tizedesekkel).
- A weboldal egyes óráknál azt is kiírja, hogy „eső viharos széllel”; az API ugyanezekre az órákra csak annyit ad, hogy „eső”.
- Az óránkénti előrejelzésben nincs széllökés. A szélsebesség mértékegységét az Időkép nem közli; az értékek nagyságrendje és a weboldal szöveges leírásai alapján km/h.
- A figyelmeztetések szövege magyar nyelvű, ahogy az Időképen megjelenik.
- Ha az Időkép olyan időjárási állapotot jelez, amelyet az integráció még nem ismer, az állapot üres lesz, és a naplóban egyszer figyelmeztetés jelenik meg. Kérlek, jelezd ezt egy issue-ban.

## Hibaelhárítás

- **Az entitások nem elérhetők:** nézd meg az *Elérhetőség* szenzort és a Home Assistant naplót. Átmeneti hálózati hibánál az integráció magától helyreáll.
- **„Az Időkép adatai nem olvashatók” hiba beállításkor vagy feldolgozási hiba a naplóban:** próbáld újra később. Ha a hiba tartós és már a legújabb verziót használod, jelentsd a problémát a GitHubon.
- **„Az Időkép nem ismeri a helyszínt” figyelmeztetés:** a helyszín neve nem egyezik az Időkép által ismerttel. Javítsd a bejegyzés újrakonfigurálásával.
- **Az idokep.hu oldalán frissebb az előrejelzés:** a Home Assistant a következő ütemezett lekérésig a korábbi előrejelzést mutatja. Ellenőrzéshez töltsd újra az Időkép bejegyzést, majd kérd le újra a napi vagy órás adatokat a `weather.get_forecasts` akcióval.
- **A beállítás kapcsolódási hibával megáll:** ellenőrizd, hogy a Home Assistant eléri-e a `https://androidapi.idokep.hu` címet.
- **Csak a radar vagy az észlelések nem elérhetők:** ezekhez a Home Assistantnak a `https://www.idokep.hu` és a `https://cdn.idokep.hu` címet is el kell érnie.
- **Az átvett helyszínnél „még használatban van” hiba látszik:** az integráció magától újrapróbálja. Ha pár perc múlva is ezt látod, indítsd újra a Home Assistantot.
- **Hibabejelentéshez:** töltsd le a diagnosztikai adatokat (bejegyzés menüje > **Diagnosztika letöltése**), és kapcsold be a részletes naplózást:

```yaml
logger:
  logs:
    custom_components.idokep_hu: debug
```

## Eltávolítás

1. **Beállítások > Eszközök és szolgáltatások > Időkép**: minden bejegyzésnél válaszd a **⋮ > Törlés** lehetőséget.
2. HACS-ban az Időkép integrációnál válaszd az **Eltávolítás** lehetőséget (kézi telepítésnél töröld a `custom_components/idokep_hu` mappát).
3. Indítsd újra a Home Assistantot.

## Átállás a korábbi Időkép integrációról

A korábbi [HA-Idokep](https://github.com/FabianGabor/HA-Idokep) integráció azonosítója `idokep` volt, ezé `idokep_hu`. A kettő egymás mellé telepíthető, és az új átveszi a régi helyszíneit.

1. Készíts biztonsági mentést a Home Assistantról.
2. Ha a korábbi integráció Időkép kártyáit használod, telepítsd a különálló [Skyscape Weather Cards](https://github.com/FabianGabor/ha-skyscape-cards) csomagot. A régi típusú kártyáid azzal is működnek, az irányítópultokat nem kell átírnod.
3. Telepítsd ezt az integrációt a régi mellé, és indítsd újra a Home Assistantot. A régit még ne távolítsd el.
4. A **Beállítások > Eszközök és szolgáltatások** oldalon kattints a **+ Integráció hozzáadása** gombra, keresd meg az „Időkép” integrációt, és válaszd **A korábbi helyszínek átvétele** lehetőséget. Ha a listában két „Időkép” is van, és ez a lehetőség nem jelenik meg, a másikat válaszd.
5. Kb. 5 perc múlva az integráció törli a régi bejegyzéseket. Ezután távolítsd el a régi integrációt a HACS-ból, és indítsd újra a Home Assistantot. A régi, `custom:idokep-…-card` típusú kártyák csak ezután jelenítik meg az átvett helyszíneket.

**Átkerül:** minden engedélyezett helyszín a beállításaival és az időjárás-állomásaival, valamint az eszközök és az entitások a saját neveddel, ikonoddal, helyiségeddel és címkéiddel együtt. Az entitás- és eszközazonosítók nem változnak, ezért az előzmények, az irányítópultok és az automatizálások megmaradnak. A térképkártyán használt forrás neve (például `idokep_budapest`) is ugyanaz.

**Nem kerül át:**

- A letiltott helyszín: engedélyezd, majd indítsd el újra az átvételt.
- Az a helyszín, amelyet az új integrációban már felvettél: ha a régi entitásait szeretnéd megtartani, előbb töröld az új bejegyzést.
- A [rinyakok-féle integráció](https://github.com/rinyakok/homeassistant_idokep) bejegyzései. Annak is `idokep` az azonosítója, de ez az integráció nem nyúl hozzá.

**Amit kézzel kell átírni, ha használod:** az `integration_entities('idokep')` sablon és a `custom_components.idokep` naplózási beállítás, mindkettőben `idokep_hu` lesz az új azonosító.

**Ami megszűnt:** ez az integráció már csak az Időkép API-ját használja, amelyből néhány adat hiányzik:

- a várható csapadék mennyisége (az időjárás entitás `precipitation` attribútuma és a napi előrejelzés `precipitation` mezője); helyette az óránkénti `precipitation_probability` használható,
- a napi előrejelzés 22–30. napja,
- a szél szöveges leírása (`wind_description`); a `wind_speed` és a `wind_bearing` megmaradt,
- a riasztások ikonja (`icon_url`, mindig üres).

**Ha a 2026.12.1 béta verzióit használtad:** a veszélyjelzés entitásait az időjárási jelenségek szenzorai váltották fel, ezért nem kerülnek át.

Ha az 5 perc letelte előtt törlöd az új bejegyzést, minden visszakerül a régihez. Ha az átvétel félbeszakad, például áramszünet miatt, a következő indításkor magától folytatódik.

## Hibák, fejlesztés

Hibát vagy javaslatot a [GitHub issue-k](https://github.com/FabianGabor/ha-idokep-hu/issues) között jelezhetsz. A fejlesztői tudnivalók a [CONTRIBUTING.md](CONTRIBUTING.md) fájlban találhatók.