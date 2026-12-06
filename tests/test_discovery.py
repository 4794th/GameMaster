import json

from gamemaster import discovery


def device(udid, name, reality="physical", platform="iOS", tunnel="connected", pairing="paired",
           model="iPhone 17 Pro", os_version="27.2.1"):
    return {"identifier": f"id-{udid}",
            "hardwareProperties": {"udid": udid, "marketingName": model, "platform": platform, "reality": reality},
            "deviceProperties": {"name": name, "osVersionNumber": os_version},
            "connectionProperties": {"tunnelState": tunnel, "pairingState": pairing}}


def devicectl(devs, code=0, usb=(), network=(), table=""):
    """A runner that behaves like `xcrun devicectl list devices` (JSON and text) and `idevice_id -l` / `-n`."""
    def run(argv, input=None):
        if argv[0] == "idevice_id":
            found = usb if argv[1] == "-l" else network
            return 0, "\n".join(found)
        if argv[:4] == ["xcrun", "devicectl", "list", "devices"]:
            if "--json-output" in argv:
                if code == 0:
                    with open(argv[argv.index("--json-output") + 1], "w") as f:
                        json.dump({"info": {}, "result": {"devices": devs}}, f)
                return code, ""
            return 0, table
        return 1, ""
    return run


def test_only_physical_iphones_are_listed():
    devs = [device("U1", "My iPhone"), device("U2", "Simulator", reality="simulated"),
            device("U3", "Apple Watch", platform="watchOS")]
    assert discovery.devices(devicectl(devs)) == [
        {"udid": "U1", "name": "My iPhone", "model": "iPhone 17 Pro", "os": "27.2.1",
         "connected": True, "paired": True}]


def test_a_phone_off_the_cable_is_listed_but_not_connected():
    got = discovery.devices(devicectl([device("U1", "My iPhone", tunnel="disconnected")]))
    assert got[0]["connected"] is False


def test_an_unpaired_phone_says_so():
    assert discovery.devices(devicectl([device("U1", "P", pairing="unpaired")]))[0]["paired"] is False


def test_a_cabled_phone_is_connected_even_though_apples_tunnel_is_closed():
    # devicectl reports tunnelState "disconnected" for a phone that is plugged in and paired: the tunnel only opens
    # when a command needs it. The USB list (libimobiledevice) is what says the phone is really there.
    phone = device("U1", "My iPhone", tunnel="disconnected")
    assert discovery.devices(devicectl([phone], usb=["U1"]))[0]["connected"] is True


def test_a_phone_found_over_the_network_is_connected():
    phone = device("U1", "My iPhone", tunnel="disconnected")
    assert discovery.devices(devicectl([phone], network=["U1"]))[0]["connected"] is True


REAL_UDID = "00008160-000A408C0150000A"          # the shape of a real one (made-up digits)


def test_devicectls_own_table_says_available_when_libimobiledevice_is_missing():
    phone = device(REAL_UDID, "My iPhone", tunnel="disconnected")
    table = (f"Name  Identifier  State  Model\n"
             f"My iPhone              {REAL_UDID} (UDID)              available (paired)   iPhone (iPhone19,4)          physical\n")
    assert discovery.devices(devicectl([phone], table=table))[0]["connected"] is True


def test_an_unavailable_phone_is_not_connected():
    phone = device(REAL_UDID, "My iPhone", tunnel="disconnected")
    table = f"My iPhone              {REAL_UDID} (UDID)              unavailable   iPhone (iPhone19,4)          physical\n"
    assert discovery.devices(devicectl([phone], table=table))[0]["connected"] is False


def test_another_phone_on_the_cable_does_not_make_this_one_connected():
    phone = device("U1", "My iPhone", tunnel="disconnected")
    assert discovery.devices(devicectl([phone], usb=["U2"]))[0]["connected"] is False


def test_devicectl_failing_means_no_devices():
    assert discovery.devices(devicectl([], code=1)) == []


def test_a_device_without_a_udid_is_skipped():
    bad = device("", "Ghost")
    assert discovery.devices(devicectl([bad])) == []


IDENTITIES = '''  1) AAAA1111AAAA1111AAAA1111AAAA1111AAAA1111 "Apple Development: Jo Doe (ABCDE12345)"
  2) BBBB2222BBBB2222BBBB2222BBBB2222BBBB2222 "Apple Development: Jo Doe (FGHIJ67890)"
  3) CCCC3333CCCC3333CCCC3333CCCC3333CCCC3333 "Developer ID Application: Jo Doe (ZZZZZ99999)"
     3 valid identities found
'''


def security(subjects):
    """A runner for `security` and `openssl`: subjects maps certificate name -> RFC2253 subject line."""
    def run(argv, input=None):
        if argv[:2] == ["security", "find-identity"]:
            return 0, IDENTITIES
        if argv[:2] == ["security", "find-certificate"]:
            name = argv[argv.index("-c") + 1]
            return 0, f"-----BEGIN CERTIFICATE-----\n{name}\n-----END CERTIFICATE-----\n"
        if argv[0] == "openssl":
            for name, subject in subjects.items():
                if name in input:
                    return 0, f"subject={subject}"
        return 1, ""
    return run


def test_team_id_is_the_certificate_ou():
    subjects = {"Apple Development: Jo Doe (ABCDE12345)": "UID=U,CN=Apple Development: Jo Doe (ABCDE12345),OU=TEAM000001,O=Jo Doe,C=US",
                "Apple Development: Jo Doe (FGHIJ67890)": "UID=U,CN=x,OU=TEAM000002,O=Jo Doe Studio,C=US"}
    got = discovery.teams(security(subjects))
    assert got == [{"id": "TEAM000001", "name": "Jo Doe"}, {"id": "TEAM000002", "name": "Jo Doe Studio"}]


def test_the_same_team_twice_is_listed_once():
    subjects = {"Apple Development: Jo Doe (ABCDE12345)": "OU=TEAM000001,O=Jo Doe",
                "Apple Development: Jo Doe (FGHIJ67890)": "OU=TEAM000001,O=Jo Doe"}
    assert [t["id"] for t in discovery.teams(security(subjects))] == ["TEAM000001"]


def test_only_development_certificates_count():
    subjects = {"Developer ID Application: Jo Doe (ZZZZZ99999)": "OU=NOPE000000,O=x"}
    assert discovery.teams(security(subjects)) == []


def test_no_identities_means_no_teams():
    assert discovery.teams(lambda argv, input=None: (0, "     0 valid identities found")) == []
    assert discovery.teams(lambda argv, input=None: (1, "")) == []


def test_a_subject_without_a_team_like_ou_is_ignored():
    subjects = {"Apple Development: Jo Doe (ABCDE12345)": "OU=not a team id,O=x"}
    assert discovery.teams(security(subjects)) == []
