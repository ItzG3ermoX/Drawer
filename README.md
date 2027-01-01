# Drawer

Parts inventory for your electronics drawers, on your own server, with an Android app.

- Type a part (`BC547C hFE 507 x3 @drawer 2`) and Drawer works out what it is
- Checks a KiCad schematic against your stock and suggests substitutes
- QR labels for boxes and parts, scanned in the app
- Reads chip markings from a photo, keeps datasheets, imports shop orders
- Keeps track of parts still soldered on salvaged boards, and of what to buy

![Parts, a place and an order being checked](docs/screens.png)

## Run it at home

Get the code with `git clone https://github.com/ItzG3ermoX/drawer.git`, or download it as a zip and unpack it.

**Windows:** double-click `start-windows.bat`. Python 3.10 or newer is needed. If Windows
asks about the firewall, allow private networks, or the phone cannot connect.

**Linux without Docker:** `./start-linux.sh`

**Docker, for a server that is always on:**

    cp .env.example .env
    docker compose up -d --build

Then open `http://COMPUTER:8095`. All three keep everything in the `data` folder, so you can
move that folder from one computer to another.

There is no password unless you set `PASSWORD` in `.env`. Set one, and use HTTPS, before you make
Drawer reachable from the internet.

## Android app

On the phone, open `http://COMPUTER:8095/drawer.apk` in the browser and install the file.
Then tap "Find it on this network" or type the address. It is built for Android 5 and newer. To update it, install the new file over the old one. The app shows
the page from your server, so web page changes appear in it without a new APK.

The source is in `android`, and `android/build.sh` builds it. Keep `android/drawer.keystore` and
`android/keystore.pass` private and backed up: Android only accepts an update signed with the same key.
Both are left out of Git on purpose. In a fresh clone the script makes a new key.

## Typing parts

    4k7 x20 @drawer 1
    100nF 50V ceramic x12 @drawer 3
    BC547C hFE 507 x3
    D1458 NPN 20V 500mA            your own limits win over the built-in table

No count means "not counted": the part is treated as in stock. A line like `[Old TV board]`
in a list puts the parts below it on that salvaged board.

## Types

Every part has a type, such as fuse, push button, trimmer or tantalum capacitor. Drawer works it out from the
text or the part number. To change it, tap "Type" while adding, or open the part. The type list is
searchable in English and Czech, and "Find a type" on the Parts page shows only that type.
The list is in `app/catalog.py`.
Radio gear has its own group: SDRs, antennas, amplifiers and filters, with SMA, BNC, N, F, MCX and u.FL under connectors.

## A bag marked with another value

Write the real value first and the marked one in brackets: `680k (670k) x27 @resistor box`. Drawer matches
projects with 680k and shows both, so you know which compartment to open. It is counted apart from other 680k.

## Reading a marking from a photo

Tap the camera, drag a box tightly around the text, then tap "Read marking". Hold the phone so the light
comes from the side: etched print shows up much better. The reading runs on your own computer.

## Places and labels

Give each box or drawer a page under Places and print its label. The code holds only the box or part
(for example `DRAWER:BOX:7:drawer 3`), never the server's address, so labels keep working when the address
changes. Scan them inside Drawer, with the code button next to the search box.

- "Add to print sheet" collects labels on one A4. The printer button at the top shows how many are waiting.
  The sheet is kept on the server, so you can add labels on the phone and print them from a computer.
  "My own size" takes any width and height in millimetres, for example to fit the label field of a box.
  Tap one label on the sheet to change only its size. Equal sizes are printed together, so they are easy to cut.
- For a box with several parts, open one of them, tap "QR code", then "+ Add" and tick the others. The label
  is for the box, so what is in it can change without a new print.
- In a place, "Scan a part into it" puts the scanned part there.
- While editing a part, "Scan" next to Place fills in the scanned place.
- The Android app version 2 scans live. In a browser on plain http, and in version 1, it takes a photo instead,
  because browsers only allow the live camera over https.

## Datasheets

Open a part. "Find it" tries the makers' own sites and saves the PDF on this server, in `data/datasheets`.
If it finds nothing, search the web and paste the link of the PDF, or upload it. BC547B and BC547C share one.

## Shop orders

Parts page, "Add from a shop order": choose the PDF invoice, or paste the item list from the email or cart,
then check it and add it. The invoice is read and not saved.

## KiCad

Choose the `.kicad_sch` file. If the project has sub-sheets, choose all of them together.
A BOM exported as `.csv` also works. Parts marked "do not populate" or "exclude from BOM" are ignored.

## Substitutes

- Resistors and coils within 10 %, or two resistors in series or parallel within 5 %.
- Capacitors within 20 %, two together within 5 %, or up to about twice the value from 1 uF up.
  Too low a voltage rating is refused when both ratings are known.
- Transistors of the same type with similar limits, using your measured hFE and noting other leg orders.
- Diodes and a few interchangeable chips.

These are suggestions from typical datasheet values in `app/engine.py`. Check the datasheet for
anything that carries mains, high current or radio frequencies.

## Backup

Everything is in the `data` folder (database and photos). The Parts page can also download the
database, without photos.

## Update and tests

    docker compose up -d --build
    pip install -r requirements.txt pytest && python -m pytest tests

## License

MIT, see [LICENSE](LICENSE). The fonts and the two QR code libraries keep their own licences, listed in
[THIRD-PARTY.txt](THIRD-PARTY.txt).
