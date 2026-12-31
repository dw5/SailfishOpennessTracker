#!/usr/bin/env python3
"""Builds components.json, and index.html from page.html: how open Sailfish OS is, component by component.

  build.py PACKAGES.tsv REPOS.json     (package list: name, version, size, licence, URL; made with
      rpm -qa --qf '%{NAME}\t%{VERSION}-%{RELEASE}\t%{SIZE}\t%{LICENSE}\t%{URL}\n' on a phone.
      REPOS.json: {name: [[url, created, pushed, ...]]} from GitHub's sailfishos organisations.)

A component's openness is the share of its real packages under an open licence. Translation packs,
empty packages and package groups ("patterns") don't count. `importance` and `swap` are opinions.
"""
import csv, json, re, sys

D = "https://docs.sailfishos.org/Reference/"
A = D + "Core_Areas_and_APIs/"
# Third-party apps from the phone the list came from. Not part of Sailfish OS.
SKIP = r"harbour-|sailfishos-chum|angelfish|kf6|qt6-|qcoro|futuresql|qt-runner|nemo-password-manager|gpg-pubkey"
IGNORE = r"translations|^patterns-|^feature-"
# id, name, layer, what it does, importance 1-5, swap (easy/medium/hard), what could replace it, repos, docs, packages
C = [
 ("silica", "Silica UI toolkit", "UI", "The buttons, pages, pulley menus and gestures that nearly every Sailfish app is made of.", 5, "hard", "Onyx, Kremnium and other rewrites have started, none complete", [], A+"Silica_Component_API/", r"sailfishsilica|sailfish-silica-background"),
 ("home", "Home screen and app grid", "UI", "What you see after unlocking: home, Events, the top menu, app covers and the lock screen.", 5, "hard", "Nemo Mobile's Glacier home, with a different look", [], A+"Apps_and_MW/Lipstick/", r"lipstick-jolla-home|sailfish-homescreen|eventsview-extensions$|ambienced|sailfish-wayland-libs"),
 ("lipstick", "Lipstick compositor", "UI", "Draws the windows and handles notifications, under the home screen.", 5, "", "", ["lipstick"], A+"Apps_and_MW/Lipstick/", r"lipstick-qt5"),
 ("settings", "Settings app", "UI", "The settings pages for the system, accounts and network.", 4, "medium", "New pages over the open system interfaces", [], None, r"jolla-settings(?!-accounts-extensions-webcal|-transferui)|libjollasettings|sailfish-settings|jolla-startupwizard|jolla-common-conf|jolla-developer-mode|sailfish-privacyswitch|sailfish-tutorial"),
 ("components", "Shared app parts", "UI", "File and contact pickers, time zone and phone widgets that several apps share.", 4, "medium", "Can be rewritten one by one", [], None, r"sailfish-components-(contacts|pickers|bluetooth|telephony|timezone|calendar|media|store|textlinking)"),
 ("keyboard", "On-screen keyboard", "UI", "Jolla's keyboard and its layouts. The engine below it, Maliit, is open.", 4, "easy", "Maliit's own keyboard, or community layouts", [], None, r"jolla-keyboard(?!-(hwr|settings-xt9))"),
 ("prediction", "Word prediction and handwriting", "UI", "Suggestions while typing (Nuance XT9) and handwriting input.", 2, "easy", "Presage and Hunspell; Whisper for speech", [], None, r"jolla-xt9|jolla-handwriting|jolla-keyboard-(hwr|settings-xt9)"),
 ("themes", "Icons, sounds and ambiences", "UI", "Jolla's icons, ringtones and wallpapers.", 2, "easy", "Any free icon, sound and wallpaper set", [], None, r"sailfish-content|jolla-ambient|sailfish-preload"),
 ("fonts", "Fonts", "UI", "Sail Sans and the other system fonts.", 2, "", "", ["sailfish-fonts"], None, r"sailfish-fonts|fontpackages"),

 ("phone", "Phone app", "Apps", "The dialer and call screens. The call service behind it is open.", 4, "medium", "A new dialer over the open voicecall service", [], A+"Apps_and_MW/Telephony/", r"voicecall-ui|obexd-calldata"),
 ("messages", "Messages app", "Apps", "SMS, MMS and chat.", 4, "medium", "A new app over the open Telepathy services", [], A+"Apps_and_MW/Messaging/", r"jolla-messages"),
 ("people", "People app", "Apps", "The address book. Its database is open.", 4, "medium", "A new app over the open contacts database", [], A+"Apps_and_MW/Contacts/", r"jolla-contacts"),
 ("email", "Email app", "Apps", "The mail screens. The mail engine is open.", 3, "easy", "Another Linux mail app", [], A+"Apps_and_MW/Email/", r"jolla-email"),
 ("calendar", "Calendar app", "Apps", "The calendar screens. The storage is open.", 3, "easy", "A new app over the open calendar storage", [], A+"Apps_and_MW/Calendar/", r"jolla-calendar"),
 ("clock", "Clock and alarms", "Apps", "Alarms, timers and the alarm screen.", 3, "easy", "A new app over the open alarm service", [], A+"Apps_and_MW/Alarms/", r"jolla-clock|jolla-alarm"),
 ("media", "Media player", "Apps", "Plays music.", 2, "easy", "Several open players exist", [], A+"Multimedia/", r"jolla-mediaplayer|libjollamediaplayer"),
 ("calculator", "Calculator and voice recorder", "Apps", "Two small tools.", 1, "easy", "Many open ones", [], None, r"jolla-calculator|sailfish-audiorecorder"),
 ("camera", "Camera app", "Apps", "Photos and video. Public since October 2025.", 4, "", "", ["jolla-camera"], None, r"jolla-camera"),
 ("gallery", "Gallery app", "Apps", "Shows photos and video. Public since December 2025; the Dropbox and OneDrive add-ons are still closed.", 3, "easy", "The closed add-ons are optional", ["jolla-gallery"], None, r"jolla-gallery|sailfish-components-gallery"),
 ("notes", "Notes app", "Apps", "Short text notes. Public since September 2025.", 2, "", "", ["jolla-notes"], None, r"jolla-notes"),
 ("weather", "Weather app", "Apps", "The forecast. Public since September 2025.", 1, "", "", ["sailfish-weather"], None, r"sailfish-weather|sailfish-components-weather"),
 ("office", "Documents app", "Apps", "Opens PDF and office files.", 2, "", "", ["sailfish-office"], None, r"sailfish-office|calligra|poppler|libkf5archive"),
 ("browser", "Browser", "Apps", "The web browser and its engine, based on Firefox.", 4, "", "", ["sailfish-browser"], A+"Browser/", r"sailfish-browser|xulrunner|qtmozembed|embedlite|sailfish-components-webview|mapplauncherd-booster-browser|nspr|nss"),
 ("tools", "Files, terminal and utilities", "Apps", "File manager parts, the terminal and system tools.", 2, "easy", "Only the archive helper is closed", ["sailfish-utilities"], None, r"fingerterm|sailfish-utilities|sailfish-archive|nemo-qml-plugin-filemanager|sailfish-components-filemanager|qr-filter|zxing"),

 ("store", "Jolla Store", "Services", "Jolla's app store and its preinstalled files.", 2, "easy", "Storeman and Chum already do this", [], None, r"store-client|sailfish-installationhandler"),
 ("update", "System updates", "Services", "Offers and installs new versions of the system.", 4, "medium", "The open command line tools under it can update too", [], None, r"os-update-service|sailfish-upgrade|ssu-vendor"),
 ("encryption", "Encryption and device lock", "Services", "Unlocks the encrypted storage, and checks PIN and fingerprint.", 4, "medium", "Standard LUKS tools; security code needs care", [], D+"Security/", r"sailfish-device-encryption|sailfish-devicelock|sailfish-fpd"),
 ("policy", "Device policy (MDM)", "Services", "Lets companies restrict a phone. Some settings also depend on it.", 2, "medium", "", [], None, r"sailfish-policy"),
 ("vault", "Backup app", "Services", "The screens for backup and restore. The engine, vault, is open.", 2, "easy", "A new front for the open engine", ["vault"], None, r"jolla-vault|^vault$"),
 ("exchange", "Microsoft Exchange", "Services", "Mail, calendar and contacts from Exchange (ActiveSync).", 1, "medium", "CalDAV, CardDAV and IMAP cover most people", [], None, r"sailfish-eas|sailfisheas|qmf-eas"),
 ("accounts", "Accounts and sync", "Services", "Signing in to online services, and syncing calendars and contacts.", 3, "medium", "The closed parts are mostly sign-in screens", ["buteo-syncfw"], A+"Apps_and_MW/Accounts_and_SSO/", r"accounts|signon|jollasignon|buteo-sync|socialcache|sailfish-account|jolla-signon|libsailfishkeyprovider"),
 ("sharing", "Sharing between apps", "Services", "The Share menu and where it can send things.", 2, "easy", "Small add-ons", ["transfer-engine"], None, r"transferengine|sailfishshare|transferui|sailfish-nfcshare|contentaction"),
 ("android", "Android app support", "Services", "Runs Android apps. Part of it is Android itself, which is open, but Jolla's package isn't.", 3, "medium", "Waydroid", [], D+"Android_Compatibility/", r"appsupport|alien|apkd|libapkd"),
 ("secrets", "Password and key storage", "Services", "Keeps passwords and keys for apps.", 3, "", "", ["sailfish-secrets"], A+"Apps_and_MW/Secrets_and_Crypto/", r"sailfishsecrets|sailfishcrypto|sqlcipher|sailfish-access-control|libtls-padding"),
 ("sandbox", "App sandbox", "Services", "Limits what each app may use.", 4, "", "", ["sailjail", "sailjail-permissions"], D+"Security/", r"sailjail|firejail|xdg-dbus-proxy"),
 ("packages", "Package management", "Services", "Installs and updates packages.", 4, "", "", ["ssu"], D+"Software_Packaging/", r"^ssu|PackageKit|zypp|libsolv|^rpm$|deltarpm"),

 ("qt", "Qt 5.6 with Jolla's changes", "Middleware", "The framework all the apps and the UI are written in.", 5, "", "", ["qtbase", "qtwayland"], D+"Qt/", r"^qt5-|qtscenegraph|qtchooser|quazip|libsailfishapp|mapplauncherd|mlite|amber|qtsparql|libqt5sparql|qtcontacts"),
 ("telephony", "Calls, SMS and mobile data", "Middleware", "Talks to the modem and handles calls and messages. One add-on for MediaTek modems is closed.", 5, "hard", "Only the MediaTek add-on, which other phones don't need", ["ofono", "voicecall"], A+"Networking/Cellular_Telephony_Architecture/", r"ofono|voicecall|telepathy|commhistory|mms-|cell-broadcast|mobile-broadband|provisioning|simkit|libwsp|farstream|libnice"),
 ("network", "Wi-Fi, VPN and Bluetooth", "Middleware", "Connections of every kind.", 5, "easy", "Only small default settings are closed", ["connman", "bluez5"], A+"Networking/", r"connman|connection|wpa_|bluez|bluebinder|obex|openvpn|openconnect|openfortivpn|vpnc|ppp|pptp|xl2tpd|iw$|crda|wireless-regdb|iptables|iproute|dummy_netd|tayga|gsupplicant|pacrunner"),
 ("data", "Contacts, calendar and mail engines", "Middleware", "The storage and services under the personal apps.", 4, "", "", ["nemo-qml-plugin-contacts", "mkcal"], A+"Apps_and_MW/", r"nemo-qml-plugin-(contacts|calendar|email|messages|alarms|notifications)|contactsd|mkcal|calendarcore|qmf|timed|libphonenumber|libical"),
 ("audio", "Sound, video and camera engine", "Middleware", "Plays and records, through the Android drivers.", 4, "easy", "Only a small settings package is closed", ["gst-droid", "droidmedia"], A+"Multimedia/", r"gstreamer|pulseaudio|droidmedia|gecko-camera|ffmpeg|ohm|ngf|profiled|alsa|grilo|libresource|policy-settings|audiosystem|nemo-gstreamer|nemo-qtmultimedia|libcanberra|prolog|libtrace"),
 ("sensors", "Location, NFC and sensors", "Middleware", "GPS, NFC, rotation and light sensors.", 3, "", "", ["sensorfw", "nfcd"], A+"Apps_and_MW/Positioning/", r"geoclue|nfc|libncicore|libnciplugin|sensor"),
 ("system", "Phone system services", "Middleware", "Screen, buttons, battery, USB and system settings.", 5, "easy", "Only small settings files are closed", ["mce", "nemo-qml-plugin-systemsettings"], None, r"^mce|libmce|dsme|usb-moded|nemo-qml|libkeepalive|libiphb|sailfish-setup|sailfish-version|sailfish-locale|systemd-config-sailfish|jolla-sessions|user-managerd|yamui|sailfish-minui|jolla-actdead|mtp|thumbnaild|symbiosis|jolla-toh|libiodata|libdbus|libglibutil|libshadow|libmlocale|oneshot|basesystem"),
 ("maliit", "Keyboard engine (Maliit)", "Middleware", "Connects the on-screen keyboard to the apps.", 3, "", "", ["maliit-framework"], None, r"maliit"),

 ("hybris", "Android driver bridge", "Hardware", "Lets Linux use the phone's Android drivers.", 5, "", "", ["libhybris", "libgbinder"], D+"Architecture/", r"hybris|gbinder|binder-utils|hwcomposer"),
 ("kernel", "Kernel and phone setup", "Hardware", "The Linux kernel and the settings for this phone model. The kernel is GPL, but its source for the 2026 Jolla Phone wasn't on Jolla's GitHub when checked. Jolla gives it on request.", 5, "", "", ["droid-hal-device"], D+"Architecture/", r"droid-hal(?!.*vbmeta)|droid-config"),
 ("drivers", "Phone maker's drivers", "Hardware", "Files from the chip and phone makers. The package says it's open, but the drivers inside are not. Nearly every phone has this problem.", 5, "hard", "Only on phones with open drivers, such as the PinePhone", [], None, r"droid-system|vbmeta|platform-images"),
 ("factory", "Factory test app", "Hardware", "Checks the hardware.", 1, "easy", "Not needed to use the phone", [], None, r"^csd|sailfish-aml"),

 ("base", "Linux base system", "Base", "The same system libraries and tools as on other Linux systems.", 5, "", "", ["systemd", "glibc"], D+"Architecture/", r"."),
]
FORCE = {"drivers": 0.0}  # The licence label is about the packaging, not the driver files.


def main(tsv, repofile):
    repos = json.load(open(repofile))
    rows = [r for r in csv.reader(open(tsv), delimiter="\t") if not re.match(SKIP, r[0])
            and not r[1].endswith(".bso") and "next153" not in r[0]]  # community builds and a browser preview
    parts = {c[0]: [] for c in C}
    for name, version, size, licence, url in rows:
        cid = next(c[0] for c in C if re.search(c[9], name))
        parts[cid].append(dict(name=name, licence=licence, size=int(size), open="ropriet" not in licence,
                               counts=not re.search(IGNORE, name) and int(size) > 0,
                               url=url if url.startswith("http") and "unknown" not in url and "bitbucket.org/jolla" not in url else None))
    out = []
    for cid, name, layer, what, imp, swap, how, rs, docs, _ in C:
        real = [p for p in parts[cid] if p["counts"]]
        assert real, cid
        links = []
        for r in rs:
            assert r in repos, f"no repository called {r}"
            best = sorted(repos[r], key=lambda x: "/sailfishos/" not in x[0])[0]
            links.append(dict(name=r, url=best[0], updated=best[2]))
        share = FORCE.get(cid, sum(p["open"] for p in real) / len(real))
        out.append(dict(id=cid, name=name, layer=layer, what=what, importance=imp, open=round(100 * share),
                        packages=len(real), closed=sorted(p["name"] for p in real if not p["open"]),
                        swap=swap or None, replacement=how or None, repos=links, docs=docs))
    every = [p for ps in parts.values() for p in ps if p["counts"]]
    s = lambda cs, w: round(sum(c["open"] * w(c) for c in cs) / sum(w(c) for c in cs))
    sail = [c for c in out if c["layer"] in ("UI", "Apps", "Services")]
    data = dict(system="Sailfish OS", version="5.2.0.22", device="Jolla Phone (2026)", checked="2026-12-31",
                scores=dict(weighted=s(out, lambda c: c["importance"]), visible=s(sail, lambda c: c["importance"]),
                            packages=round(100 * sum(p["open"] for p in every) / len(every))),
                counts=dict(packages=len(every), closed=sum(not p["open"] for p in every)), components=out)
    json.dump(data, open("components.json", "w"), indent=1, ensure_ascii=False)
    page = open("page.html").read()
    assert page.count("/*DATA*/") == 1
    open("index.html", "w").write(page.replace("/*DATA*/", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")))
    print(data["scores"], data["counts"], len(out))
    for c in out:
        print(f'{c["open"]:4} {c["importance"]} {c["packages"]:4} {c["layer"]:10} {c["name"]:38} {" ".join(c["closed"])[:110]}')
    print("BASE:", " ".join(p["name"] for p in parts["base"] if p["counts"]))


main(*sys.argv[1:])
