"""Every type of part Drawer knows, with the words that find it.

Each row is: id | name | group | words. Words are English and Czech without
accents. They are used both to search and to recognise a typed part; a word
starting with ~ is only used to search."""
import re
import unicodedata
from functools import lru_cache

ROWS = """
resistor|Resistor|resistor|resistor,rezistor,odpor
power_resistor|Power resistor|resistor|power resistor,wirewound,cement resistor,dratovy,vykonovy odpor,vykonovy rezistor
resistor_network|Resistor network|resistor|resistor network,resistor array,odporova sit,rezistorova sit,~sip
pot|Potentiometer|pot|potentiometer,potenciometr,potencioneter,pot,~volume knob,~regulator hlasitosti
slide_pot|Slide potentiometer|pot|slide potentiometer,slide pot,fader,tahovy potenciometr
switched_pot|Potentiometer with switch|pot|potentiometer with switch,potenciometr s vypinacem
trimmer|Trimmer|pot|trimmer,trimr,trimpot,trimmer potentiometer,preset potentiometer
multiturn|Multi-turn trimmer|pot|multi-turn trimmer,multiturn trimmer,multi-turn,multiturn,viceotackovy
digital_pot|Digital potentiometer|pot|digital potentiometer,digipot,digitalni potenciometr
capacitor|Capacitor|capacitor|capacitor,kondenzator,cap
ceramic_cap|Ceramic capacitor|capacitor|ceramic,keramick,mlcc
electrolytic_cap|Electrolytic capacitor|capacitor|electrolytic,elektrolyt,elyt,elko
bipolar_cap|Non-polarised electrolytic|capacitor|bipolar electrolytic,bipolar capacitor,bipolarni elektrolyt
polymer_cap|Polymer capacitor|capacitor|polymer capacitor,polymer,polymerov
tantalum_cap|Tantalum capacitor|capacitor|tantalum,tantal
film_cap|Film capacitor|capacitor|film capacitor,foil,foliov,polyester,polypropylene,mkt,mkp,mylar,styroflex
mica_cap|Mica capacitor|capacitor|mica,slidov
paper_cap|Paper capacitor|capacitor|paper capacitor,papirovy kondenzator,svitkovy
safety_cap|Safety capacitor X or Y|capacitor|safety capacitor,x2 capacitor,y2 capacitor,odrusovaci
supercap|Supercapacitor|capacitor|supercapacitor,supercap,superkondenzator,ultracapacitor,~goldcap
tuning_cap|Tuning capacitor|capacitor|tuning capacitor,tuning cap,variable capacitor,ladici kondenzator,otocny kondenzator,c variable,~varicon
trimmer_cap|Trimmer capacitor|capacitor|trimmer capacitor,trimmer cap,c trim,kapacitni trimr,doladovaci kondenzator
inductor|Coil|inductor|inductor,coil,civka,induktor
choke|Choke|inductor|choke,tlumivka
ferrite_rod|Ferrite rod|inductor|ferrite rod,ferrite antenna,feritova antena,feritova tyc,feritovy trn
ferrite_bead|Ferrite bead|inductor|ferrite bead,feritova perla,feritova koralka
ferrite_core|Ferrite core or toroid|inductor|ferrite core,toroid,feritove jadro,toroidni jadro
if_coil|IF transformer|inductor|if transformer,if coil,mf trafo,mezifrekvencni
npn|NPN transistor|transistor|npn,~transistor,~tranzistor,~bjt
pnp|PNP transistor|transistor|pnp,~transistor,~tranzistor,~bjt
darlington|Darlington transistor|transistor|darlington,~transistor,~tranzistor
nmos|N-channel MOSFET|transistor|n-mosfet,nmosfet,nmos,n-channel mosfet,n-kanal,~fet,~tranzistor
pmos|P-channel MOSFET|transistor|p-mosfet,pmosfet,pmos,p-channel mosfet,p-kanal,~fet,~tranzistor
jfet|JFET|transistor|jfet,njfet,pjfet,~fet,~tranzistor
igbt|IGBT|transistor|igbt
unijunction|Unijunction transistor|transistor|unijunction,ujt
phototransistor|Phototransistor|transistor|phototransistor,fototranzistor
transistor|Transistor|transistor|transistor,tranzistor,mosfet
thyristor|Thyristor|transistor|thyristor,tyristor,scr
triac|Triac|transistor|triac,triak
diac|Diac|transistor|diac,diak
diode|Diode|diode|diode,dioda
signal_diode|Signal diode|diode|signal diode,switching diode,signalova dioda,spinaci dioda
rectifier|Rectifier diode|diode|rectifier diode,rectifier,usmernovaci dioda,usmernovac
bridge|Bridge rectifier|diode|bridge rectifier,rectifier bridge,diode bridge,diodovy mustek,usmernovaci mustek,mustek,graetz
schottky|Schottky diode|diode|schottky
zener|Zener diode|diode|zener
germanium|Germanium diode|diode|germanium,germaniov,~crystal radio
led|LED|diode|led,ledka,svitiva dioda
rgb_led|RGB LED|diode|rgb led,rgb ledka,rgb,ws2812,neopixel
ir_led|Infrared LED|diode|infrared led,ir led,infra led,infra dioda,ir dioda
laser_diode|Laser diode|diode|laser diode,laserova dioda,laser
photodiode|Photodiode|diode|photodiode,fotodioda
varicap|Varicap|diode|varicap,varikap,varactor
fuse|Fuse|fuse|fuse,pojistka
resettable_fuse|Resettable fuse|fuse|resettable fuse,polyfuse,polyswitch,ptc fuse,vratna pojistka
thermal_fuse|Thermal fuse|fuse|thermal fuse,tepelna pojistka
breaker|Circuit breaker|fuse|circuit breaker,breaker,jistic
fuse_holder|Fuse holder|fuse|fuse holder,fuseholder,pojistkove pouzdro,drzak pojistky
varistor|Varistor|fuse|varistor,mov
tvs|TVS diode|fuse|tvs,transil,transient suppressor
spark_gap|Spark gap or gas tube|fuse|spark gap,gas discharge tube,gdt,bleskojistka,jiskriste
switch|Switch|switch|switch,sw,vypinac,prepinac,spinac
push_button|Push button|switch|push button,pushbutton,button,tactile switch,tact switch,tactile,push switch,sw push,tlacitko,tlacitka,mikrotlacitko
latching_button|Latching button|switch|latching button,latching push button,latching switch,aretacni tlacitko,tlacitko s aretaci
toggle_switch|Toggle switch|switch|toggle switch,toggle,packovy
slide_switch|Slide switch|switch|slide switch,posuvny prepinac,posuvny vypinac,sunovy
rocker_switch|Rocker switch|switch|rocker switch,rocker,kolebkov
rotary_switch|Rotary switch|switch|rotary switch,band switch,otocny prepinac,vlnovy prepinac
dip_switch|DIP switch|switch|dip switch,dipswitch,sw dip,dip prepinac
micro_switch|Microswitch|switch|limit switch,microswitch,micro switch,endstop,koncovy spinac,mikrospinac
reed_switch|Reed switch|switch|reed switch,reed,jazyckov
tilt_switch|Tilt switch|switch|tilt switch,naklonov
key_switch|Key switch|switch|key switch,klicovy spinac
keypad|Keypad|switch|keypad,membrane keypad,klavesnice
encoder|Rotary encoder|switch|rotary encoder,encoder,enkoder,rotacni encoder
joystick|Joystick|switch|joystick
relay|Relay|relay|relay,rele
ssr|Solid state relay|relay|solid state relay,ssr,polovodicove rele
relay_module|Relay module|relay|relay module,relay board,modul rele,rele modul
contactor|Contactor|relay|contactor,stykac
connector|Connector|connector|connector,conn,konektor
pin_header|Pin header|connector|pin header,female header,male header,header,dupont,kolikova lista,dutinkova lista,lamaci lista
terminal|Screw terminal|connector|screw terminal,terminal block,terminal,svorkovnice,svorka,~wago
jst|JST connector|connector|jst,ph2.0,xh2.54
usb|USB connector|connector|usb connector,usb-c connector,usb socket,micro usb,mini usb,usb konektor,usb
audio_jack|Audio jack|connector|audio jack,headphone jack,3.5mm jack,jack 3.5,jack,sluchatkovy konektor
dc_jack|DC power jack|connector|dc jack,barrel jack,power jack,napajeci konektor,souosy konektor
rca|RCA connector|connector|rca,cinch
bnc|BNC connector|connector|bnc
sma|SMA connector|connector|sma,rp-sma,sma konektor
n_connector|N connector|connector|n-type connector,~n connector,~n konektor
f_connector|F connector|connector|f-type connector,~f connector,~f konektor,~satellite,~satelit
uhf_connector|UHF connector PL-259 or SO-239|connector|pl-259,so-239,uhf connector,uhf konektor
mcx|MCX or MMCX connector|connector|mcx,mmcx
ufl|u.FL or IPEX connector|connector|u.fl,ufl,ipex,i-pex,mhf4
tv_connector|TV antenna connector|connector|iec 169-2,tv connector,tv antenna connector,tv konektor,televizni konektor,~koax,~belling-lee
rf_connector|Other RF connector|connector|rf connector,tnc,coaxial connector,antenna connector,antenni konektor,koaxialni konektor
rf_adapter|RF adapter|connector|rf adapter,~sma adapter,~sma to bnc,~redukce,~gender changer
coax|Coax cable or pigtail|connector|coax,coaxial cable,pigtail,rg58,rg59,rg174,rg178,rg213,rg316,lmr-400,koaxialni kabel,~sma cable,~anteni kabel
rj45|RJ45 or RJ11 connector|connector|rj45,rj11,ethernet connector
dsub|D-sub connector|connector|d-sub,dsub,db9,db25,canon,vga connector
idc|IDC connector|connector|idc,box header,ribbon connector
fpc|FPC connector|connector|fpc,ffc
din|DIN connector|connector|din connector,din konektor,petikolik
banana|Banana plug or socket|connector|banana,bananek,zdirka
ic_socket|Chip socket|connector|ic socket,chip socket,dip socket,patice
jumper|Jumper|connector|jumper,propojka
crocodile|Crocodile clip|connector|crocodile clip,alligator clip,krokodyl
wire|Wire or cable|connector|test lead,merici snur,merici vodic,merici hrot,probe,wire,cable,dupont wire,jumper wire,kabel,drat,vodic,lanko
speaker|Speaker|sound|speaker,loudspeaker,reproduktor
buzzer|Buzzer|sound|buzzer,bzucak,siren
piezo|Piezo disc|sound|piezo disc,piezo,piezo element
microphone|Microphone|sound|microphone,mikrofon,electret,elektret,mic
earphone|Earphone or headphones|sound|earphone,headphone,sluchatk,earpiece
crystal|Crystal|crystal|crystal,krystal,xtal,quartz,krystalovy rezonator,crystal resonator
oscillator|Oscillator module|crystal|oscillator,oscilator,tcxo,vcxo
resonator|Ceramic resonator|crystal|ceramic resonator,resonator,rezonator
filter|Ceramic or SAW filter|crystal|ceramic filter,saw filter,saw,crystal filter,keramicky filtr,pasmovy filtr
chip|Chip|ic|chip,cip,ic,integrated circuit,integrovany obvod,~io
op_amp|Op amp|ic|op amp,op-amp,opamp,operational amplifier,operacni zesilovac
comparator|Comparator|ic|comparator,komparator
regulator|Voltage regulator|ic|voltage regulator,regulator,ldo,stabilizator
voltage_ref|Voltage reference|ic|voltage reference,napetova reference
timer|Timer chip|ic|timer,casovac
logic|Logic chip|ic|logic chip,logic gate,shift register,logicky obvod,hradlo
audio_amp|Audio amplifier chip|ic|audio amplifier,amplifier chip,nf zesilovac,~zesilovac
radio_chip|Radio chip|ic|radio chip,radio ic,~receiver,~prijimac
tv_chip|TV chip|ic|tv chip,colour decoder,color decoder,dekoder barev
memory|Memory chip|ic|memory chip,eeprom,eprom,flash memory,spi flash,sram,pamet
microcontroller|Microcontroller chip|ic|microcontroller,mcu,mikrokontroler,mikroprocesor
optocoupler|Optocoupler|ic|optocoupler,optoisolator,optoclen
driver_chip|Driver chip|ic|motor driver chip,driver chip,led driver,budic
converter_chip|ADC or DAC|ic|adc,dac,prevodnik
rtc|Real-time clock|ic|real-time clock,rtc,hodiny realneho casu
temperature|Temperature sensor|sensor|temperature sensor,teplotni cidlo,teplotni senzor,cidlo teploty,teplomer,thermocouple,termoclanek
humidity|Humidity sensor|sensor|humidity sensor,temperature and humidity,cidlo vlhkosti,vlhkomer
pressure|Pressure sensor|sensor|pressure sensor,barometer,cidlo tlaku,barometr
thermistor|Thermistor|sensor|thermistor,ntc,termistor
ldr|Photoresistor|sensor|photoresistor,ldr,fotorezistor,fotoodpor
light_sensor|Light sensor|sensor|light sensor,cidlo svetla,colour sensor
ir_receiver|Infrared receiver|sensor|ir receiver,infrared receiver,infra prijimac,tsop
motion|Motion sensor|sensor|motion sensor,pir,radar sensor,pohybove cidlo
distance|Distance sensor|sensor|distance sensor,ultrasonic,ultrazvukov,time of flight
hall|Hall sensor|sensor|hall sensor,hall,hallova sonda
imu|Accelerometer or gyro|sensor|accelerometer,gyroscope,gyro,imu,akcelerometr,gyroskop,magnetometer
gas|Gas sensor|sensor|gas sensor,plynovy senzor,co2 sensor
current_sensor|Current sensor|sensor|current sensor,current transformer,proudove cidlo
load_cell|Load cell|sensor|load cell,strain gauge,tenzometr
sensor|Sensor|sensor|sensor,senzor,cidlo
seven_segment|7-segment display|display|7-segment,7 segment,seven segment,sedmisegment
lcd|LCD|display|lcd
oled|OLED display|display|oled
tft|TFT display|display|tft
epaper|E-paper display|display|e-paper,epaper,e-ink,eink
led_matrix|LED matrix|display|led matrix,ledkova matice,led strip,led pasek
nixie|Nixie or VFD tube|display|nixie,vfd,digitron
lamp|Lamp or bulb|display|lamp,light bulb,bulb,zarovka,doutnavka,neon lamp
panel_meter|Panel meter|display|panel meter,ampermeter,voltmeter,rucickovy meridlo,vu meter
display|Display|display|display,displej
transformer|Transformer|power|transformer,trafo,transformator
battery|Battery|power|battery,baterie,akumulator,li-ion,lipo,18650,cr2032
battery_holder|Battery holder or clip|power|battery holder,battery clip,battery snap,drzak baterie,drzak baterii,klip na baterii
power_module|Power converter module|power|dc-dc,buck converter,boost converter,step-down,step-up,menic,charger module,nabijeci modul,tp4056 module
power_supply|Power supply|power|power supply,power adapter,napajeci zdroj,zdroj,adapter
solar|Solar panel|power|solar panel,solar cell,solarni
mcu_board|Microcontroller board|module|microcontroller board,development board,dev board,esp32,esp8266,arduino,nodemcu,wemos,raspberry pi,raspberry,blue pill,vyvojova deska
radio_module|Radio module|module|radio module,receiver module,transmitter module,transceiver,lora,nrf24,433 mhz,433mhz,868 mhz,radiovy modul
wireless_module|WiFi or Bluetooth module|module|bluetooth module,wifi module,bluetooth,hc-05,hc-06,zigbee
tuner|Tuner|module|tuner,tv tuner,ladici dil,kanalovy volic
amp_module|Amplifier module|module|amplifier module,amplifier board,modul zesilovace,pam8403 module
motor_driver|Motor driver module|module|motor driver,stepper driver,h-bridge,driver motoru
usb_serial|USB-serial adapter|module|usb-uart,usb serial,usb to serial,ftdi,usb ttl
card_module|SD card module|module|sd card module,sd card,microsd,sd karta
gps|GPS module|module|gps,gnss
module|Module|module|module,modul,breakout
sdr|SDR|radio|sdr,software defined radio,hackrf,rtl-sdr,msi.sdr,sdrplay,airspy,nesdr,~receiver,~prijimac,~rsp1,~dongle
antenna|Antenna|radio|antenna,antena,aerial,dipole,dipol,discone,yagi
lna|Low-noise amplifier|radio|low-noise amplifier,lna,antenna amplifier,antenni zesilovac,antenni predzesilovac
rf_filter|Radio filter|radio|~fm filter,~bandpass,~bandstop,~notch,~low pass,~high pass,~pasmova propust,~pasmova zadrz
attenuator|Attenuator or dummy load|radio|attenuator,terminator,dummy load,utlumovy clanek,utlum,umela zatez,zakoncovaci odpor
upconverter|Upconverter or mixer|radio|upconverter,up-converter,downconverter,ham it up,rf mixer,smesovac
bias_tee|Bias tee|radio|bias tee,bias-t,biastee
balun|Balun or unun|radio|balun,unun
splitter|RF splitter or switch|radio|rf splitter,antenna splitter,antenna switch,rf switch,antenni prepinac,rozbocovac
rf_meter|Antenna or spectrum analyser|radio|nanovna,tinysa,vna,spectrum analyser,spectrum analyzer,antenna analyser,antenna analyzer,swr meter,psv metr
two_way|Two-way radio|radio|walkie-talkie,walkie talkie,two-way radio,ham radio,cb radio,baofeng,quansheng,vysilacka
motor|Motor|hardware|motor,dc motor,motorek
servo|Servo|hardware|servo
stepper|Stepper motor|hardware|stepper motor,stepper,krokovy motor
fan|Fan|hardware|fan,ventilator,vetrak
solenoid|Solenoid|hardware|solenoid,elektromagnet
pump|Pump|hardware|pump,cerpadlo
heatsink|Heat sink|hardware|heat sink,heatsink,chladic
pcb|Circuit board|hardware|perfboard,stripboard,prototype board,copper clad,cuprextit,univerzalni deska,plosny spoj,pcb
breadboard|Breadboard|hardware|breadboard,nepajive pole
enclosure|Enclosure|hardware|enclosure,project box,krabicka
knob|Knob|hardware|knob,knoflik
screw|Screws, nuts and standoffs|hardware|screw,nut,standoff,spacer,sroub,sroubek,matice,distancni sloupek
magnet|Magnet|hardware|magnet
heatshrink|Heat-shrink tube|hardware|heat shrink,heatshrink,heat-shrink,smrstovack,buzirka
tube|Vacuum tube|other|vacuum tube,valve,elektronka
other|Other part|other|~misc,~jine
"""

TYPES = {}
for _row in ROWS.strip().splitlines():
    _id, _name, _kind, _words = _row.split("|")
    TYPES[_id] = dict(id=_id, name=_name, kind=_kind, words=_words.split(","))

# Broad words. They only count when nothing more exact is in the text.
BROAD = {"resistor", "capacitor", "transistor", "diode", "chip", "inductor", "switch", "connector",
         "module", "sensor", "display", "wire", "usb", "rf_connector", "other"}

# The usual type when only the group is known.
USUAL = {"resistor": "resistor", "capacitor": "capacitor", "inductor": "inductor", "transistor": "transistor",
         "diode": "diode", "ic": "chip", "crystal": "crystal", "pot": "pot", "module": "module", "fuse": "fuse",
         "switch": "switch", "relay": "relay", "connector": "connector", "sensor": "sensor", "display": "display"}

TECH = {"NPN": "npn", "PNP": "pnp", "NPN darlington": "darlington", "PNP darlington": "darlington",
        "N-MOSFET": "nmos", "P-MOSFET": "pmos", "signal": "signal_diode", "rectifier": "rectifier",
        "Schottky": "schottky", "Zener": "zener", "germanium": "germanium", "LED": "led"}

# Part numbers that say what the part is.
NUMBERS = [(re.compile(rx), t) for rx, t in (
    (r"^(DHT\d\d|AM23\d\d|SHT\d\d|HTU21|SI7021|AHT\d\d)", "humidity"), (r"^(DS18[BS]?20|LM35($|[A-Z])|LM75($|[A-Z])|TMP\d\d|MAX6675)", "temperature"),
    (r"^(LTR-?\d{3}|BH17\d\d|TSL2\d{3}|VEML\d+|MAX44009|APDS-?99\d\d|SI11(32|45)|TCS34\d+)", "light_sensor"), (r"^[TF]\d+(\.\d+)?M?A($|[LH]?\d*V?$|-[LHE]?\d*V?$)", "fuse"),
    (r"^(BMP\d+|BME\d+|MS5611|LPS\d\d)", "pressure"), (r"^HC-?SR0?4", "distance"), (r"^VL53", "distance"), (r"^HC-?SR50\d", "motion"),
    (r"^(MPU\d{4}|ADXL\d+|HMC5883|QMC5883|LSM\d+)", "imu"), (r"^(TSOP\d+|VS1838)", "ir_receiver"), (r"^MQ-?\d+$", "gas"),
    (r"^(ACS712|INA\d{3})", "current_sensor"), (r"^(A3144|SS49)", "hall"), (r"^(BT13\d|BTA\d\d|MAC97|TIC2\d\d|Z0\d{3})", "triac"),
    (r"^(BT15\d|TIC10\d|TYN\d+|C106|2N506\d|BT169)", "thyristor"), (r"^(J310|J201|BF24[4-6]|BF256|2N38(19|23)|2N54[5-8]\d|2SK\d+|2SJ\d+)", "jfet"),
    (r"^BB\d{3}", "varicap"), (r"^(P6KE|1\.5KE|SMAJ|SMBJ)", "tvs"), (r"^(KBP|KBL|KBU|GBU|W0\d|DB10\d|MB\dS|B\d{2,3}C\d{3,4})", "bridge"),
    (r"^(BC51[67]|TIP1[1-4]\d|BDX\d\d|BD67\d|BD68\d)", "darlington"),
    (r"^(L|LM|MC|UA|KA|AN)?7[89][LM]?\d\d($|[A-Z])|^(LM317|LM337|LM338|LM350|LM2940|LM2931|LM723|L200|AMS1117|LM1117|AP2112|HT73\d\d|HT75\d\d|LM25\d\d|MC34063|XL\d{4})", "regulator"),
    (r"^(TL431|LM431|KA431|LM385|LM336)", "voltage_ref"), (r"^(NE|LM|SE|SA|TLC|ICM7)?55[56]($|[A-Z])", "timer"),
    (r"^(LM358|LM324|LM290[24]|TL0[678]\d|NE553\d|LM741|UA741|MC1458|RC4558|JRC4558|NJM4558|OP\d\d|OPA\d+|AD8\d\d|CA31[34]0|LF35\d|LF41\d|MCP60\d+|LM833)", "op_amp"),
    (r"^(LM311|LM393|LM339|LM290[13]|LM319)", "comparator"), (r"^(CD4\d{3,4}|HCF4\d{3}|HEF4\d{3}|MC14\d{3}|MHB4\d{3}|74[A-Z]*\d{2,4}|SN74|MH74)", "logic"),
    (r"^(LM386|LM3886|LM1875|TDA20[0-5]\d|TDA2822|TDA7[0-3]\d\d|TDA7560|TDA7850|TDA1[05]\d\d|TBA8[12]0|PAM84\d\d|TPA3\d+|LA4\d{3}|STK4\d+|MAX98\d+)", "audio_amp"),
    (r"^(KA224\d\d|KA22[46]\d|CXA1\d{3}|TEA5\d{3}|TA76\d\d|TA2003|TA7358|TA81\d\d|TDA7000|TDA7088|TDA1083|SI47\d\d|RDA5807|R820T|NE6[01]2|SA6[01]2|TCA440|MK484|ZN414|LA1\d{3}|CC1101|SX127\d|SYN4[78]0|MC336\d)", "radio_chip"),
    (r"^(TDA4\d{3}|TDA3[56]\d\d|TDA83\d\d|TDA88\d\d|TDA25\d\d|TDA98\d\d|TBA5[24]0|TBA9[25]0)", "tv_chip"),
    (r"^(AT)?(24[CL]C?\d+|93C\d\d|25Q\d+|27C\d+|28C\d+|29F\d+|62\d{2,3})|^(W25Q|GD25|MX25|EN25|ZB25)", "memory"),
    (r"^(ATMEGA|ATTINY|AT89|AT90|PIC1\d|STM32|STM8|STC\d|CH32V|RP20\d\d|ESP82\d\d(EX)?$)", "microcontroller"),
    (r"^(PC8\d7|EL817|LTV8\d7|4N\d\d|6N13\d|MOC30\d\d|TLP\d+)", "optocoupler"), (r"^(ULN2\d{3}|L29[378]|A4988|DRV88\d\d|TB6612|MAX7219|IR21\d\d)", "driver_chip"),
    (r"^(ADS1\d+|MCP3\d{3}|MCP47\d\d|PCF8591|DAC0?8\d+|ADC0?8\d+|AD983\d|HX711)", "converter_chip"), (r"^(DS1302|DS1307|DS3231|PCF8563|PCF8583)", "rtc"),
    (r"^(E[CFLMZ][CFLHMYZ]?\d{2,3}|PC[CFL]\d+|PL\d\d|6[A-Z]\d+[A-Z]?|12A[XTU]7)$", "tube"))]


def plain(text):
    """Lower case, no accents, one spelling of separators."""
    t = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[_/,;:()]+", " ", t)).strip()


def _rx(word):
    end = r"s?" if len(word) <= 4 else r"[a-z]{0,4}"
    return re.compile(r"(?<![a-z0-9])" + re.escape(word).replace(r"\-", "[- ]?").replace(r"\ ", "[ -]") + end + r"(?![a-z])")


_FIND = [(t["id"], w, _rx(w)) for t in TYPES.values() for w in t["words"] if not w.startswith("~")]


# Radio gear is named by what it is, not by the plug on it: "SMA male to BNC female" is an adapter and
# "433 MHz antenna SMA" an antenna. The first rule that fits wins.
_RF = r"(?:(?:rp-?)?sma|bnc|m?mcx|smb|tnc|u\.?fl|ipex|pl-?259|so-?239|uhf|iec|n[ -](?:type|male|female)|f-type)"
_PLUG = rf"(?:{_RF}|n|f)"          # a lone N or F counts only next to another plug
_SDR = (r"hackrf|rtl-? ?sdr|msi\.? ?sdr|sdrplay|sdr ?play|rsp ?(?:1[ab]?|2|dx)|airspy|nesdr|pluto ?sdr|adalm-? ?pluto|limesdr|"
        r"bladerf|usrp|kiwi ?sdr|kraken ?sdr|funcube|fobos|portapack|sdr")
_RADIO = [(re.compile(rx), tid) for rx, tid in (
    (r"\b(?:bias[ -]?tee|bias-t)\b", "bias_tee"), (r"\b(?:up|down)-?converter\b|\bham it up\b", "upconverter"),
    (r"\b(?:fm|am|rf|notch|band ?stop|band ?pass|high ?pass|low ?pass|ads-?b|lc)[ -]+(?:\S+ )?filt(?:er|r)\b|\bpasmova (?:propust|zadrz)\b", "rf_filter"),
    (r"\blna\b", "lna"), (r"\b(?:antenna|antenn?i) (?:switch|splitter|prepinac|rozbocovac)\b", "splitter"),
    (r"\b(?:attenuator|terminator|dummy load)\b", "attenuator"),
    (rf"\b{_RF}\b.*\b(?:pigtail|coax|cable|kabel)\b|\b(?:pigtail|coax|cable|kabel|rg-?\d+\w*)\b.*\b{_RF}\b", "coax"),
    (rf"^(?=.*\b(?:sma|bnc|mcx|uhf|pl-?259|so-?239|u\.?fl|tnc)\b)(?=.*\b(?:adapt[eo]r|redukce|spojka|coupler)\b)", "rf_adapter"),
    (rf"^(?=.*\b{_RF}\b).*\b{_PLUG}\b(?: (?:male|female|plug|socket|samec|samice|m|f))?(?: (?:to|na)|-) ?{_PLUG}\b", "rf_adapter"),
    (r"^(?!.*(?:ferrit|ferit|connector|konektor|socket|analy[sz]|amplif|zesil|cable|kabel)).*\b(?:antenna|antena|aerial)\b", "antenna"),
    (rf"\b(?:{_SDR})\b", "sdr"),
    (r"\bn[ -](?:type|male|female|connector|konektor|plug|socket|samec|samice)\b(?!.*(?:transistor|tranzistor|mosfet|fet\b))", "n_connector"),
    (r"\bf[ -](?:type|connector|konektor|plug|socket)\b", "f_connector"))]


def radio_type(t):
    """`t` is plain text. What comes after "for" or "with" says little about the thing itself."""
    main = re.split(r" (?:for|with|pro|vcetne) ", t)[0]
    return next((tid for rx, tid in _RADIO if rx.search(main)), None)


@lru_cache(maxsize=5000)
def from_words(text):
    """The most exact type named in the text, or None."""
    t = plain(text)
    if re.search(r"\b(?:diode|dioda|d|tvs|zener|schottky|1n\d{2,4}\w*|ss\d\d|m[1-7]|us1\w)\b", t):
        t = re.sub(r"\bsma\b", " ", t)                    # here SMA is the size of a diode, not a connector
    radio = radio_type(t)
    if radio:
        return radio
    if re.search(r" (?:for|pro) ", t):                    # "SMA connector for RTL-SDR" is no SDR
        t = re.sub(rf" (?:for|pro) .*\b(?:{_SDR})\b.*", "", t)
    best, score = None, 0
    for tid, word, rx in _FIND:
        n = len(word) + (0 if tid in BROAD else 100)
        if n > score and rx.search(t):
            best, score = tid, n
    return best


@lru_cache(maxsize=5000)
def from_number(name):
    n = re.sub(r"\s+", "", str(name or "")).upper()
    return next((t for rx, t in NUMBERS if rx.match(n)), None)


def public():
    return [dict(id=t["id"], name=t["name"], kind=t["kind"],
                 find=plain(t["name"] + " " + " ".join(w.lstrip("~") for w in t["words"]))) for t in TYPES.values()]
