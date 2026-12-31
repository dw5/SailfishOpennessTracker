#!/usr/bin/env python3
"""Builds components.json, and index.html from page.html: how open Sailfish OS is, component by component.

  build.py PACKAGES.tsv REPOS.json     (package list: name, version, size, licence, URL; made with
      rpm -qa --qf '%{NAME}\t%{VERSION}-%{RELEASE}\t%{SIZE}\t%{LICENSE}\t%{URL}\n' on a phone.
      REPOS.json: {name: [[url, created, pushed, ...]]} from GitHub's sailfishos organisations.)

sources.json: the public source of each open package. For Jolla's repositories that comes from the
build files, which name the packages they make. Otherwise it's the link in the package itself.

A component's openness is the share of its real packages under an open licence. A package
labelled as both proprietary and BSD counts as half. Translation packs,
empty packages and package groups ("patterns") don't count. `importance` and `swap` are opinions.
"""
import csv, json, re, sys

D = "https://docs.sailfishos.org/Reference/"
A = D + "Core_Areas_and_APIs/"
H = "https://docs.sailfishos.org/Support/Help_Articles/"
# Third-party apps from the phone the list came from. Not part of Sailfish OS.
SKIP = r"harbour-|sailfishos-chum|angelfish|kf6|qt6-|qcoro|futuresql|qt-runner|gpg-pubkey"
IGNORE = r"translations|^patterns-|^feature-"
# id, name, layer, what it does, importance 1-5, swap (easy/medium/hard), what could replace it, repos, docs, packages
C = [
 ("silica", "Silica UI toolkit", "UI", "The buttons, pages, pulley menus and gestures that nearly every Sailfish app is made of.", 5, "hard", "[Kremnium](https://github.com/nemomobile-ux/kremnium) rebuilds it for Qt 6. By [its own count](https://github.com/nemomobile-ux/kremnium/blob/HEAD/docs/compatibility.md), 74 of 86 UI types load, but much of their behaviour is still missing (December 2026). [Keel](https://github.com/patrickjquinn/Marathon-Shell/tree/HEAD/keel-silica) also brings it to Qt 6, using the parts Jolla put under BSD, and Marathon OS runs on it. [Onyx](https://codeberg.org/decon/onyx) is another attempt", [], A+"Silica_Component_API/", r"sailfishsilica|sailfish-silica-background"),
 ("home", "Home screen and app grid", "UI", "What you see after unlocking: home, Events, the top menu, app covers and the lock screen. The one open package only adds Nextcloud to Events.", 5, "hard", "Nemo Mobile's Glacier home, or [Marathon OS](https://github.com/patrickjquinn/Marathon-Shell), each with a different look", [], A+"Apps_and_MW/Lipstick/", r"lipstick-jolla-home|sailfish-homescreen|eventsview-extensions|ambienced|sailfish-wayland-libs"),
 ("lipstick", "Lipstick compositor", "UI", "Draws the windows and handles notifications, under the home screen.", 5, "", "", ["lipstick"], A+"Apps_and_MW/Lipstick/", r"lipstick-qt5"),
 ("settings", "Settings app", "UI", "The settings pages for the system, accounts and network. The plug-in that reads and changes system settings is open, and new experimental pages are made in the open, in Settings Labs.", 4, "medium", "New pages over the open system interfaces", ["sailfish-settings-labs"], None, r"jolla-settings|libjollasettings|sailfish-settings|jolla-common-conf"),
 ("wizard", "Start-up wizard and tutorial", "UI", "The first setup of a new phone, and the lesson on gestures.", 3, "medium", "New screens over the open system interfaces", [], None, r"jolla-startupwizard|sailfish-tutorial"),
 ("components", "Shared app parts", "UI", "File and contact pickers, time zone and phone widgets that several apps share.", 4, "medium", "Can be rewritten one by one", [], None, r"sailfish-components-(contacts|pickers|bluetooth|telephony|timezone|calendar|media|store|textlinking)"),
 ("keyboard", "On-screen keyboard", "UI", "Jolla's keyboard and its layouts. The packages are partly BSD and partly proprietary, with no public repository. The engine below it, Maliit, is open.", 5, "medium", "Maliit's own keyboard could be adapted", [], None, r"jolla-keyboard(?!-(hwr|settings-xt9))"),
 ("prediction", "Word prediction and handwriting", "UI", "Suggestions while typing (Nuance XT9) and handwriting input.", 2, "medium", "Presage and Hunspell for suggestions. Whisper lets you speak instead of type. Handwriting would need something else", [], None, r"jolla-xt9|jolla-handwriting|jolla-keyboard-(hwr|settings-xt9)"),
 ("themes", "Icons, sounds and ambiences", "UI", "Jolla's icons, ringtones and wallpapers, and the default settings for some apps.", 4, "easy", "Any free icon, sound and wallpaper set, and a few new settings files", [], None, r"sailfish-content|jolla-ambient|sailfish-preload"),
 ("fonts", "Fonts", "UI", "The Sail Sans Pro font and others that come with it.", 4, "", "", ["sailfish-fonts"], None, r"sailfish-fonts|fontpackages"),

 ("phone", "Phone app", "Apps", "The dialer and call screens. The call service behind it is open.", 5, "medium", "A new dialer over the open voicecall service", [], A+"Apps_and_MW/Telephony/", r"voicecall-ui"),
 ("messages", "Messages app", "Apps", "SMS, MMS and chat.", 4, "medium", "A new app over the open Telepathy services", [], A+"Apps_and_MW/Messaging/", r"jolla-messages"),
 ("people", "People app", "Apps", "The address book. Its database is open.", 4, "medium", "A new app over the open contacts database", [], A+"Apps_and_MW/Contacts/", r"jolla-contacts"),
 ("email", "Email app", "Apps", "The mail screens. The mail engine is open.", 3, "easy", "[Posthoorn](https://github.com/readefries/sfos-posthoorn), an open mail app that uses the same accounts", [], A+"Apps_and_MW/Email/", r"jolla-email"),
 ("calendar", "Calendar app", "Apps", "The calendar screens. The storage is open.", 3, "medium", "A new app over the open calendar storage", [], A+"Apps_and_MW/Calendar/", r"jolla-calendar"),
 ("clock", "Clock and alarms", "Apps", "Alarms, timers and the alarm screen.", 4, "medium", "A new app over the open alarm service", [], A+"Apps_and_MW/Alarms/", r"jolla-clock|jolla-alarm"),
 ("media", "Media player", "Apps", "Plays music.", 2, "easy", "Several open players exist", [], A+"Multimedia/", r"jolla-mediaplayer|libjollamediaplayer"),
 ("calculator", "Calculator and voice recorder", "Apps", "Two small tools.", 1, "easy", "Many open ones", [], None, r"jolla-calculator|sailfish-audiorecorder"),
 ("camera", "Camera app", "Apps", "Photos and video. Public since October 2025.", 4, "", "", ["jolla-camera"], None, r"jolla-camera"),
 ("gallery", "Gallery app", "Apps", "Shows photos and video. Public since December 2025; the ambience maker and the Dropbox and OneDrive add-ons are still closed.", 3, "easy", "The closed add-ons are optional", ["jolla-gallery"], None, r"jolla-gallery|sailfish-components-gallery"),
 ("notes", "Notes app", "Apps", "Short text notes. Public since September 2025.", 2, "", "", ["jolla-notes"], None, r"jolla-notes"),
 ("weather", "Weather app", "Apps", "The forecast. Briefly public in October 2023, and again since September 2025.", 1, "", "", ["sailfish-weather"], None, r"sailfish-weather|sailfish-components-weather"),
 ("office", "Documents app", "Apps", "Opens PDF and office files.", 2, "", "", ["sailfish-office"], None, r"sailfish-office|calligra|poppler|libkf5archive"),
 ("browser", "Browser", "Apps", "Sailfish's own browser. It uses Gecko, the engine from Firefox.", 4, "", "", ["sailfish-browser"], A+"Browser/", r"sailfish-browser|xulrunner|qtmozembed|embedlite|sailfish-components-webview|mapplauncherd-booster-browser|^nspr|^nss"),
 ("tools", "Files, terminal and utilities", "Apps", "The terminal, system tools, QR code reading and the file manager. The file manager has no icon of its own: it's inside Settings, under Storage.", 2, "easy", "Only the archive helper is closed", ["sailfish-utilities"], None, r"fingerterm|sailfish-utilities|sailfish-archive|nemo-qml-plugin-filemanager|sailfish-components-filemanager|qr-filter|zxing"),

 ("privacy", "Privacy switch", "Services", "Decides what the Jolla Phone's privacy switch turns off.", 3, "medium", "A new one over the open system services", [], None, r"sailfish-privacyswitch"),
 ("devmode", "Developer mode and SSH", "Services", "Turns on the terminal, full (root) access and remote login. Jolla's switches for it are closed; the SSH programs are the usual open ones.", 2, "medium", "A new switch over the open tools", ["openssh"], H+"Enabling_Developer_Mode/", r"jolla-developer-mode|jolla-settings-system-developermode|^openssh"),
 ("users", "Several users and access rights", "Services", "Lets people share a phone with separate accounts, and controls which user may do what.", 2, "", "", ["user-managerd"], H+"Shared_Device_Multiple_Users/", r"user-managerd|sailfish-access-control|^libuser$"),
 ("store", "Jolla Store", "Services", "Jolla's app store and its preinstalled files.", 3, "easy", "Storeman and Chum are open app stores with their own apps. They don't include Jolla Store's catalogue", [], H+"Jolla_Store/", r"store-client|sailfish-installationhandler"),
 ("update", "System updates", "Services", "Offers and installs new versions of the system.", 4, "medium", "The open command line tools under it can update too", [], H+"Managing_Sailfish_OS/Updating_Sailfish_OS/", r"os-update-service|sailfish-upgrade|ssu-vendor"),
 ("lock", "Device lock and fingerprint", "Services", "Checks the security code and fingerprint, and locks the phone.", 4, "medium", "[Community versions](https://github.com/sailfishos-open) exist, but need work for each phone", ["nemo-qml-plugin-devicelock"], H+"Device_Lock_and_Security_Code/", r"sailfish-devicelock|sailfish-fpd|nemo-qml-plugin-devicelock"),
 ("encryption", "Storage encryption", "Services", "Protects your files if the phone is stolen. The encryption itself is the open Linux standard, LUKS. Jolla's setup and unlock screens around it are closed; they were public under BSD in October 2023, then hidden.", 4, "medium", "[Community versions](https://github.com/sailfishos-open) exist, but need work for each phone", ["cryptsetup"], H+"Encryption_of_User_Data/", r"sailfish-device-encryption|cryptsetup|libblockdev-crypto"),
 ("policy", "Device policy (MDM)", "Services", "Lets companies restrict a phone. It was public under BSD in October 2023, then hidden. Some settings also depend on it.", 1, "medium", "A new one could be written; most people never need it", [], None, r"sailfish-policy"),
 ("vault", "Backup app", "Services", "The screens for backup and restore. The engine, vault, is open.", 3, "medium", "A new front for the open engine", ["vault"], None, r"jolla-vault|^vault$"),
 ("aml", "Emergency call location", "Services", "Sends your location to the emergency services during an emergency call, where that's supported (AML).", 3, "medium", "A new one over the open phone and location services", [], None, r"sailfish-aml"),
 ("exchange", "Microsoft Exchange", "Services", "Mail, calendar and contacts from Exchange (ActiveSync).", 1, "hard", "No open replacement that's ready for Sailfish. [Evolution's add-on](https://github.com/GNOME/evolution-activesync) speaks the same protocol, but would have to be adapted. IMAP, CalDAV and CardDAV do the job if the server offers them", [], H+"Accounts_Setup/Setup_Exchange_Account/", r"sailfish-eas|sailfisheas|qmf-eas"),
 ("accounts", "Accounts and sync", "Services", "Signing in to online services, and syncing calendars and contacts.", 3, "medium", "The closed parts are mostly sign-in screens", ["buteo-syncfw"], A+"Apps_and_MW/Accounts_and_SSO/", r"accounts|signon|jollasignon|buteo-sync|socialcache|sailfish-account|jolla-signon|libsailfishkeyprovider"),
 ("sharing", "Sharing between apps", "Services", "The Share menu and where it can send things. The engine is open, but Jolla's add-ons for Bluetooth, email and messages come from a separate closed project.", 2, "easy", "Small add-ons", ["transfer-engine"], None, r"transferengine|sailfishshare|sailfish-nfcshare|contentaction"),
 ("android", "Android app support", "Services", "Runs Android apps (AppSupport, with microG in place of Google services). Android and microG have a lot of open code, but nearly all the packages they come in are labelled proprietary, and this page goes by the label.", 4, "hard", "Waydroid is open, but people [report that it doesn't work](https://forum.sailfishos.org/t/waydroid-on-new-jolla-phone-2026/35883) on this phone yet", [], D+"Android_Compatibility/", r"appsupport|alien|apkd|libqapk|^lxc"),
 ("secrets", "Password and key storage", "Services", "Keeps passwords and keys for apps.", 4, "", "", ["sailfish-secrets"], A+"Apps_and_MW/Secrets_and_Crypto/", r"sailfishsecrets|sailfishcrypto|sqlcipher|libtls-padding"),
 ("sandbox", "App sandbox", "Services", "Limits what sandboxed apps may use.", 4, "", "", ["sailjail", "sailjail-permissions"], D+"Security/", r"sailjail|firejail|xdg-dbus-proxy"),
 ("packages", "Package management", "Services", "Installs and updates packages.", 4, "", "", ["ssu"], D+"Software_Packaging/", r"^ssu|PackageKit|zypp|libsolv|^rpm$|deltarpm"),

 ("indexing", "File and media indexing", "Middleware", "Finds photos, music and documents so that apps can list them (Tracker).", 3, "", "", ["tinysparql"], None, r"tinysparql|localsearch|libmediaart|totem-pl|exempi|libexif|libiptc|qt5sparql|qtdocgallery|grilo-plugin-tracker"),
 ("qt", "Qt 5.6 with Jolla's changes", "Middleware", "The framework behind the UI and most native apps.", 5, "", "", ["qtbase", "qtwayland"], D+"Qt/", r"^qt5-|qtscenegraph|qtchooser|quazip|libsailfishapp|mapplauncherd|mlite|amber|qtsparql|libqt5sparql"),
 ("telephony", "Calls, SMS and mobile data", "Middleware", "Talks to the modem and handles calls, SMS, MMS, SIM menus and Jabber (XMPP) chat, and holds the list of emergency alert channels. One add-on for MediaTek modems is closed.", 5, "hard", "Only the MediaTek add-on, which other phones don't need", ["ofono", "voicecall"], A+"Networking/Cellular_Telephony_Architecture/", r"ofono|voicecall|telepathy|commhistory|mms-|cell-broadcast|mobile-broadband|provisioning|simkit|libwsp|farstream|libnice"),
 ("network", "Wi-Fi, VPN and Bluetooth", "Middleware", "Connections of every kind.", 5, "easy", "Only small helper packages are closed", ["connman", "bluez5"], A+"Networking/", r"connman|connection|wpa_|bluez|bluebinder|obex|openvpn|openconnect|openfortivpn|vpnc|ppp|pptp|xl2tpd|iw$|crda|wireless-regdb|iptables|iproute|dummy_netd|nemo-qml-plugin-connectivity|tayga|gsupplicant|pacrunner"),
 ("data", "Contacts, calendar and mail engines", "Middleware", "The storage and services under the personal apps, including alarms and time.", 4, "", "", ["nemo-qml-plugin-contacts", "mkcal"], A+"Apps_and_MW/", r"nemo-qml-plugin-(contacts|calendar|email|messages|alarms|notifications)|contactsd|mkcal|calendarcore|qmf|qtcontacts|^timed|tzdata-timed|libphonenumber|libical"),
 ("audio", "Sound, video and camera engine", "Middleware", "Plays and records, through the Android drivers. Also vibration, sound profiles and deciding which app may use the speaker or the volume keys.", 4, "easy", "Only a small settings package is closed", ["gst-droid", "droidmedia"], A+"Multimedia/", r"gstreamer|pulseaudio|droidmedia|gecko-camera|ffmpeg|ohm|ngf|profiled|alsa|grilo|libresource|nemo-qml-plugin-policy|policy-settings|audiosystem|nemo-gstreamer|nemo-qtmultimedia|libcanberra|prolog|libtrace|libdres|libquill"),
 ("location", "Location", "Middleware", "Finds where you are, from GPS and nearby phone masts and Wi-Fi.", 3, "", "", ["geoclue"], A+"Apps_and_MW/Positioning/", r"geoclue"),
 ("sensors", "NFC and sensors", "Middleware", "NFC, and the rotation, light and distance sensors.", 4, "", "", ["sensorfw", "nfcd"], None, r"nfc|libncicore|libnciplugin|sensor"),
 ("toh", "The Other Half", "Middleware", "Recognises the smart back covers of the Jolla Phone (2026) and starts what belongs to them.", 2, "", "", ["symbiosis"], "https://docs.sailfishos.org/Develop/Hardware/JP2601-TOH/", r"symbiosis|jolla-toh"),
 ("boot", "Start-up, charging and recovery screens", "Middleware", "What the phone shows before Sailfish itself is running.", 3, "easy", "Only the charging screen is closed", ["yamui"], None, r"yamui|sailfish-minui|jolla-actdead"),
 ("system", "Phone system services", "Middleware", "Screen, buttons, battery, USB and file transfer, thumbnails, languages and system settings.", 5, "easy", "Only small settings files are closed", ["mce", "nemo-qml-plugin-systemsettings"], None, r"^mce|libmce|dsme|usb-moded|nemo-qml|libkeepalive|libiphb|sailfish-setup|sailfish-version|sailfish-locale|systemd-config-sailfish|jolla-sessions|mtp|thumbnaild|libiodata|libdbus|libglibutil|libshadow|libmlocale|oneshot|basesystem|nemo-password-manager"),
 ("maliit", "Keyboard engine (Maliit)", "Middleware", "Connects the on-screen keyboard to the apps.", 5, "", "", ["maliit-framework"], None, r"maliit"),

 ("hybris", "Android driver bridge", "Hardware", "Lets Linux use the phone's Android drivers.", 5, "", "", ["libhybris", "libgbinder"], D+"Architecture/", r"hybris|gbinder|binder-utils|hwcomposer"),
 ("kernel", "Kernel and phone setup", "Hardware", "The Linux kernel and the settings for this phone model. The kernel is GPL, but its source for the 2026 Jolla Phone wasn't on Jolla's GitHub when checked. Jolla offers it on written request.", 5, "", "", ["droid-hal-device"], D+"Architecture/", r"droid-hal(?!.*vbmeta)|droid-config"),
 ("drivers", "Phone maker's drivers", "Hardware", "Files from the chip and phone makers. The package says it's open, but most of the drivers inside are not. That's normal for hardware made for Android: most Android custom ROMs depend on such drivers too, and so do Droidian and UBports' Ubuntu Touch on most phones.", 5, "hard", "Only on phones with open drivers, such as the PinePhone, and even those need some closed firmware", [], None, r"droid-system|vbmeta|platform-images"),
 ("factory", "Factory test app", "Hardware", "Tests the screen, sensors and other hardware.", 1, "medium", "A new one over the open system services. The phone works without it", [], H+"Test_Tool_CSD/", r"^csd"),

 ("base", "Linux base system", "Base", "Everything else, mostly the same system libraries and tools as on other Linux systems: systemd, Wayland, disk tools, graphics and file format libraries.", 5, "", "", ["systemd", "glibc"], D+"Architecture/", r"."),
]
FORCE = {"drivers": 0.0}  # The licence label is about the packaging, not the driver files.


# What small closed packages do, where the name doesn't say it.
DEAD = "Labelled BSD, but its GitHub link gives a 404. There's [a copy from 2023](https://github.com/icefishos/%s)."
NOTES = {
    "sailfishsilica-qt5": "Partly open in practice. Its licence file says the QML code is BSD and the rest is proprietary: 131 of its 168 QML files carry the BSD text. The compiled core is closed, and Jolla labels the whole package Proprietary, so it counts as closed here.",
    "ngfd-settings-sailfish": "Settings for ngfd, the open service that plays sounds and vibrates for calls, messages and alarms. They set what each event sounds and feels like. The ngfd project has open example settings.",
    "ofono-vendor-mtk-radio-plugin": "Lets the open phone service, oFono, use MediaTek modems.",
    "connman-configs-sailfish": "Settings for ConnMan, the open network service.",
    "obexd-contentfilter-helper": "A tiny script (329 bytes) for files received over Bluetooth.",
    "mtp-vendor-configuration-sailfish": "Settings for copying files to a computer over USB.",
    "systemd-config-sailfish": "Settings for systemd, the open program that starts everything.",
    "jolla-actdead-charging": "The charging animation while the phone is off.",
    "transferengine-plugin-bluetooth": "Sends files over Bluetooth.",
    "libqapk": "Labelled open (Apache), but its link goes to a page on Jolla's Bitbucket that gives a 404.",
    "jolla-settings-accounts-extensions-webcal": "Labelled BSD, but names no source page. It has the same version number as Jolla's closed account settings. The part that syncs these calendars [is public](https://github.com/sailfishos/buteo-sync-plugin-webcal).",
    "jolla-settings-transferui-qt5": DEAD % "declarative-transferengine",
    "declarative-transferengine-qt5": DEAD % "declarative-transferengine",
    "sailfishshare-components": DEAD % "declarative-transferengine",
    "sailfish-components-filemanager": DEAD % "sailfish-components-filemanager",
    "sailfish-minui-resources-z1.5": DEAD % "sailfish-minui",
    "jolla-signon-ui": "Labelled BSD, but names no source page.",
    "jolla-sessions-qt5": "Labelled BSD, but names no source page.",
    "simkit": "Labelled open (Apache), but names no source page.",
    "droid-system-jp2601": "The phone's Android system files. The open licence covers the scripts that pack them.",
    "droid-system-jp2601-system_ext": "More Android system files, with additions from the makers.",
    "droid-system-jp2601-vendor": "The drivers from the chip and phone makers. Most are closed.",
    "transferengine-plugins": "More places to send files to, such as email, messages and online services.",
}
KNOWN = r"GPL|BSD|MIT|ASL|Apache|MPL|zlib|ISC|Public Domain|OpenSSL|OFL|AFL|IJG|libtiff|Boost|FTL|CC0"


def openness(name, licence):
    if "ropriet" in licence:
        return .5 if "BSD" in licence else 0
    assert re.search(KNOWN, licence), f"check this licence by hand: {name}: {licence}"
    return 1


def main(tsv, repofile):
    repos = json.load(open(repofile))
    sources = json.load(open("sources.json"))
    rows = [r for r in csv.reader(open(tsv), delimiter="\t") if not re.match(SKIP, r[0])
            and not r[1].endswith(".bso") and "next153" not in r[0]]  # not the regular system
    parts = {c[0]: [] for c in C}
    for name, version, size, licence, url in rows:
        cid = next(c[0] for c in C if re.search(c[9], name))
        parts[cid].append(dict(name=name, licence=licence, size=int(size),
                               open=openness(name, licence),
                               counts=not re.search(IGNORE, name) and int(size) > 0,
                               url=url if url.startswith("http") and "unknown" not in url and "bitbucket.org/jolla" not in url else None))
    out = []
    for cid, name, layer, what, imp, swap, how, rs, docs, _ in C:
        real = [p for p in parts[cid] if p["counts"]]
        assert real, cid
        links = []
        for r in rs:
            assert r in repos, f"no repository called {r}"
            best = sorted(repos[r], key=lambda x: ("/sailfishos/" not in x[0], "/mer-hybris/" not in x[0]))[0]
            links.append(dict(name=r, url=best[0], updated=best[2]))
        share = FORCE.get(cid, sum(p["open"] for p in real) / len(real))
        out.append(dict(id=cid, name=name, layer=layer, what=what, importance=imp, open=round(100 * share), share=round(share, 6),
                        packages=len(real), closed=sorted(p["name"] for p in real if not p["open"]), mixed=sorted(p["name"] for p in real if p["open"] == .5),
                        opened=sorted(p["name"] for p in real if p["open"] == 1), notes={p["name"]: NOTES[p["name"]] for p in real if p["name"] in NOTES}, sources={p["name"]: sources[p["name"]] for p in real if p["name"] in sources}, forced=cid in FORCE, swap=swap or None, replacement=how or None, repos=links, docs=docs))
    every = [p for ps in parts.values() for p in ps if p["counts"]]
    s = lambda cs, w: round(sum(100 * c["share"] * w(c) for c in cs) / sum(w(c) for c in cs))
    sail = [c for c in out if c["layer"] in ("UI", "Apps", "Services")]
    assert not set(NOTES) - {p["name"] for p in every}
    ids = re.findall(r'id="([\w-]+)"', open("page.html").read())
    assert not set(ids) & set(parts), "a part and the page use the same id"
    data = dict(system="Sailfish OS", version="5.2.0.22", device="Jolla Phone (2026)", checked="2026-12-31",
                scores=dict(weighted=s(out, lambda c: c["importance"]), visible=s(sail, lambda c: c["importance"]),
                            packages=round(100 * sum(p["open"] for p in every) / len(every))),
                counts=dict(packages=len(every), closed=sum(not p["open"] for p in every), mixed=sum(p["open"] == .5 for p in every)), components=out)
    licences = {p["name"]: p["licence"] for p in sorted(every, key=lambda p: p["name"])}
    json.dump(dict(data, licences=licences), open("components.json", "w"), indent=1, ensure_ascii=False)
    page = open("page.html").read()
    assert page.count("/*DATA*/") == 1
    open("index.html", "w").write(page.replace("/*DATA*/", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")))
    print(data["scores"], data["counts"], len(out))
    for c in out:
        print(f'{c["open"]:4} {c["importance"]} {c["packages"]:4} {c["layer"]:10} {c["name"]:38} {" ".join(c["closed"])[:110]}')
    print("BASE:", " ".join(p["name"] for p in parts["base"] if p["counts"]))


main(*sys.argv[1:])
