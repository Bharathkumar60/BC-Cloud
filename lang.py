"""English / Telugu. The screens are written in English; T() turns a text into the chosen language.

TELUGU maps English to Telugu. "{}" stands for a changing part (a name, a number), so texts that come from the
updater, the tools or the login server are translated too without changes there. A text that is not in the table
stays English. tests/test_lang.py checks that nothing on the screens is missing.

What the admin writes in a notification is shown as it was written.
"""
from __future__ import annotations

import json
import re

import updater as up

FILE = up.ROOT / "language.json"
LANGS = (("en", "English"), ("te", "తెలుగు"))
_now = {"lang": None}
_cache: dict[str, str] = {}

TELUGU = {
    # menu and header
    "Dashboard": "డాష్ బోర్డ్",
    "Software": "సాఫ్ట్ వేర్",
    "Drivers": "డ్రైవర్లు",
    "Notifications": "నోటిఫికేషన్లు",
    "Device Tools": "డివైజ్ టూల్స్",
    "Browser & Cookies": "బ్రౌజర్ & కుకీలు",
    "System Check": "సిస్టమ్ చెక్",
    "Settings": "సెట్టింగ్స్",
    "About": "BC Cloud గురించి",
    "Software & Device": "సాఫ్ట్ వేర్, డివైజ్ సపోర్ట్",
    "Management for {} BC": "{} BC పాయింట్లకు",
    "{} BC POINT SUPPORT": "{} BC పాయింట్ సపోర్ట్",
    "Developed by": "తయారు చేసినవారు",
    "Developed by {}": "తయారు చేసినవారు: {}",
    "🔑 Change password": "🔑 పాస్ వర్డ్ మార్చు",
    "🔑  Change password": "🔑  పాస్ వర్డ్ మార్చు",
    "Change password": "పాస్ వర్డ్ మార్చు",
    "Log out": "లాగ్ అవుట్",
    # status words
    "Ready": "సిద్ధం",
    "Offline": "ఇంటర్నెట్ లేదు",
    "Checking...": "చూస్తోంది...",
    "Installing...": "ఇన్ స్టాల్ అవుతోంది...",
    "Working...": "పని జరుగుతోంది...",
    "Clearing...": "క్లియర్ అవుతోంది...",
    "Cookies & Temp Cleared": "కుకీలు క్లియర్ అయ్యాయి",
    "Opening SBI Kiosk…": "SBI Kiosk ఓపెన్ అవుతోంది…",
    "Update will retry": "అప్ డేట్ మళ్ళీ ప్రయత్నిస్తుంది",
    "Removing {}...": "{} తీసేస్తోంది...",
    "Up to date": "తాజాగా ఉంది",
    "Update Available": "అప్ డేట్ ఉంది",
    "Not Installed": "ఇన్ స్టాల్ కాలేదు",
    "Coming soon": "త్వరలో వస్తుంది",
    "Not detected": "కనిపించలేదు",
    "Installed": "ఇన్ స్టాల్ అయింది",
    "Installing": "అవుతున్నవి",
    "{} update": "{} అప్ డేట్",
    "{} updates": "{} అప్ డేట్లు",
    "{} to install": "{} ఇన్ స్టాల్",
    # dashboard
    "BC Cloud • Software, driver and device management": "BC Cloud • సాఫ్ట్ వేర్, డ్రైవర్లు, డివైజ్ లు ఒకే చోట",
    "Welcome to BC Cloud": "BC Cloud కి స్వాగతం",
    "Detect • Compare • Download • Install • Repair": "గుర్తించు • పోల్చు • డౌన్ లోడ్ • ఇన్ స్టాల్ • రిపేర్",
    "CHECK UPDATES": "అప్ డేట్లు చూడు",
    "INSTALL ALL": "అన్నీ ఇన్ స్టాల్",
    "CLEAR COOKIES": "కుకీలు క్లియర్",
    "Software & Device Status": "సాఫ్ట్ వేర్ & డివైజ్ స్థితి",
    "Bank:": "బ్యాంక్:",
    "My devices": "నా డివైజ్ లు",
    "Install selected": "ఇన్ స్టాల్ చేయి",
    "Uninstall selected": "తీసేయి",
    "Software / Device": "సాఫ్ట్ వేర్ / డివైజ్",
    "Latest": "కొత్త వెర్షన్",
    "Status": "స్థితి",
    "Action": "చర్య",
    "Any": "ఏదైనా",
    "Install": "ఇన్ స్టాల్",
    "Update": "అప్ డేట్",
    "Uninstall": "తీసేయి",
    "Quick Links": "క్విక్ లింక్స్",
    "Major Updates": "ముఖ్యమైన అప్ డేట్లు",
    "Everything is on the latest GitHub release": "అన్నీ కొత్త వెర్షన్ లో ఉన్నాయి",
    "BC Cloud • Developed by {}": "BC Cloud • తయారు చేసినవారు: {}",
    # dashboard: one sentence, Quick Links, devices
    "Fix finger": "ఫింగర్ ఫిక్స్",
    "Check PC": "PC చెక్",
    "Restart Peri": "Peri రీస్టార్ట్",
    "Restart RD": "RD రీస్టార్ట్",
    "Clear cookies": "కుకీలు క్లియర్",
    "Updates": "అప్‌డేట్లు",
    "Quick repair": "త్వరిత రిపేర్",
    "Install all": "అన్నీ ఇన్‌స్టాల్",
    "Everything is ready": "అంతా రెడీ",
    "Devices and software are all fine.": "డివైజ్‌లు, సాఫ్ట్‌వేర్ అన్నీ బాగున్నాయి.",
    "You can start your work.": "మీ పని మొదలుపెట్టవచ్చు.",
    "You can start your work": "మీ పని మొదలుపెట్టవచ్చు",
    "Looking at this PC…": "ఈ PC ని చూస్తోంది…",
    "This takes a few seconds.": "కొన్ని సెకన్లు పడుతుంది.",
    "Your devices": "మీ డివైజ్‌లు",
    "No device is chosen yet.": "ఇంకా ఏ డివైజ్ ఎంచుకోలేదు.",
    "{} more": "ఇంకా {}",
    "Software: {} of {} up to date": "సాఫ్ట్‌వేర్: {} / {} అప్‌డేట్‌గా ఉన్నాయి",
    "See the list": "లిస్ట్ చూడండి",
    "Our website": "మన వెబ్‌సైట్",
    "VLE login": "VLE లాగిన్",
    "Bank login": "బ్యాంక్ లాగిన్",
    "Install its software": "సాఫ్ట్‌వేర్ ఇన్‌స్టాల్ చేయండి",
    "Check the USB cable": "USB వైర్ చూడండి",
    "Working": "పని చేస్తోంది",
    "BC Cloud installs everything by itself.": "BC Cloud అన్నీ తనే ఇన్‌స్టాల్ చేస్తుంది.",
    "It has to be installed by hand. The steps are short.": "దీన్ని మీరే ఇన్‌స్టాల్ చేయాలి. కొన్ని స్టెప్స్ మాత్రమే.",
    "{}: not installed": "{}: ఇన్‌స్టాల్ కాలేదు",
    "{}: not connected": "{}: కనెక్ట్ కాలేదు",
    "PeriServices is not running": "PeriServices ఆగిపోయింది",
    "SBI Kiosk needs it.": "SBI Kiosk కి ఇది కావాలి.",
    "The bank page needs it.": "బ్యాంక్ పేజీకి ఇది కావాలి.",
    "One press starts it again.": "ఒక్కసారి నొక్కితే మళ్ళీ మొదలవుతుంది.",
    "Morpho is not running": "Morpho సర్వీస్ ఆగిపోయింది",
    "Its software is there but does not answer.": "సాఫ్ట్‌వేర్ ఉంది కానీ జవాబు ఇవ్వట్లేదు.",
    "Fix fingerprint starts it again.": "ఫింగర్ ఫిక్స్ నొక్కితే మళ్ళీ మొదలవుతుంది.",
    "Morpho is not ready": "Morpho రెడీగా లేదు",
    "1. Take its USB cable out and plug it in again.": "1. USB వైర్ తీసి, మళ్ళీ పెట్టండి.",
    "2. If that does not help, use another USB port.": "2. అవ్వకపోతే వేరే USB పోర్ట్‌లో పెట్టండి.",
    "{} programs to install": "{} సాఫ్ట్‌వేర్ ఇన్‌స్టాల్ చేయాలి",
    "{} updates are ready": "{} అప్‌డేట్లు రెడీగా ఉన్నాయి",
    "Not connected: {}": "కనెక్ట్ కాలేదు: {}",
    "BC Cloud has a new look on every page. The first page shows your devices, your software with its buttons, and the repair buttons at the top.":
        "BC Cloud లో ప్రతి పేజీ కొత్త లుక్‌లో ఉంది. మీ డివైజ్‌లు, సాఫ్ట్‌వేర్, రిపేర్ బటన్లు అన్నీ మొదటి పేజీలోనే ఉన్నాయి.",
    "New page Shortcuts: open your bank page there, or put a lost icon back on the desktop.":
        "కొత్త పేజీ షార్ట్‌కట్స్: బ్యాంక్ పేజీ అక్కడి నుంచి ఓపెన్ చేయవచ్చు, పోయిన ఐకాన్‌ని మళ్ళీ డెస్క్‌టాప్ మీద పెట్టుకోవచ్చు.",
    "Fix fingerprint also repairs the USB connection when the Morpho is plugged in but Windows does not connect it.":
        "Morpho పెట్టి ఉన్నా Windows కనెక్ట్ చేయకపోతే, ఫింగర్ ఫిక్స్ నొక్కితే USB కనెక్షన్ కూడా సరి అవుతుంది.",
    "The installation window closes by itself when everything is installed.":
        "అన్నీ ఇన్‌స్టాల్ అయ్యాక ఇన్‌స్టాల్ విండో తనంతట తానే మూసుకుంటుంది.",
    # the new first page, Shortcuts
    "Welcome to BC Cloud": "BC Cloud కి స్వాగతం",
    "Restart PeriServices": "PeriServices రీస్టార్ట్",
    "1 program to install": "1 సాఫ్ట్‌వేర్ ఇన్‌స్టాల్ చేయాలి",
    "1 update is ready": "1 అప్‌డేట్ రెడీగా ఉంది",
    "Press How to in the list. The steps are short.": "లిస్ట్‌లో How to నొక్కండి. కొన్ని స్టెప్స్ మాత్రమే.",
    "Press Restart PeriServices.": "PeriServices రీస్టార్ట్ నొక్కండి.",
    "Press Fix fingerprint.": "ఫింగర్ బటన్ నొక్కండి.",
    "Press Restart RD.": "RD రీస్టార్ట్ నొక్కండి.",
    "Take its USB cable out and plug it in again.": "USB వైర్ తీసి, మళ్ళీ పెట్టండి.",
    "New version": "కొత్త వెర్షన్",
    "Shortcuts": "షార్ట్‌కట్స్",
    "Open a page here, or put its icon on the desktop.": "పేజీని ఇక్కడ ఓపెన్ చేయండి, లేదా ఐకాన్‌ని డెస్క్‌టాప్ మీద పెట్టండి.",
    "On the desktop": "డెస్క్‌టాప్ మీద ఉంది",
    "Open": "ఓపెన్",
    "Add to desktop": "డెస్క్‌టాప్ మీద పెట్టు",
    "The icon could not be put on the desktop. Try again in a minute.": "ఐకాన్ డెస్క్‌టాప్ మీదకి రాలేదు. ఒక నిమిషం ఆగి మళ్ళీ నొక్కండి.",
    "Bank pages": "బ్యాంక్ పేజీలు",
    "Open the page of your bank.": "మీ బ్యాంక్ పేజీ ఓపెన్ చేయండి.",
    # software
    "Every software for this PC and its version": "ఈ PC కి కావాల్సిన ప్రతి సాఫ్ట్ వేర్, దాని వెర్షన్",
    "Version on this PC": "ఈ PC లో వెర్షన్",
    "Latest version": "కొత్త వెర్షన్",
    "BC Cloud (this app)": "BC Cloud (ఈ యాప్)",
    "Download": "డౌన్ లోడ్",
    "IDBI Kiosk and BOI Kiosk icons on the desktop, like SBI Kiosk.":
        "IDBI Kiosk, BOI Kiosk ఐకాన్ లు డెస్క్ టాప్ మీద వస్తాయి, SBI Kiosk లాగే.",
    "PNB, IDBI: the ✓ of iWinNAC on the login page comes by itself. No more Advanced and Proceed.":
        "PNB, IDBI: లాగిన్ పేజీలో iWinNAC ✓ తనంతట తానే వస్తుంది. Advanced, Proceed నొక్కనవసరం లేదు.",
    "phone app": "ఫోన్ యాప్",
    "For your Android phone, not for this PC. Remove the old i-locator from the phone first.":
        "ఇది మీ Android ఫోన్ కోసం, ఈ PC కోసం కాదు. ముందు ఫోన్ లో పాత i-locator తీసేయండి.",
    "SBI: if the fingerprint software does not work because Microsoft Visual C++ (Visual Basic) is missing, BC Cloud installs it by itself.":
        "SBI: Microsoft Visual C++ (Visual Basic) లేక ఫింగర్ ప్రింట్ సాఫ్ట్ వేర్ పని చేయకపోతే, BC Cloud దాన్ని తనంతట తానే ఇన్ స్టాల్ చేస్తుంది.",
    "BC Cloud starts safely even when a cleaner empties the TEMP folder of the PC.":
        "PC లోని TEMP ఫోల్డర్ ని ఏదైనా క్లీనర్ ఖాళీ చేసినా BC Cloud సరిగ్గా తెరుచుకుంటుంది.",
    "IDBI: the Software page has the i-locator phone app.":
        "IDBI: సాఫ్ట్ వేర్ పేజీలో i-locator ఫోన్ యాప్ ఉంది.",
    "Install and update from the Dashboard.": "ఇన్ స్టాల్, అప్ డేట్ డాష్ బోర్డ్ లో చేయండి.",
    "Open Dashboard": "డాష్ బోర్డ్ ఓపెన్",
    "Checking the software list…": "సాఫ్ట్ వేర్ లిస్ట్ చూస్తోంది…",
    # drivers
    "Drivers for the devices at your BC point": "మీ BC పాయింట్ లోని డివైజ్ లకు డ్రైవర్లు",
    "GPS device": "GPS డివైజ్",
    "Passbook printer": "పాస్ బుక్ ప్రింటర్",
    "Micro ATM": "మైక్రో ATM",
    "Fingerprint device": "ఫింగర్ ప్రింట్ డివైజ్",
    "Iris device": "ఐరిస్ డివైజ్",
    "Other": "ఇతరాలు",
    "Version {}": "వెర్షన్ {}",
    # notifications
    "Messages from BC Cloud": "BC Cloud నుంచి వచ్చిన మెసేజ్ లు",
    "BC Cloud messages": "BC Cloud మెసేజ్ లు",
    "🔔  Messages from BC Cloud": "🔔  BC Cloud నుంచి వచ్చిన మెసేజ్ లు",
    "No messages yet.": "ఇంకా మెసేజ్ లు లేవు.",
    "Message": "మెసేజ్",
    "NEW": "కొత్తది",
    "▶  Play video": "▶  వీడియో చూడు",
    "Loading poster…": "పోస్టర్ లోడ్ అవుతోంది…",
    "Open poster in browser": "పోస్టర్ ని బ్రౌజర్ లో ఓపెన్ చేయండి",
    # device tools
    "Status, service restart and repair for each device": "ప్రతి డివైజ్ స్థితి, సర్వీస్ రీస్టార్ట్, రిపేర్",
    "GPS Device": "GPS డివైజ్",
    "● Installed": "● ఇన్ స్టాల్ అయింది",
    "● Not detected": "● కనిపించలేదు",
    "Running": "పనిచేస్తోంది",
    "Stopped": "ఆగిపోయింది",
    "Reinstall": "మళ్ళీ ఇన్ స్టాల్",
    "Restart service": "సర్వీస్ రీస్టార్ట్",
    "Allow port 11100": "పోర్ట్ 11100",
    "Morpho advanced repair": "Morpho అడ్వాన్స్ డ్ రిపేర్",
    "Only when Morpho L1 RD is being repaired. Not run during normal installation.":
        "Morpho L1 RD రిపేర్ చేసేటప్పుడు మాత్రమే వాడండి. మామూలు ఇన్ స్టాల్ లో ఇది జరగదు.",
    "Log out needs the admin's permission. Press Log out, and BC Cloud asks the admin. You do not need to log out every day.":
        "లాగ్ అవుట్ కి అడ్మిన్ అనుమతి కావాలి. లాగ్ అవుట్ నొక్కితే BC Cloud అడ్మిన్ ని అడుగుతుంది. రోజూ లాగ్ అవుట్ అవసరం లేదు.",
    "If the internet comes late after the PC starts, BC Cloud logs in by itself and does not ask for the password.":
        "PC ఆన్ అయ్యాక ఇంటర్నెట్ ఆలస్యంగా వచ్చినా BC Cloud తనే లాగిన్ అవుతుంది, పాస్ వర్డ్ అడగదు.",
    "After each update BC Cloud restarts the Morpho service once by itself, when nobody is using the PC.":
        "ప్రతి అప్డేట్ తర్వాత, PC ఖాళీగా ఉన్నప్పుడు BC Cloud తనే Morpho సర్వీస్‌ని ఒక్కసారి రీస్టార్ట్ చేస్తుంది.",
    "Fix fingerprint also works while the bank page is open.":
        "బ్యాంక్ పేజీ ఓపెన్ లో ఉన్నా ఫింగర్ ఫిక్స్ పనిచేస్తుంది.",
    "New bank Kiosk icons on the desktop, in one style for all banks.":
        "డెస్క్‌టాప్ మీద అన్ని బ్యాంకుల Kiosk కి ఒకే స్టైల్ లో కొత్త ఐకాన్స్.",
    "Bank of Baroda: if the Epson PLQ-35 passbook printer is not set correctly, BC Cloud shows the steps and checks the printer.":
        "బ్యాంక్ ఆఫ్ బరోడా: Epson PLQ-35 పాస్ బుక్ ప్రింటర్ సెట్టింగ్ సరిగ్గా లేకపోతే, BC Cloud స్టెప్స్ చూపించి ప్రింటర్ ని చెక్ చేస్తుంది.",
    "SBI: Device Tools has Fix fingerprint, for when the Morpho device is connected but the finger is not captured.":
        "SBI: Morpho డివైజ్ కనెక్ట్ అయి ఉన్నా ఫింగర్ తీసుకోకపోతే Device Tools లో ఫింగర్ ఫిక్స్ బటన్ ఉంది.",
    "SBI: installing the Morpho software no longer leaves the old certificate file that stopped the finger capture.":
        "SBI: Morpho సాఫ్ట్‌వేర్ ఇన్‌స్టాల్ చేసినప్పుడు ఫింగర్ క్యాప్చర్ ఆపేసే పాత సర్టిఫికేట్ ఫైల్ ఇక మిగలదు.",
    "Deep cleanup": "పూర్తి క్లీనప్",
    "Fix fingerprint": "ఫింగర్ ఫిక్స్",
    "Only when the Morpho device is connected but the finger is not captured.\n\nThe internet must be on. The device is registered again.\n\nContinue?":
        "Morpho డివైజ్ కనెక్ట్ అయి ఉన్నా ఫింగర్ తీసుకోకపోతేనే ఇది వాడండి.\n\nఇంటర్నెట్ ఆన్ లో ఉండాలి. డివైజ్ మళ్ళీ రిజిస్టర్ అవుతుంది.\n\nకొనసాగించాలా?",
    "Now take the Morpho device out, plug it in again and wait 2 minutes with the internet on. Then open SBI Kiosk and try the finger.":
        "ఇప్పుడు Morpho డివైజ్ తీసి మళ్ళీ పెట్టండి, ఇంటర్నెట్ ఆన్ ఉంచి 2 నిమిషాలు ఆగండి. తర్వాత SBI Kiosk ఓపెన్ చేసి ఫింగర్ పెట్టండి.",
    "Checking Morpho...": "Morpho చెక్ అవుతోంది...",
    "Morpho is ready.": "Morpho రెడీగా ఉంది.",
    "Put the finger again. If the amount was already submitted, check that transaction first.":
        "మళ్ళీ ఫింగర్ పెట్టండి. అమౌంట్ ఇప్పటికే సబ్మిట్ చేసి ఉంటే, ముందు ఆ ట్రాన్సాక్షన్ అయిందో లేదో చూడండి.",
    "If the finger is still not captured, press Fix fingerprint again.":
        "ఫింగర్ ఇంకా తీసుకోకపోతే, మళ్ళీ ఫింగర్ ఫిక్స్ నొక్కండి.",
    "Morpho is not ready. Take its USB cable out, plug it in again, wait 1 minute and put the finger again.":
        "Morpho రెడీగా లేదు. దాని USB కేబుల్ తీసి మళ్ళీ పెట్టండి, 1 నిమిషం ఆగి ఫింగర్ పెట్టండి.",
    "Close the SBI Kiosk window first, then press Fix fingerprint again.":
        "ముందు SBI Kiosk విండో మూసేసి, మళ్ళీ ఫింగర్ ఫిక్స్ నొక్కండి.",
    "Morpho L1 RD Service is not installed on this PC.": "ఈ PC లో Morpho L1 RD Service ఇన్‌స్టాల్ కాలేదు.",
    "Disable Morpho USB": "Morpho USB ఆపు",
    "Re-enable Morpho USB": "Morpho USB మళ్ళీ ఆన్",
    # browser
    "BC Cloud browser cleanup and Kiosk shortcuts": "బ్రౌజర్ క్లీనప్, Kiosk లింకులు",
    "Clears Windows TEMP and the cookies & cache of Google Chrome and Microsoft Edge.\n"
    "Chrome and Edge will be closed first.":
        "Windows TEMP, Google Chrome, Microsoft Edge కుకీలు, cache క్లియర్ చేస్తుంది.\n"
        "ముందు Chrome, Edge మూసేస్తుంది.",
    "Clear Cookies & Cache": "కుకీలు & Cache క్లియర్",
    "Open SBI Kiosk (NEW)": "SBI Kiosk (NEW) ఓపెన్",
    "SBI Kiosk in normal browser": "మామూలు బ్రౌజర్ లో SBI Kiosk",
    "Open SBI Kiosk (OLD)": "SBI Kiosk (OLD) ఓపెన్",
    # system check
    "One click tells you what works on this PC and what does not": "ఈ PC లో ఏది పనిచేస్తోంది, ఏది లేదు అని ఒక్క క్లిక్ లో తెలుసుకోండి",
    "Check again": "మళ్ళీ చెక్ చేయి",
    "Checking this PC…": "ఈ PC ని చెక్ చేస్తోంది…",
    "Everything is working": "అన్నీ బాగా పనిచేస్తున్నాయి",
    "{} thing needs attention": "{} విషయం చూడాలి",
    "{} things need attention": "{} విషయాలు చూడాలి",
    "Internet": "ఇంటర్నెట్",
    "Connected": "కనెక్ట్ అయింది",
    "No internet. Check the cable or Wi-Fi.": "ఇంటర్నెట్ లేదు. కేబుల్ లేదా Wi-Fi చూడండి.",
    "Date and time": "తేదీ, సమయం",
    "Correct": "సరిగ్గా ఉంది",
    "Wrong by {} minutes. Set the right time in Windows.": "{} నిమిషాలు తేడా ఉంది. Windows లో సరైన సమయం పెట్టండి.",
    "Could not check": "చెక్ చేయలేకపోయింది",
    "Free space on C:": "C: లో ఖాళీ స్థలం",
    "{} GB free": "{} GB ఖాళీగా ఉంది",
    "Only {} GB free. Delete files you do not need.": "{} GB మాత్రమే ఖాళీ. అవసరం లేని ఫైళ్ళు తీసేయండి.",
    "Bank software": "బ్యాంక్ సాఫ్ట్ వేర్",
    "{} login": "{} లాగిన్",
    "How to": "ఎలా?",
    "How to install": "ఎలా ఇన్ స్టాల్ చేయాలి",
    "Take the software only from your bank or your BC company, never from a link under a video.": "సాఫ్ట్ వేర్ ని మీ బ్యాంక్ లేదా BC కంపెనీ నుండి మాత్రమే తీసుకోండి. వీడియో కింద ఉన్న లింక్ నుండి తీసుకోవద్దు.",
    "Then press CHECK UPDATES in BC Cloud. The software must show ✓ at the top.": "తర్వాత BC Cloud లో అప్ డేట్లు చూడు నొక్కండి. పైన సాఫ్ట్ వేర్ కి ✓ రావాలి.",
    "Extract the downloaded ZIP and copy its version folder to D:, not to C:.": "డౌన్ లోడ్ అయిన ZIP ని Extract చేసి, వెర్షన్ ఫోల్డర్ ని D: లో పెట్టండి. C: లో పెట్టవద్దు.",
    "Search for cmd in Windows, right-click it and choose Run as administrator.": "Windows లో cmd అని వెతికి, రైట్ క్లిక్ చేసి Run as administrator నొక్కండి.",
    "Type D: and press Enter. Type cd, a space and the folder name, and press Enter. Type run and press Enter.": "D: అని టైప్ చేసి Enter నొక్కండి. cd, ఒక ఖాళీ, ఫోల్డర్ పేరు టైప్ చేసి Enter నొక్కండి. run అని టైప్ చేసి Enter నొక్కండి.",
    "When it says Press any key, press Enter. Wait until it is finished.": "Press any key అని వస్తే Enter నొక్కండి. పూర్తయ్యే వరకు ఆగండి.",
    "Open Services in Windows and restart Integra WinNAC. Then open the login page again: iWinNAC must show ✓.": "Windows లో Services తెరిచి Integra WinNAC ని Restart చేయండి. తర్వాత లాగిన్ పేజీ మళ్ళీ తెరవండి: iWinNAC కి ✓ రావాలి.",
    "Right-click the ZIP and choose Extract All. Open the Release folder.": "ZIP మీద రైట్ క్లిక్ చేసి Extract All నొక్కండి. Release ఫోల్డర్ తెరవండి.",
    "Right-click PeriServiceInstallerScript and choose Run as administrator.": "PeriServiceInstallerScript మీద రైట్ క్లిక్ చేసి Run as administrator నొక్కండి.",
    "It removes the old version, installs the new one and starts the service. Wait until its window closes.": "అది పాత వెర్షన్ తీసేసి, కొత్తది ఇన్ స్టాల్ చేసి, సర్వీస్ స్టార్ట్ చేస్తుంది. ఆ విండో మూసుకునే వరకు ఆగండి.",
    "Uninstall the old PeriServiceSetup first, if there is one.": "పాత PeriServiceSetup ఉంటే ముందు దాన్ని Uninstall చేయండి.",
    "Right-click setup, choose Install, press Next until it is finished, then Close.": "setup మీద రైట్ క్లిక్ చేసి Install నొక్కండి. పూర్తయ్యే వరకు Next, తర్వాత Close నొక్కండి.",
    "Restart the PC once, so that the service starts.": "సర్వీస్ స్టార్ట్ అవ్వడానికి PC ని ఒకసారి Restart చేయండి.",
    "Open PNB Kiosk between 8 AM and 8 PM. Click the red ✕ next to iWinNAC on the login page: the download starts.": "PNB Kiosk ని ఉదయం 8 నుండి రాత్రి 8 లోపు తెరవండి. లాగిన్ పేజీలో iWinNAC పక్కన ఎర్ర ✕ నొక్కండి: డౌన్ లోడ్ మొదలవుతుంది.",
    "Open IDBI Kiosk. Click the red ✕ next to iWinNAC: the download starts.": "IDBI Kiosk తెరవండి. iWinNAC పక్కన ఎర్ర ✕ నొక్కండి: డౌన్ లోడ్ మొదలవుతుంది.",
    "Press Install next to Epson PLQ-35 in BC Cloud. No other window opens.": "BC Cloud లో Epson PLQ-35 పక్కన ఇన్ స్టాల్ నొక్కండి. వేరే విండో ఏదీ రాదు.",
    "Connect the printer with the USB cable and switch it on. Windows adds the printer by itself.": "ప్రింటర్ ని USB కేబుల్ తో కనెక్ట్ చేసి ఆన్ చేయండి. Windows ప్రింటర్ ని తానే యాడ్ చేస్తుంది.",
    "Important: the printer must speak PR2 on USB. If not, the passbook page shows PERI_INIT_FAILED.":
        "ముఖ్యం: USB లో ప్రింటర్ PR2 లో ఉండాలి. లేకపోతే పాస్ బుక్ పేజీలో PERI_INIT_FAILED వస్తుంది.",
    "Printer off, wait 5 seconds. Hold F1/Eject and F2 together and switch it on. Insert an A4 paper.":
        "ప్రింటర్ ఆఫ్ చేసి 5 సెకన్లు ఆగండి. F1/Eject, F2 రెండూ నొక్కి పట్టుకుని ఆన్ చేయండి. A4 పేపర్ పెట్టండి.",
    "Language: F2. Print the current settings: F1. Main Menu: F2 until Target Printer Mode Settings, then F1. Olivetti Mode: F1.":
        "Language: F2. Print the current settings: F1. Main Menu లో Target Printer Mode Settings వచ్చే వరకు F2, తర్వాత F1. Olivetti Mode: F1.",
    "I/F mode: F2 until Single, then F1. Interface: F2 until USB, then F1. Software: F2 until PR2, then F1. Switch the printer off and on.":
        "I/F mode: Single వచ్చే వరకు F2, తర్వాత F1. Interface: USB వచ్చే వరకు F2, తర్వాత F1. Software: PR2 వచ్చే వరకు F2, తర్వాత F1. ప్రింటర్ ఆఫ్ చేసి ఆన్ చేయండి.",
    "Open System Check in BC Cloud: Passbook printer must show ✓.":
        "BC Cloud లో System Check తెరవండి: Passbook printer దగ్గర ✓ రావాలి.",
    "Passbook printer": "పాస్ బుక్ ప్రింటర్",
    "Connected and set to PR2": "కనెక్ట్ అయింది, PR2 లో ఉంది",
    "The printer is not set to PR2. The passbook page will show PERI_INIT_FAILED.":
        "ప్రింటర్ PR2 లో లేదు. పాస్ బుక్ పేజీలో PERI_INIT_FAILED వస్తుంది.",
    "Set the passbook printer once": "పాస్ బుక్ ప్రింటర్ సెట్టింగ్ ఒక్కసారి చేయండి",
    "BC Cloud cannot do this setting. Please do it with the buttons of the Epson PLQ-35 printer. Without it, passbooks do not print.":
        "ఈ సెట్టింగ్ BC Cloud చేయలేదు. Epson PLQ-35 ప్రింటర్ మీద ఉన్న బటన్లతో మీరే చేయాలి. ఇది లేకపోతే పాస్ బుక్ ప్రింట్ అవ్వదు.",
    "I did it": "చేశాను",
    "I need help": "సహాయం కావాలి",
    "Checking the printer…": "ప్రింటర్ చెక్ చేస్తున్నాం…",
    "✓ The printer is set correctly. Print one test passbook from BOB Kiosk.":
        "✓ ప్రింటర్ సెట్టింగ్ కరెక్ట్ గా ఉంది. BOB Kiosk నుండి ఒక పాస్ బుక్ టెస్ట్ ప్రింట్ తీయండి.",
    "The printer is not on PR2 yet. Do the steps again: Single, USB, PR2. Then switch the printer off and on.":
        "ప్రింటర్ ఇంకా PR2 లోకి రాలేదు. స్టెప్స్ మళ్ళీ చేయండి: Single, USB, PR2. తర్వాత ప్రింటర్ ఆఫ్ చేసి ఆన్ చేయండి.",
    "Your request for help is sent to the BC Cloud admin.": "మీ సహాయం రిక్వెస్ట్ BC Cloud అడ్మిన్ కి పంపాం.",
    "Another program is using the printer. Close the bank page and check again.":
        "వేరే ప్రోగ్రామ్ ప్రింటర్ వాడుతోంది. బ్యాంక్ పేజీ మూసి మళ్ళీ చెక్ చేయండి.",
    "Printer is not seen. Switch it on and connect the USB cable.":
        "ప్రింటర్ కనిపించడం లేదు. ఆన్ చేసి USB కేబుల్ కనెక్ట్ చేయండి.",
    "The GPS driver installs on PCs with an old Windows 10 too, and where PowerShell scripts are blocked.":
        "పాత Windows 10 ఉన్న PC ల్లో, PowerShell స్క్రిప్ట్ లు బ్లాక్ అయిన PC ల్లో కూడా GPS డ్రైవర్ ఇన్ స్టాల్ అవుతుంది.",
    "BC Cloud no longer reads the serial number of the Morpho device.":
        "BC Cloud ఇక Morpho పరికరం సీరియల్ నంబర్ చదవదు.",
    "BOB: How to shows the exact button steps to set the Epson PLQ-35 printer to PR2 on USB.":
        "BOB: Epson PLQ-35 ప్రింటర్ ని USB లో PR2 కి మార్చే బటన్ స్టెప్స్ How to లో ఉన్నాయి.",
    "BOB: System Check tells if the passbook printer is ready, and How to shows the right printer setting (PR2).":
        "BOB: పాస్ బుక్ ప్రింటర్ సిద్ధంగా ఉందో System Check చెప్తుంది. సరైన ప్రింటర్ సెట్టింగ్ (PR2) How to లో ఉంది.",
    "Print one test passbook from BOB Kiosk.": "BOB Kiosk నుండి ఒక పాస్ బుక్ టెస్ట్ ప్రింట్ తీయండి.",
    "For login:": "లాగిన్ కి:",
    "Not installed: {}": "ఇన్ స్టాల్ కాలేదు: {}",
    "Everything it needs is installed: {}": "కావాల్సినవన్నీ ఇన్ స్టాల్ అయ్యాయి: {}",
    "All installed and up to date": "అన్నీ ఇన్ స్టాల్ అయ్యాయి, కొత్త వెర్షన్ లో ఉన్నాయి",
    "{} to install or update": "{} ఇన్ స్టాల్ లేదా అప్ డేట్ చేయాలి",
    "Fingerprint service (Morpho)": "ఫింగర్ ప్రింట్ సర్వీస్ (Morpho)",
    "Fingerprint service (Mantra)": "ఫింగర్ ప్రింట్ సర్వీస్ (Mantra)",
    "SBI PeriServices": "SBI PeriServices",
    "Service is running": "సర్వీస్ పనిచేస్తోంది",
    "Service is stopped": "సర్వీస్ ఆగిపోయింది",
    "Service was not found": "సర్వీస్ కనిపించలేదు",
    "Fingerprint connection (port 11100)": "ఫింగర్ ప్రింట్ కనెక్షన్ (పోర్ట్ 11100)",
    "The browser can reach the fingerprint service": "బ్రౌజర్ కి ఫింగర్ ప్రింట్ సర్వీస్ అందుతోంది",
    "No answer. Restart the fingerprint service.": "స్పందన లేదు. ఫింగర్ ప్రింట్ సర్వీస్ రీస్టార్ట్ చేయండి.",
    "Devices": "డివైజ్ లు",
    "All connected": "అన్నీ కనెక్ట్ అయ్యాయి",
    "Not connected: {}. Check the USB cable.": "కనెక్ట్ కాలేదు: {}. USB కేబుల్ చూడండి.",
    "Not connected": "కనెక్ట్ కాలేదు",
    "Connected:": "కనెక్ట్ అయ్యాయి:",
    "Not connected:": "కనెక్ట్ కాలేదు:",
    "Start service": "సర్వీస్ స్టార్ట్",
    # settings
    "BC Cloud preferences": "BC Cloud సెట్టింగ్స్",
    "Language": "భాష",
    "BC Cloud version": "BC Cloud వెర్షన్",
    "{}  (latest {})": "{}  (కొత్తది {})",
    "Build version": "బిల్డ్ వెర్షన్",
    "Automatic updates": "ఆటోమేటిక్ అప్ డేట్లు",
    "On · BC Cloud updates itself": "ఆన్ · BC Cloud తనంతట తానే అప్ డేట్ అవుతుంది",
    "Update check": "అప్ డేట్ చెక్",
    "Every 10 minutes, also when closed (icon by the clock)": "ప్రతి 10 నిమిషాలకు, మూసేసినా కూడా (గడియారం పక్కన ఐకాన్)",
    "Logs folder": "లాగ్స్ ఫోల్డర్",
    # profile
    "Profile": "ప్రొఫైల్",
    "Your details and your devices": "మీ వివరాలు, మీ డివైజ్ లు",
    "Not logged in": "లాగిన్ అవ్వలేదు",
    "KO code": "KO కోడ్",
    "Phone number": "ఫోన్ నంబర్",
    "District": "జిల్లా",
    "Region": "రీజియన్",
    "This PC": "ఈ PC",
    "Not chosen yet": "ఇంకా ఎంచుకోలేదు",
    "Change": "మార్చు",
    # what BC Cloud does ("I agree")
    "Before you start": "మొదలుపెట్టే ముందు",
    "Please read what BC Cloud does on this PC.": "ఈ PC లో BC Cloud ఏమి చేస్తుందో చదవండి.",
    "I agree": "నేను ఒప్పుకుంటున్నాను",
    "Messages, posters and videos from the BC Cloud admin come on your screen. You can close them.":
        "BC Cloud అడ్మిన్ పంపే మెసేజ్ లు, పోస్టర్లు, వీడియోలు మీ స్క్రీన్ మీద వస్తాయి. వాటిని మీరు మూసేయవచ్చు.",
    "BC Cloud installs and updates the bank software for your devices, and itself, without asking each time.":
        "మీ డివైజ్ ల బ్యాంక్ సాఫ్ట్ వేర్ ని, తనని తాను, ప్రతిసారీ అడగకుండా ఇన్ స్టాల్, అప్ డేట్ చేస్తుంది.",
    "It starts PeriServices and the fingerprint service again when they stop.":
        "PeriServices, ఫింగర్ ప్రింట్ సర్వీస్ ఆగిపోతే మళ్ళీ స్టార్ట్ చేస్తుంది.",
    "BC Cloud is protected, so it is not deleted by mistake. Only the admin can remove it from this PC.":
        "పొరపాటున డిలీట్ కాకుండా BC Cloud కి రక్షణ ఉంది. ఈ PC నుంచి తీసేయాలంటే అడ్మిన్ మాత్రమే తీయగలరు.",
    "BC Cloud cannot be deleted by mistake, and a deleted desktop icon comes back by itself.":
        "BC Cloud పొరపాటున డిలీట్ అవ్వదు. డిలీట్ చేసిన డెస్క్ టాప్ ఐకాన్ దానంతట అదే మళ్ళీ వస్తుంది.",
    "The desktop shortcuts work only while you are logged in.":
        "డెస్క్ టాప్ షార్ట్ కట్లు మీరు లాగిన్ లో ఉన్నప్పుడు మాత్రమే పనిచేస్తాయి.",
    "The admin can see your ID, this PC's name, the software BC Cloud installs, why an installation failed, which devices are connected and which messages were shown.":
        "మీ ID, ఈ PC పేరు, BC Cloud ఇన్ స్టాల్ చేసిన సాఫ్ట్ వేర్, ఇన్ స్టాల్ అవ్వకపోతే కారణం, ఏ డివైజ్ లు కనెక్ట్ అయ్యాయో, ఏ మెసేజ్ లు చూపించిందో అడ్మిన్ కి కనిపిస్తాయి.",
    # what is new
    "What is new": "కొత్తగా ఏమి వచ్చింది",
    "On this PC": "ఈ PC లో ఉన్నది",
    "SBI Kiosk opens only when the GPS driver, PeriServices and the fingerprint device are ready. BC Cloud helps you.":
        "GPS డ్రైవర్, PeriServices, ఫింగర్ ప్రింట్ డివైజ్ సిద్ధంగా ఉంటేనే SBI Kiosk ఓపెన్ అవుతుంది. BC Cloud సహాయం చేస్తుంది.",
    "Profile shows the serial number of your Morpho device, with a Copy button.":
        "మీ Morpho డివైజ్ సీరియల్ నంబర్ ప్రొఫైల్ లో కనిపిస్తుంది, పక్కన కాపీ బటన్ ఉంది.",
    "Scrolling messages now have a Skip button after the text has run 2 times.":
        "స్క్రోలింగ్ మెసేజ్ 2 సార్లు తిరిగిన తర్వాత Skip బటన్ వస్తుంది.",
    "Give stars to BC Cloud and tell us what is wrong. The new Feedback page is always in the menu.":
        "BC Cloud కి స్టార్స్ ఇవ్వండి, ఏదైనా సమస్య ఉంటే చెప్పండి. కొత్త Feedback పేజీ ఎప్పుడూ మెనూలో ఉంటుంది.",
    "Old notifications no longer pop up when the PC was off for days; they are under the bell.":
        "PC కొన్ని రోజులు ఆఫ్ లో ఉంటే పాత నోటిఫికేషన్లు స్క్రీన్ మీదకి రావు, బెల్ కింద ఉంటాయి.",
    "Each bank has its own version of the fingerprint and GPS software. An update for one bank does not touch the others.":
        "ఫింగర్ ప్రింట్, GPS సాఫ్ట్ వేర్ ప్రతి బ్యాంక్ కి వేరుగా ఉంటుంది. ఒక బ్యాంక్ అప్ డేట్ మిగతా బ్యాంక్ లను మార్చదు.",
    "Iris device has its own picture, and My devices fits on small screens.":
        "ఐరిస్ డివైజ్ కి సొంత బొమ్మ వచ్చింది. నా డివైజ్ లు చిన్న స్క్రీన్ లో కూడా పూర్తిగా కనిపిస్తుంది.",
    "BC Cloud has the colours of your own bank.": "BC Cloud మీ బ్యాంక్ కలర్ లో కనిపిస్తుంది.",
    "BOB, BOI, PNB and IDBI are here too. You see only the software of your own bank.":
        "BOB, BOI, PNB, IDBI కూడా వచ్చాయి. మీ బ్యాంక్ సాఫ్ట్ వేర్ మాత్రమే మీకు కనిపిస్తుంది.",
    "The Dashboard shows if everything needed for login is ready on this PC.":
        "లాగిన్ కి కావలసినవి ఈ PC లో ఉన్నాయో లేదో డాష్ బోర్డ్ లో కనిపిస్తుంది.",
    "BOB Kiosk and PNB Kiosk icons on the desktop, like SBI Kiosk.":
        "SBI Kiosk లాగే BOB Kiosk, PNB Kiosk ఐకాన్ లు డెస్క్ టాప్ మీద వస్తాయి.",
    "How to install: the steps for BOB, BOI, PNB and IDBI software and the Epson PLQ-35 printer.":
        "ఎలా ఇన్ స్టాల్ చేయాలి: BOB, BOI, PNB, IDBI సాఫ్ట్ వేర్, Epson PLQ-35 ప్రింటర్ కి స్టెప్ లు.",
    "The login page is a small window again, with the same new look.":
        "లాగిన్ పేజీ మళ్ళీ చిన్న విండో లో వస్తుంది, చూడడానికి కొత్త డిజైన్ అలాగే ఉంది.",
    "If another installation is still running, BC Cloud waits and tries again instead of failing.":
        "ఇంకో ఇన్ స్టాల్ నడుస్తుంటే BC Cloud ఆగి, మళ్ళీ ప్రయత్నిస్తుంది. ఫెయిల్ అవ్వదు.",
    "Telugu / English button at the top, next to the bell. Change it at any time.":
        "పైన బెల్ పక్కన తెలుగు / English బటన్. ఎప్పుడైనా మార్చుకోవచ్చు.",
    "Profile page: your details, and your devices. Change a device there when you buy a new one.":
        "ప్రొఫైల్ పేజీ: మీ వివరాలు, మీ డివైజ్ లు. కొత్త డివైజ్ కొంటే అక్కడ మార్చుకోండి.",
    "This page tells you what is new in every version.": "ప్రతి వెర్షన్ లో కొత్తగా ఏమి వచ్చిందో ఈ పేజీలో కనిపిస్తుంది.",
    "New screens in Telugu and English, and the first login page again.":
        "తెలుగు, English లో కొత్త స్క్రీన్లు, మొదటి లాగిన్ పేజీ మళ్ళీ వచ్చింది.",
    "Fingerprint, passbook printer and Micro ATM side by side: one click each.":
        "ఫింగర్ ప్రింట్, పాస్ బుక్ ప్రింటర్, మైక్రో ATM పక్కపక్కన: ఒక్కో క్లిక్ చాలు.",
    "System Check really tests internet, services, fingerprint connection and GPS.":
        "సిస్టమ్ చెక్ ఇంటర్నెట్, సర్వీసులు, ఫింగర్ ప్రింట్ కనెక్షన్, GPS ని నిజంగా చెక్ చేస్తుంది.",
    "Desktop shortcuts are there only while you are logged in.":
        "డెస్క్ టాప్ షార్ట్ కట్లు లాగిన్ లో ఉన్నప్పుడు మాత్రమే కనిపిస్తాయి.",
    "PeriServices and the fingerprint service start again by themselves when they stop.":
        "PeriServices, ఫింగర్ ప్రింట్ సర్వీస్ ఆగిపోతే వాటంతట అవే మళ్ళీ స్టార్ట్ అవుతాయి.",
    "Check for updates": "అప్ డేట్లు చూడు",
    "Open Logs": "లాగ్స్ ఓపెన్",
    # about
    "The story of BC Cloud": "BC Cloud కథ",
    "BC Cloud was made by {} for the people who run SBI BC points.":
        "SBI BC పాయింట్లు నడిపేవారి కోసం BC Cloud ని {} తయారు చేశారు.",
    "Every new version of the fingerprint, PeriServices and printer software meant removing the old one and installing "
    "the new one by hand, on every PC. BC Cloud was built to end that work.":
        "ఫింగర్ ప్రింట్, PeriServices, ప్రింటర్ సాఫ్ట్ వేర్ కొత్త వెర్షన్ వచ్చిన ప్రతిసారీ, ప్రతి PC లో పాతది తీసేసి "
        "కొత్తది చేతితో ఇన్ స్టాల్ చేయాల్సి వచ్చేది. ఆ పని లేకుండా చేయడానికే BC Cloud వచ్చింది.",
    "Now one app finds what your PC needs, installs it, keeps it up to date and brings you every message, so you can give "
    "your time to your customers.":
        "ఇప్పుడు ఒక్క యాప్ మీ PC కి ఏం కావాలో చూసి, ఇన్ స్టాల్ చేసి, అప్ డేట్ గా ఉంచుతుంది, ప్రతి మెసేజ్ మీకు చేరుస్తుంది. "
        "మీ సమయం మీ కస్టమర్లకు ఇవ్వొచ్చు.",
    "Made by": "తయారు చేసినవారు",
    "Started": "మొదలైంది",
    "Users": "యూజర్లు",
    "Updates so far": "ఇప్పటివరకు అప్ డేట్లు",
    "{} CSPs": "{} CSP లు",
    "January {}": "జనవరి {}",
    "February {}": "ఫిబ్రవరి {}",
    "March {}": "మార్చి {}",
    "April {}": "ఏప్రిల్ {}",
    "May {}": "మే {}",
    "June {}": "జూన్ {}",
    "July {}": "జూలై {}",
    "August {}": "ఆగస్టు {}",
    "September {}": "సెప్టెంబర్ {}",
    "October {}": "అక్టోబర్ {}",
    "November {}": "నవంబర్ {}",
    "December {}": "డిసెంబర్ {}",
    "BC Cloud Version {} · build {}": "BC Cloud వెర్షన్ {} · బిల్డ్ {}",
    "BC Cloud Version {}": "BC Cloud వెర్షన్ {}",
    # login
    "Welcome back": "మళ్ళీ స్వాగతం",
    "Checking your login…": "మీ లాగిన్ చూస్తోంది…",
    "User ID": "యూజర్ ID",
    "Password": "పాస్ వర్డ్",
    "New password": "కొత్త పాస్ వర్డ్",
    "New password again": "కొత్త పాస్ వర్డ్ మళ్ళీ",
    "Current password": "ఇప్పటి పాస్ వర్డ్",
    "Show": "చూపించు",
    "Hide": "దాచు",
    "Log in": "లాగిన్",
    "Logging in…": "లాగిన్ అవుతోంది…",
    "Save password": "పాస్ వర్డ్ సేవ్ చేయి",
    "Saving…": "సేవ్ అవుతోంది…",
    "Log in with your BC Cloud User ID and password": "మీ BC Cloud యూజర్ ID, పాస్ వర్డ్ తో లాగిన్ అవ్వండి",
    "Need a User ID or forgot your password? Contact BC Cloud support.":
        "యూజర్ ID కావాలా, పాస్ వర్డ్ మర్చిపోయారా? BC Cloud సపోర్ట్ ని అడగండి.",
    "Software & Device Management\nfor SBI BC points": "SBI BC పాయింట్లకు\nసాఫ్ట్ వేర్, డివైజ్ ల నిర్వహణ",
    "Automatic software & driver updates": "సాఫ్ట్ వేర్, డ్రైవర్లు ఆటోమేటిక్ అప్ డేట్",
    "Morpho RD, PeriServices, GPS in one place": "Morpho RD, PeriServices, GPS ఒకే చోట",
    "Messages and posters from BC Cloud admin": "BC Cloud అడ్మిన్ మెసేజ్ లు, పోస్టర్లు",
    "Your ID is locked to this PC for safety": "భద్రత కోసం మీ ID ఈ PC కి మాత్రమే",
    "Welcome! Choose your own password (at least 6 characters). Do not share it with anyone.":
        "స్వాగతం! మీ సొంత పాస్ వర్డ్ పెట్టుకోండి (కనీసం 6 అక్షరాలు). ఎవరికీ చెప్పకండి.",
    "Enter User ID and password.": "యూజర్ ID, పాస్ వర్డ్ టైప్ చేయండి.",
    "Log in to BC Cloud to open {}.": "{} ఓపెన్ చేయడానికి BC Cloud లో లాగిన్ అవ్వండి.",
    "Log in first.": "ముందు లాగిన్ అవ్వండి.",
    "No internet. Connect to the internet and try again.": "ఇంటర్నెట్ లేదు. ఇంటర్నెట్ కనెక్ట్ చేసి మళ్ళీ ప్రయత్నించండి.",
    "Password must have at least 6 characters.": "పాస్ వర్డ్ లో కనీసం 6 అక్షరాలు ఉండాలి.",
    "The two passwords are not the same. Type them again.": "రెండు పాస్ వర్డ్ లు ఒకేలా లేవు. మళ్ళీ టైప్ చేయండి.",
    "Password must not be the same as the User ID.": "పాస్ వర్డ్, యూజర్ ID ఒకటే ఉండకూడదు.",
    "Change your BC Cloud password": "మీ BC Cloud పాస్ వర్డ్ మార్చండి",
    "At least 6 characters. Do not share it.": "కనీసం 6 అక్షరాలు. ఎవరికీ చెప్పకండి.",
    "Type your current password.": "ఇప్పటి పాస్ వర్డ్ టైప్ చేయండి.",
    "Password changed.": "పాస్ వర్డ్ మారింది.",
    "Wrong User ID or password": "యూజర్ ID లేదా పాస్ వర్డ్ తప్పు",
    "Wrong User ID or password.": "యూజర్ ID లేదా పాస్ వర్డ్ తప్పు.",
    "This User ID is blocked. Contact BC Cloud support.": "ఈ యూజర్ ID బ్లాక్ అయింది. BC Cloud సపోర్ట్ ని అడగండి.",
    "Admin permission is needed to log out": "లాగ్ అవుట్ అవ్వాలంటే అడ్మిన్ అనుమతి కావాలి",
    "You do not need to log out at the end of the day. Just close BC Cloud.":
        "రోజూ పని అయ్యాక లాగ్ అవుట్ అవసరం లేదు. BC Cloud మూసేస్తే చాలు.",
    "No internet": "ఇంటర్నెట్ లేదు",
    "Sending…": "పంపుతోంది…",
    "Stay logged in": "లాగిన్ లోనే ఉంటాను",
    "Ask the admin": "అడ్మిన్ ని అడగండి",
    "Ask again": "మళ్ళీ అడగండి",
    "Request sent to the admin": "అడ్మిన్ కి రిక్వెస్ట్ వెళ్ళింది",
    "BC Cloud logs out when the admin allows it. You can close this window and go on working. "
    "Press Log out again later to see the answer.":
        "అడ్మిన్ అనుమతి ఇచ్చాక లాగ్ అవుట్ అవుతుంది. ఈ విండో మూసి మీ పని చేసుకోవచ్చు. "
        "జవాబు చూడటానికి తర్వాత మళ్ళీ లాగ్ అవుట్ నొక్కండి.",
    "The admin did not allow the log out": "అడ్మిన్ లాగ్ అవుట్ కి అనుమతి ఇవ్వలేదు",
    "You stay logged in. Call the admin if you need to log out.":
        "మీరు లాగిన్ లోనే ఉన్నారు. లాగ్ అవుట్ అవసరమైతే అడ్మిన్ కి కాల్ చేయండి.",
    "The admin's permission is needed. Connect to the internet and try again.":
        "అడ్మిన్ అనుమతి కావాలి. ఇంటర్నెట్ కనెక్ట్ చేసి మళ్ళీ ప్రయత్నించండి.",
    "The request could not be sent": "రిక్వెస్ట్ వెళ్ళలేదు",
    "You stay logged in. Try again later or call the admin.":
        "మీరు లాగిన్ లోనే ఉన్నారు. కాసేపటి తర్వాత ప్రయత్నించండి లేదా అడ్మిన్ కి కాల్ చేయండి.",
    "Log out of BC Cloud on this PC?": "ఈ PC లో BC Cloud నుంచి లాగ్ అవుట్ అవ్వాలా?",
    # my devices
    "Welcome! ": "స్వాగతం! ",
    "Click the device you have, in each box. A fingerprint device is required. If you do not have one of the "
    "others, click Not available.":
        "ప్రతి బాక్స్ లో మీ దగ్గర ఉన్న డివైజ్ మీద క్లిక్ చేయండి. ఫింగర్ ప్రింట్ డివైజ్ తప్పనిసరి. "
        "మిగతా వాటిలో ఏదైనా లేకపోతే 'నా దగ్గర లేదు' క్లిక్ చేయండి.",
    "Not available": "నా దగ్గర లేదు",
    "Both": "రెండూ",
    "(Coming soon)": "(త్వరలో వస్తుంది)",
    "Choose one in: {}": "ఇందులో ఒకటి ఎంచుకోండి: {}",
    "Save": "సేవ్",
    "Cancel": "వద్దు",
    # rating
    "How is BC Cloud?": "BC Cloud ఎలా ఉంది?",
    "Tap a star. It helps us improve.": "ఒక స్టార్ నొక్కండి. మాకు ఉపయోగపడుతుంది.",
    "What was the problem? Tap all that apply.": "ఏం ప్రాబ్లమ్ వచ్చింది? ఉన్నవన్నీ నొక్కండి.",
    "Software did not install": "సాఫ్ట్ వేర్ ఇన్ స్టాల్ అవ్వలేదు",
    "Fingerprint device does not work": "ఫింగర్ ప్రింట్ డివైజ్ పని చేయట్లేదు",
    "Bank page does not open": "బ్యాంక్ పేజీ ఓపెన్ అవ్వట్లేదు",
    "Printer does not work": "ప్రింటర్ పని చేయట్లేదు",
    "BC Cloud is slow": "BC Cloud స్లో గా ఉంది",
    "Hard to understand": "అర్థం కావట్లేదు",
    "Something else": "వేరే ప్రాబ్లమ్",
    "Write what you want to tell us (Telugu or English)": "మీరు చెప్పాలనుకున్నది ఇక్కడ రాయండి (తెలుగు లేదా English)",
    "Send": "పంపు",
    "Tap one reason or write a few words.": "ఒక కారణం నొక్కండి, లేదా కొంచెం రాయండి.",
    "Please write a few words.": "దయచేసి కొంచెం రాయండి.",
    "Thank you for your rating.": "రేటింగ్ ఇచ్చినందుకు ధన్యవాదాలు.",
    "Feedback": "ఫీడ్ బ్యాక్",
    "Tell us about a problem, or what you want in BC Cloud.": "ఏదైనా ప్రాబ్లమ్ ఉన్నా, BC Cloud లో ఏదైనా కావాలన్నా మాకు చెప్పండి.",
    "Stars for BC Cloud (if you want)": "BC Cloud కి స్టార్లు (ఇష్టమైతే)",
    "Thank you. Your feedback goes to the BC Cloud admin.": "ధన్యవాదాలు. మీ ఫీడ్ బ్యాక్ BC Cloud అడ్మిన్ కి వెళ్తుంది.",
    "If an installation stops in the middle (PC off, slow internet), BC Cloud goes on by itself when it opens again. It removes what is left and installs fresh.":
        "ఇన్ స్టాలేషన్ మధ్యలో ఆగిపోతే (PC ఆఫ్ అయినా, నెట్ స్లో అయినా), BC Cloud మళ్ళీ ఓపెన్ అయినప్పుడు తనంతట తానే కొనసాగిస్తుంది. మిగిలిన పాత ఫైళ్లు తీసేసి కొత్తగా ఇన్ స్టాల్ చేస్తుంది.",
    "If you click the BC Cloud icon many times, only one BC Cloud opens. If it is stuck, it starts again.":
        "BC Cloud ఐకాన్ ఎన్నిసార్లు నొక్కినా ఒక్క BC Cloud మాత్రమే ఓపెన్ అవుతుంది. స్టక్ అయితే మళ్ళీ స్టార్ట్ అవుతుంది.",
    "The BC Cloud window has one size now, without the maximise button.":
        "BC Cloud విండో ఇప్పుడు ఒకే సైజ్ లో ఉంటుంది, మాక్సిమైజ్ బటన్ పని చేయదు.",
    "If a software is missing or old, BC Cloud support can install it on your PC. You need not press anything.":
        "ఏదైనా సాఫ్ట్ వేర్ లేకపోతే లేదా పాతదైతే, BC Cloud సపోర్ట్ మీ PC లో ఇన్ స్టాల్ చేయగలదు. మీరు ఏమీ నొక్కక్కర్లేదు.",
    "If a new BC Cloud does not open after its update, the one before it comes back by itself.":
        "అప్ డేట్ తర్వాత కొత్త BC Cloud ఓపెన్ అవ్వకపోతే, ముందున్న BC Cloud తనంతట తానే తిరిగి వస్తుంది.",
    "The BC Cloud Website icon is no longer on the desktop. Open BC Cloud with its own icon.":
        "BC Cloud Website ఐకాన్ ఇక డెస్క్‌టాప్ మీద ఉండదు. BC Cloud ని దాని సొంత ఐకాన్ తోనే తెరవండి.",
    "If you have not given stars yet, BC Cloud asks you once a day until you do.":
        "మీరు ఇంకా స్టార్లు ఇవ్వకపోతే, ఇచ్చేవరకు BC Cloud రోజుకి ఒకసారి అడుగుతుంది.",
    "Write again": "మళ్ళీ రాయండి",
    "Not now": "ఇప్పుడు వద్దు",
    # install and uninstall
    "Please wait, BC Cloud is still working.": "కొంచెం ఆగండి, BC Cloud ఇంకా పని చేస్తోంది.",
    "All managed software is already up to date.": "అన్ని సాఫ్ట్ వేర్ లు కొత్త వెర్షన్ లోనే ఉన్నాయి.",
    "The following components will be installed / updated:": "ఇవి ఇన్ స్టాల్ / అప్ డేట్ అవుతాయి:",
    "Older versions are removed automatically first.": "పాత వెర్షన్లు ముందుగా ఆటోమేటిక్ గా తీసేస్తుంది.",
    "Please close the bank kiosk and browser windows.": "బ్యాంక్ kiosk, బ్రౌజర్ విండోలు మూసేయండి.",
    "Continue?": "కొనసాగించాలా?",
    "Preparing...": "సిద్ధం చేస్తోంది...",
    "Waiting": "ఆగి ఉంది",
    "Working…": "జరుగుతోంది…",
    "✓ Verified": "✓ పూర్తయింది",
    "✗ Failed": "✗ అవ్వలేదు",
    "Installing {}": "{} ఇన్ స్టాల్ అవుతోంది",
    "You need not press anything. Do not switch off the PC until it ends.": "మీరు ఏమీ నొక్కక్కర్లేదు. అయ్యే వరకు PC ఆపకండి.",
    "Restart the PC once when your work is finished.": "మీ పని అయ్యాక PC ని ఒకసారి రీస్టార్ట్ చేయండి.",
    "You can go on with your work.": "మీ పని కొనసాగించవచ్చు.",
    "Did not install": "ఇన్ స్టాల్ అవ్వలేదు",
    "BC Cloud support was told. You need not do anything.": "BC Cloud సపోర్ట్ కి తెలిసింది. మీరు ఏమీ చేయక్కర్లేదు.",
    "Restart PeriServices and Morpho?": "PeriServices, Morpho రీస్టార్ట్ చేయాలా?",
    "Restart PeriServices?": "PeriServices రీస్టార్ట్ చేయాలా?",
    "What is shown in red is not ready. The restart takes up to half a minute.": "ఎర్రగా కనిపించేది రెడీగా లేదు. రీస్టార్ట్ కి అర నిమిషం వరకు పట్టవచ్చు.",
    "Restarting…": "రీస్టార్ట్ అవుతోంది…",
    "SBI Kiosk opens by itself when everything is ready.": "రెడీ అవ్వగానే SBI Kiosk తనంతట తానే ఓపెన్ అవుతుంది.",
    "Morpho is still not ready": "Morpho ఇంకా రెడీ కాలేదు",
    "PeriServices is still not ready": "PeriServices ఇంకా రెడీ కాలేదు",
    "Pull out the USB cable of the Morpho and plug it in again. SBI Kiosk opens when it is ready.": "Morpho USB వైర్ తీసి, మళ్ళీ పెట్టండి. రెడీ అవ్వగానే SBI Kiosk ఓపెన్ అవుతుంది.",
    "Restart the PC when your work is finished. If it stays like this, tell BC Cloud support.": "మీ పని అయ్యాక PC ని రీస్టార్ట్ చేయండి. అయినా ఇలాగే ఉంటే BC Cloud సపోర్ట్ కి చెప్పండి.",
    "Not ready": "రెడీగా లేదు",
    "Looking…": "చూస్తోంది…",
    "Yes, restart": "అవును, రీస్టార్ట్",
    "No, open now": "వద్దు, వెంటనే ఓపెన్",
    "Open now": "అలాగే ఓపెన్ చేయి",
    "Look again": "మళ్ళీ చూడు",
    "Installing {} of {}: {}": "{} / {} ఇన్ స్టాల్ అవుతోంది: {}",
    "Downloading from GitHub… {} / {} MB": "డౌన్ లోడ్ అవుతోంది… {} / {} MB",
    "Checking installed version…": "ఉన్న వెర్షన్ చూస్తోంది…",
    "Downloading…": "డౌన్ లోడ్ అవుతోంది…",
    "Stopping related services…": "సంబంధించిన సర్వీస్ లు ఆపుతోంది…",
    "Removing old files and services…": "పాత ఫైళ్ళు, సర్వీస్ లు తీసేస్తోంది…",
    "Removing old version…": "పాత వెర్షన్ తీసేస్తోంది…",
    "Removing old version {}…": "పాత వెర్షన్ {} తీసేస్తోంది…",
    "Installing new version…": "కొత్త వెర్షన్ ఇన్ స్టాల్ అవుతోంది…",
    "Retrying installation…": "మళ్ళీ ఇన్ స్టాల్ చేస్తోంది…",
    "Verifying…": "సరిచూస్తోంది…",
    # before an installation, and why it failed (installhelp.py)
    "Checking this PC": "ఈ PC ని చెక్ చేస్తోంది",
    "Before installing": "ఇన్ స్టాల్ కి ముందు",
    "{} is not plugged in. Connect its USB cable now.": "{} కనెక్ట్ అయి లేదు. దాని USB కేబుల్ ఇప్పుడే పెట్టండి.",
    "Windows is waiting for a restart. Restart the PC first, then install.":
        "Windows రీస్టార్ట్ కోసం ఆగి ఉంది. ముందు PC రీస్టార్ట్ చేసి, తర్వాత ఇన్ స్టాల్ చేయండి.",
    "It goes on by itself in 1 minute.": "1 నిమిషంలో తనే ఇన్ స్టాల్ మొదలుపెడుతుంది.",
    "Did not install. Removing what is left of it, then installing fresh…": "ఇన్ స్టాల్ అవ్వలేదు. మిగిలిన పాత ఫైళ్లు తీసేసి మళ్ళీ కొత్తగా ఇన్ స్టాల్ చేస్తోంది…",
    "Waiting for another installation to finish…": "ఇంకో ఇన్ స్టాలేషన్ పూర్తయ్యే వరకు ఆగుతోంది…",
    "Did not install. Trying once more…": "ఇన్ స్టాల్ అవ్వలేదు. ఇంకోసారి ప్రయత్నిస్తోంది…",
    "No internet. Check the cable or Wi-Fi, then press Install again.":
        "ఇంటర్నెట్ లేదు. కేబుల్ లేదా Wi-Fi చూసి, మళ్ళీ 'ఇన్ స్టాల్' నొక్కండి.",
    "The file could not be downloaded. Check the internet and press Install again.":
        "ఫైల్ డౌన్ లోడ్ అవ్వలేదు. ఇంటర్నెట్ చూసి, మళ్ళీ 'ఇన్ స్టాల్' నొక్కండి.",
    "C: drive is full. Delete files you do not need, then press Install again.":
        "C: డ్రైవ్ నిండిపోయింది. అవసరం లేని ఫైళ్ళు తీసేసి, మళ్ళీ 'ఇన్ స్టాల్' నొక్కండి.",
    "Restart the PC, then press Install again.": "PC రీస్టార్ట్ చేసి, మళ్ళీ 'ఇన్ స్టాల్' నొక్కండి.",
    "Another installation is still running. Restart the PC, then press Install again.":
        "వేరే ఇన్ స్టాల్ ఇంకా నడుస్తోంది. PC రీస్టార్ట్ చేసి, మళ్ళీ 'ఇన్ స్టాల్' నొక్కండి.",
    "Windows security or the antivirus stopped it. BC Cloud support gets the reason by itself.":
        "Windows సెక్యూరిటీ లేదా యాంటీవైరస్ దీన్ని ఆపింది. కారణం BC Cloud సపోర్ట్ కి తనే వెళ్తుంది.",
    "The old version could not be removed. Restart the PC, then press Install again.":
        "పాత వెర్షన్ తీసేయలేకపోయింది. PC రీస్టార్ట్ చేసి, మళ్ళీ 'ఇన్ స్టాల్' నొక్కండి.",
    "This software is not ready to install yet.": "ఈ సాఫ్ట్ వేర్ ఇన్ స్టాల్ కి ఇంకా సిద్ధంగా లేదు.",
    "Restart the PC, then press Install again. BC Cloud support gets the reason by itself.":
        "PC రీస్టార్ట్ చేసి, మళ్ళీ 'ఇన్ స్టాల్' నొక్కండి. కారణం BC Cloud సపోర్ట్ కి తనే వెళ్తుంది.",
    "BC Cloud shows if your GPS, passbook printer and Micro ATM are connected or not.":
        "GPS, పాస్ బుక్ ప్రింటర్, మైక్రో ATM కనెక్ట్ అయ్యాయో లేదో BC Cloud చూపిస్తుంది.",
    "Before installing, BC Cloud checks the internet, C: drive, restart and USB device. If it fails, it tries once more, tells you what to do and tells support why.":
        "ఇన్ స్టాల్ కి ముందు ఇంటర్నెట్, C: డ్రైవ్, రీస్టార్ట్, USB డివైజ్ చెక్ చేస్తుంది. అవ్వకపోతే ఇంకోసారి ప్రయత్నించి, ఏమి చేయాలో మీకు, కారణం సపోర్ట్ కి చెబుతుంది.",
    "Installation completed with errors.": "కొన్ని ఇన్ స్టాల్ అవ్వలేదు.",
    "Installation completed successfully.": "ఇన్ స్టాల్ విజయవంతంగా పూర్తయింది.",
    "Restart required to finish one or more changes.": "పూర్తి కావడానికి PC రీస్టార్ట్ చేయాలి.",
    "{} component(s) installed and verified.": "{} ఇన్ స్టాల్ అయ్యాయి, సరిచూసింది.",
    "Close": "మూసేయి",
    "Skip": "స్కిప్",
    "Restart Windows": "Windows రీస్టార్ట్",
    "Tick the software to install (☐ in the first column). Only items that are not installed or have an update are "
    "installed.": "ఇన్ స్టాల్ చేయాల్సినవి టిక్ చేయండి (మొదటి కాలమ్ లో ☐). ఇన్ స్టాల్ కానివి, అప్ డేట్ ఉన్నవి మాత్రమే "
                  "ఇన్ స్టాల్ అవుతాయి.",
    "Tick the installed software to uninstall (☐ in the first column).":
        "తీసేయాల్సినవి టిక్ చేయండి (మొదటి కాలమ్ లో ☐).",
    "Uninstall these from this PC?": "ఈ PC నుంచి ఇవి తీసేయాలా?",
    "Uninstall {} from this PC?": "ఈ PC నుంచి {} తీసేయాలా?",
    "Not removed:": "ఇవి తీసేయలేకపోయింది:",
    "{} item(s) uninstalled.": "{} తీసేసింది.",
    "{} was uninstalled.": "{} తీసేసింది.",
    "BC Cloud — Installing": "BC Cloud — ఇన్ స్టాల్ అవుతోంది",
    "BC Cloud — Prepare System": "BC Cloud — సిద్ధం చేయడం",
    "BC Cloud — Reinstall": "BC Cloud — మళ్ళీ ఇన్ స్టాల్",
    "Reinstall all": "అన్నీ మళ్ళీ ఇన్ స్టాల్",
    "Mantra RD": "Mantra RD",
    "Not working? Reinstall removes the old software with its folders on C: and installs it fresh.":
        "పని చేయట్లేదా? 'మళ్ళీ ఇన్ స్టాల్' పాత సాఫ్ట్ వేర్ ని C: లో ఉన్న ఫోల్డర్ల తో సహా తీసేసి, కొత్తగా ఇన్ స్టాల్ చేస్తుంది.",
    "These will be removed completely and installed fresh:": "ఇవి పూర్తిగా తీసేసి, కొత్తగా ఇన్ స్టాల్ అవుతాయి:",
    "Their old folders on C: are deleted too. The new files are downloaded first.":
        "C: లో ఉన్న వీటి పాత ఫోల్డర్లు కూడా తీసేస్తుంది. కొత్త ఫైళ్ళు ముందే డౌన్ లోడ్ అవుతాయి.",
    "There is no file to install now, so nothing was removed.": "ఇప్పుడు ఇన్ స్టాల్ చేయడానికి ఫైల్ లేదు, కాబట్టి ఏదీ తీసేయలేదు.",
    "The new file could not be downloaded, so nothing was removed. Check the internet and try again.":
        "కొత్త ఫైల్ డౌన్ లోడ్ అవ్వలేదు, కాబట్టి ఏదీ తీసేయలేదు. ఇంటర్నెట్ చూసి మళ్ళీ ప్రయత్నించండి.",
    "The old one was removed, but the new one did not install. Restart the PC and press Install.":
        "పాతది తీసేసింది, కానీ కొత్తది ఇన్ స్టాల్ అవ్వలేదు. PC రీస్టార్ట్ చేసి 'ఇన్ స్టాల్' నొక్కండి.",
    "Device Tools: Reinstall removes GPS, Morpho, Mantra or PeriServices completely, with the old folders on C:, and installs it fresh.":
        "డివైజ్ టూల్స్: 'మళ్ళీ ఇన్ స్టాల్' నొక్కితే GPS, Morpho, Mantra, PeriServices పాతవి C: లో ఉన్న ఫోల్డర్ల తో సహా పూర్తిగా తీసేసి, కొత్తగా ఇన్ స్టాల్ చేస్తుంది.",
    "BC Cloud — Advanced Repair": "BC Cloud — అడ్వాన్స్ డ్ రిపేర్",
    "BC Cloud — Clear Complete": "BC Cloud — క్లియర్ పూర్తయింది",
    # tools
    "This is an advanced Windows repair action.": "ఇది Windows అడ్వాన్స్ డ్ రిపేర్.",
    "It can remove Morpho configuration data or change the USB device state.":
        "ఇది Morpho సెట్టింగ్స్ తీసేయవచ్చు, లేదా USB డివైజ్ ని మార్చవచ్చు.",
    "Continue only if Morpho L1 RD is being repaired.": "Morpho L1 RD రిపేర్ చేస్తుంటేనే కొనసాగించండి.",
    "Chrome and Edge will be closed, then cookies, cache and Windows TEMP files will be cleared.":
        "Chrome, Edge మూసేసి, కుకీలు, cache, Windows TEMP ఫైళ్ళు క్లియర్ చేస్తుంది.",
    "Cleanup completed.": "క్లీనప్ పూర్తయింది.",
    "✓ Google Chrome cookies & cache": "✓ Google Chrome కుకీలు, cache",
    "✓ Microsoft Edge cookies & cache": "✓ Microsoft Edge కుకీలు, cache",
    "Items removed: {}": "తీసేసినవి: {}",
    "Skipped (in use / protected): {}": "వదిలేసినవి (వాడుకలో ఉన్నాయి): {}",
    "{}: Started": "{}: స్టార్ట్ అయింది",
    "No matching service was found.": "సర్వీస్ కనిపించలేదు.",
    "Morpho RD TCP 11100 firewall rules applied.": "Morpho RD పోర్ట్ 11100 అనుమతించబడింది.",
    "No connected Morpho/IDEMIA device was detected.": "Morpho డివైజ్ కనెక్ట్ అయి కనిపించలేదు.",
    "Re-enable completed. Refresh Morpho RD status to check the device.": "Morpho USB మళ్ళీ ఆన్ అయింది.",
    # SBI Kiosk opens only when its services run (kioskgate.py)
    "Getting this PC ready for SBI Kiosk…": "SBI Kiosk కోసం ఈ PC ని సిద్ధం చేస్తోంది…",
    "SBI Kiosk is not ready to open": "SBI Kiosk ఇప్పుడే ఓపెన్ అవ్వదు",
    "This could not be put right": "ఇది సరి చేయలేకపోయింది",
    "It opens by itself when everything is running.": "అన్నీ స్టార్ట్ అవ్వగానే అదే ఓపెన్ అవుతుంది.",
    "SBI Kiosk needs what is shown below. BC Cloud puts it right first, then opens SBI Kiosk.":
        "SBI Kiosk కి కింద ఉన్నవి కావాలి. BC Cloud ముందు వాటిని సరి చేసి, తర్వాత SBI Kiosk ఓపెన్ చేస్తుంది.",
    "Restart the PC and try again. If it still does not open, tell BC Cloud support what is shown here.":
        "PC రీస్టార్ట్ చేసి మళ్ళీ ప్రయత్నించండి. అయినా ఓపెన్ అవ్వకపోతే, ఇక్కడ ఉన్నది BC Cloud సపోర్ట్ కి చెప్పండి.",
    "Fingerprint RD service": "ఫింగర్ ప్రింట్ RD సర్వీస్",
    "Not running": "ఆగిపోయింది",
    "Not chosen": "ఎంచుకోలేదు",
    "Starting…": "స్టార్ట్ అవుతోంది…",
    "Choose fingerprint device": "ఫింగర్ ప్రింట్ డివైజ్ ఎంచుకోండి",
    "Try again": "మళ్ళీ ప్రయత్నించండి",
    "Install now": "ఇప్పుడే ఇన్ స్టాల్ చేయండి",
    # validity of the Morpho RD service
    "Check validity": "వ్యాలిడిటీ చూడు",
    "Renew": "రెన్యువల్",
    # BC Cloud's own update, clock icon
    "⬆  Updating BC Cloud to {}…": "⬆  BC Cloud {} కి అప్ డేట్ అవుతోంది…",
    "⬆  BC Cloud {} is ready": "⬆  BC Cloud {} సిద్ధంగా ఉంది",
    "Update now": "ఇప్పుడే అప్ డేట్",
    "BC Cloud update": "BC Cloud అప్ డేట్",
    "Version {} is ready": "వెర్షన్ {} సిద్ధంగా ఉంది",
    "Installing in a few seconds… BC Cloud will reopen by itself.":
        "కొన్ని సెకన్లలో ఇన్ స్టాల్ అవుతుంది… BC Cloud మళ్ళీ తనే ఓపెన్ అవుతుంది.",
    "Tap Update now to install.": "'ఇప్పుడే అప్ డేట్' నొక్కండి.",
    "Update did not finish. BC Cloud will try again by itself in a few minutes.":
        "అప్ డేట్ పూర్తి కాలేదు. కొన్ని నిమిషాల్లో BC Cloud తనే మళ్ళీ ప్రయత్నిస్తుంది.",
    "BC Cloud keeps running here and will tell you about updates. Click this icon to open it.":
        "BC Cloud ఇక్కడ నడుస్తూనే ఉంటుంది, అప్ డేట్లు చెబుతుంది. ఓపెన్ చేయడానికి ఈ ఐకాన్ నొక్కండి.",
}


def current() -> str:
    if _now["lang"] is None:
        try:
            v = json.loads(FILE.read_text("utf-8")).get("lang")
        except (OSError, ValueError, AttributeError):
            v = ""
        _now["lang"] = v if v in dict(LANGS) else "en"
    return _now["lang"]


def choose(code: str) -> None:
    _now["lang"] = code if code in dict(LANGS) else "en"
    _cache.clear()
    try:
        up.ROOT.mkdir(parents=True, exist_ok=True)
        FILE.write_text(json.dumps({"lang": _now["lang"]}), encoding="utf-8")
    except OSError as e:
        up.log.warning("language: %s", e)


# the longest fixed text first: "Removing old version {}…" is tried before a shorter pattern that fits as well
_PATTERNS = [(re.compile(re.escape(en).replace(r"\{\}", "(.+?)") + r"\Z"), te) for en, te in
             sorted(((e, t) for e, t in TELUGU.items() if "{}" in e), key=lambda x: -len(x[0].replace("{}", "")))]


def _telugu(text: str) -> str:
    if text in TELUGU:
        return TELUGU[text]
    if "\n" in text:                                     # a dialog of several lines: line by line
        return "\n".join(_telugu(line) if line.strip() else line for line in text.split("\n"))
    for rx, te in _PATTERNS:
        m = rx.match(text)
        if m:
            return te.format(*(", ".join(TELUGU.get(x, x) for x in g.split(", ")) for g in m.groups()))
    return text


def T(text: str) -> str:
    """The text in the chosen language."""
    if current() == "en" or not text:
        return text
    if text not in _cache:
        if len(_cache) > 2000:
            _cache.clear()
        _cache[text] = _telugu(text)
    return _cache[text]
